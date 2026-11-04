"""
Prueba de arquitectura: garantiza que el monolito se pueda partir en
microservicios. Reglas:
  1. Un módulo solo importa a otro a través de `apps.<otro>.interfaz`.
  2. Esa importación solo puede estar en `clientes.py` (el "puerto" del módulo).
  3. `apps.common` no depende de ningún módulo de dominio.
  4. No hay ForeignKey hacia modelos de otro módulo.
"""

import ast
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2] / "apps"
MODULOS = {"registro", "cobros", "gestion_detalles", "monitoreo", "notificaciones"}


def _archivos(modulo):
    return [p for p in (RAIZ / modulo).rglob("*.py")]


def _importaciones(ruta: Path):
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            for alias in nodo.names:
                yield alias.name, nodo.lineno
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
            for alias in nodo.names:
                yield f"{nodo.module}.{alias.name}", nodo.lineno


def test_los_modulos_solo_se_comunican_por_su_interfaz():
    violaciones = []
    for modulo in MODULOS:
        for ruta in _archivos(modulo):
            for importado, linea in _importaciones(ruta):
                partes = importado.split(".")
                if len(partes) < 2 or partes[0] != "apps":
                    continue
                destino = partes[1]
                if destino in (modulo, "common"):
                    continue
                es_interfaz = len(partes) >= 3 and partes[2] == "interfaz"
                if not es_interfaz:
                    violaciones.append(f"{ruta.relative_to(RAIZ)}:{linea} importa {importado} (usa su interfaz)")
                elif ruta.name != "clientes.py":
                    violaciones.append(f"{ruta.relative_to(RAIZ)}:{linea} importa {importado} fuera de clientes.py")
    assert not violaciones, "\n".join(violaciones)


def test_common_no_depende_de_modulos_de_dominio():
    violaciones = [
        f"{ruta.relative_to(RAIZ)}:{linea} importa {importado}"
        for ruta in _archivos("common")
        for importado, linea in _importaciones(ruta)
        if importado.split(".")[:2] in [["apps", m] for m in MODULOS]
    ]
    assert not violaciones, "\n".join(violaciones)


def test_no_hay_llaves_foraneas_entre_modulos():
    patron = re.compile(r"ForeignKey\(\s*[\"'](\w+)\.")
    violaciones = []
    for modulo in MODULOS:
        for ruta in _archivos(modulo):
            for app_label in patron.findall(ruta.read_text(encoding="utf-8")):
                if app_label != modulo:
                    violaciones.append(f"{ruta.relative_to(RAIZ)} referencia {app_label}")
    assert not violaciones, "\n".join(violaciones)
