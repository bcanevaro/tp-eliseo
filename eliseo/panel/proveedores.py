"""Proveedores del edificio desde el panel (change proveedores-y-presupuestos).

Como `documentos.py`: independiente de la interfaz, con la `Sesion` primero y todo limitado a los
consorcios de la administración de la sesión. Los datos y el rubro de cada proveedor están en
`eliseo.proveedores`.
"""
from __future__ import annotations

import re

from eliseo import proveedores as prov
from eliseo.cuentas import Sesion
from eliseo.panel.padron import DatoInvalido
from eliseo.panel.servicio import NoEncontrado, _conn, _consorcio_de

MIN_DIGITOS = 6


def listar(sesion: Sesion, consorcio_id: str, conn=None) -> list[dict]:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    return prov.listar(conn, consorcio_id)


def obtener(sesion: Sesion, consorcio_id: str, proveedor_id: int, conn=None) -> dict:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    p = prov.obtener(conn, consorcio_id, proveedor_id)
    if p is None:
        raise NoEncontrado(proveedor_id)
    return p


def validar(rubro: str, nombre: str, telefono: str) -> dict[str, str]:
    """Errores por campo (vacío si está todo bien)."""
    errores = {}
    if prov.rubro_valido(rubro) is None:
        errores["rubro"] = "Elegí el rubro."
    if not " ".join((nombre or "").split()):
        errores["nombre"] = "Escribí el nombre del proveedor."
    if len(re.sub(r"\D", "", telefono or "")) < MIN_DIGITOS:
        errores["telefono"] = "Escribí un teléfono con código de área."
    return errores


def guardar(sesion: Sesion, consorcio_id: str, *, rubro: str, nombre: str, telefono: str, notas: str = "",
            proveedor_id: int | None = None, conn=None) -> int:
    """Agrega un proveedor o, con `proveedor_id`, lo edita. DatoInvalido con el primer error."""
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    errores = validar(rubro, nombre, telefono)
    if errores:
        raise DatoInvalido(next(iter(errores.values())))
    if proveedor_id is not None and prov.obtener(conn, consorcio_id, proveedor_id) is None:
        raise NoEncontrado(proveedor_id)
    return prov.guardar(conn, consorcio_id, rubro=prov.rubro_valido(rubro), nombre=nombre, telefono=telefono,
                        notas=notas, autor=sesion.email, proveedor_id=proveedor_id)


def quitar(sesion: Sesion, consorcio_id: str, proveedor_id: int, conn=None) -> None:
    conn = _conn(conn)
    obtener(sesion, consorcio_id, proveedor_id, conn)
    prov.quitar(conn, consorcio_id, proveedor_id)
