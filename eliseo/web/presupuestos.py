"""Presentación de los presupuestos de un caso (#caso-presupuestos; change proveedores-y-presupuestos).

`contexto` arma lo que necesita `partials/caso_presupuestos.html`: cada presupuesto con su votación
(porcentajes, si alcanza la mayoría, el voto de cada unidad) y el formulario para mandar uno nuevo.
"""
from __future__ import annotations

from decimal import Decimal

from eliseo.cuentas import Sesion
from eliseo.formato import pesos
from eliseo.panel import presupuestos as panel_pres
from eliseo.panel import proveedores as panel_prov
from eliseo.panel import seguimiento
from eliseo.web.expensas import frase_periodo
from eliseo.web.i18n import _, ngettext

_ESTADO = {"abierta": ("pendiente", _("En votación")), "aprobado": ("ok", _("Aprobado")),
           "rechazado": ("danger", _("No aprobado"))}


def _pct(valor: Decimal) -> str:
    return f"{valor:.1f}".replace(".", ",") + "%"


def _coef(valor: str | Decimal) -> str:
    return f"{Decimal(valor):.4f}".replace(".", ",")


def _voto(v: int | None) -> dict:
    if v is None:
        return {"tipo": "badge", "texto": _("Sin votar"), "variante": "neutral"}
    return ({"tipo": "badge", "texto": _("Aprueba"), "variante": "ok"} if v
            else {"tipo": "badge", "texto": _("No aprueba"), "variante": "danger"})


def _cobro(d: dict) -> dict | None:
    """Si está aprobado: dónde se cobró (con el enlace a la liquidación) o el aviso de que falta cobrarlo."""
    p = d["p"]
    if p["estado"] != "aprobado":
        return None
    if not p.get("comprobante"):
        return {"cobrado": False,
                "texto": _("Está aprobado pero todavía no está en las expensas.")}
    if p["paga"] == "unidades":
        return {"cobrado": True, "href": None,
                "texto": ngettext("Se le cargó su parte en la cuenta corriente a %(num)d unidad.",
                                  "Se le cargó su parte en la cuenta corriente a %(num)d unidades.",
                                  len(d["votantes"]))}
    periodo = d.get("periodo_cobro")
    return {"cobrado": True, "href": f"/expensas?periodo={periodo}" if periodo else "/expensas",
            "texto": (_("Está como gasto en la liquidación de %(periodo)s.", periodo=frase_periodo(periodo))
                      if periodo else _("Está como gasto en las expensas."))}


def _vista(d: dict) -> dict:
    p, r, votantes = d["p"], d["resultado"], d["votantes"]
    variante, estado = _ESTADO[p["estado"]]
    if p["estado"] != "abierta":
        conclusion = None
    elif r.alcanzada:
        conclusion = ("success", _("Ya alcanza la mayoría absoluta por unidades y por coeficientes: si cerrás ahora, queda aprobado."))
    else:
        conclusion = ("info", _("Todavía no alcanza la mayoría absoluta: hace falta más de la mitad de las unidades y más de la mitad del coeficiente."))
    return {
        "id": p["id"],
        "titulo": _("Presupuesto %(n)s: %(que)s", n=p["id"], que=p["descripcion"]),
        "estado": estado,
        "estado_variante": variante,
        "abierta": p["estado"] == "abierta",
        "cobro": _cobro(d),
        "datos": [
            (_("Proveedor"), p["proveedor"]),
            (_("Total"), pesos(Decimal(p["monto"]))),
            (_("Lo pagan"), _("Todo el consorcio") if p["paga"] == "consorcio"
             else ngettext("%(num)d unidad", "%(num)d unidades", r.total)),
            (_("Votaron"), _("%(v)s de %(t)s unidades", v=r.votaron, t=r.total)),
        ],
        "archivo_href": f"/casos/{p['caso_id']}/presupuestos/{p['id']}/archivo",
        "archivo_texto": _("Ver el presupuesto (%(nombre)s)", nombre=p["archivo_nombre"]),
        "medidor": [
            {"etiqueta": _("Unidades a favor"), "pct": float(r.pct_unidades), "ok": r.por_unidades,
             "texto": _("%(pct)s (%(n)s de %(t)s)", pct=_pct(r.pct_unidades), n=r.a_favor, t=r.total)},
            {"etiqueta": _("Coeficiente a favor"), "pct": float(r.pct_coeficientes), "ok": r.por_coeficientes,
             "texto": _pct(r.pct_coeficientes)},
        ],
        "conclusion": conclusion,
        "columnas": [{"texto": _("Unidad")}, {"texto": _("Coeficiente"), "alineacion": "right"},
                     {"texto": _("Le toca"), "alineacion": "right"}, {"texto": _("Voto")}],
        "filas": [{"celdas": [{"valor": v["unidad"], "fuerte": True},
                              {"valor": _coef(v["coeficiente"]), "mono": True, "alineacion": "right"},
                              {"valor": pesos(v["parte"]), "mono": True, "alineacion": "right"},
                              _voto(v["voto"])]} for v in votantes],
    }


def contexto(sesion: Sesion, caso_id: int, seg, *, form: dict | None = None, error: str | None = None) -> dict:
    """`seg`: el `Seguimiento` del caso (eliseo.panel.seguimiento.vista)."""
    datos = panel_pres.vista(sesion, caso_id)
    lista = datos["presupuestos"] if seg.es_principal else []
    abierta = any(d["p"]["estado"] == "abierta" for d in lista)
    unidades = datos["unidades"]
    involucradas = {i.unidad for i in seg.involucrados}
    proveedores = panel_prov.listar(sesion, seg.caso.consorcio_id)
    form = form or {"paga": "consorcio", "unidades": [u["unidad_id"] for u in unidades if u["unidad"] in involucradas],
                    "proveedor": "", "descripcion": "", "monto": ""}
    return {
        "presupuestos": [_vista(d) for d in lista],
        "mostrar_presupuestos": seg.es_principal and (seg.en_curso or bool(lista)),
        "puede_mandar": seg.es_principal and seg.en_curso and not abierta,
        "hay_abierta": abierta,
        "form_presupuesto": form,
        "error_presupuesto": error,
        "opciones_paga": [("consorcio", _("Todo el consorcio")), ("unidades", _("Algunas unidades"))],
        "opciones_unidades_pagan": [{"valor": u["unidad_id"], "texto": u["unidad"],
                                     "detalle": _("coeficiente %(c)s", c=_coef(u["coeficiente"])), "aviso": None}
                                    for u in unidades],
        "sugerencia_proveedores": ", ".join(p["nombre"] for p in proveedores[:4]),
        "lote_presupuesto": seguimiento.nuevo_lote(),
    }
