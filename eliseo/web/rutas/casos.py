"""Página del caso (spec panel-web §4.5, FR-050 a FR-055 y FR-064) y descarga de fotos."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse

from eliseo.cuentas import Sesion
from eliseo.panel import padron, servicio
from eliseo.schemas import EstadoCaso
from eliseo.web import corte, i18n
from eliseo.web.i18n import _
from eliseo.web.plantillas import render
from eliseo.web.sesion import activar_edificio_de, sesion_actual

router = APIRouter()


def _estado_caso(estado: EstadoCaso) -> tuple[str, str]:
    """(etiqueta traducida, variante de badge) para cada EstadoCaso."""
    mapa = {
        EstadoCaso.PENDIENTE_APROBACION: (_("Pendiente de aprobación"), "pendiente"),
        EstadoCaso.APROBADO: (_("Aprobado"), "ok"),
        EstadoCaso.RECHAZADO: (_("Rechazado"), "danger"),
        EstadoCaso.EN_ANALISIS: (_("En análisis"), "consulta"),
        EstadoCaso.INCOMPLETO: (_("Incompleto"), "incompleto"),
        EstadoCaso.REGISTRADO: (_("Registrado"), "neutral"),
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
    """Miniaturas de las fotos que tienen archivo en disco, conservando su índice original."""
    fotos = []
    for n, foto in enumerate(det.caso.reclamo.fotos):
        if foto.ruta_local and Path(foto.ruta_local).is_file():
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


@router.get("/casos/{caso_id}")
def detalle(request: Request, caso_id: int, sesion: Sesion = Depends(sesion_actual)):
    det = servicio.detalle_caso(sesion, caso_id)
    activar_edificio_de(request, sesion, det.caso)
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
    return render(request, "pages/caso.html", {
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
    })


@router.get("/casos/{caso_id}/fotos/{indice}")
def foto(caso_id: int, indice: int, sesion: Sesion = Depends(sesion_actual)):
    det = servicio.detalle_caso(sesion, caso_id)
    fotos = det.caso.reclamo.fotos
    if indice < 0 or indice >= len(fotos):
        raise HTTPException(status_code=404)
    ruta_local = fotos[indice].ruta_local
    if not ruta_local:
        raise HTTPException(status_code=404)
    ruta = Path(ruta_local)
    if not ruta.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(ruta)
