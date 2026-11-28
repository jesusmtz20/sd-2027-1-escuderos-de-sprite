# Arquitectura

## 1. Componentes y dueños de datos

```mermaid
flowchart TB
    U[Cliente / Operador / Repartidor<br/>Postman · Swagger] -->|HTTP :8000| GW

    subgraph GW[API Gateway · Nginx]
      direction LR
      R1[enrutar por prefijo] --- R2[balancear réplicas] --- R3[timeouts y cola limitada]
    end

    GW -->|/api/v1/envios| REG[Registro ×1]
    GW -->|/api/v1/cobros| COB[Cobros ×2]
    GW -->|/api/v1/operaciones| GES[Gestión de detalles ×2]
    GW -->|/api/v1/monitoreo| MON[Monitoreo ×2]
    GW -->|/api/v1/notificaciones| NOT[Notificaciones ×1]

    REG -- "HTTP /interno/ (saga)" --> COB
    REG -- "HTTP /interno/" --> GES
    REG -- "HTTP /interno/" --> NOT
    GES -- "HTTP /interno/ (datos del domicilio)" --> REG
    OUT[[worker outbox]] -. "eventos HTTP" .-> MON
    OUT -. "eventos HTTP" .-> NOT
    CON[[conciliador]] --- REG

    REG --- DR[(db-registro)]
    COB --- DC[(db-cobros)]
    GES --- DG[(db-gestion)]
    OUT --- DG
    MON --- DM[(db-monitoreo)]
    NOT --- DN[(db-notificaciones)]
```

| Servicio | Réplicas | Base | Es dueño de |
| --- | --- | --- | --- |
| **Registro** | 1 + conciliador | `db-registro` | El envío y los datos personales de remitente y destinatario. Orquesta la saga. |
| **Cobros** | 2 | `db-cobros` | Tarifas, recargos y transacciones. Consistencia fuerte. |
| **Gestión de detalles** | 2 + worker outbox | `db-gestion` | Sucursales, empleados y roles; estado operativo del paquete (fuente de verdad); bitácora; outbox. |
| **Monitoreo** | 2 | `db-monitoreo` | Vista pública del rastreo, construida por eventos (consistencia eventual). |
| **Notificaciones** | 1 | `db-notificaciones` | Medios de contacto, asociación evento → aviso, historial de avisos. |
| **Gateway** | 1 (se reinicia solo) | — | Nada: solo enruta. |

Reglas que verifica `pruebas_e2e/test_arquitectura.py`:
- Ningún servicio importa código de otro. Solo comparten la librería `comun/`, que no conoce a ningún servicio.
- Toda llamada a otro servicio sale de `clientes.py`.
- Solo el gateway publica un puerto; cada servicio apunta a su propia base.

## 2. Cómo se comunican

**Peticiones de usuarios.** Entran por el gateway, que:
- enruta por prefijo de URL;
- elige réplica por round robin y salta las que no responden (`proxy_next_upstream`, solo en GET);
- agrega un `X-Request-Id` que todos los servicios escriben en sus logs y reenvían;
- borra cualquier `X-Token-Interno` que mande el cliente;
- no enruta `/interno/`.

**Entre servicios.** HTTP síncrono a `http://<servicio>:8000/interno/...` con `logistica_comun/http.py`:
- **Descubrimiento:** el DNS de Docker resuelve `cobros` a las réplicas vivas.
- **Timeouts:** 1 s para conectar y 3 s para leer. Nunca se espera indefinidamente.
- **Errores:** red caída, timeout o 5xx se convierten en `ServicioNoDisponible`, que se reintenta. Un 4xx se convierte en el **mismo error** que lanzó el otro servicio (un 409 de Gestión llega a Registro como `TransicionNoPermitida`), y no se reintenta.
- **Autenticación:** secreto compartido en `X-Token-Interno`.

**Eventos.** Gestión no llama a Monitoreo ni a Notificaciones mientras atiende una petición. Guarda el evento en su outbox y un worker lo entrega después (ver §5).

## 3. Saga de creación del envío (orquestada por Registro)

