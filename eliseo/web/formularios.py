"""Helpers reutilizables para formularios y errores `DatoInvalido` → 422 (FR-118, BR-032).

Pensado para edificios (iteración 7), vecinos (iteración 8) y documentos (iteración 9).
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Mapping

from fastapi import Request

from eliseo.panel import padron
from eliseo.web.plantillas import render
from eliseo.web.sesion import es_htmx


def error_dato_invalido(
    request: Request,
    exc: Exception,
    *,
    plantilla_parcial: str,
    plantilla_pagina: str,
    contexto: dict,
    clave_error: str = "error",
    campo: str | None = None,
    clave_errores: str = "errores",
    retarget: str | None = None,
    reswap: str | None = None,
):
    """Convierte un `DatoInvalido` (u otra excepción de validación del servicio) en respuesta 422
    conservando el mensaje tal cual (BR-032 / VC-135) y lo escrito por el usuario (FR-118)."""
    mensaje = str(exc)
    ctx = dict(contexto)
    if campo:
        errores = dict(ctx.get(clave_errores) or {})
        errores[campo] = mensaje
        ctx[clave_errores] = errores
    else:
        ctx[clave_error] = mensaje

    if es_htmx(request):
        resp = render(request, plantilla_parcial, ctx, status_code=422)
        if retarget:
            resp.headers["HX-Retarget"] = retarget
        if reswap:
            resp.headers["HX-Reswap"] = reswap
        return resp
    return render(request, plantilla_pagina, ctx, status_code=422)


def campo_error_consorcio(mensaje: str) -> str | None:
    """Mapea los mensajes de campos vacíos de `padron._texto` al nombre del campo del formulario."""
    mapa = {
        "Falta el nombre.": "nombre",
        "Falta la dirección.": "direccion",
        "Falta el teléfono de emergencias.": "telefono_emergencias",
    }
    return mapa.get(mensaje)


def leer_filas_unidades(form: Mapping) -> list[dict]:
    """Lee las listas paralelas (`unidad_id`, `piso`, `depto`, `coeficiente`) de un POST de tabla
    editable y devuelve dicts con las cadenas tal cual las escribió el usuario (para poder
    redibujarlas en un 422)."""
    uids = form.getlist("unidad_id") if hasattr(form, "getlist") else []
    pisos = form.getlist("piso") if hasattr(form, "getlist") else []
    deptos = form.getlist("depto") if hasattr(form, "getlist") else []
    coefs = form.getlist("coeficiente") if hasattr(form, "getlist") else []
    n = max(len(uids), len(pisos), len(deptos), len(coefs), 0)
    filas = []
    for i in range(n):
        uid = str(uids[i]).strip() if i < len(uids) else ""
        piso = str(pisos[i]).strip() if i < len(pisos) else ""
        depto = str(deptos[i]).strip() if i < len(deptos) else ""
        coef = str(coefs[i]).strip() if i < len(coefs) else ""
        if not uid and not piso and not depto and not coef:
            continue
        filas.append({"unidad_id": uid or None, "piso": piso, "depto": depto, "coeficiente": coef})
    return filas


def a_unidades_nuevas(filas: list[dict]) -> list[padron.UnidadNueva]:
    """Convierte las filas crudas del formulario en `padron.UnidadNueva`."""
    unidades = []
    for f in filas:
        try:
            piso = int(f["piso"])
        except (TypeError, ValueError):
            raise padron.DatoInvalido("El piso tiene que ser un número entero (0 para PB).") from None
        if piso < 0:
            raise padron.DatoInvalido("El piso no puede ser negativo (0 para PB).")
        depto = (f["depto"] or "").strip()
        if not depto:
            raise padron.DatoInvalido("Falta el departamento en una de las unidades.")
        unidades.append(padron.UnidadNueva(
            piso=piso,
            depto=depto,
            coeficiente=f["coeficiente"],
            unidad_id=f.get("unidad_id") or None,
        ))
    return unidades


def decimal_seguro(valor) -> Decimal | None:
    """Parsea un coeficiente tolerando coma o punto; devuelve None si no es un número válido."""
    try:
        return Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, AttributeError):
        return None
