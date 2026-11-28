# Arquitectura del monolito modular

Este documento explica cómo el monolito implementa el PRD y qué cambia al
separarlo en microservicios.

## 1. Módulos y dueños de datos

Cada módulo tiene **su propia base de datos** (un router de Django la elige
según el módulo). No hay `ForeignKey` entre módulos: se referencian por guía o
UUID. La prueba `tests/unitarias/test_arquitectura.py` falla si alguien rompe
estas reglas.

| Módulo | Base | Es dueño de | Contrato público |
| --- | --- | --- | --- |
| `registro` | `logistica_registro` | Envío y datos personales de remitente/destinatario. Orquesta la saga. | `obtener_datos_logisticos` |
| `cobros` | `logistica_cobros` | Tarifas, recargos y transacciones (consistencia fuerte). | `cotizar`, `preautorizar`, `capturar`, `anular`, `reembolsar` |
| `gestion_detalles` | `logistica_gestion_detalles` | Sucursales, empleados y roles, estado operativo (fuente de verdad), bitácora y outbox. | `registrar_envio`, `cancelar_por_cliente`, `cancelar_por_sistema` |
| `monitoreo` | `logistica_monitoreo` | Vista pública del rastreo (consistencia eventual). | `aplicar_evento` |
| `notificaciones` | `logistica_notificaciones` | Medios de contacto, asociación evento → aviso e historial. | `notificar_resultado_envio`, `procesar_evento_operativo` |
| `common` | — | Utilidades sin dueño de negocio: identidad, permisos, errores, reintentos, geografía. | — |

### Cómo se comunican

```
apps/<modulo>/
├── interfaz.py   ← lo ÚNICO que otros módulos pueden usar (recibe y devuelve dict/str)
├── clientes.py   ← lo ÚNICO que importa la interfaz de otros módulos (el "puerto")
├── services.py   ← lógica de negocio; solo toca modelos propios
└── models.py     ← tablas propias
```

En el monolito, `clientes.py` llama a la `interfaz` del otro módulo en el
mismo proceso. En la fase distribuida, `clientes.py` hará peticiones HTTP con
timeout (o publicará en una cola) y traducirá errores de red a
`ServicioNoDisponible`. **Nada más cambia**: la saga, los reintentos y las
compensaciones ya están escritos contra esa interfaz.

```mermaid
flowchart LR
    R[Registro] -->|preautorizar / capturar / anular / reembolsar| C[Cobros]
    R -->|registrar / cancelar| G[Gestión de detalles]
    R -->|resultado del envío| N[Notificaciones]
    G -.->|outbox: eventos| M[Monitoreo]
    G -.->|outbox: eventos| N
    G -->|datos de contacto para el repartidor| R
```

## 2. Saga de creación del envío (orquestada por Registro)

```mermaid
sequenceDiagram
    participant Cli as Cliente
    participant R as Registro
    participant C as Cobros
    participant G as Gestión
    participant N as Notificaciones
    Cli->>R: POST /envios (Idempotency-Key)
    R->>C: cotizar
    R->>R: Envío PENDIENTE_PAGO
    R->>C: preautorizar (clave preauth-<id>)
    alt rechazado
        R->>R: CANCELADO (PAGO_RECHAZADO), sin guía
        R->>N: aviso con el motivo
    else aprobado
        R->>R: genera guía MX-CMX-YUC-2026-XXXXXXXX
        R->>G: registrar_envio (hasta 3 intentos)
        alt Gestión falla
            R->>G: cancelar_por_sistema (por si alcanzó a guardar)
            R->>C: reembolsar → ANULADA (no hubo cargo)
            R->>R: CANCELADO (FALLA_SERVICIO)
            R->>N: aviso
        else Gestión OK
            R->>C: capturar (hasta 3 intentos)
            R->>R: CONFIRMADO
            R->>N: aviso con la guía
        end
    end
```

Garantías:

- **Sin cargos dobles.** La creación es idempotente por `(cliente, Idempotency-Key)`. Cada paso hacia Cobros es idempotente por clave o por estado, y la captura no ocurre dos veces.
- **Sin cargos huérfanos.** Si una compensación falla, el envío queda con `requiere_conciliacion=True`. El servicio `conciliador` la termina después.
- **Sin esperas infinitas.** Los reintentos usan retroceso exponencial. PostgreSQL corta consultas con `statement_timeout` y bloqueos con `lock_timeout`.

## 3. Máquina de estados del paquete (Gestión de detalles)