```mermaid
sequenceDiagram
    autonumber
    participant C as Cliente
    participant GW as Gateway
    participant R as Registro
    participant CO as Cobros
    participant G as Gestión
    participant N as Notificaciones
    C->>GW: POST /api/v1/envios (Idempotency-Key)
    GW->>R: (X-Request-Id)
    R->>CO: POST /interno/cotizaciones
    R->>R: Envío PENDIENTE_PAGO
    R->>CO: POST /interno/transacciones/preautorizar (clave preauth-<id>)
    alt rechazada
        R->>R: CANCELADO (PAGO_RECHAZADO), sin guía
        R->>N: POST /interno/resultados (motivo)
        R-->>C: 402
    else aprobada
        R->>R: guía MX-CMX-YUC-2026-XXXXXXXX
        R->>G: POST /interno/envios (hasta 3 intentos)
        alt Gestión no responde
            R->>G: cancelar-por-sistema (por si alcanzó a guardar)
            R->>CO: reembolsar → ANULADA
            R->>N: aviso de falla
            R-->>C: 503 (sin cargo)
        else Gestión OK
            R->>CO: capturar (hasta 3 intentos)
            R->>R: CONFIRMADO
            R->>N: aviso con la guía
            R-->>C: 201
        end
    end
```

**Garantías:**
- **Nunca se cobra dos veces.** La creación es idempotente por `(cliente, Idempotency-Key)`. Cada operación de Cobros también es idempotente: preautorizar por su clave; capturar, anular y reembolsar por el estado de la transacción. Nginx nunca reintenta un POST.
- **No hay cargos huérfanos.** Si una compensación falla, el envío queda con `requiere_conciliacion` y el `registro-conciliador` la termina en cuanto el servicio vuelve.
- **El aviso siempre llega.** Si Notificaciones está caído, el aviso se guarda en `AvisoPendiente` y el conciliador lo reenvía.
- **No hay 2PC.** Cada paso es una transacción local en la base de su servicio.

## 4. Máquina de estados del paquete (Gestión de detalles)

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
    RECIBIDO_EN_SUCURSAL --> EN_REPARTO: misma sucursal
    EN_REPARTO --> ENTREGADO: repartidor asignado
    RECOLECCION_ASIGNADA --> INCIDENCIA
    EN_TRANSITO --> INCIDENCIA
    EN_REPARTO --> INCIDENCIA
    INCIDENCIA --> CONFIRMADO: reprogramar recolección
    INCIDENCIA --> EN_TRANSITO: continuar viaje
    INCIDENCIA --> EN_SUCURSAL_DESTINO: reintento de entrega
    CONFIRMADO --> CANCELADO: cliente
    RECOLECCION_ASIGNADA --> CANCELADO: cliente
    ENTREGADO --> [*]
    CANCELADO --> [*]
```

El cliente puede cancelar mientras el paquete no esté en manos de la empresa:
- con recolección a domicilio, hasta `RECOLECCION_ASIGNADA`;
- si lo lleva a sucursal, solo en `CONFIRMADO`.

## 5. Consistencia eventual: el outbox

```mermaid
flowchart LR
    A[Operador registra avance] --> T{{"Una transacción en db-gestion"}}
    T --> E1[EnvioOperativo.estado]
    T --> E2[EventoEnvio · bitácora]
    T --> E3[MensajeOutbox · pendiente]
    W[[worker outbox<br/>cada 3 s]] -->|lee pendientes| E3
    W -->|POST /interno/eventos| M[Monitoreo]
    W -->|POST /interno/eventos| N[Notificaciones]
    M -.->|descarta repetidos por evento_id| M
