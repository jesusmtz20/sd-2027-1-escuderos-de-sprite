#!/usr/bin/env python3
"""
Demo en vivo del manejo de fallas. Tira partes REALES del sistema (docker stop)
y muestra cómo responde. Solo usa la librería estándar de Python.

Uso (desde la raíz del repo, con el sistema levantado):
    python3 scripts/demo_fallas.py              # todos los escenarios, con pausas
    python3 scripts/demo_fallas.py replica      # solo uno
    python3 scripts/demo_fallas.py --sin-pausa  # sin esperar Enter entre pasos

Escenarios: balanceo, replica, monitoreo, gestion, notificaciones, gateway, saturacion
"""

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
GATEWAY = "http://localhost:8000"
PAUSAR = "--sin-pausa" not in sys.argv

AZUL, VERDE, ROJO, AMARILLO, GRIS, FIN = "\033[94m", "\033[92m", "\033[91m", "\033[93m", "\033[90m", "\033[0m"


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def titulo(texto):
    print(f"\n{AZUL}{'═' * 72}\n  {texto}\n{'═' * 72}{FIN}")


def paso(texto):
    print(f"\n{AMARILLO}▶ {texto}{FIN}")


def ok(texto):
    print(f"  {VERDE}✔ {texto}{FIN}")


def mal(texto):
    print(f"  {ROJO}✘ {texto}{FIN}")


def nota(texto):
    print(f"  {GRIS}{texto}{FIN}")


def pausa():
    if PAUSAR:
        input(f"{GRIS}  [Enter para continuar]{FIN}")


def http(metodo, ruta, datos=None, encabezados=None, timeout=70):
    cuerpo = json.dumps(datos).encode() if datos is not None else None
    peticion = urllib.request.Request(f"{GATEWAY}{ruta}", data=cuerpo, method=metodo)
    peticion.add_header("Content-Type", "application/json")
    for clave, valor in (encabezados or {}).items():
        peticion.add_header(clave, valor)
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            return respuesta.status, _json(respuesta.read()), dict(respuesta.headers)
    except urllib.error.HTTPError as error:
        return error.code, _json(error.read()), dict(error.headers)
    except (urllib.error.URLError, ConnectionError, TimeoutError) as error:
        return 0, {"error": str(error)}, {}


def _json(contenido):
    try:
        return json.loads(contenido or b"null")
    except ValueError:
        return {"texto": contenido.decode(errors="replace")[:200]}


def docker(*argumentos, capturar=False):
    resultado = subprocess.run(
        ["docker", *argumentos], cwd=RAIZ, check=False, text=True, capture_output=capturar
    )
    return resultado.stdout.strip() if capturar else resultado.returncode


def compose(*argumentos, capturar=False):
    return docker("compose", *argumentos, capturar=capturar)


def esperar(condicion, segundos=90, cada=1.0):
    inicio = time.monotonic()
    while time.monotonic() - inicio < segundos:
        if condicion():
            return time.monotonic() - inicio
        time.sleep(cada)
    return None


def esperar_servicio(nombre):
    tardo = esperar(lambda: http("GET", f"/salud/{nombre}/")[0] == 200)
    if tardo is None:
        mal(f"{nombre} no volvió en 90 s")
    else:
        ok(f"{nombre} disponible de nuevo ({tardo:.0f} s)")


CLIENTE = {"X-User-Role": "CLIENTE", "X-User-Id": "cli-demo"}
OPERADOR_CMX = {"X-User-Role": "OPERADOR_SUCURSAL", "X-User-Id": "op-cmx-01"}


def nuevo_envio():
    datos = {
        "remitente": {"nombre": "Ana Torres", "email": "ana@example.com", "telefono": "5512345678"},
        "origen": {
            "calle": "Av. Insurgentes Sur", "numero": "1602", "colonia": "Crédito Constructor",
            "ciudad": "Ciudad de México", "estado": "CDMX", "codigo_postal": "03940",
        },
        "destinatario": {"nombre": "Carlos Pérez", "telefono": "9991234567"},
        "destino": {
            "calle": "Calle 60", "numero": "491", "colonia": "Centro",
            "ciudad": "Mérida", "estado": "YUC", "codigo_postal": "97000",
        },
        "paquete": {
            "peso_kg": "3.2", "largo_cm": "30", "ancho_cm": "20", "alto_cm": "15",
            "descripcion_contenido": "Libros", "valor_declarado": "0",
        },
        "servicio": "ESTANDAR",
        "modalidad": "RECOLECCION_DOMICILIO",
        "pago": {"numero_tarjeta": "4242424242424242", "titular": "ANA TORRES", "expiracion": "12/30", "cvv": "123"},
    }
    estado, cuerpo, encabezados = http(
        "POST", "/api/v1/envios/", datos, {**CLIENTE, "Idempotency-Key": str(uuid.uuid4())}
    )
    return estado, cuerpo or {}, encabezados


