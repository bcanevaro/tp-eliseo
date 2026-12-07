"""Página del caso (spec panel-web §4.5, FR-050 a FR-064), fotos y decisión con confirmación."""
from __future__ import annotations

import logging
import mimetypes
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from pydantic import ValidationError

from eliseo import archivos
from eliseo.cuentas import Sesion
from eliseo.panel import padron, servicio
from eliseo.schemas import AccionAdmin, DecisionAdmin, EstadoCaso
from eliseo.web import corte, grupos as grupos_web, i18n, seguimiento as seguimiento_web
from eliseo.web.i18n import _
from eliseo.web.plantillas import render
from eliseo.web.sesion import (
    activar_edificio_de,
    disparar_toast,
    es_htmx,
    requiere_edificio,
    sesion_actual,
    toast_despues,
)

log = logging.getLogger(__name__)
router = APIRouter()


def _estado_caso(estado: EstadoCaso) -> tuple[str, str]:
    """(etiqueta traducida, variante de badge) para cada EstadoCaso."""
    mapa = {
        EstadoCaso.PENDIENTE_APROBACION: (_("Pendiente de aprobación"), "pendiente"),
        EstadoCaso.APROBADO: (_("Aprobado · en curso"), "ok"),
        EstadoCaso.RECHAZADO: (_("Rechazado"), "danger"),
        EstadoCaso.EN_ANALISIS: (_("En análisis"), "consulta"),
        EstadoCaso.INCOMPLETO: (_("Incompleto"), "incompleto"),
        EstadoCaso.REGISTRADO: (_("Registrado"), "neutral"),
        EstadoCaso.AGRUPADO: (_("Agrupado"), "consulta"),
        EstadoCaso.CERRADO: (_("Cerrado"), "neutral"),
    }
    return mapa[estado]


def _titulo_caso(det: servicio.DetalleCaso) -> str:
    desc = (det.caso.reclamo.descripcion or "").strip()
    if not desc:
        return _("Caso #%(n)s · %(unidad)s", n=det.caso.caso_id, unidad=det.vecino["unidad"])
    resumen = desc.splitlines()[0].strip()
    if len(resumen) > 80:
        resumen = resumen[:77].rstrip() + "..."
    return _("Caso #%(n)s · %(resumen)s", n=det.caso.caso_id, resumen=resumen)


def _fotos_visibles(det: servicio.DetalleCaso) -> list[dict]:
    """Miniaturas de las fotos guardadas (en disco o en Supabase Storage), con su índice original."""
    fotos = []
    for n, foto in enumerate(det.caso.reclamo.fotos):
        if archivos.foto_disponible(foto.ruta_local):
            fotos.append({
                "url": f"/casos/{det.caso.caso_id}/fotos/{n}",
                "alt": _("Foto %(n)s del reclamo", n=n + 1),
            })
    return fotos


def _hipotesis_vista(det: servicio.DetalleCaso) -> list[dict]:
    if not det.dictamen:
        return []
    fallas = {f["cita"]: f["motivo"] for f in (det.verificacion or {}).get("fallas", [])}
    salida = []
    for h in det.dictamen.hipotesis:
        responsable = _("responsable: la unidad") if h.responsable == "unidad" else _("responsable: el consorcio")
        citas = []
        for ref in h.citas:
            fuente = det.fuentes.get(ref, "")
            motivo = fallas.get(ref)
            citas.append({
                "ref": ref,
                "texto": fuente,
                "variante": "rechazada" if motivo is not None else "verificada",
                "resumen": fuente.split(". ", 1)[0][:80] if fuente else "",
                "motivo": motivo,
            })
        salida.append({
            "id": h.id,
            "responsable_texto": responsable,
            "descripcion": h.descripcion,
            "a_favor": h.a_favor,
            "en_contra": h.en_contra,
            "confirmaria": h.confirmaria,
            "citas": citas,
        })
    return salida


