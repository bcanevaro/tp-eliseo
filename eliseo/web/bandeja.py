"""Presentación de la bandeja (spec panel-web §4.2, §4.4): filtra por grupo, resuelve la selección y
arma las filas y los contadores. Solo conversiones de presentación (BR-001): los datos llegan de
`servicio.bandeja` y `padron.unidades`.

La selección viaja en la query como `sel=<tipo>-<id>` (`caso-12`, `derivacion-7`, `unidad-R4520-5A`);
para los elementos de la bandeja el tipo es el de `servicio.Item.tipo`, y `unidad-<unidad_id>`
selecciona una unidad del corte sin elementos pendientes (FR-035).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlencode

from eliseo.panel import servicio
from eliseo.web.i18n import _, ngettext

# Grupo de servicio.GRUPOS → variante de estado de badge, avatar y unit_cell.
ESTADOS = {"urgencias": "urgente", "pendientes": "pendiente", "sin_fuente": "consulta", "hablar": "persona",
           "incompletos": "incompleto"}
# Grupos cuyas filas muestran lo que escribió el vecino (entre comillas).
GRUPOS_CON_CITA = {"urgencias", "sin_fuente", "hablar"}
PATRON_SEL = re.compile(r"^(caso|derivacion)-(\d+)$")
PATRON_SEL_UNIDAD = re.compile(r"^unidad-([A-Za-z0-9_-]+)$")


def grupos_en_orden() -> list[str]:
    """El orden de FR-021 (el de `servicio.GRUPOS`). También es la prioridad que usa el corte."""
    return [g for g, _titulo in servicio.GRUPOS]


def etiquetas_grupo() -> dict[str, str]:
    """El texto de cada contador de la franja (FR-022)."""
    return {"urgencias": _("Urgencias"), "pendientes": _("Dictámenes por aprobar"),
            "sin_fuente": _("Consultas sin fuente"), "hablar": _("Piden una persona"),
            "incompletos": _("Reclamos incompletos")}


def etiquetas_elemento() -> dict[str, str]:
    """El badge de cada fila según su grupo."""
    return {"urgencias": _("Urgencia"), "pendientes": _("Dictamen por aprobar"),
            "sin_fuente": _("Consulta sin fuente"), "hablar": _("Pide una persona"),
            "incompletos": _("Reclamo incompleto")}


def texto_filtro(grupo: str | None) -> str:
    """La bajada del título "Bandeja": qué se está mostrando."""
    return {None: _("Más urgente primero"), "urgencias": _("Solo urgencias"), "pendientes": _("Solo dictámenes"),
            "sin_fuente": _("Solo consultas"), "hablar": _("Solo pedidos de hablar"),
            "incompletos": _("Solo incompletos")}[grupo]


def tipos_derivacion() -> dict[str, str]:
    """El tipo de una derivación, para el badge del detalle (FR-040)."""
    return {"urgencia": _("Urgencia"), "sin_fuente": _("Consulta sin fuente"),
            "hablar_con_admin": _("Pide hablar con una persona"), "no_entendido": _("El bot no entendió")}


def _etiqueta(grupo: str, item: servicio.Item, etiquetas: dict[str, str]) -> str:
    """El badge de la fila. Un pedido de hablar que atiende la administración dice si hay mensajes
    nuevos del vecino o que la conversación sigue abierta."""
    if item.nuevos:
        return ngettext("%(num)s mensaje nuevo", "%(num)s mensajes nuevos", item.nuevos)
    if item.en_conversacion:
        return _("En conversación")
    return etiquetas[grupo]


def clave(item: servicio.Item) -> str:
    """El valor de `sel` de un elemento: `<tipo>-<id>`."""
    return f"{item.tipo}-{item.id}"


def clave_unidad(unidad_id: str) -> str:
    """El valor de `sel` de una unidad del corte sin elementos: `unidad-<unidad_id>`."""
    return f"unidad-{unidad_id}"


def url(grupo: str | None = None, sel: str | None = None, base: str = "/") -> str:
    """`/`, `/bandeja/lista` o `/bandeja/detalle` con `grupo` y `sel` (solo los que tienen valor)."""
    query = {k: v for k, v in (("grupo", grupo), ("sel", sel)) if v}
    return base + ("?" + urlencode(query) if query else "")


@dataclass
class Vista:
    grupo: str | None  # el filtro activo (None: todos)
    sel: str | None  # la clave del elemento o unidad elegida, o None
    sel_pedida: str | None  # la `sel` que llegó en la query (se conserva al refrescar)
    elegido: tuple[str, servicio.Item] | None  # (grupo, item) del elemento elegido
    unidad_elegida: str | None  # unidad_id si sel=unidad-<unidad_id> (FR-035)
    filas: list[dict]
    filtros: list[dict]
    total: int
    urgencias: int

    @property
    def sel_vigente(self) -> str | None:
        """La `sel` que conserva el refresco de 30 s (FR-026)."""
        return self.sel or self.sel_pedida

    @property
    def url_lista(self) -> str:
        return url(self.grupo, self.sel_vigente, "/bandeja/lista")

    @property
    def url_pagina(self) -> str:
        return url(self.grupo, self.sel_vigente)


def armar(grupos: dict[str, list[servicio.Item]], grupo: str | None, sel: str | None,
          unidades: dict[str, str]) -> Vista:
    """La bandeja lista para dibujar.

    - `grupo` desconocido se ignora (todos los grupos).
    - Sin `sel`: el primer elemento visible (FR-029). Con una `sel` que sigue en la bandeja: ese
      elemento (FR-028), aunque el filtro sea otro. Con `sel=unidad-<id>` de una unidad del
      edificio: esa unidad (FR-035). Con una `sel` que ya no está: ninguno.
    - `unidades`: `unidad_id` → etiqueta ("4°B"), para el círculo de cada fila."""
    grupo = grupo if grupo in grupos else None
    sel = sel or None
    orden = grupos_en_orden()
    por_clave = {clave(i): (g, i) for g in orden for i in grupos.get(g, [])}
    visibles = [(g, i) for g in orden if grupo in (None, g) for i in grupos.get(g, [])]
    unidad_elegida = None
    if sel is None:
        elegido = visibles[0] if visibles else None
    elif PATRON_SEL.match(sel):
        elegido = por_clave.get(sel)
    elif (m := PATRON_SEL_UNIDAD.match(sel)) and m.group(1) in unidades:
        elegido = None
        unidad_elegida = m.group(1)
    else:
        elegido = None
    elegida = (clave(elegido[1]) if elegido
               else (clave_unidad(unidad_elegida) if unidad_elegida else None))

    etiquetas = etiquetas_elemento()
    filas = [{
        "titulo": i.titulo,
        "texto": i.detalle,
        "creado": i.creado,
        "etiqueta": _etiqueta(g, i, etiquetas),
        "estado": ESTADOS[g],
        "avatar": unidades.get(i.unidad_id or "", "—"),
        "cita": g in GRUPOS_CON_CITA,
        "clave": clave(i),
        "href": url(grupo, clave(i)),
        "url_detalle": url(grupo, clave(i), "/bandeja/detalle"),
        "selected": clave(i) == elegida,
    } for g, i in visibles]
    nombres = etiquetas_grupo()
    filtros = [{"grupo": g, "etiqueta": nombres[g], "cantidad": len(grupos.get(g, [])), "activo": g == grupo,
                "href": "/" if g == grupo else url(g)} for g in orden]
    return Vista(grupo=grupo, sel=elegida, sel_pedida=sel, elegido=elegido, unidad_elegida=unidad_elegida,
                 filas=filas, filtros=filtros,
                 total=sum(len(grupos.get(g, [])) for g in orden), urgencias=len(grupos.get("urgencias", [])))
