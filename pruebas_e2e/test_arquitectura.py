"""
Prueba de arquitectura: garantiza que los servicios son de verdad independientes.

  1. Ningún servicio importa código de otro servicio (solo de logistica_comun).
  2. Las llamadas a otros servicios salen únicamente de `clientes.py`.
  3. La librería común no conoce a ningún servicio.
  4. Solo el gateway publica un puerto hacia fuera, y cada servicio tiene su propia base.
"""

import ast
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SERVICIOS = RAIZ / "servicios"
PAQUETES = {"registro", "cobros", "gestion_detalles", "monitoreo", "notificaciones"}


def _archivos(carpeta: Path):
    return [p for p in carpeta.rglob("*.py") if "migrations" not in p.parts]


def _importaciones(ruta: Path):
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            for alias in nodo.names:
                yield alias.name, nodo.lineno
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
            yield nodo.module, nodo.lineno


def _paquete_propio(ruta: Path) -> str:
    carpeta = SERVICIOS / ruta.relative_to(SERVICIOS).parts[0]
    return next(p.name for p in carpeta.iterdir() if p.name in PAQUETES)


def test_hay_cinco_servicios():
    assert {p.name for p in SERVICIOS.iterdir() if p.is_dir()} == {
        "registro",
        "cobros",
        "gestion",
        "monitoreo",
        "notificaciones",
    }


def test_ningun_servicio_importa_codigo_de_otro():
    violaciones = []
    for ruta in _archivos(SERVICIOS):
        propio = _paquete_propio(ruta)
        for modulo, linea in _importaciones(ruta):
            raiz = modulo.split(".")[0]
            if raiz in PAQUETES and raiz != propio:
                violaciones.append(f"{ruta.relative_to(RAIZ)}:{linea} importa {modulo}")
    assert not violaciones, "\n".join(violaciones)


def test_las_llamadas_a_otros_servicios_solo_salen_de_clientes():
    violaciones = []
    for ruta in _archivos(SERVICIOS):
        if ruta.name == "clientes.py" or "pruebas" in ruta.parts:
            continue
        for modulo, linea in _importaciones(ruta):
            if modulo in ("requests", "logistica_comun.http", "urllib.request", "httpx"):
                violaciones.append(f"{ruta.relative_to(RAIZ)}:{linea} hace HTTP fuera de clientes.py")
        if "settings_base import cliente" in ruta.read_text(encoding="utf-8"):
            violaciones.append(f"{ruta.relative_to(RAIZ)} crea clientes HTTP fuera de clientes.py")
    assert not violaciones, "\n".join(violaciones)


def test_comun_no_conoce_a_ningun_servicio():
    violaciones = [
        f"{ruta.relative_to(RAIZ)}:{linea} importa {modulo}"
        for ruta in _archivos(RAIZ / "comun" / "logistica_comun")
        for modulo, linea in _importaciones(ruta)
        if modulo.split(".")[0] in PAQUETES
    ]
    assert not violaciones, "\n".join(violaciones)


def test_solo_el_gateway_publica_puertos_y_cada_servicio_tiene_su_base():
    compose = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
    assert compose.count("ports:") == 1, "Solo el gateway debe publicar un puerto"
    assert '"8000:80"' in compose
    bases = re.findall(r"POSTGRES_HOST: (db-[a-z]+)", compose)
    assert set(bases) == {"db-registro", "db-cobros", "db-gestion", "db-monitoreo", "db-notificaciones"}