def contenedores(servicio):
    return [c for c in compose("ps", "-q", servicio, capturar=True).splitlines() if c]


def estado_outbox():
    salida = compose("exec", "-T", "gestion", "python", "manage.py", "estado_outbox", capturar=True)
    return salida.splitlines()[-1] if salida else "?"


# ---------------------------------------------------------------------------
# Escenarios
# ---------------------------------------------------------------------------
def balanceo():
    titulo("1 · Balanceo: el gateway reparte las peticiones entre réplicas")
    paso("8 peticiones seguidas a Cobros (tiene 2 réplicas)")
    for numero in range(1, 9):
        estado, _, enc = http("GET", "/api/v1/cobros/tarifas/")
        print(f"  #{numero}  {estado}  atendió la réplica {enc.get('X-Instancia', '?')}  ({enc.get('X-Atendido-Por', '')})")
    nota("Nginx alterna (round robin). El DNS de Docker le dice cuáles réplicas existen.")
    pausa()


def replica():
    titulo("2 · Se cae una réplica de Cobros: el sistema sigue funcionando")
    ids = contenedores("cobros")
    if len(ids) < 2:
        mal("Se necesitan 2 réplicas de cobros levantadas")
        return
    paso(f"docker stop {ids[0][:12]}  (una de las dos réplicas)")
    docker("stop", ids[0], capturar=True)
    paso("Peticiones a Cobros y un envío nuevo (Registro → Cobros por HTTP)")
    for _ in range(4):
        estado, _, enc = http("GET", "/api/v1/cobros/tarifas/")
        print(f"  {estado}  atendió {enc.get('X-Instancia', '?')}")
    estado, envio, _ = nuevo_envio()
    (ok if estado == 201 else mal)(f"Envío {envio.get('guia')} → {estado} {envio.get('estado')}")
    nota("Si una petición tocó la réplica muerta, Nginx (GET) o los reintentos de Registro la mandaron a la viva.")
    pausa()
    paso("La levantamos de nuevo")
    docker("start", ids[0], capturar=True)
    esperar_servicio("cobros")
    pausa()


def monitoreo():
    titulo("3 · Se cae la base de Monitoreo: consistencia eventual en vivo")
    paso("docker compose stop db-monitoreo")
    compose("stop", "db-monitoreo")
    estado, envio, _ = nuevo_envio()
    guia = envio.get("guia")
    (ok if estado == 201 else mal)(f"Aun así se crea y se cobra el envío {guia} → {estado}")
    estado, cuerpo, _ = http("GET", f"/api/v1/monitoreo/{guia}/")
    print(f"  Rastreo de {guia} → {estado} {cuerpo.get('error', '')}")
    time.sleep(4)
    print(f"  Outbox de Gestión: {estado_outbox()}  ← los eventos esperan, no se pierden")
    pausa()
    paso("docker compose start db-monitoreo  (y medimos cuánto tarda en ponerse al día)")
    compose("start", "db-monitoreo")
    tardo = esperar(lambda: http("GET", f"/api/v1/monitoreo/{guia}/")[0] == 200, segundos=120)
    if tardo is None:
        mal("El rastreo no se actualizó en 120 s")
    else:
        ok(f"El rastreo apareció {tardo:.0f} s después: el outbox reintentó con espera creciente")
    print(f"  Outbox de Gestión: {estado_outbox()}")
    pausa()