def _ubicacion(sesion: Sesion, det: servicio.DetalleCaso) -> dict | None:
    unidades = padron.unidades(sesion, det.caso.consorcio_id)
    grilla_col = corte.grilla_columna(unidades, det.caso.unidad_id)
    if grilla_col is None:
        return None
    actual = grilla_col["actual"]
    depto = grilla_col["depto"]
    arriba = grilla_col["arriba"]
    if arriba:
        vecinos = servicio.vecinos(sesion, det.caso.consorcio_id)
        vecino_arriba = next((v["nombre"] for v in vecinos if v["unidad_id"] == arriba["unidad_id"]), None)
        if vecino_arriba:
            texto = _("%(unidad)s, columna %(depto)s. Arriba está el %(arriba)s (%(vecino)s).",
                      unidad=actual["unidad"], depto=depto, arriba=arriba["unidad"], vecino=vecino_arriba)
        else:
            texto = _("%(unidad)s, columna %(depto)s. Arriba está el %(arriba)s.",
                      unidad=actual["unidad"], depto=depto, arriba=arriba["unidad"])
    else:
        texto = _("%(unidad)s, columna %(depto)s. Último piso de la columna.",
                  unidad=actual["unidad"], depto=depto)
    return {
        "grilla": grilla_col,
        "texto": texto,
        "aria_label": _("Columna %(depto)s de la unidad %(unidad)s", depto=depto, unidad=actual["unidad"]),
    }


def _registro(det: servicio.DetalleCaso) -> tuple[list[dict], list[dict]]:
    acciones = {"APROBAR": _("Aprobar"), "MODIFICAR": _("Modificar"), "RECHAZAR": _("Rechazar")}
    tipos_pedido = {"inspeccion": _("Inspección"), "trabajo": _("Trabajo")}
    decisiones = []
    for dec in det.decisiones:
        datos = [
            (_("Acción"), acciones.get(dec["accion"], dec["accion"])),
            (_("Autor"), dec["admin_id"]),
            (_("Fecha"), i18n.fecha_hora(dec["creado"])),
        ]
        if dec.get("motivo"):
            datos.append((_("Motivo"), dec["motivo"]))
        decisiones.append({"datos": datos, "mensaje_final": dec.get("mensaje_final")})
    pedidos = []
    for p in det.pedidos:
        datos = [
            (_("Pedido"), tipos_pedido.get(p["tipo"], p["tipo"])),
            (_("Detalle"), p["descripcion"]),
        ]
        if p.get("creado"):
            datos.append((_("Fecha"), i18n.fecha_hora(p["creado"])))
        pedidos.append({"datos": datos})
    return decisiones, pedidos


def _contexto_caso(sesion: Sesion, det: servicio.DetalleCaso, **seguimiento) -> dict:
    """Todo lo que dibuja la página del caso. `seguimiento`: lo que se le pasa a
    `eliseo.web.seguimiento.contexto` (el paso en edición, los errores y lo escrito en los formularios)."""
    estado_texto, estado_variante = _estado_caso(det.caso.estado)
    r = det.caso.reclamo
    gotea = _("Sí") if r.gotea is True else (_("No") if r.gotea is False else None)
    reclamo_datos = [
        (_("Ambiente"), r.ambiente),
        (_("Desde"), r.desde_cuando),
        (_("¿Gotea?"), gotea),
        (_("Fotos"), len(r.fotos)),
    ]
    fallas = (det.verificacion or {}).get("fallas") or []
    verificador_ok = det.verificacion is None or bool(det.verificacion.get("ok"))
    fallas_texto = "; ".join(f"{f['cita']} ({f['motivo']})" for f in fallas)
    rec_titulo = None
    if det.dictamen:
        rec = det.dictamen.recomendacion
        rec_titulo = (
            _("Recomendación: inspección.") if rec.tipo == "inspeccion"
            else _("Recomendación: asignar según la hipótesis %(h)s.", h=rec.hipotesis)
        )
    decisiones_vista, pedidos_vista = _registro(det)
    esperando = det.esperando_decision and det.caso.estado is EstadoCaso.PENDIENTE_APROBACION
    cid = det.caso.caso_id
    pendiente = det.caso.estado is EstadoCaso.PENDIENTE_APROBACION
    opciones = servicio.opciones_para_agrupar(sesion, "caso", cid) if pendiente else []
    grupo_vista = grupos_web.vista(det.grupo, opciones, "caso", cid, f"/casos/{cid}", "caso")
    return {
        **seguimiento_web.contexto(sesion, cid, **seguimiento),
        # Con el caso decidido, el seguimiento va antes que el dictamen (lo que hay que hacer, arriba).
        "seguimiento_arriba": det.caso.estado in (EstadoCaso.APROBADO, EstadoCaso.RECHAZADO, EstadoCaso.CERRADO),
        "grupo_vista": grupo_vista,
        "seccion": "casos",
        "det": det,
        "caso": det.caso,
        "titulo_caso": _titulo_caso(det),
        "estado_texto": estado_texto,
        "estado_variante": estado_variante,
        "reclamo_datos": reclamo_datos,
        "fotos": _fotos_visibles(det),
        "hipotesis_vista": _hipotesis_vista(det),
        "verificador_ok": verificador_ok,
        "fallas_texto": fallas_texto,
        "rec_titulo": rec_titulo,
        "ubicacion": _ubicacion(sesion, det),
        "esperando": esperando,
        "decisiones_vista": decisiones_vista,
        "pedidos_vista": pedidos_vista,
    }


