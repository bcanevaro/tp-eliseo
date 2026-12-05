"""La bandeja (spec panel-web §4.2, §4.4): `GET /` (página), `GET /bandeja/lista` y
`GET /bandeja/detalle` (fragmentos de HTMX), y las respuestas a derivaciones
(`POST /derivaciones/{id}/respuesta`, `POST /derivaciones/{id}/descartar`).

Todas dependen del edificio activo (FR-009: sin edificios, "Bienvenida"). La query lleva `grupo`
(el filtro) y `sel` (`<tipo>-<id>`, ver `eliseo.web.bandeja`).

Elementos que reemplaza HTMX (ids):
- `#bandeja`: la página entera (filtros: `GET /?grupo=…`).
- `#bandeja-resumen`: franja de resumen y aviso de FR-025 (fuera de banda en las respuestas de lista).
- `#bandeja-filas`: las filas; se reemplaza su contenido (innerHTML) al refrescar cada 30 s, al elegir
  un elemento y después de responder o descartar.
- `#bandeja-detalle`: el panel de detalle (outerHTML).
- `#bandeja-corte`: la tarjeta del corte del edificio (FR-030 a FR-038; fuera de banda al elegir y refrescar).
"""
from fastapi import APIRouter, Depends, Form, Request
from starlette.responses import RedirectResponse

from eliseo import cuentas
from eliseo.cuentas import Sesion
from eliseo.panel import padron, servicio
from eliseo.web import bandeja as presentacion, corte as corte_edificio, grupos as grupos_web, sesion as ses
from eliseo.web.i18n import _, ngettext
from eliseo.web.plantillas import render
from eliseo.web.sesion import requiere_edificio, sesion_actual

router = APIRouter()


def _nombre_edificio(request: Request, sesion: Sesion, consorcio_id: str) -> str:
    return next((e["nombre"] for e in ses.edificios(request, sesion) if e["consorcio_id"] == consorcio_id),
                consorcio_id)


def _detalle(sesion: Sesion, consorcio_id: str, vista: presentacion.Vista, unidades_lista: list[dict],
             vecinos_lista: list[dict]) -> dict:
    """Qué muestra el panel de detalle: `tipo` (derivacion, caso, incompleto, unidad, sin_eleccion,
    vacio) y sus datos, leídos del servicio (FR-035, FR-040, FR-043, FR-044, FR-029)."""
    if vista.unidad_elegida is not None:
        unidad = next(u for u in unidades_lista if u["unidad_id"] == vista.unidad_elegida)
        vecinos = [v for v in vecinos_lista if v["unidad_id"] == vista.unidad_elegida]
        return {"tipo": "unidad", "unidad": unidad, "vecinos": vecinos, "consorcio_id": consorcio_id}
    if vista.elegido is None:
        return {"tipo": "vacio" if not vista.filas else "sin_eleccion"}
    grupo, item = vista.elegido
    base = {"grupo_item": grupo, "estado": presentacion.ESTADOS[grupo], "clave": presentacion.clave(item)}
    if item.tipo == "derivacion":
        d = servicio.derivacion(sesion, item.id)
        opciones = servicio.opciones_para_agrupar(sesion, "derivacion", item.id)
        volver = presentacion.url(vista.grupo, presentacion.clave(item))
        return {**base, "tipo": "derivacion", "derivacion": d,
                "grupo_vista": grupos_web.vista(d["grupo"], opciones, "derivacion", item.id, volver, "bandeja")}
    detalle = servicio.detalle_caso(sesion, item.id)
    return {**base, "tipo": "caso" if grupo == "pendientes" else "incompleto", "caso": detalle}


def _contexto(request: Request, sesion: Sesion, consorcio_id: str, grupo: str | None, sel: str | None,
              con_detalle: bool = True, texto: str = "", error: str | None = None) -> dict:
    grupos = servicio.bandeja(sesion, consorcio_id)
    unidades_lista = padron.unidades(sesion, consorcio_id)
    vecinos_lista = servicio.vecinos(sesion, consorcio_id)
    unidades = {u["unidad_id"]: u["unidad"] for u in unidades_lista}
    vista = presentacion.armar(grupos, grupo, sel, unidades)
    nombre = (sesion.nombre or "").split(" ", 1)[0]
    titular = (ngettext("%(num)s cosa espera una persona", "%(num)s cosas esperan una persona", vista.total)
               if vista.total else _("Nada pendiente"))
    corte = corte_edificio.grilla_bandeja(
        unidades_lista, vecinos_lista, grupos,
        grupo_activo=vista.grupo, elegido=vista.elegido, unidad_elegida=vista.unidad_elegida,
    )
    return {
        "seccion": "bandeja",
        "consorcio_id": consorcio_id,
        "vista": vista,
        "corte": corte,
        "leyenda": corte_edificio.leyenda(),
        "edificio_nombre": _nombre_edificio(request, sesion, consorcio_id),
        "bajada_unidades": ngettext("%(num)s unidad", "%(num)s unidades", len(unidades_lista)),
        "saludo": _("Hola, %(nombre)s", nombre=nombre) if nombre else _("Hola"),
        "titular": titular,
        "texto_filtro": presentacion.texto_filtro(vista.grupo),
        # FR-025: hay urgencias y la administración no tiene chat de avisos vinculado.
        "aviso_chat": bool(vista.urgencias) and not cuentas.chat_avisos(sesion.administracion_id),
        "detalle": _detalle(sesion, consorcio_id, vista, unidades_lista, vecinos_lista) if con_detalle else None,
        "tipos_derivacion": presentacion.tipos_derivacion(),
        "texto": texto,
        "error": error,
    }