```mermaid
stateDiagram-v2
    [*] --> CONFIRMADO
    CONFIRMADO --> RECOLECCION_ASIGNADA: operador origen asigna repartidor
    RECOLECCION_ASIGNADA --> RECOLECTADO: repartidor asignado
    RECOLECTADO --> RECIBIDO_EN_SUCURSAL: operador origen
    CONFIRMADO --> RECIBIDO_EN_SUCURSAL: operador origen (entrega en sucursal)
    RECIBIDO_EN_SUCURSAL --> EN_TRANSITO: operador origen
    EN_TRANSITO --> EN_SUCURSAL_DESTINO: operador destino
    EN_SUCURSAL_DESTINO --> EN_REPARTO: operador destino asigna repartidor
    RECIBIDO_EN_SUCURSAL --> EN_REPARTO: misma sucursal origen/destino
    EN_REPARTO --> ENTREGADO: repartidor asignado
    RECOLECCION_ASIGNADA --> INCIDENCIA
    EN_TRANSITO --> INCIDENCIA
    EN_REPARTO --> INCIDENCIA
    INCIDENCIA --> CONFIRMADO: se reprograma la recolección
    INCIDENCIA --> EN_TRANSITO: continúa el viaje
    INCIDENCIA --> EN_SUCURSAL_DESTINO: reintento de entrega
    CONFIRMADO --> CANCELADO: cliente
    RECOLECCION_ASIGNADA --> CANCELADO: cliente
    ENTREGADO --> [*]
    CANCELADO --> [*]
```

**Regla de cancelación:**

- *Recolección a domicilio:* el cliente cancela hasta `RECOLECCION_ASIGNADA`. Desde `RECOLECTADO` el paquete ya está en manos de un repartidor.
- *Entrega en sucursal:* el cliente cancela solo en `CONFIRMADO`, antes de que la sucursal lo reciba.

## 4. Roles y permisos

La identidad llega en `X-User-Role` y `X-User-Id`. En producción los pondrá el
API Gateway tras validar la sesión, y eliminará los que mande el cliente.

Hay dos niveles de control:

1. **Por rol (vista).** Las clases de `apps/common/permisos.py` responden 403 si el rol no corresponde.
2. **Por objeto (servicio).** Gestión verifica que `X-User-Id` sea un empleado activo con ese rol. Después comprueba que esté involucrado en el envío: sucursal de origen o destino, o repartidor asignado. Si no lo está, responde 404 para no revelar envíos ajenos.

| Acción | CLIENTE | OPERADOR_SUCURSAL | REPARTIDOR |
| --- | --- | --- | --- |
| Cotizar, rastrear, ver sucursales | ✔ (público) | ✔ | ✔ |
| Crear y pagar envío | ✔ | — | — |
| Ver / cancelar sus envíos | ✔ (solo propios) | — | — |
| Ver envíos operativos | — | los de su sucursal | los asignados a él |
| Asignar recolección / reparto | — | ✔ (su sucursal) | — |
| Recibir / despachar en sucursal | — | ✔ (su sucursal) | — |
| Recolectar / entregar | — | — | ✔ (si está asignado) |
| Reportar incidencia | — | ✔ | ✔ (si está asignado) |
| Ver domicilio y teléfono | — | ✔ | solo el de su etapa |

## 5. Consistencia eventual del rastreo (outbox)

Cada cambio de estado en Gestión guarda, **en la misma transacción**, el
envío, el evento de bitácora y un `MensajeOutbox`. El servicio `worker-outbox`
(comando `procesar_outbox --continuo`) entrega los pendientes cada 5 s a
Monitoreo y Notificaciones:

- Si alguno está caído, el mensaje se reintenta en la siguiente vuelta. Los eventos no se pierden.
- La entrega es "al menos una vez". Los consumidores descartan duplicados por `evento_id`.
- Si un evento llega tarde, Monitoreo lo agrega al historial sin retroceder el estado actual.
- `select_for_update(skip_locked=True)` permite correr varios workers en paralelo.

## 6. Demostrar fallas (`X-Simular-Falla`)

Con `PERMITIR_INYECCION_FALLAS=true` se puede mandar el encabezado con uno o
varios puntos separados por coma:

| Punto | Efecto |
| --- | --- |
| `gestion.registrar` | Criterio 3: Gestión no guarda → se anula la preautorización |
| `cobros.preautorizar` | Cobros no responde → CANCELADO sin cargo |
| `cobros.capturar` | Falla la captura → compensación completa |
| `cobros.reembolsar` | La compensación falla → queda para conciliación |
| `gestion.cancelar` | Gestión no responde al cancelar |
| `notificaciones` | El aviso falla, pero el envío NO se revierte |

Tarjetas de prueba: `4242424242424242` aprueba, `4000000000000002` declina,
`4000000000009995` sin fondos, `4000000000000069` vencida, `4000000000000119`
la pasarela no responde.

## 7. Del monolito a microservicios

| Hoy (monolito) | Fase distribuida |
| --- | --- |
| `clientes.py` llama a `interfaz.py` en proceso | `clientes.py` hace HTTP con timeout vía Service Discovery |
| 5 bases en un servidor PostgreSQL | Cada servicio con su servidor; fragmentación por `region` (ya existe el campo) |
| Encabezados de identidad confiados | El API Gateway valida la sesión e inyecta los encabezados |
| Outbox leído por un comando | Outbox publicado a una cola (RabbitMQ/Kafka) |
| Un contenedor `web` | Un contenedor por servicio detrás de Nginx, con réplicas |
