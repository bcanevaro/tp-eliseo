"""Mejorar con IA un mensaje a un vecino (eliseo/panel/redaccion.py).

`POST /redaccion/mejorar` lo usan los botones "Mejorar con IA" de los campos donde la administración
le escribe a un vecino (`partials/mejorar_ia.html`). Recibe `origen` ("derivacion:<id>" o
"caso:<id>"), `campo` (el nombre del campo, cuyo valor viene en el mismo pedido) y, si ya hubo una
sugerencia, `ia_original` (lo que había escrito la administración). Devuelve el aviso que va debajo
del campo con la sugerencia en un `<template>`: `app.js` la pasa al campo, y "Volver a mi versión"
lo deja como estaba. Nunca envía nada.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from starlette.exceptions import HTTPException

from eliseo.cuentas import Sesion
from eliseo.panel import padron, redaccion, servicio
from eliseo.web.i18n import _
from eliseo.web.plantillas import render
from eliseo.web.sesion import sesion_actual

router = APIRouter()

_CAMPOS = ("texto", "mensaje_modificar", "mensaje_rechazar", "mensaje_seguimiento")


@router.post("/redaccion/mejorar")
async def mejorar(request: Request, sesion: Sesion = Depends(sesion_actual)):
    form = await request.form()
    campo = str(form.get("campo") or "")
    if campo not in _CAMPOS:
        raise HTTPException(status_code=422)
    texto = str(form.get(campo) or "")
    original = str(form.get("ia_original") or "") or texto
    ctx = {"campo": campo, "sugerencia": "", "error_ia": "",
           "original": original if str(form.get("ia_original") or "") else ""}
    try:
        ctx["sugerencia"] = redaccion.mejorar(sesion, str(form.get("origen") or ""), texto)
        ctx["original"] = original
    except servicio.NoEncontrado as exc:
        raise HTTPException(status_code=404) from exc
    except padron.DatoInvalido:
        ctx["error_ia"] = _("Escribí un borrador para que la IA lo mejore.")
    except redaccion.ErrorIA:
        ctx["error_ia"] = _("No se pudo mejorar el texto con IA. Probá de nuevo en un rato.")
    return render(request, "partials/mejora_ia.html", ctx)
