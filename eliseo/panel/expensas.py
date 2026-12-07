"""Expensas del edificio desde el panel (change expensas-panel).

Como `proveedores.py`: independiente de la interfaz, con la `Sesion` primero y todo limitado a los
consorcios de la administración de la sesión. Las cuentas y las reglas están en `eliseo.expensas`; acá
se valida el permiso, se leen los montos que escribió la administración y los errores del dominio se
convierten en `DatoInvalido` (el mensaje se muestra tal cual).
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from eliseo import expensas as exp
from eliseo.cuentas import Sesion
from eliseo.panel.padron import DatoInvalido
from eliseo.panel.presupuestos import monto as leer_monto
from eliseo.panel.servicio import NoEncontrado, _conn, _consorcio_de

ZONA = ZoneInfo("America/Argentina/Buenos_Aires")

__all__ = ["DatoInvalido", "NoEncontrado", "hoy", "periodos", "liquidacion", "borrador", "proximo_periodo",
           "preparar", "agregar_gasto", "quitar_gasto", "descartar", "reparto", "emitir", "cuentas", "unidad",
           "movimientos", "registrar_pago", "anular_pago", "registrar_ajuste", "reabrir"]


def hoy() -> date:
    return datetime.now(ZONA).date()


def _dominio(funcion, *args, **kwargs):
    try:
        return funcion(*args, **kwargs)
    except exp.ErrorExpensas as e:
        raise DatoInvalido(str(e)) from None


def periodos(sesion: Sesion, consorcio_id: str, conn=None) -> list[dict]:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    return exp.periodos(conn, consorcio_id)


def liquidacion(sesion: Sesion, consorcio_id: str, periodo: str, conn=None) -> dict | None:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    return exp.liquidacion(conn, consorcio_id, periodo)


def borrador(sesion: Sesion, consorcio_id: str, conn=None) -> dict | None:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    return exp.borrador(conn, consorcio_id)


def proximo_periodo(sesion: Sesion, consorcio_id: str, conn=None) -> str:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    return exp.proximo_periodo(conn, consorcio_id, hoy())


def preparar(sesion: Sesion, consorcio_id: str, conn=None) -> dict:
    """Abre el borrador del período que toca liquidar."""
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    return _dominio(exp.crear_borrador, conn, consorcio_id, exp.proximo_periodo(conn, consorcio_id, hoy()))


def agregar_gasto(sesion: Sesion, consorcio_id: str, *, rubro: str, concepto: str, monto_texto: str,
                  proveedor: str = "", fecha_factura: str = "", conn=None) -> None:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    _dominio(exp.agregar_gasto, conn, consorcio_id, rubro=rubro, concepto=concepto, monto=leer_monto(monto_texto),
             proveedor=proveedor, fecha_factura=fecha_factura or None)


def quitar_gasto(sesion: Sesion, consorcio_id: str, linea_id: int, conn=None) -> dict:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    return _dominio(exp.quitar_gasto, conn, consorcio_id, linea_id)


def descartar(sesion: Sesion, consorcio_id: str, conn=None) -> str:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    return _dominio(exp.descartar_borrador, conn, consorcio_id)


def reparto(sesion: Sesion, consorcio_id: str, total: Decimal, conn=None) -> dict[str, Decimal]:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    return _dominio(exp.reparto, conn, consorcio_id, total)


def emitir(sesion: Sesion, consorcio_id: str, *, fecha_emision: str, vencimiento: str, conn=None) -> dict:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    return _dominio(exp.emitir, conn, consorcio_id, fecha_emision, vencimiento)


def cuentas(sesion: Sesion, consorcio_id: str, liq: str | None = None, conn=None) -> list[dict]:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    return exp.cuentas(conn, consorcio_id, liq)


def unidad(sesion: Sesion, consorcio_id: str, unidad_id: str, conn=None) -> dict:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    u = exp.unidad(conn, consorcio_id, unidad_id)
    if u is None:
        raise NoEncontrado(unidad_id)
    return u


def movimientos(sesion: Sesion, consorcio_id: str, unidad_id: str, conn=None) -> list[exp.Movimiento]:
    conn = _conn(conn)
    unidad(sesion, consorcio_id, unidad_id, conn)
    return exp.movimientos(conn, unidad_id)


def registrar_pago(sesion: Sesion, consorcio_id: str, unidad_id: str, *, monto_texto: str, fecha: str,
                   conn=None) -> Decimal:
    conn = _conn(conn)
    unidad(sesion, consorcio_id, unidad_id, conn)
    valor = leer_monto(monto_texto)
    _dominio(exp.registrar_pago, conn, consorcio_id, unidad_id, monto=valor, fecha=fecha)
    return valor


def anular_pago(sesion: Sesion, consorcio_id: str, unidad_id: str, movimiento_id: int, conn=None) -> Decimal:
    """Deja sin efecto un pago mal cargado (movimiento compensatorio al debe). Devuelve el monto."""
    conn = _conn(conn)
    unidad(sesion, consorcio_id, unidad_id, conn)
    return _dominio(exp.anular_pago, conn, consorcio_id, unidad_id, movimiento_id, hoy())


def registrar_ajuste(sesion: Sesion, consorcio_id: str, unidad_id: str, *, sentido: str, monto_texto: str,
                     fecha: str, motivo: str, conn=None) -> Decimal:
    """Un cargo o un crédito con su motivo en la cuenta de la unidad. Devuelve el monto."""
    conn = _conn(conn)
    unidad(sesion, consorcio_id, unidad_id, conn)
    valor = leer_monto(monto_texto)
    _dominio(exp.registrar_ajuste, conn, consorcio_id, unidad_id, sentido=sentido, monto=valor, fecha=fecha,
             motivo=motivo)
    return valor


def reabrir(sesion: Sesion, consorcio_id: str, periodo: str, conn=None) -> dict:
    """Vuelve a borrador una liquidación emitida para corregirla (acredita lo cargado a cada unidad)."""
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    return _dominio(exp.reabrir, conn, consorcio_id, periodo, hoy())
