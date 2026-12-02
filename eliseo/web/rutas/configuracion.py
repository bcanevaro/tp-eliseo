"""Configuración: chat de avisos y datos de la cuenta (FR-105, FR-106)."""
from fastapi import APIRouter, Depends, Request

from eliseo import cuentas
from eliseo.cuentas import Sesion
from eliseo.web.plantillas import render
from eliseo.web.sesion import es_htmx, sesion_actual

router = APIRouter()


def _pagina(request: Request, sesion: Sesion, codigo: str | None = None):
    vinculado = bool(cuentas.chat_avisos(sesion.administracion_id))
    return render(request, "pages/configuracion.html",
                  {"seccion": "configuracion", "vinculado": vinculado, "codigo": codigo})


@router.get("/configuracion")
def ver(request: Request, sesion: Sesion = Depends(sesion_actual)):
    """FR-105: estado del chat de avisos, botón para vincular o cambiar, cuenta y "Cerrar sesión"."""
    return _pagina(request, sesion)


@router.post("/configuracion/codigo-avisos")
def generar_codigo(request: Request, sesion: Sesion = Depends(sesion_actual)):
    """FR-106: genera un código de un solo uso y muestra `/admin <código>`. Con HTMX devuelve solo
    el bloque del código (`partials/codigo_avisos.html`); sin HTMX, la página entera."""
    codigo = cuentas.generar_codigo_avisos(sesion)
    if es_htmx(request):
        return render(request, "partials/codigo_avisos.html", {"codigo": codigo})
    return _pagina(request, sesion, codigo)
