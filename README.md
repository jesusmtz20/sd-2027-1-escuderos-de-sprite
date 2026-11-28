# Plataforma Logística de Envíos

**Equipo:** Escuderos de Sprite · Sistemas Distribuidos

| Integrante | GitHub |
| --- | --- |
| Martínez Trejo Jesús | @jesusmtz20 |
| Pérez Nava Francisco Javier | @FranciscoNava1702 |
| Santiago González Kevin | @KevinSantiag0 |
| Victoria Domínguez Alejandro | @VicAlDo23 |

Sistema distribuido para generar, pagar y rastrear envíos de paquetería en México
([PRD](docs/PRD.md)). Son **cinco microservicios Django**, cada uno con **su propia
base PostgreSQL**, detrás de un **API Gateway Nginx**:

```
                      Postman / Swagger / curl
                               │  :8000
                       ┌───────▼────────┐
                       │    gateway     │  Nginx: enruta, balancea, timeouts,
                       │    (Nginx)     │  cola limitada, oculta /interno/
                       └─┬───┬───┬───┬──┘
        ┌────────────────┘   │   │   └──────────────────┐
        ▼                    ▼   ▼                      ▼
   registro ×1         cobros ×2  gestion ×2      monitoreo ×2   notificaciones ×1
   + conciliador                  + worker outbox
        │                    │       │                  │              │
   db-registro          db-cobros  db-gestion      db-monitoreo   db-notificaciones
```

El diseño completo, con diagramas, está en [docs/arquitectura.md](docs/arquitectura.md).
El reporte final está en [docs/reporte-final.pdf](docs/reporte-final.pdf).

## 1. Levantarlo

Requisito: **Docker Desktop** (o Docker Engine con Compose v2.24+). Nada más.

```bash
docker compose up --build -d
```

La primera vez tarda un par de minutos (descarga imágenes y aplica migraciones).
Está listo cuando todos los servicios aparecen `healthy`:

```bash
docker compose ps
curl http://localhost:8000/salud/cobros/      # {"servicio": "cobros", "instancia": "...", "base": "ok"}
```

| Qué | Dónde |
| --- | --- |
| **Swagger de los 5 servicios** (para probar sin frontend) | http://localhost:8000/api/docs/ |
| Salud del gateway / de cada servicio | http://localhost:8000/salud/ · `/salud/<servicio>/` |
| Colección de Postman | Importa [docs/postman_coleccion.json](docs/postman_coleccion.json) y corre las carpetas en orden |

Solo el gateway publica un puerto (8000). Los servicios y las bases no son
alcanzables desde fuera.

## 2. Probarlo

```bash
# Pruebas de cada servicio (con sus dependencias simuladas)
docker compose run --rm registro pytest
docker compose run --rm cobros pytest
docker compose run --rm gestion pytest
docker compose run --rm monitoreo pytest
docker compose run --rm notificaciones pytest

# Pruebas de punta a punta por el gateway + prueba de arquitectura
docker compose --profile pruebas run --rm pruebas
```

O todo junto: `./scripts/probar_todo.sh`

| Pruebas | Qué demuestran |
| --- | --- |
| `pruebas_e2e/test_historia_generacion_pago.py` | Los **3 criterios de aceptación** del PRD, cruzando 4 servicios por HTTP, e idempotencia |
| `pruebas_e2e/test_flujo_operativo.py` | Recolección → entrega, consistencia eventual del rastreo, permisos y cancelación |
| `pruebas_e2e/test_sistema_distribuido.py` | Balanceo entre réplicas, rutas internas ocultas, salud por servicio, trazabilidad |
| `pruebas_e2e/test_arquitectura.py` | Ningún servicio importa código de otro; solo el gateway expone puertos; una base por servicio |
| `servicios/*/pruebas/` | Lógica de cada servicio: saga con servicios caídos, máquina de estados, outbox, tarifas… |

## 3. Demo de fallas en vivo

Con el sistema arriba:

```bash
python3 scripts/demo_fallas.py                 # todos los escenarios, con pausas
python3 scripts/demo_fallas.py replica gestion # solo algunos
```

| Escenario | Qué se apaga | Qué se ve |
| --- | --- | --- |
| `balanceo` | nada | El gateway alterna entre las 2 réplicas de Cobros |
| `replica` | 1 réplica de Cobros | Todo sigue funcionando con la otra |
| `monitoreo` | La base de Monitoreo | Los envíos se siguen creando; el rastreo se pone al día solo al volver |
| `gestion` | Gestión completa | El envío se cancela y la preautorización se anula: criterio 3 con una falla real |
| `notificaciones` | Notificaciones | El envío se confirma; el aviso con la guía llega cuando vuelve |
| `gateway` | El proceso de Nginx | Docker lo reinicia en segundos |
| `saturacion` | nada | 300 peticiones simultáneas: la cola limitada responde 429 al excedente |

