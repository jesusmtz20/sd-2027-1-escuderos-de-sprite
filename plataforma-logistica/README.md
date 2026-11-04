# Plataforma Logística de Envíos

**Equipo:** Escuderos de Sprite · Sistemas Distribuidos

Monolito modular en Django + DRF que implementa el [PRD](docs/PRD.md). Tiene
cinco módulos: Registro, Cobros, Gestión de detalles, Monitoreo y
Notificaciones. Cada uno es dueño de su propia base de datos y solo se
comunica con los demás por un contrato (`interfaz.py`), así que se puede
separar en microservicios sin reescribir la lógica.

El diseño completo está en [docs/arquitectura.md](docs/arquitectura.md).

## Levantar el proyecto

Requisitos: Docker y Docker Compose (v2.24 o superior).

```bash
docker compose up --build
```

Esto levanta cuatro contenedores:

| Servicio | Qué hace |
| --- | --- |
| `db` | PostgreSQL 18 con 6 bases: `logistica_core` + una por módulo |
| `web` | Aplica migraciones en todas las bases y sirve la API en http://localhost:8000 |
| `worker-outbox` | Entrega los eventos de Gestión a Monitoreo y Notificaciones cada 5 s |
| `conciliador` | Termina envíos que quedaron a medias (cada 60 s) |

Una vez arriba:

- **Swagger (para probar todo sin frontend):** http://localhost:8000/api/docs/
- **Salud:** http://localhost:8000/salud/
- **Admin de Django:** http://localhost:8000/admin/. Primero crea un usuario con `docker compose exec web python manage.py createsuperuser`.
- **Colección de Postman:** importa [docs/postman_coleccion.json](docs/postman_coleccion.json) y ejecuta las carpetas en orden.

En Swagger, presiona **Authorize** y llena `X-User-Role` y `X-User-Id`. Para
crear envíos agrega también el encabezado `Idempotency-Key` con un UUID nuevo.

## Pruebas

```bash
docker compose run --rm web pytest
```

