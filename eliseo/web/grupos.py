"""Presentación de los grupos de la misma problemática (spec agrupamiento y panel-admin): qué
etiqueta lleva cada reporte, si se puede separar y con qué se puede agrupar a mano. Solo arma
datos para las plantillas; las reglas viven en `eliseo.panel.servicio`."""
from __future__ import annotations

from eliseo.web.i18n import _

_ESTADOS_ABIERTOS = {"pendiente", "REGISTRADO", "EN_ANALISIS", "PENDIENTE_APROBACION", "AGRUPADO"}


def clave(ref_tipo: str, ref_id: int) -> str:
    return f"{ref_tipo}-{ref_id}"


def vista(reportes: list[dict], opciones: list[dict], ref_tipo: str, ref_id: int, volver: str, prefijo: str) -> dict:
    """Lo que dibuja `partials/grupo.html`. `reportes`: los de `servicio` (el principal primero).
    `prefijo`: la página que lo incluye (bandeja o caso), para sus clases de ubicación."""
    filas = []
    for r in reportes:
        if r["principal"]:
            etiqueta, variante, nota = _("Primer reporte"), "neutral", None
        elif r["por"] == "agrupador":
            confianza = round((r["confianza"] or 0) * 100)
            etiqueta = _("Agrupado por la IA · %(n)s%% de confianza", n=confianza)
            variante, nota = "consulta", r["motivo"] or None
        else:
            etiqueta, variante, nota = _("Agrupado por %(quien)s", quien=r["por"]), "persona", None
        separable = r["estado"] in _ESTADOS_ABIERTOS and not (r["principal"] and r["ref_tipo"] == "caso")
        filas.append({**r, "etiqueta": etiqueta, "variante": variante, "nota": nota, "separable": separable,
                      "dialogo": f"dialogo-separar-{clave(r['ref_tipo'], r['ref_id'])}"})
    return {
        "filas": filas,
        "cantidad": len(reportes),
        "ref_tipo": ref_tipo,
        "ref_id": ref_id,
        "volver": volver,
        "prefijo": prefijo,
        "bajada": (_("La decisión les llega a todos, cada uno con su número de caso.") if ref_tipo == "caso"
                   else _("La respuesta les llega a todos.")),
        "opciones": [(clave(o["ref_tipo"], o["ref_id"]), o["texto"]) for o in opciones],
    }