def gestion():
    titulo("4 · Se cae Gestión de detalles por completo: criterio 3 con una falla real")
    paso("docker compose stop gestion  (las 2 réplicas)")
    compose("stop", "gestion")
    estado, envio, _ = nuevo_envio()
    print(f"  Envío → {estado} {envio.get('estado')} / {envio.get('motivo_cancelacion')}")
    print(f"  {envio.get('detalle_cancelacion', '')}")
    _, transacciones, _ = http("GET", f"/api/v1/cobros/transacciones/?referencia_envio={envio.get('id')}", encabezados=CLIENTE)
    for trans in transacciones or []:
        (ok if trans["estado"] == "ANULADA" else mal)(f"Transacción {trans['id'][:8]}… → {trans['estado']} (sin cargo)")
    nota("Registro reintentó 3 veces, se rindió y compensó: anuló la preautorización en Cobros.")
    pausa()
    paso("docker compose start gestion")
    compose("start", "gestion")
    esperar_servicio("gestion")
    pausa()


def notificaciones():
    titulo("5 · Se cae Notificaciones: el envío se confirma igual y el aviso llega después")
    paso("docker compose stop notificaciones")
    compose("stop", "notificaciones")
    estado, envio, _ = nuevo_envio()
    guia = envio.get("guia")
    (ok if estado == 201 else mal)(f"Envío {guia} → {estado} {envio.get('estado')}  (avisar no es crítico)")
    estado, _, _ = http("GET", f"/api/v1/notificaciones/?guia={guia}", encabezados=CLIENTE)
    print(f"  Consultar avisos → {estado} (el servicio está caído)")
    pausa()
    paso("docker compose start notificaciones  (el conciliador reenvía el aviso pendiente)")
    compose("start", "notificaciones")
    esperar_servicio("notificaciones")

    def llego():
        estado, avisos, _ = http("GET", f"/api/v1/notificaciones/?guia={guia}", encabezados=CLIENTE)
        return estado == 200 and any(a["tipo"] == "ENVIO_CONFIRMADO" for a in avisos)

    tardo = esperar(llego, segundos=60)
    (ok if tardo is not None else mal)(
        f"El remitente recibió su guía {tardo:.0f} s después" if tardo is not None else "El aviso no llegó en 60 s"
    )
    pausa()


def gateway():
    titulo("6 · Se cae el gateway: Docker lo levanta solo en segundos")
    paso("Matamos el proceso de Nginx dentro del contenedor")
    compose("exec", "-T", "gateway", "nginx", "-s", "stop")
    inicio = time.monotonic()
    time.sleep(0.5)
    print(f"  /salud/ → {http('GET', '/salud/', timeout=2)[0] or 'sin respuesta'}")
    tardo = esperar(lambda: http("GET", "/salud/", timeout=2)[0] == 200, segundos=60, cada=0.5)
    if tardo is None:
        mal("El gateway no volvió")
    else:
        ok(f"Gateway de vuelta en {time.monotonic() - inicio:.1f} s (restart: unless-stopped)")
    pausa()


def saturacion():
    titulo("7 · Saturación: la cola limitada del gateway protege a los servicios")
    paso("300 peticiones simultáneas a Cobros")
    with ThreadPoolExecutor(max_workers=100) as hilos:
        estados = list(hilos.map(lambda _: http("GET", "/api/v1/cobros/tarifas/", timeout=30)[0], range(300)))
    atendidas, rechazadas = estados.count(200), estados.count(429)
    print(f"  Atendidas: {atendidas}   Rechazadas con 429: {rechazadas}   Otras: {len(estados) - atendidas - rechazadas}")
    nota("Hasta 30 peticiones/s por IP; 60 más esperan en cola; el resto se rechaza de inmediato (PRD §7).")
    pausa()


ESCENARIOS = {
    "balanceo": balanceo,
    "replica": replica,
    "monitoreo": monitoreo,
    "gestion": gestion,
    "notificaciones": notificaciones,
    "gateway": gateway,
    "saturacion": saturacion,
}

if __name__ == "__main__":
    pedidos = [a for a in sys.argv[1:] if not a.startswith("--")] or list(ESCENARIOS)
    if desconocidos := [p for p in pedidos if p not in ESCENARIOS]:
        sys.exit(f"Escenarios desconocidos: {desconocidos}. Opciones: {', '.join(ESCENARIOS)}")
    if http("GET", "/salud/", timeout=3)[0] != 200:
        sys.exit("El gateway no responde en http://localhost:8000. Levanta el sistema con: docker compose up -d")
    for nombre in pedidos:
        ESCENARIOS[nombre]()
    titulo("Fin de la demo")