Sin Docker, con SQLite:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
DB_MOTOR=sqlite pytest
```

| Archivo | Qué cubre |
| --- | --- |
| `tests/integracion/test_historia_generacion_pago.py` | Los 3 criterios de aceptación, idempotencia, fallas de Cobros y conciliación |
| `tests/integracion/test_operaciones.py` | Flujos de recolección y entrega en sucursal, permisos por rol y sucursal, incidencias |
| `tests/integracion/test_cancelacion.py` | Reglas de cancelación y reembolso |
| `tests/integracion/test_rastreo_y_outbox.py` | Consistencia eventual, reintentos del outbox, duplicados, eventos desordenados |
| `tests/integracion/test_identidad_y_api.py` | Encabezados de identidad, endpoints públicos, OpenAPI |
| `tests/unitarias/` | Tarifas, zonas, guías, pasarela, reintentos y la **prueba de arquitectura** |

## Identidad simulada

| Encabezado | Valores |
| --- | --- |
| `X-User-Role` | `CLIENTE`, `OPERADOR_SUCURSAL`, `REPARTIDOR` |
| `X-User-Id` | Cliente: cualquier ID (`cli-102`). Personal: debe existir (ver abajo). |

Se precarga una sucursal por estado (`SUC-CMX-01`, `SUC-YUC-01`, …) y este personal de demostración:

| ID | Rol | Sucursal |
| --- | --- | --- |
| `op-cmx-01` | OPERADOR_SUCURSAL | Ciudad de México |
| `rep-cmx-01`, `rep-cmx-02` | REPARTIDOR | Ciudad de México |
| `op-yuc-01` / `rep-yuc-01` | Operador / Repartidor | Mérida |
| `op-jal-01` / `rep-jal-01` | Operador / Repartidor | Guadalajara |
| `op-nle-01` / `rep-nle-01` | Operador / Repartidor | Monterrey |

## Endpoints

| Método y ruta | Quién | Para qué |
| --- | --- | --- |
| `POST /api/v1/cobros/cotizaciones/` | público | Cotizar antes de enviar |
| `GET /api/v1/cobros/tarifas/` | público | Tarifas y recargos vigentes |
| `POST /api/v1/envios/` | CLIENTE | Registrar y pagar (requiere `Idempotency-Key`) |
| `GET /api/v1/envios/` · `GET /api/v1/envios/{guía o id}/` | CLIENTE | Mis envíos |
| `POST /api/v1/envios/{guía}/cancelar/` | CLIENTE | Cancelar y reembolsar |
| `GET /api/v1/monitoreo/{guía}/` | público | Rastreo |
| `GET /api/v1/operaciones/envios/` · `.../{guía}/` | OPERADOR, REPARTIDOR | Envíos de mi sucursal o asignados a mí |
| `POST /api/v1/operaciones/envios/{guía}/eventos/` | OPERADOR, REPARTIDOR | Registrar un avance: `{"estado": "...", ...}` |
| `GET /api/v1/operaciones/repartidores/` | OPERADOR | Repartidores de mi sucursal |
| `GET /api/v1/operaciones/sucursales/` | público | Sucursales activas |
| `GET /api/v1/cobros/transacciones/` | CLIENTE, OPERADOR | Transacciones (el cliente ve las suyas) |
| `GET /api/v1/notificaciones/` | CLIENTE, OPERADOR | Avisos enviados |

## Datos de prueba

- **Tarjetas:**
  - `4242424242424242` aprueba
  - `4000000000000002` declina
  - `4000000000009995` sin fondos
  - `4000000000000069` vencida
  - `4000000000000119` la pasarela no responde
- **Guía:** `MX-<origen>-<destino>-<año>-<8 caracteres>`, con códigos ISO de estado. Por ejemplo, `MX-CMX-YUC-2026-7K3QF9XA`. En la entrada se aceptan alias como `CDMX` o nombres como `Yucatán`.
- **Tarifa (estilo DHL/FedEx):**
  - El peso facturable es el mayor entre el real y el volumétrico (L×A×H/5000), redondeado al medio kilo.
  - Hay 4 zonas: mismo estado, misma región, región colindante, resto del país.
  - Recargos: combustible 15 %, recolección $65 y seguro opcional de 1.5 % (mínimo $30).
  - Al final se suma el IVA.
- **Simular fallas:** encabezado `X-Simular-Falla` (ver [arquitectura §6](docs/arquitectura.md#6-demostrar-fallas-x-simular-falla)).

## Estructura

```
plataforma-logistica/
├── config/                 settings (una base por módulo), router de bases, urls
├── apps/
│   ├── common/             identidad por encabezados, permisos, errores, reintentos, geografía, fallas simuladas
│   ├── registro/           envío + datos personales; orquesta la saga (services.py)
│   ├── cobros/             tarifas, pasarela simulada, transacciones
│   ├── gestion_detalles/   sucursales, empleados, máquina de estados, bitácora, outbox
│   ├── monitoreo/          rastreo público (vista de lectura)
│   └── notificaciones/     contactos, plantillas e historial de avisos
├── tests/                  unitarias/ e integracion/
├── docs/                   PRD, arquitectura, colección de Postman
├── docker/postgres/        script que crea las bases por módulo
├── Dockerfile
└── docker-compose.yml
```

Cada módulo de dominio sigue la misma forma: `models.py`, `services.py`
(lógica), `interfaz.py` (contrato público), `clientes.py` (llamadas a otros
módulos), `serializers.py`, `views.py`, `urls.py` y `admin.py`.

## Comandos útiles

```bash
docker compose exec web python manage.py migrar_todo        # migraciones en las 6 bases
docker compose exec web python manage.py procesar_outbox     # entrega eventos una vez
docker compose exec web python manage.py conciliar_envios    # concilia una vez
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose logs -f worker-outbox                         # ver los avisos "enviados"
docker compose down -v                                       # borra todo, incluidas las bases
```
