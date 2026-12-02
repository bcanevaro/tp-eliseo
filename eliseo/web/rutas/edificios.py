"""Edificio activo y edificios: POST /edificio-activo (FR-006 a FR-008), GET /edificios (FR-075,
FR-076), GET /edificios/nuevo y GET /edificios/{id} (FR-011; provisorios hasta la iteración 7)."""
from fastapi import APIRouter, Depends, Request
from starlette.responses import RedirectResponse, Response

from eliseo.cuentas import Sesion
from eliseo.panel import padron, servicio
from eliseo.web import corte, sesion as ses
from eliseo.web.i18n import _, ngettext
from eliseo.web.plantillas import render
from eliseo.web.sesion import sesion_actual

router = APIRouter()


@router.post("/edificio-activo")
async def cambiar_edificio(request: Request, sesion: Sesion = Depends(sesion_actual)):
    """FR-007: guarda el edificio elegido (si es de la administración, BR-002; si no, 404) y vuelve
    a la página de origen (campo oculto `origen`) según las reglas de `destino_tras_cambio`."""
    form = await request.form()
    consorcio_id = str(form.get("consorcio_id") or "")
    ses.activar_edificio(request, sesion, consorcio_id)
    destino = ses.destino_tras_cambio(str(form.get("origen") or "/"), consorcio_id)
    if ses.es_htmx(request):
        return Response(status_code=204, headers={"HX-Redirect": destino})
    return RedirectResponse(destino, status_code=303)


@router.get("/edificios")
def lista(request: Request, sesion: Sesion = Depends(sesion_actual)):
    """FR-075: una tarjeta por edificio activo con nombre, dirección, unidades y vecinos."""
    tarjetas = []
    for c in ses.edificios(request, sesion):
        datos = padron.consorcio(sesion, c["consorcio_id"])
        unidades = padron.unidades(sesion, c["consorcio_id"])
        vecinos = servicio.vecinos(sesion, c["consorcio_id"])
        tarjetas.append({
            "consorcio_id": c["consorcio_id"],
            "nombre": datos["nombre"],
            "direccion": datos["direccion"],
            "unidades": len(unidades),
            "vecinos": len(vecinos),
            "detalle": _("%(unidades)s · %(vecinos)s",
                         unidades=ngettext("%(num)d unidad", "%(num)d unidades", len(unidades)),
                         vecinos=ngettext("%(num)d vecino en el padrón", "%(num)d vecinos en el padrón",
                                          len(vecinos))),
            "grilla": corte.grilla(unidades),
        })
    return render(request, "pages/edificios.html", {"seccion": "edificios", "tarjetas": tarjetas})


@router.get("/edificios/nuevo")
def nuevo(request: Request, sesion: Sesion = Depends(sesion_actual)):
    """Alta de edificio (FR-083): llega en la iteración 7; por ahora la ruta existe (FR-009)."""
    return render(request, "pages/en_construccion.html", {"seccion": "edificios", "titulo": _("Nuevo edificio")})


@router.get("/edificios/{consorcio_id}")
def ficha(request: Request, consorcio_id: str, sesion: Sesion = Depends(sesion_actual)):
    """Ficha del edificio. FR-011: abrirla deja ese edificio como activo. FR-010: de otra
    administración o inexistente → 404 (`servicio.NoEncontrado`). Provisoria hasta la iteración 7."""
    datos = padron.consorcio(sesion, consorcio_id)
    ses.activar_edificio_de(request, sesion, datos)
    return render(request, "pages/edificio.html", {"seccion": "edificios", "edificio_datos": datos})