def _campos_decision(decision: DecisionAdmin) -> list[tuple[str, str]]:
    return [
        ("accion", decision.accion.value),
        ("mensaje_final", decision.mensaje_final or ""),
        ("motivo", decision.motivo or ""),
    ]


def _texto_error_validacion(exc: ValidationError | ValueError) -> str:
    if isinstance(exc, ValidationError):
        return exc.errors()[0]["msg"].removeprefix("Value error, ")
    return str(exc)


def _respuesta_error_formulario(
    request: Request,
    sesion: Sesion,
    det: servicio.DetalleCaso,
    *,
    accion: str,
    valor_modificar: str,
    valor_motivo: str,
    valor_rechazar: str,
    mensaje_error: str,
):
    errores: dict[str, str] = {}
    error_general: str | None = None
    if accion == AccionAdmin.RECHAZAR.value:
        errores["motivo"] = mensaje_error
    elif accion == AccionAdmin.MODIFICAR.value:
        errores["mensaje_modificar"] = mensaje_error
    else:
        error_general = mensaje_error
        accion = AccionAdmin.APROBAR.value
    ctx = {
        **_contexto_caso(sesion, det),
        "accion_elegida": accion,
        "valor_modificar": valor_modificar,
        "valor_motivo": valor_motivo,
        "valor_rechazar": valor_rechazar,
        "errores_decision": errores,
        "error_decision": error_general,
    }
    if es_htmx(request):
        resp = render(request, "partials/caso_decision.html", ctx, status_code=422)
        resp.headers["HX-Retarget"] = "#caso-decision"
        resp.headers["HX-Reswap"] = "outerHTML"
        return resp
    return render(request, "pages/caso.html", ctx, status_code=422)


def _url_casos(estado: str = "", unidad: str = "", q: str = "") -> str:
    params = {k: v for k, v in (("estado", estado), ("unidad", unidad), ("q", q)) if v}
    return f"/casos?{urlencode(params)}" if params else "/casos"


