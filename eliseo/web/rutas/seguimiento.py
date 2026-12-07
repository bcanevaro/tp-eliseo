"""Seguimiento de un caso en curso (eliseo/panel/seguimiento.py, change seguimiento-casos).

Plan (checklist), con HTMX cada acción devuelve el bloque #caso-plan; sin HTMX, 303 a la página del
caso (o la página entera con el error, 422):

    GET  /casos/{id}/plan                    el bloque del plan (sin HTMX, la página del caso)
    POST /casos/{id}/plan                    agregar un paso (texto)
    POST /casos/{id}/plan/generar            armar el plan con IA, si el caso no tiene
    GET  /casos/{id}/plan/{paso}/editar      el plan con ese paso en edición (sin HTMX, la página entera)
    POST /casos/{id}/plan/{paso}             guardar el texto del paso
    POST /casos/{id}/plan/{paso}/hecho       tildar o destildar (hecho=1|0)
    POST /casos/{id}/plan/{paso}/mover       subir o bajar (direccion=arriba|abajo)
    POST /casos/{id}/plan/{paso}/quitar      quitar el paso

Mensajes y cierre:

    POST /casos/{id}/mensajes   escribirles a los involucrados (mensaje_seguimiento, telefonos, lote)
    POST /casos/{id}/cerrar     cerrar el caso (mensaje_cierre opcional, lote), desde su confirm_dialog

Los teléfonos de los destinatarios van en el cuerpo del POST, nunca en la URL (BR-005).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from starlette.responses import RedirectResponse

from eliseo.cuentas import Sesion
from eliseo.panel import seguimiento, servicio
from eliseo.panel.padron import DatoInvalido
from eliseo.web import seguimiento as presentacion
from eliseo.web.i18n import _, ngettext
from eliseo.web.plantillas import render
from eliseo.web.rutas.casos import _contexto_caso
from eliseo.web.sesion import activar_edificio_de, disparar_toast, es_htmx, sesion_actual, toast_despues

router = APIRouter()


def _url(caso_id: int, ancla: str = "") -> str:
    return f"/casos/{caso_id}" + (f"#{ancla}" if ancla else "")


def _pagina(request: Request, sesion: Sesion, caso_id: int, status_code: int = 200, **extra):
    det = servicio.detalle_caso(sesion, caso_id)
    activar_edificio_de(request, sesion, det.caso)
    return render(request, "pages/caso.html", _contexto_caso(sesion, det, **extra), status_code=status_code)


def _bloque(request: Request, sesion: Sesion, caso_id: int, plantilla: str, status_code: int = 200,
            toast: str | None = None, **extra):
    ctx = presentacion.contexto(sesion, caso_id, **extra)
    respuesta = render(request, plantilla, {"caso": ctx["seg"].caso, **ctx}, status_code=status_code)
    return disparar_toast(respuesta, toast) if toast else respuesta


def _plan(request: Request, sesion: Sesion, caso_id: int, accion, toast: str | None = None, **extra):
    """Corre `accion()` y responde: el bloque del plan (HTMX) o 303 a la página. Si el servicio no
    acepta el dato (DatoInvalido) o el estado del caso (NoEditable, p. ej. ya cerrado), el mismo bloque o
    la página con el error y 422 (FR-118: HTMX dibuja los 422; los demás 4xx no reemplazan nada)."""
    try:
        accion()
    except (DatoInvalido, seguimiento.NoEditable) as e:
        if es_htmx(request):
            return _bloque(request, sesion, caso_id, "partials/caso_plan_respuesta.html", status_code=422,
                           error_plan=str(e), **extra)
        return _pagina(request, sesion, caso_id, status_code=422, error_plan=str(e), **extra)
    if es_htmx(request):
        return _bloque(request, sesion, caso_id, "partials/caso_plan_respuesta.html", toast=toast)
    if toast:
        toast_despues(request, toast)
    return RedirectResponse(_url(caso_id, "caso-plan"), status_code=303)


# ---------------------------------------------------------------- plan

@router.get("/casos/{caso_id}/plan")
def ver_plan(request: Request, caso_id: int, sesion: Sesion = Depends(sesion_actual)):
    if es_htmx(request):
        return _bloque(request, sesion, caso_id, "partials/caso_plan_respuesta.html")
    return _pagina(request, sesion, caso_id)


@router.post("/casos/{caso_id}/plan")
async def agregar_paso(request: Request, caso_id: int, sesion: Sesion = Depends(sesion_actual)):
    texto = str((await request.form()).get("texto") or "")
    return _plan(request, sesion, caso_id, lambda: seguimiento.agregar_paso(sesion, caso_id, texto),
                 texto_paso=texto)


@router.post("/casos/{caso_id}/plan/generar")
def generar_plan(request: Request, caso_id: int, sesion: Sesion = Depends(sesion_actual)):
    return _plan(request, sesion, caso_id, lambda: seguimiento.generar_plan(sesion, caso_id),
                 toast=_("Plan armado. Revisalo y ajustalo a lo que haga falta."))


@router.get("/casos/{caso_id}/plan/{paso_id}/editar")
def editar_paso_form(request: Request, caso_id: int, paso_id: int, sesion: Sesion = Depends(sesion_actual)):
    if not any(p.id == paso_id for p in seguimiento.vista(sesion, caso_id).pasos):
        raise servicio.NoEncontrado(f"No existe el paso {paso_id}")
    if es_htmx(request):
        return _bloque(request, sesion, caso_id, "partials/caso_plan_respuesta.html", editando=paso_id)
    return _pagina(request, sesion, caso_id, editando=paso_id)


@router.post("/casos/{caso_id}/plan/{paso_id}")
async def editar_paso(request: Request, caso_id: int, paso_id: int, sesion: Sesion = Depends(sesion_actual)):
    texto = str((await request.form()).get("texto") or "")
    return _plan(request, sesion, caso_id, lambda: seguimiento.editar_paso(sesion, caso_id, paso_id, texto),
                 editando=paso_id)


@router.post("/casos/{caso_id}/plan/{paso_id}/hecho")
async def marcar_paso(request: Request, caso_id: int, paso_id: int, sesion: Sesion = Depends(sesion_actual)):
    hecho = str((await request.form()).get("hecho") or "") == "1"
    return _plan(request, sesion, caso_id, lambda: seguimiento.marcar_paso(sesion, caso_id, paso_id, hecho))


@router.post("/casos/{caso_id}/plan/{paso_id}/mover")
async def mover_paso(request: Request, caso_id: int, paso_id: int, sesion: Sesion = Depends(sesion_actual)):
    direccion = str((await request.form()).get("direccion") or "")
    return _plan(request, sesion, caso_id, lambda: seguimiento.mover_paso(sesion, caso_id, paso_id, direccion))


@router.post("/casos/{caso_id}/plan/{paso_id}/quitar")
def quitar_paso(request: Request, caso_id: int, paso_id: int, sesion: Sesion = Depends(sesion_actual)):
    return _plan(request, sesion, caso_id, lambda: seguimiento.quitar_paso(sesion, caso_id, paso_id))


# ---------------------------------------------------------------- mensajes a los involucrados

@router.post("/casos/{caso_id}/mensajes")
async def enviar_mensaje(request: Request, caso_id: int, sesion: Sesion = Depends(sesion_actual)):
    form = await request.form()
    datos = {"texto": str(form.get("mensaje_seguimiento") or ""),
             "telefonos": [str(t) for t in form.getlist("telefonos")],
             "lote": str(form.get("lote") or "") or seguimiento.nuevo_lote()}
    try:
        enviados = seguimiento.enviar_mensaje(sesion, caso_id, datos["texto"], datos["telefonos"], datos["lote"])
    except (DatoInvalido, seguimiento.NoEditable) as e:
        sin_elegidos = isinstance(e, DatoInvalido) and not datos["telefonos"]
        errores = {"error_elegidos": str(e)} if sin_elegidos else {"error_mensaje": str(e)}
        if es_htmx(request):
            return _bloque(request, sesion, caso_id, "partials/caso_mensajes.html", status_code=422,
                           form_mensaje=datos, **errores)
        return _pagina(request, sesion, caso_id, status_code=422, form_mensaje=datos, **errores)
    aviso = ngettext("Mensaje encolado para %(num)d vecino.", "Mensaje encolado para %(num)d vecinos.", len(enviados))
    if es_htmx(request):
        return _bloque(request, sesion, caso_id, "partials/caso_mensajes.html", toast=aviso)
    toast_despues(request, aviso)
    return RedirectResponse(_url(caso_id, "caso-mensajes"), status_code=303)


# ---------------------------------------------------------------- cierre manual

@router.post("/casos/{caso_id}/cerrar")
async def cerrar(request: Request, caso_id: int, sesion: Sesion = Depends(sesion_actual)):
    form = await request.form()
    mensaje = str(form.get("mensaje_cierre") or "")
    lote = str(form.get("lote") or "") or seguimiento.nuevo_lote()
    try:
        seguimiento.cerrar(sesion, caso_id, mensaje, lote=lote)
    except (DatoInvalido, seguimiento.NoEditable) as e:
        form_cierre = {"mensaje": mensaje, "lote": lote}
        if es_htmx(request):
            return _bloque(request, sesion, caso_id, "partials/caso_cierre.html", status_code=422,
                           error_cierre=str(e), form_cierre=form_cierre)
        return _pagina(request, sesion, caso_id, status_code=422, error_cierre=str(e), form_cierre=form_cierre)
    aviso = _("Caso #%(n)s cerrado.", n=caso_id)
    if not es_htmx(request):
        toast_despues(request, aviso)
        return RedirectResponse(_url(caso_id), status_code=303)
    det = servicio.detalle_caso(sesion, caso_id)
    respuesta = render(request, "partials/caso_cerrado.html", _contexto_caso(sesion, det))
    return disparar_toast(respuesta, aviso)
