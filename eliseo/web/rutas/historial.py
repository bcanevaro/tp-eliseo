"""Historial de la bandeja (eliseo/panel/historial.py): `GET /historial` lista lo que ya salió de la
bandeja del edificio activo (derivaciones resueltas y casos decididos), con pestañas por tipo y
búsqueda; `GET /historial/derivaciones/{id}` muestra una derivación resuelta, sin acciones: qué
escribió el vecino, qué se le respondió, quién la resolvió y, si fue un pedido de hablar, el chat.
Los casos se abren en su página (`/casos/{id}`).
"""
from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from starlette.responses import RedirectResponse

from eliseo.cuentas import Sesion
from eliseo.panel import historial as servicio_historial, padron, servicio
from eliseo.schemas import EstadoCaso
from eliseo.web import bandeja as presentacion, i18n
from eliseo.web.i18n import _
from eliseo.web.plantillas import render
from eliseo.web.rutas.casos import _estado_caso
from eliseo.web.sesion import requiere_edificio, sesion_actual

router = APIRouter()

MAX_TEXTO = 90


def _tipos() -> dict[str, tuple[str, str]]:
    """Grupo de la bandeja → (etiqueta, variante de badge)."""
    return {"urgencias": (_("Urgencia"), "urgente"), "sin_fuente": (_("Consulta sin fuente"), "consulta"),
            "hablar": (_("Pidió hablar"), "persona"), "casos": (_("Caso"), "pendiente")}


def _pestanas() -> list[tuple[str, str]]:
    return [("", _("Todo")), ("urgencias", _("Urgencias")), ("sin_fuente", _("Consultas sin fuente")),
            ("hablar", _("Pedidos de hablar")), ("casos", _("Casos"))]


def resultado(item_resultado: str, tipo: str) -> tuple[str, str]:
    """(etiqueta, variante de badge) de lo que pasó con el elemento."""
    if tipo == "caso":
        return _estado_caso(EstadoCaso(item_resultado))
    return {"respondida": (_("Respondida"), "ok"), "descartada": (_("Resuelta sin responder"), "neutral"),
            "terminada": (_("Conversación terminada"), "ok")}.get(item_resultado, (_("Resuelta"), "neutral"))


def _url(tipo: str = "", q: str = "") -> str:
    params = {k: v for k, v in (("tipo", tipo), ("q", q)) if v}
    return f"/historial?{urlencode(params)}" if params else "/historial"


def _corto(texto: str) -> str:
    texto = " ".join((texto or "").split())
    return texto if len(texto) <= MAX_TEXTO else texto[:MAX_TEXTO - 1].rstrip() + "…"


@router.get("/historial")
def historial(request: Request, tipo: str = "", q: str = "", sesion: Sesion = Depends(sesion_actual),
              consorcio_id: str = Depends(requiere_edificio)):
    items = servicio_historial.resueltos(sesion, consorcio_id)
    unidades = {u["unidad_id"]: u["unidad"] for u in padron.unidades(sesion, consorcio_id)}
    tipos = _tipos()
    tipo = tipo if tipo in tipos else ""
    termino = q.strip()

    def coincide(i) -> bool:
        if tipo and i.grupo != tipo:
            return False
        texto = f"{unidades.get(i.unidad_id or '', '')} {i.texto} {i.por or ''} #{i.id}".lower()
        return not termino or termino.lower() in texto

    filtrados = [i for i in items if coincide(i)]
    tabs = [{"texto": texto, "cantidad": sum(1 for i in items if not clave or i.grupo == clave),
             "href": _url(clave, termino), "activo": clave == tipo} for clave, texto in _pestanas()]
    columnas = [{"texto": _("Qué")}, {"texto": _("Unidad")}, {"texto": _("Mensaje")}, {"texto": _("Resultado")},
                {"texto": _("Resuelto por")}, {"texto": _("Fecha")},
                {"texto": _("Abrir"), "sr_only": True, "alineacion": "right"}]
    filas = []
    for i in filtrados:
        href = f"/casos/{i.id}" if i.tipo == "caso" else f"/historial/derivaciones/{i.id}"
        etiqueta, variante = tipos[i.grupo]
        res, res_variante = resultado(i.resultado, i.tipo)
        filas.append({"celdas": [
            {"tipo": "badge", "texto": f"{etiqueta} #{i.id}" if i.tipo == "caso" else etiqueta, "variante": variante},
            {"tipo": "texto", "valor": unidades.get(i.unidad_id or "", "—"), "fuerte": True},
            {"tipo": "enlace", "texto": _corto(i.texto) or "—", "href": href},
            {"tipo": "badge", "texto": res, "variante": res_variante},
            {"tipo": "texto", "valor": i.por or "—", "apagado": True},
            {"tipo": "texto", "valor": i18n.fecha_hora(i.fecha), "apagado": True},
            {"tipo": "icono", "icono": "chevron", "href": href, "etiqueta": _("Abrir"), "alineacion": "right"},
        ]})
    return render(request, "pages/historial.html", {
        "seccion": "bandeja",
        "edificio_nombre": padron.consorcio(sesion, consorcio_id)["nombre"],
        "hay_items": bool(items),
        "tabs": tabs,
        "q": termino,
        "ocultos": [("tipo", tipo)] if tipo else [],
        "limpiar_href": "/historial" if (tipo or termino) else None,
        "columnas": columnas,
        "filas": filas,
        "pie_tabla": _("Mostrando %(n)d de %(total)d", n=len(filas), total=len(items)),
    })


@router.get("/historial/derivaciones/{derivacion_id}")
def derivacion(request: Request, derivacion_id: int, sesion: Sesion = Depends(sesion_actual),
               consorcio_id: str = Depends(requiere_edificio)):
    try:
        d = servicio_historial.derivacion_resuelta(sesion, derivacion_id)
    except servicio.NoEncontrado:
        # Si sigue pendiente, está en la bandeja; si no es de esta administración, la bandeja no la muestra.
        return RedirectResponse(presentacion.url(None, f"derivacion-{derivacion_id}"), status_code=303)
    tipos = _tipos()
    grupo = servicio_historial._grupo(d["tipo"])
    res, res_variante = resultado(d["resultado"], "derivacion")
    return render(request, "pages/historial_derivacion.html", {
        "seccion": "bandeja",
        "d": d,
        "edificio_nombre": padron.consorcio(sesion, d["consorcio_id"])["nombre"],
        "tipo_texto": presentacion.tipos_derivacion().get(d["tipo"], tipos[grupo][0]),
        "estado": presentacion.ESTADOS[grupo],
        "resultado": res,
        "resultado_variante": res_variante,
        "sondear": False,
    })