También se pueden simular fallas puntuales con el encabezado `X-Simular-Falla`
(por ejemplo `gestion.registrar`); ver [arquitectura §6](docs/arquitectura.md#6-manejo-de-fallas).

## 4. Usarlo

La identidad se simula con dos encabezados (en producción los pondría el gateway
tras validar la sesión):

| Encabezado | Valores |
| --- | --- |
| `X-User-Role` | `CLIENTE`, `OPERADOR_SUCURSAL`, `REPARTIDOR` |
| `X-User-Id` | Cliente: cualquiera (`cli-102`). Personal: uno precargado (abajo) |

Hay una sucursal por estado (`SUC-CMX-01`, `SUC-YUC-01`, …) y este personal:

| ID | Rol | Sucursal |
| --- | --- | --- |
| `op-cmx-01` · `rep-cmx-01` · `rep-cmx-02` | Operador · Repartidores | Ciudad de México |
| `op-yuc-01` · `rep-yuc-01` | Operador · Repartidor | Mérida |
| `op-jal-01` · `rep-jal-01` | Operador · Repartidor | Guadalajara |
| `op-nle-01` · `rep-nle-01` | Operador · Repartidor | Monterrey |

**Endpoints públicos** (todos por `http://localhost:8000`):

| Método y ruta | Servicio | Quién |
| --- | --- | --- |
| `POST /api/v1/cobros/cotizaciones/` · `GET /api/v1/cobros/tarifas/` | Cobros | público |
| `POST /api/v1/envios/` (requiere `Idempotency-Key`) | Registro | CLIENTE |
| `GET /api/v1/envios/` · `GET /api/v1/envios/{guía o id}/` · `POST …/cancelar/` | Registro | CLIENTE |
| `GET /api/v1/monitoreo/{guía}/` | Monitoreo | público |
| `GET /api/v1/operaciones/envios/` · `…/{guía}/` · `POST …/{guía}/eventos/` | Gestión | OPERADOR, REPARTIDOR |
| `GET /api/v1/operaciones/repartidores/` · `GET /api/v1/operaciones/sucursales/` | Gestión | OPERADOR · público |
| `GET /api/v1/cobros/transacciones/` | Cobros | CLIENTE, OPERADOR |
| `GET /api/v1/notificaciones/` | Notificaciones | CLIENTE, OPERADOR |

**Datos de prueba:**
- Tarjetas: `4242424242424242` aprueba · `4000000000000002` declina · `4000000000009995` sin fondos · `4000000000000069` vencida · `4000000000000119` la pasarela no responde.
- Guía: `MX-<origen>-<destino>-<año>-<8 caracteres>`, p. ej. `MX-CMX-YUC-2026-7K3QF9XA`.
- Tarifa estilo DHL/FedEx: peso facturable = mayor entre real y volumétrico (L×A×H/5000); 4 zonas; recargos de combustible, recolección y seguro; IVA.

## 5. Estructura

```
plataforma-logistica/
├── gateway/                 nginx.conf (API Gateway) y Swagger unificado
├── comun/logistica_comun/   librería compartida: cliente HTTP con timeouts, errores,
│                            identidad, fallas simuladas, settings base
├── servicios/
│   ├── registro/            envíos + datos personales; orquesta la saga; conciliador
│   ├── cobros/              tarifas, pasarela simulada, transacciones
│   ├── gestion/             sucursales, personal, máquina de estados, outbox
│   ├── monitoreo/           rastreo público (vista de lectura por eventos)
│   └── notificaciones/      contactos, plantillas e historial de avisos
├── pruebas_e2e/             pruebas de punta a punta y de arquitectura
├── scripts/                 demo de fallas y script de pruebas
├── docker/                  Dockerfile de los servicios
├── docs/                    PRD, arquitectura, reporte final, Postman
└── docker-compose.yml       5 servicios, réplicas, 5 PostgreSQL, gateway, workers
```

Cada servicio tiene la misma forma: `models.py`, `services.py` (lógica),
`views.py` + `urls.py` (API pública), `views_internas.py` + `urls_internas.py`
(API para otros servicios) y `clientes.py` (único lugar desde donde llama a otros
servicios).

## 6. Comandos útiles

```bash
docker compose logs -f gestion-outbox                   # ver los eventos que se entregan
docker compose logs | grep <X-Request-Id>               # seguir una petición por todos los servicios
docker compose exec gestion python manage.py estado_outbox
docker compose exec db-cobros psql -U logistica cobros  # entrar a la base de un servicio
docker compose up -d --scale cobros=3                   # agregar réplicas en caliente
docker compose down                                     # apagar (conserva los datos)
docker compose down -v                                  # apagar y borrar las 5 bases
```
