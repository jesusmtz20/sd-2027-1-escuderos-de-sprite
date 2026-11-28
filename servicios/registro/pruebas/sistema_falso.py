"""
Doble de prueba de los servicios con los que habla Registro.

Reemplaza las funciones de `registro/clientes.py`, así la saga se prueba sin
levantar Cobros, Gestión ni Notificaciones. Permite simular servicios caídos
(`caidos`) o fallas intermitentes (`fallas_restantes`).
"""

import uuid

from logistica_comun.errores import Conflicto, NoEncontrado, ServicioNoDisponible, TransicionNoPermitida

TARJETA_RECHAZADA = "4000000000009995"
CANCELABLES = ("CONFIRMADO", "RECOLECCION_ASIGNADA")

OPERACIONES = {
    "cotizar": "cobros",
    "preautorizar": "cobros",
    "capturar": "cobros",
    "anular": "cobros",
    "anular_por_referencia": "cobros",
    "reembolsar": "cobros",
    "registrar_en_gestion": "gestion",
    "cancelar_en_gestion_por_cliente": "gestion",
    "cancelar_en_gestion_por_sistema": "gestion",
    "estado_en_gestion": "gestion",
    "notificar": "notificaciones",
}


class SistemaFalso:
    def __init__(self):
        self.transacciones: dict[str, dict] = {}
        self.por_clave: dict[str, str] = {}
        self.gestion: dict[str, str] = {}  # guía → estado operativo
        self.avisos: list[dict] = []
        self.caidos: set[str] = set()  # servicios ("gestion") u operaciones ("capturar")
        self.fallas_restantes: dict[str, int] = {}
        self.llamadas: list[str] = []

    # --- utilidades ------------------------------------------------------------------
    def _revisar(self, operacion: str) -> None:
        self.llamadas.append(operacion)
        if OPERACIONES[operacion] in self.caidos or operacion in self.caidos:
            raise ServicioNoDisponible(f"{OPERACIONES[operacion]} no está disponible.")
        if self.fallas_restantes.get(operacion, 0) > 0:
            self.fallas_restantes[operacion] -= 1
            raise ServicioNoDisponible("Falla intermitente.")

    def transaccion_de(self, envio_id) -> dict:
        return next(t for t in self.transacciones.values() if t["referencia"] == str(envio_id))

    def conectar(self, monkeypatch, modulo_clientes) -> None:
        for nombre in OPERACIONES:
            monkeypatch.setattr(modulo_clientes, nombre, getattr(self, nombre))

    # --- Cobros ---------------------------------------------------------------------
    def cotizar(self, **datos):
        self._revisar("cotizar")
        return {
            "total": "415.57",
            "moneda": "MXN",
            "zona": 3,
            "peso_facturable_kg": "3.5",
            "dias_habiles_estimados": 4,
            "desglose": {"flete": "255.00"},
        }

    def preautorizar(self, *, clave_idempotencia, referencia_envio, cliente_id, monto, tarjeta):
        self._revisar("preautorizar")
        if clave_idempotencia in self.por_clave:
            return self.transacciones[self.por_clave[clave_idempotencia]]
        rechazada = tarjeta["numero_tarjeta"] == TARJETA_RECHAZADA
        trans = {
            "id": str(uuid.uuid4()),
            "referencia": str(referencia_envio),
            "monto": str(monto),
            "estado": "RECHAZADA" if rechazada else "PREAUTORIZADA",
            "motivo_rechazo": "La tarjeta no tiene fondos suficientes." if rechazada else "",
        }
        self.transacciones[trans["id"]] = trans
        self.por_clave[clave_idempotencia] = trans["id"]
        return trans

    def capturar(self, transaccion_id):
        self._revisar("capturar")
        trans = self.transacciones[str(transaccion_id)]
        if trans["estado"] not in ("PREAUTORIZADA", "CAPTURADA"):
            raise Conflicto(f"No se puede capturar en {trans['estado']}.")
        trans["estado"] = "CAPTURADA"
        return trans

    def anular(self, transaccion_id):
        self._revisar("anular")
        trans = self.transacciones[str(transaccion_id)]
        if trans["estado"] == "PREAUTORIZADA":
            trans["estado"] = "ANULADA"
        return trans

    def anular_por_referencia(self, referencia_envio):
        self._revisar("anular_por_referencia")
        anuladas = []
        for trans in self.transacciones.values():
            if trans["referencia"] == str(referencia_envio) and trans["estado"] == "PREAUTORIZADA":
                trans["estado"] = "ANULADA"
                anuladas.append(trans)
        return anuladas

    def reembolsar(self, transaccion_id):
        self._revisar("reembolsar")
        trans = self.transacciones[str(transaccion_id)]
        trans["estado"] = {"PREAUTORIZADA": "ANULADA", "CAPTURADA": "REEMBOLSADA"}.get(trans["estado"], trans["estado"])
        return trans

    # --- Gestión de detalles ------------------------------------------------------------
    def registrar_en_gestion(self, **datos):
        self._revisar("registrar_en_gestion")
        self.gestion.setdefault(datos["guia"], "CONFIRMADO")
        return {"guia": datos["guia"], "estado": self.gestion[datos["guia"]]}

    def cancelar_en_gestion_por_cliente(self, *, guia, cliente_id):
        self._revisar("cancelar_en_gestion_por_cliente")
        if guia not in self.gestion:
            raise NoEncontrado("No existe.")
        if self.gestion[guia] not in (*CANCELABLES, "CANCELADO"):
            raise TransicionNoPermitida("No se puede cancelar: el paquete ya fue recolectado.")
        self.gestion[guia] = "CANCELADO"
        return {"guia": guia, "estado": "CANCELADO"}

    def cancelar_en_gestion_por_sistema(self, *, guia, motivo):
        self._revisar("cancelar_en_gestion_por_sistema")
        if guia not in self.gestion:
            return None
        self.gestion[guia] = "CANCELADO"
        return {"guia": guia, "estado": "CANCELADO"}

    def estado_en_gestion(self, guia):
        self._revisar("estado_en_gestion")
        return {"guia": guia, "estado": self.gestion[guia]} if guia in self.gestion else None

    # --- Notificaciones -------------------------------------------------------------------
    def notificar(self, **datos):
        self._revisar("notificar")
        self.avisos.append(datos)
        return 1
