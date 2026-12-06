"""Comunicados a los vecinos del edificio activo: a todo el edificio o a los vecinos elegidos.

Flujo en dos pasos, como la decisión de un caso: `/comunicados/vista-previa` valida y abre el
confirm_dialog con cómo le llega a un vecino; `/comunicados` encola los mensajes. El texto, los
destinatarios y el `lote` (idempotencia) viajan en campos ocultos del diálogo; los teléfonos van
siempre en el cuerpo de un POST, nunca en la URL (BR-005).

`/comunicados/mejorar` le pide a la IA una versión más profesional del borrador y devuelve solo el
bloque del mensaje; `/comunicados/restaurar` vuelve al texto que había escrito la administración.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from starlette.datastructures import FormData
from starlette.responses import RedirectResponse

from eliseo.cuentas import Sesion
from eliseo.panel import comunicados, padron
from eliseo.web import sesion as ses
from eliseo.web.i18n import _, ngettext
from eliseo.web.navegacion import subnav_edificio
from eliseo.web.plantillas import render
from eliseo.web.sesion import requiere_edificio, sesion_actual

router = APIRouter()

TODOS, ELEGIDOS = "todos", "elegidos"


def _opciones_vecinos(lista: list[comunicados.Destinatario]) -> list[dict]:
    return [
        {
            "valor": d.telefono,
            "texto": d.nombre,
            "detalle": d.unidad,
            "aviso": None if d.vinculado else _("Sin Telegram"),
        }
        for d in lista
    ]


def _formulario(form: FormData | None = None) -> dict:
    """Lo que escribió la administración, para volver a dibujarlo tal cual."""
    if form is None:
        return {"mensaje": "", "destinatarios": TODOS, "telefonos": [], "lote": comunicados.nuevo_lote()}
    modo = str(form.get("destinatarios") or TODOS)
    return {
        "mensaje": str(form.get("mensaje") or ""),
        "destinatarios": modo if modo in (TODOS, ELEGIDOS) else TODOS,
        "telefonos": [str(t) for t in form.getlist("telefonos")],
        "lote": str(form.get("lote") or "") or comunicados.nuevo_lote(),
    }


def _contexto(sesion: Sesion, consorcio_id: str, datos: dict | None = None, **extra) -> dict:
    edificio = padron.consorcio(sesion, consorcio_id)
    lista = comunicados.destinatarios(sesion, consorcio_id)
    sin_telegram = sum(1 for d in lista if not d.vinculado)
    ctx = {
        "seccion": "edificios",
        "consorcio_id": consorcio_id,
        "subnav": subnav_edificio(consorcio_id),
        "edificio_nombre": edificio["nombre"],
        "hay_vecinos": bool(lista),
        "opciones_vecinos": _opciones_vecinos(lista),
        "opcion_todos": ngettext("Todo el edificio (%(num)d vecino)", "Todo el edificio (%(num)d vecinos)",
                                 len(lista)),
        "aviso_sin_telegram": ngettext(
            "%(num)d vecino todavía no vinculó Telegram: recibe el comunicado cuando le escriba al bot.",
            "%(num)d vecinos todavía no vincularon Telegram: reciben el comunicado cuando le escriban al bot.",
            sin_telegram) if sin_telegram else None,
        "max_caracteres": comunicados.MAX_CARACTERES,
        "form": datos or _formulario(),
        "error": None,
        "error_elegidos": None,
        "error_ia": None,
        "original": None,
        "prev": None,
        "campos_envio": [],
        "abierto_dialogo": False,
        "enviado": None,
    }
    ctx.update(extra)
    return ctx


def _telefonos_elegidos(datos: dict) -> list[str] | None:
    return datos["telefonos"] if datos["destinatarios"] == ELEGIDOS else None


def _error(request: Request, sesion: Sesion, consorcio_id: str, datos: dict, exc: Exception):
    mensaje = str(exc)
    sobre_elegidos = datos["destinatarios"] == ELEGIDOS and "vecino" in mensaje.lower()
    ctx = _contexto(sesion, consorcio_id, datos, error=None if sobre_elegidos else mensaje,
                    error_elegidos=mensaje if sobre_elegidos else None)
    plantilla = "partials/comunicados_contenido.html" if ses.es_htmx(request) else "pages/comunicados.html"
    return render(request, plantilla, ctx, status_code=422)


def _campos_envio(datos: dict) -> list[tuple[str, str]]:
    campos = [("mensaje", datos["mensaje"]), ("destinatarios", datos["destinatarios"]), ("lote", datos["lote"])]
    if datos["destinatarios"] == ELEGIDOS:
        campos += [("telefonos", t) for t in datos["telefonos"]]
    return campos


@router.get("/comunicados")
def pagina(
    request: Request,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """Formulario para escribirles a los vecinos del edificio activo."""
    return render(request, "pages/comunicados.html", _contexto(sesion, consorcio_id))


@router.get("/edificios/{consorcio_id}/comunicados")
def ir_a_comunicados(request: Request, consorcio_id: str, sesion: Sesion = Depends(sesion_actual)):
    datos = padron.consorcio(sesion, consorcio_id)
    ses.activar_edificio_de(request, sesion, datos)
    return RedirectResponse("/comunicados", status_code=303)


@router.post("/comunicados/vista-previa")
async def vista_previa(
    request: Request,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """Valida el comunicado y abre el diálogo de confirmación con cómo le llega a un vecino."""
    datos = _formulario(await request.form())
    try:
        prev = comunicados.vista_previa(sesion, consorcio_id, datos["mensaje"], _telefonos_elegidos(datos))
    except padron.DatoInvalido as exc:
        return _error(request, sesion, consorcio_id, datos, exc)
    ctx = _contexto(sesion, consorcio_id, datos, prev=prev, campos_envio=_campos_envio(datos),
                    abierto_dialogo=not ses.es_htmx(request))
    plantilla = "partials/comunicados_contenido.html" if ses.es_htmx(request) else "pages/comunicados.html"
    return render(request, plantilla, ctx)


@router.post("/comunicados")
async def enviar(
    request: Request,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """Encola el comunicado para cada destinatario (confirmado desde el diálogo)."""
    datos = _formulario(await request.form())
    try:
        prev = comunicados.enviar(sesion, consorcio_id, datos["mensaje"], _telefonos_elegidos(datos),
                                  lote=datos["lote"])
    except padron.DatoInvalido as exc:
        return _error(request, sesion, consorcio_id, datos, exc)
    n = len(prev.destinatarios)
    toast = ngettext("Comunicado enviado a %(num)d vecino.", "Comunicado enviado a %(num)d vecinos.", n)
    if ses.es_htmx(request):
        resp = render(request, "partials/comunicados_contenido.html",
                      _contexto(sesion, consorcio_id, enviado=toast))
        return ses.disparar_toast(resp, toast)
    ses.toast_despues(request, toast)
    return RedirectResponse("/comunicados", status_code=303)


@router.post("/comunicados/mejorar")
async def mejorar(
    request: Request,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """Reescribe el borrador con IA y devuelve el bloque del mensaje con la sugerencia."""
    form = await request.form()
    datos = _formulario(form)
    original = str(form.get("original") or "") or datos["mensaje"]
    ctx = _contexto(sesion, consorcio_id, datos)
    try:
        datos["mensaje"] = comunicados.mejorar_redaccion(sesion, consorcio_id, datos["mensaje"])
        ctx["original"] = original
    except padron.DatoInvalido as exc:
        ctx["error"] = str(exc)
    except comunicados.ErrorIA as exc:
        ctx["error_ia"] = str(exc)
    if not ses.es_htmx(request):
        return render(request, "pages/comunicados.html", ctx)
    return render(request, "partials/comunicado_mensaje.html", ctx)


@router.post("/comunicados/restaurar")
async def restaurar(
    request: Request,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """Vuelve al texto que había escrito la administración antes de mejorarlo con IA."""
    form = await request.form()
    datos = _formulario(form)
    datos["mensaje"] = str(form.get("original") or datos["mensaje"])
    ctx = _contexto(sesion, consorcio_id, datos)
    plantilla = "partials/comunicado_mensaje.html" if ses.es_htmx(request) else "pages/comunicados.html"
    return render(request, plantilla, ctx)
