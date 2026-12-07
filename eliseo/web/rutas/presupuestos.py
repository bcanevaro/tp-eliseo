"""Presupuestos de un caso y su votación (eliseo/panel/presupuestos.py, change proveedores-y-presupuestos).

Con HTMX cada acción devuelve el bloque #caso-presupuestos (y el historial de mensajes fuera de banda);
sin HTMX, 303 a la página del caso (o la página entera con el error, 422):

    GET  /casos/{id}/presupuestos                     el bloque (sin HTMX, la página del caso)
    POST /casos/{id}/presupuestos                     subir y mandar a votar (multipart: archivo,
                                                      descripcion, proveedor, monto, paga, unidades, lote)
    POST /casos/{id}/presupuestos/{p}/cerrar          cerrar la votación
    GET  /casos/{id}/presupuestos/{p}/archivo         el archivo subido (igual con y sin HTMX)
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from starlette.responses import RedirectResponse, Response

from eliseo.cuentas import Sesion
from eliseo.panel import presupuestos as panel_pres
from eliseo.web.i18n import _, ngettext
from eliseo.web.rutas.seguimiento import _bloque, _pagina, _url
from eliseo.web.sesion import es_htmx, sesion_actual, toast_despues

router = APIRouter()
RESPUESTA = "partials/caso_presupuestos_respuesta.html"
ANCLA = "caso-presupuestos"


def _responder(request: Request, sesion: Sesion, caso_id: int, accion, toast) -> Response:
    """Corre `accion()`; con DatoInvalido / NoEditable, el bloque (o la página) con el error y 422.
    `toast`: función del resultado de la acción al texto del toast."""
    try:
        resultado = accion()
    except (panel_pres.DatoInvalido, panel_pres.NoEditable) as e:
        extra = {"error_presupuesto": str(e), "form_presupuesto": getattr(request.state, "form_presupuesto", None)}
        if es_htmx(request):
            return _bloque(request, sesion, caso_id, RESPUESTA, status_code=422, **extra)
        return _pagina(request, sesion, caso_id, status_code=422, **extra)
    mensaje = toast(resultado)
    if es_htmx(request):
        return _bloque(request, sesion, caso_id, RESPUESTA, toast=mensaje)
    toast_despues(request, mensaje)
    return RedirectResponse(_url(caso_id, ANCLA), status_code=303)


@router.get("/casos/{caso_id}/presupuestos")
def ver(request: Request, caso_id: int, sesion: Sesion = Depends(sesion_actual)):
    if es_htmx(request):
        return _bloque(request, sesion, caso_id, RESPUESTA)
    return _pagina(request, sesion, caso_id)


@router.post("/casos/{caso_id}/presupuestos")
async def mandar(request: Request, caso_id: int, sesion: Sesion = Depends(sesion_actual)):
    form = await request.form()
    archivo = form.get("archivo")
    contenido = await archivo.read() if archivo is not None and hasattr(archivo, "read") else b""
    nombre = (getattr(archivo, "filename", None) or "").strip() or "presupuesto"
    datos = {k: str(form.get(k) or "") for k in ("descripcion", "proveedor", "monto")}
    paga = str(form.get("paga") or "")
    unidades = [str(u) for u in form.getlist("unidades")]
    request.state.form_presupuesto = {**datos, "paga": paga or "consorcio", "unidades": unidades}

    def accion():
        return panel_pres.crear(sesion, caso_id, proveedor=datos["proveedor"], descripcion=datos["descripcion"],
                                monto_texto=datos["monto"], archivo_nombre=nombre, contenido=contenido, paga=paga,
                                unidades=unidades, lote=str(form.get("lote") or ""))

    def toast(r):
        pid, enviados = r
        return ngettext("Presupuesto %(pid)s enviado a votar a %(num)d vecino.",
                        "Presupuesto %(pid)s enviado a votar a %(num)d vecinos.", enviados, pid=pid)

    return _responder(request, sesion, caso_id, accion, toast)


@router.post("/casos/{caso_id}/presupuestos/{presupuesto_id}/cerrar")
def cerrar(request: Request, caso_id: int, presupuesto_id: int, sesion: Sesion = Depends(sesion_actual)):
    def toast(estado):
        if estado == "aprobado":
            return _("Votación cerrada: el presupuesto %(n)s quedó aprobado.", n=presupuesto_id)
        return _("Votación cerrada: el presupuesto %(n)s no se aprobó.", n=presupuesto_id)

    return _responder(request, sesion, caso_id,
                      lambda: panel_pres.cerrar_votacion(sesion, caso_id, presupuesto_id), toast)


@router.get("/casos/{caso_id}/presupuestos/{presupuesto_id}/archivo")
def descargar(caso_id: int, presupuesto_id: int, sesion: Sesion = Depends(sesion_actual)):
    nombre, contenido, mime = panel_pres.archivo(sesion, caso_id, presupuesto_id)
    seguro = "".join(c if c.isalnum() or c in "._-" else "_" for c in nombre)[:80] or "presupuesto"
    return Response(content=contenido, media_type=mime,
                    headers={"Content-Disposition": f'inline; filename="{seguro}"'})