```

- El cambio de estado y su evento se guardan **juntos**. No puede existir un cambio sin evento ni un evento sin cambio.
- Cada destino se registra por separado en `entregado_a`, así que Notificaciones caído no frena a Monitoreo.
- Los reintentos esperan cada vez más: 5, 10, 20, 40 y 60 s como máximo. Un servicio caído no se bombardea y al volver se pone al día solo.
- La entrega es "al menos una vez". Monitoreo y Notificaciones descartan duplicados por `evento_id`; si un evento llega fuera de orden, Monitoreo no retrocede el estado.
- `select_for_update(skip_locked=True)` permite correr varios workers en paralelo.

## 6. Manejo de fallas

| Si falla… | Qué pasa | Cómo se demuestra |
| --- | --- | --- |
| **Una réplica** (Cobros, Gestión o Monitoreo) | El DNS de Docker la retira y el gateway deja de mandarle tráfico (`max_fails=1 fail_timeout=5s`). Las llamadas internas que la tocaron se reintentan y caen en la otra. | `demo_fallas.py replica` |
| **Gestión completa** | La saga reintenta 3 veces, compensa (anula la preautorización) y responde 503 sin cargo. El conciliador termina la compensación en Gestión cuando vuelve. | `demo_fallas.py gestion` |
| **Cobros completo** | No se puede cotizar: 503 sin crear nada. | `docker compose stop cobros` |
| **La base de Monitoreo** | Los envíos se siguen creando y operando; el rastreo responde 503; los eventos esperan en el outbox y se entregan al volver. | `demo_fallas.py monitoreo` |
| **Notificaciones** | El envío se confirma igual. El aviso queda en `AvisoPendiente` y los eventos en el outbox; ambos se entregan al volver. | `demo_fallas.py notificaciones` |
| **Registro** (para Gestión) | El detalle operativo sigue funcionando, sin los datos de contacto (`"disponible": false`). | prueba `test_si_registro_esta_caido…` |
| **El gateway** | `restart: unless-stopped`: Docker lo levanta en segundos. | `demo_fallas.py gateway` |
| **Exceso de tráfico** | Cola de 60 peticiones por IP a 30/s; el resto recibe 429 en vez de saturar los servicios. | `demo_fallas.py saturacion` |
| **Un servicio lento** | Timeout de 3 s en llamadas internas y de 15 a 60 s en el gateway; `statement_timeout` de 5 s en PostgreSQL. | — |
| **Arranque simultáneo de réplicas** | `migrar_seguro` toma un `pg_advisory_lock`: solo una réplica migra la base. | `docker compose up` |

**Fallas simuladas** con el encabezado `X-Simular-Falla`. El encabezado viaja de servicio en servicio y cada uno revisa los puntos que le tocan:

| Punto | Efecto |
| --- | --- |
| `gestion.registrar` | Criterio 3: Gestión no guarda, así que se anula la preautorización |
| `cobros.preautorizar` · `cobros.capturar` · `cobros.anular` · `cobros.reembolsar` | Falla esa operación de Cobros |
| `gestion.cancelar` | Gestión no responde al cancelar |
| `monitoreo` · `notificaciones` | Ese servicio rechaza eventos o avisos |

## 7. Roles y permisos

Hay dos niveles:
1. **Por rol, en la vista.** Responde 401 sin identidad y 403 si el rol no corresponde.
2. **Por objeto, en el servicio.** Gestión verifica que el empleado exista y esté activo con ese rol, y que esté involucrado en el envío: operador de origen o de destino, o repartidor asignado. Si no lo está, responde **404**, para no revelar que el envío existe.

| Acción | CLIENTE | OPERADOR_SUCURSAL | REPARTIDOR |
| --- | --- | --- | --- |
| Cotizar, rastrear, ver sucursales | ✔ (público) | ✔ | ✔ |
| Crear, ver y cancelar sus envíos | ✔ (solo propios) | — | — |
| Ver envíos operativos | — | los de su sucursal | los asignados a él |
| Asignar recolección o reparto; recibir y despachar | — | ✔ (su sucursal) | — |
| Recolectar y entregar | — | — | ✔ (si está asignado) |
| Ver domicilio y teléfono | — | ✔ | solo el de su etapa |

## 8. Lo que no se hizo (y cómo se haría)

| Pendiente | Cómo se haría |
| --- | --- |
| Fragmentación geográfica de las bases (PRD §9) | El campo `region` ya existe en Registro y Gestión. Se enrutaría a una base por región con un router de Django o con particiones de PostgreSQL. |
| Autenticación real | El gateway validaría un JWT (`auth_request` de Nginx) e inyectaría `X-User-*`. |
| Varias instancias del gateway | Dos Nginx detrás de un balanceador del proveedor de nube, o con keepalived y una IP virtual. |
| Cola de mensajes | El worker del outbox publicaría en RabbitMQ o Kafka en lugar de hacer POST directos. |
| Réplica de lectura de las bases | Replicación de streaming de PostgreSQL; Monitoreo leería de la réplica. |
