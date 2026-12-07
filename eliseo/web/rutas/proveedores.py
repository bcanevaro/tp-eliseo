"""Proveedores del edificio activo (#proveedores en /documentos; change proveedores-y-presupuestos).

Con HTMX cada acción devuelve el bloque #proveedores; sin HTMX, 303 a /documentos#proveedores (o la
página entera con el error, 422):

    GET  /proveedores                  el bloque (sin HTMX, la página de documentos)
    POST /proveedores                  agregar (rubro, nombre, telefono, notas)
    GET  /proveedores/{id}/editar      el bloque con el formulario cargado para editar
    POST /proveedores/{id}             guardar los cambios
    POST /proveedores/{id}/quitar      quitarlo
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from starlette.responses import RedirectResponse

from eliseo.cuentas import Sesion
from eliseo.panel import proveedores as panel_prov
from eliseo.panel.padron import DatoInvalido
from eliseo.web import proveedores as presentacion
from eliseo.web.i18n import _
from eliseo.web.plantillas import render
from eliseo.web.rutas.documentos import _contexto_documentos
from eliseo.web.sesion import disparar_toast, es_htmx, requiere_edificio, sesion_actual, toast_despues

router = APIRouter()
ANCLA = "/documentos#proveedores"


def _responder(request: Request, sesion: Sesion, consorcio_id: str, *, status_code: int = 200,
               toast: str | None = None, **extra):
    if es_htmx(request):
        r = render(request, "partials/documentos_proveedores.html",
                   presentacion.contexto(sesion, consorcio_id, **extra), status_code=status_code)
        return disparar_toast(r, toast) if toast else r
    if status_code == 200 and not extra:
        if toast:
            toast_despues(request, toast)
        return RedirectResponse(ANCLA, status_code=303)
    return render(request, "pages/documentos.html", _contexto_documentos(sesion, consorcio_id, **extra),
                  status_code=status_code)


def _guardar(request, sesion, consorcio_id, form: dict, proveedor_id: int | None, toast: str):
    try:
        panel_prov.guardar(sesion, consorcio_id, proveedor_id=proveedor_id, **form)
    except DatoInvalido as e:
        return _responder(request, sesion, consorcio_id, status_code=422, editando=proveedor_id, form=form,
                          error_proveedor=str(e))
    return _responder(request, sesion, consorcio_id, toast=toast)


@router.get("/proveedores")
def ver(request: Request, sesion: Sesion = Depends(sesion_actual), consorcio_id: str = Depends(requiere_edificio)):
    return _responder(request, sesion, consorcio_id)


@router.post("/proveedores")
def agregar(request: Request, rubro: str = Form(""), nombre: str = Form(""), telefono: str = Form(""),
            notas: str = Form(""), sesion: Sesion = Depends(sesion_actual),
            consorcio_id: str = Depends(requiere_edificio)):
    form = {"rubro": rubro, "nombre": nombre, "telefono": telefono, "notas": notas}
    return _guardar(request, sesion, consorcio_id, form, None,
                    _("Agregaste a %(nombre)s.", nombre=" ".join(nombre.split())))


@router.get("/proveedores/{proveedor_id}/editar")
def editar(request: Request, proveedor_id: int, sesion: Sesion = Depends(sesion_actual),
           consorcio_id: str = Depends(requiere_edificio)):
    panel_prov.obtener(sesion, consorcio_id, proveedor_id)
    if es_htmx(request):
        return render(request, "partials/documentos_proveedores.html",
                      presentacion.contexto(sesion, consorcio_id, editando=proveedor_id))
    return render(request, "pages/documentos.html", _contexto_documentos(sesion, consorcio_id, editando=proveedor_id))


@router.post("/proveedores/{proveedor_id}")
def guardar(request: Request, proveedor_id: int, rubro: str = Form(""), nombre: str = Form(""),
            telefono: str = Form(""), notas: str = Form(""), sesion: Sesion = Depends(sesion_actual),
            consorcio_id: str = Depends(requiere_edificio)):
    form = {"rubro": rubro, "nombre": nombre, "telefono": telefono, "notas": notas}
    return _guardar(request, sesion, consorcio_id, form, proveedor_id, _("Guardaste los cambios."))


@router.post("/proveedores/{proveedor_id}/quitar")
def quitar(request: Request, proveedor_id: int, sesion: Sesion = Depends(sesion_actual),
           consorcio_id: str = Depends(requiere_edificio)):
    p = panel_prov.obtener(sesion, consorcio_id, proveedor_id)
    panel_prov.quitar(sesion, consorcio_id, proveedor_id)
    return _responder(request, sesion, consorcio_id, toast=_("Quitaste a %(nombre)s.", nombre=p["nombre"]))