@router.get("/")
def pagina(request: Request, grupo: str | None = None, sel: str | None = None,
           sesion: Sesion = Depends(sesion_actual), consorcio_id: str = Depends(requiere_edificio)):
    """FR-020 a FR-029: franja de resumen, lista, hueco del corte y detalle. Con HTMX, solo `#bandeja`."""
    return render(request, "pages/bandeja.html", _contexto(request, sesion, consorcio_id, grupo, sel))


@router.get("/bandeja/lista")
def lista(request: Request, grupo: str | None = None, sel: str | None = None,
          sesion: Sesion = Depends(sesion_actual), consorcio_id: str = Depends(requiere_edificio)):
    """FR-026: las filas (para `#bandeja-filas`) y, fuera de banda, la franja con los contadores.
    Sin HTMX (BR-003): 303 a la página equivalente."""
    if not ses.es_htmx(request):
        return RedirectResponse(presentacion.url(grupo, sel), status_code=303)
    return render(request, "partials/bandeja_lista.html",
                  _contexto(request, sesion, consorcio_id, grupo, sel, con_detalle=False))


@router.get("/bandeja/detalle")
def detalle(request: Request, grupo: str | None = None, sel: str | None = None,
            sesion: Sesion = Depends(sesion_actual), consorcio_id: str = Depends(requiere_edificio)):
    """FR-027: el detalle del elemento elegido (`#bandeja-detalle`) y, fuera de banda, las filas con la
    selección nueva. Sin HTMX (BR-003): 303 a la página equivalente."""
    if not ses.es_htmx(request):
        return RedirectResponse(presentacion.url(grupo, sel), status_code=303)
    return render(request, "partials/bandeja_seleccion.html", _contexto(request, sesion, consorcio_id, grupo, sel))


def _despues_de_resolver(request: Request, sesion: Sesion, consorcio_id: str, grupo: str | None, aviso: str):
    """BR-043: con HTMX, las filas actualizadas (y fuera de banda la franja y el detalle del nuevo
    primer elemento, FR-029) con el toast en `HX-Trigger`; sin HTMX, 303 a la bandeja y el toast en
    la página siguiente."""
    grupo = grupo or None
    if not ses.es_htmx(request):
        ses.toast_despues(request, aviso)
        return RedirectResponse(presentacion.url(grupo), status_code=303)
    contexto = _contexto(request, sesion, consorcio_id, grupo, None)
    respuesta = render(request, "partials/bandeja_lista.html", {**contexto, "con_detalle": True},
                       headers={"HX-Push-Url": contexto["vista"].url_pagina})
    return ses.disparar_toast(respuesta, aviso)


@router.post("/derivaciones/{derivacion_id}/respuesta")
def responder(request: Request, derivacion_id: int, texto: str = Form(""), grupo: str = Form(""),
              sesion: Sesion = Depends(sesion_actual), consorcio_id: str = Depends(requiere_edificio)):
    """FR-041: responde al vecino (`servicio.responder_derivacion`). Con el texto vacío el servicio
    no cambia nada y la respuesta es 422 con el detalle y el error (FR-118)."""
    try:
        servicio.responder_derivacion(sesion, derivacion_id, texto)
    except ValueError as e:  # texto vacío (NoEncontrado no es ValueError: sigue al 404)
        sel = f"derivacion-{derivacion_id}"
        contexto = _contexto(request, sesion, consorcio_id, grupo or None, sel, texto=texto, error=str(e))
        if contexto["detalle"]["tipo"] != "derivacion":  # ya no está pendiente o no es de la sesión
            servicio.derivacion(sesion, derivacion_id)  # NoEncontrado → 404 si es ajena
        if ses.es_htmx(request):
            return render(request, "partials/bandeja_detalle.html", contexto, status_code=422,
                          headers={"HX-Retarget": "#bandeja-detalle", "HX-Reswap": "outerHTML"})
        return render(request, "pages/bandeja.html", contexto, status_code=422)
    return _despues_de_resolver(request, sesion, consorcio_id, grupo, _("Respuesta encolada para el vecino."))


@router.post("/derivaciones/{derivacion_id}/descartar")
def descartar(request: Request, derivacion_id: int, grupo: str = Form(""),
              sesion: Sesion = Depends(sesion_actual), consorcio_id: str = Depends(requiere_edificio)):
    """FR-042: marca la derivación como resuelta sin responder (`servicio.descartar_derivacion`)."""
    servicio.descartar_derivacion(sesion, derivacion_id)
    return _despues_de_resolver(request, sesion, consorcio_id, grupo, _("Marcada como resuelta sin responder."))
