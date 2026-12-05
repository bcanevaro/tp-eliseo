"""Separar y agrupar a mano reportes de la misma problemática (spec agrupamiento, "Separar y
agrupar a mano"): `POST /grupos/separar` y `POST /grupos/agrupar`.

Los dos formularios vienen de `partials/grupo.html` (página del caso o detalle de la bandeja),
llevan `ref` (`caso-<id>` o `derivacion-<id>`) y `volver` (la URL local a la que se regresa) y
responden con un 303 a `volver` y el resultado como toast (BR-003: funciona sin HTMX)."""
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from starlette.responses import RedirectResponse

from eliseo.cuentas import Sesion
from eliseo.panel import servicio
from eliseo.web.i18n import _
from eliseo.web.sesion import sesion_actual, toast_despues

router = APIRouter()


def _ref(valor: str) -> tuple[str, int]:
    tipo, _sep, ident = valor.partition("-")
    if tipo not in ("caso", "derivacion") or not ident.isdigit():
        raise HTTPException(status_code=422)
    return tipo, int(ident)


def _volver(valor: str) -> str:
    """Solo rutas locales: nunca redirige a otro sitio."""
    return valor if valor.startswith("/") and not valor.startswith("//") else "/"


@router.post("/grupos/separar")
def separar(request: Request, ref: str = Form(""), volver: str = Form("/"),
            sesion: Sesion = Depends(sesion_actual)):
    tipo, ident = _ref(ref)
    try:
        servicio.separar(sesion, tipo, ident)
        toast_despues(request, _("El reporte quedó separado del grupo."))
    except servicio.NoAgrupable as e:
        toast_despues(request, str(e))
    return RedirectResponse(_volver(volver), status_code=303)


@router.post("/grupos/agrupar")
def agrupar(request: Request, ref: str = Form(""), con: str = Form(""), volver: str = Form("/"),
            sesion: Sesion = Depends(sesion_actual)):
    tipo, ident = _ref(ref)
    if not con:
        toast_despues(request, _("Elegí con qué reporte agruparlo."))
        return RedirectResponse(_volver(volver), status_code=303)
    con_tipo, con_id = _ref(con)
    try:
        servicio.agrupar(sesion, tipo, ident, con_tipo, con_id)
        toast_despues(request, _("Los reportes quedaron agrupados."))
    except servicio.NoAgrupable as e:
        toast_despues(request, str(e))
    return RedirectResponse(_volver(volver), status_code=303)