@router.get("/casos")
def historial(
    request: Request,
    estado: str = "",
    unidad: str = "",
    q: str = "",
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """FR-070 y FR-071: historial de hasta 20 casos fuera de la bandeja del edificio activo."""
    datos_edificio = padron.consorcio(sesion, consorcio_id)
    items = servicio.historial(sesion, consorcio_id)
    unidades_lista = padron.unidades(sesion, consorcio_id)
    etiquetas_unidad = {u["unidad_id"]: u["unidad"] for u in unidades_lista}
    unidades_unicas = [u["unidad"] for u in unidades_lista]

    estado_norm = estado.strip().upper()
    validos = {EstadoCaso.APROBADO.value, EstadoCaso.RECHAZADO.value, EstadoCaso.CERRADO.value}
    if estado_norm not in validos:
        estado_norm = ""
    unidad_norm = unidad.strip() if unidad.strip() in unidades_unicas else ""
    termino = q.strip()
    termino_low = termino.lower()

    conteos = {k: sum(1 for i in items if i["estado"] == k) for k in validos}
    tabs = [
        {"texto": _("Todos"), "cantidad": len(items), "href": _url_casos("", unidad_norm, termino), "activo": not estado_norm},
        {"texto": _("En curso"), "cantidad": conteos[EstadoCaso.APROBADO.value], "href": _url_casos(EstadoCaso.APROBADO.value, unidad_norm, termino), "activo": estado_norm == EstadoCaso.APROBADO.value},
        {"texto": _("Rechazados"), "cantidad": conteos[EstadoCaso.RECHAZADO.value], "href": _url_casos(EstadoCaso.RECHAZADO.value, unidad_norm, termino), "activo": estado_norm == EstadoCaso.RECHAZADO.value},
        {"texto": _("Cerrados"), "cantidad": conteos[EstadoCaso.CERRADO.value], "href": _url_casos(EstadoCaso.CERRADO.value, unidad_norm, termino), "activo": estado_norm == EstadoCaso.CERRADO.value},
    ]

    filtrados = []
    for item in items:
        if estado_norm and item["estado"] != estado_norm:
            continue
        et_u = etiquetas_unidad.get(item["unidad_id"], item["unidad_id"] or "")
        if unidad_norm and et_u != unidad_norm:
            continue
        estado_texto, _var = _estado_caso(EstadoCaso(item["estado"]))
        if termino_low and termino_low not in f"#{item['caso_id']} {item['caso_id']} {et_u} {estado_texto}".lower():
            continue
        filtrados.append(item)

    columnas = [
        {"texto": _("Caso")},
        {"texto": _("Unidad")},
        {"texto": _("Estado")},
        {"texto": _("Actualizado")},
        {"texto": _("Abrir"), "sr_only": True, "alineacion": "right"},
    ]
    filas = []
    for item in filtrados:
        cid = item["caso_id"]
        estado_texto, estado_variante = _estado_caso(EstadoCaso(item["estado"]))
        unidad_txt = etiquetas_unidad.get(item["unidad_id"], item["unidad_id"] or "—")
        filas.append({
            "celdas": [
                {"tipo": "enlace", "texto": f"#{cid}", "href": f"/casos/{cid}", "fuerte": True},
                {"tipo": "texto", "valor": unidad_txt},
                {"tipo": "badge", "texto": estado_texto, "variante": estado_variante},
                {"tipo": "texto", "valor": i18n.fecha_hora(item["actualizado"]), "apagado": True},
                {
                    "tipo": "icono",
                    "icono": "chevron",
                    "href": f"/casos/{cid}",
                    "etiqueta": _("Abrir el caso #%(n)s", n=cid),
                    "alineacion": "right",
                },
            ],
        })
    filtros = [
        {
            "nombre": "unidad",
            "etiqueta": _("Unidad"),
            "valor": unidad_norm,
            "opciones": [("", _("Todas"))] + [(u, u) for u in unidades_unicas],
        },
    ]
    hay_filtros = bool(estado_norm or unidad_norm or termino)
    pie_tabla = _("Mostrando %(n)d de %(total)d", n=len(filas), total=len(items)) if items else None
    return render(request, "pages/casos.html", {
        "seccion": "casos",
        "edificio_nombre": datos_edificio["nombre"],
        "columnas": columnas,
        "filas": filas,
        "hay_casos": bool(items),
        "tabs": tabs,
        "filtros": filtros,
        "q": termino,
        "ocultos": [("estado", estado_norm)] if estado_norm else [],
        "limpiar_href": "/casos" if hay_filtros else None,
        "pie_tabla": pie_tabla,
    })


@router.get("/casos/{caso_id}")
def detalle(request: Request, caso_id: int, sesion: Sesion = Depends(sesion_actual)):
    det = servicio.detalle_caso(sesion, caso_id)
    activar_edificio_de(request, sesion, det.caso)
    return render(request, "pages/caso.html", _contexto_caso(sesion, det))


@router.post("/casos/{caso_id}/vista-previa")
async def vista_previa(request: Request, caso_id: int, sesion: Sesion = Depends(sesion_actual)):
    det = servicio.detalle_caso(sesion, caso_id)
    activar_edificio_de(request, sesion, det.caso)
    form = await request.form()
    accion = str(form.get("accion") or AccionAdmin.APROBAR.value).strip()
    defecto_mod = det.dictamen.mensaje_vecino if det.dictamen else ""
    valor_modificar = str(form["mensaje_modificar"]) if "mensaje_modificar" in form else defecto_mod
    valor_motivo = str(form.get("motivo") or "")
    valor_rechazar = str(form.get("mensaje_rechazar") or "")

    if accion == AccionAdmin.MODIFICAR.value:
        mensaje_final = str(form["mensaje_modificar"]) if "mensaje_modificar" in form else str(form.get("mensaje_final") or "")
    elif accion == AccionAdmin.RECHAZAR.value:
        mensaje_final = str(form["mensaje_rechazar"]) if "mensaje_rechazar" in form else str(form.get("mensaje_final") or "")
    else:
        mensaje_final = None

    try:
        decision = servicio.armar_decision(accion, sesion, mensaje_final=mensaje_final, motivo=valor_motivo)
    except (ValidationError, ValueError) as exc:
        return _respuesta_error_formulario(
            request, sesion, det,
            accion=accion,
            valor_modificar=valor_modificar,
            valor_motivo=valor_motivo,
            valor_rechazar=valor_rechazar,
            mensaje_error=_texto_error_validacion(exc),
        )

    if det.dictamen is None and decision.accion is not AccionAdmin.RECHAZAR:
        raise HTTPException(status_code=404)

    prev = servicio.vista_previa(det, decision)
    ctx_conf = {
        "caso": det.caso,
        "prev": prev,
        "decision": decision,
        "campos_decision": _campos_decision(decision),
        "abierto_dialogo": not es_htmx(request),
    }
    if es_htmx(request):
        return render(request, "partials/caso_confirmacion.html", ctx_conf)
    return render(request, "pages/caso.html", {**_contexto_caso(sesion, det), "confirmacion": True, **ctx_conf})


@router.post("/casos/{caso_id}/decision")
async def decidir(request: Request, caso_id: int, sesion: Sesion = Depends(sesion_actual)):
    det = servicio.detalle_caso(sesion, caso_id)
    activar_edificio_de(request, sesion, det.caso)
    form = await request.form()
    accion = str(form.get("accion") or "").strip()
    mensaje_final = str(form.get("mensaje_final") or "")
    motivo = str(form.get("motivo") or "")

    try:
        decision = servicio.armar_decision(accion, sesion, mensaje_final=mensaje_final, motivo=motivo)
    except (ValidationError, ValueError) as exc:
        defecto_mod = det.dictamen.mensaje_vecino if det.dictamen else ""
        return _respuesta_error_formulario(
            request, sesion, det,
            accion=accion,
            valor_modificar=mensaje_final if accion == AccionAdmin.MODIFICAR.value else defecto_mod,
            valor_motivo=motivo,
            valor_rechazar=mensaje_final if accion == AccionAdmin.RECHAZAR.value else "",
            mensaje_error=_texto_error_validacion(exc),
        )

    try:
        caso = servicio.decidir(sesion, caso_id, decision)
    except ValueError:
        mensaje_ya = _("El caso #%(n)s ya tenía una decisión: no se ejecutó nada de nuevo.", n=caso_id)
        det_actual = servicio.detalle_caso(sesion, caso_id)
        ctx = {**_contexto_caso(sesion, det_actual), "aviso_decision": mensaje_ya}
        if es_htmx(request):
            resp = render(request, "partials/caso_decision_resultado.html", ctx)
            disparar_toast(resp, mensaje_ya)
            return resp
        return render(request, "pages/caso.html", ctx)
    except Exception:
        log.exception("Error al ejecutar la decisión del caso #%s", caso_id)
        prev = servicio.vista_previa(det, decision)
        error_ejecucion = _("No se pudo ejecutar la decisión. Revisá el estado del caso antes de reintentar.")
        ctx_conf = {
            "caso": det.caso,
            "prev": prev,
            "decision": decision,
            "campos_decision": _campos_decision(decision),
            "error_ejecucion": error_ejecucion,
            "abierto_dialogo": True,
        }
        if es_htmx(request):
            return render(request, "partials/caso_confirmacion.html", ctx_conf)
        return render(request, "pages/caso.html", {**_contexto_caso(sesion, det), "confirmacion": True, **ctx_conf})

    det_nuevo = servicio.detalle_caso(sesion, caso_id)
    estado_texto, _variante = _estado_caso(caso.estado)
    mensaje_toast = _("Caso #%(n)s: %(estado)s", n=caso_id, estado=estado_texto)
    if es_htmx(request):
        resp = render(request, "partials/caso_decision_resultado.html", _contexto_caso(sesion, det_nuevo))
        disparar_toast(resp, mensaje_toast)
        return resp
    toast_despues(request, mensaje_toast)
    return RedirectResponse(f"/casos/{caso_id}", status_code=303)


@router.get("/casos/{caso_id}/fotos/{indice}")
def foto(caso_id: int, indice: int, sesion: Sesion = Depends(sesion_actual)):
    det = servicio.detalle_caso(sesion, caso_id)
    fotos = det.caso.reclamo.fotos
    if indice < 0 or indice >= len(fotos):
        raise HTTPException(status_code=404)
    foto_ = fotos[indice]
    contenido = archivos.leer_foto(foto_.ruta_local)
    if contenido is None:
        raise HTTPException(status_code=404)
    tipo = mimetypes.guess_type(foto_.ruta_local)[0] or foto_.mime or "image/jpeg"
    return Response(contenido, media_type=tipo, headers={"Cache-Control": "private, max-age=3600"})
