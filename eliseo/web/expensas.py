"""Presentación de las expensas del edificio (/expensas; change expensas-panel).

`contexto` arma lo que necesitan `pages/expensas.html` y `partials/expensas_contenido.html`: la
navegación entre períodos y, según el período elegido, la liquidación emitida (gastos, rubros y cuentas
por unidad) o el borrador (gastos editables, reparto previo y emisión). `contexto_unidad` arma la cuenta
corriente de una unidad (`pages/expensas_unidad.html`). Los montos se formatean acá; las cuentas salen
de `eliseo.expensas` y del motor.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from eliseo import expensas as exp
from eliseo.cuentas import Sesion
from eliseo.formato import MESES, pesos
from eliseo.panel import expensas as panel_exp
from eliseo.panel import padron
from eliseo.panel.padron import DatoInvalido
from eliseo.web.i18n import _, fecha, ngettext, porcentaje
from eliseo.web.navegacion import subnav_edificio

# Los rubros pasan por _() para el .po (son los de eliseo.expensas.RUBROS).
_RUBROS = {
    "Personal": _("Personal"), "Administración": _("Administración"), "Mantenimiento": _("Mantenimiento"),
    "Limpieza": _("Limpieza"), "Servicios": _("Servicios"), "Seguros": _("Seguros"),
    "Reparaciones": _("Reparaciones"), "Fondo de reserva": _("Fondo de reserva"), "Otros": _("Otros"),
}
_MESES = [_("enero"), _("febrero"), _("marzo"), _("abril"), _("mayo"), _("junio"), _("julio"), _("agosto"),
          _("septiembre"), _("octubre"), _("noviembre"), _("diciembre")]
assert len(_MESES) == len(MESES)
MAX_PERIODOS = 6  # en la navegación; el resto se abre por URL (?periodo=AAAA-MM)


def rubro(nombre: str) -> str:
    return _RUBROS.get(nombre, nombre)


def nombre_periodo(periodo: str) -> str:
    """'2026-10' → 'Octubre 2026' (navegación entre períodos)."""
    anio, mes = periodo.split("-")
    texto = f"{_MESES[int(mes) - 1]} {anio}"
    return texto[:1].upper() + texto[1:]


def frase_periodo(periodo: str) -> str:
    """'2026-10' → 'octubre de 2026' (dentro de una frase)."""
    anio, mes = periodo.split("-")
    return _("%(mes)s de %(anio)s", mes=_MESES[int(mes) - 1], anio=anio)


def _variacion(actual: Decimal, anterior: Decimal | None) -> tuple[str, str]:
    """(valor, nota) de la métrica "Respecto del mes anterior"."""
    if anterior is None or anterior == 0:
        return "—", _("Es la primera liquidación del edificio.")
    cambio = (actual - anterior) / anterior * 100
    signo = "+" if cambio > 0 else ""
    if actual >= anterior:
        nota = _("%(monto)s más que el mes anterior", monto=pesos(actual - anterior))
    else:
        nota = _("%(monto)s menos que el mes anterior", monto=pesos(anterior - actual))
    return f"{signo}{porcentaje(cambio)}", nota


def _navegacion(lista: list[dict]) -> list[dict]:
    items = []
    for p in lista[:MAX_PERIODOS]:
        texto = nombre_periodo(p["periodo"])
        if p["estado"] == exp.BORRADOR:
            texto = _("%(periodo)s · borrador", periodo=texto)
        items.append({"id": p["periodo"], "texto": texto, "href": f"/expensas?periodo={p['periodo']}"})
    return items


def _filas_gastos(lineas: list[dict], csrf: str | None) -> list[dict]:
    """Con `csrf` (borrador) cada fila lleva el botón para quitar el gasto."""
    filas = []
    for l in lineas:
        factura = {"valor": (_("%(proveedor)s (%(comprobante)s)", proveedor=l["proveedor"], comprobante=l["comprobante"])
                             if l["proveedor"] else _("Sin factura")), "apagado": not l["proveedor"], "envolver": True}
        if l.get("presupuesto_id"):
            # Viene de un presupuesto aprobado: el comprobante es el archivo que votaron los vecinos.
            factura = {"tipo": "enlace", "texto": factura["valor"],
                       "href": f"/casos/{l['presupuesto_caso']}/presupuestos/{l['presupuesto_id']}/archivo"}
        celdas = [
            {"tipo": "badge", "texto": rubro(l["rubro"]), "variante": "neutral"},
            {"valor": l["concepto"], "fuerte": True, "envolver": True},
            factura,
            {"valor": pesos(l["monto"]), "mono": True, "alineacion": "right"},
        ]
        if csrf is not None:
            url = f"/expensas/gastos/{l['id']}/quitar"
            celdas.append({"tipo": "icono", "icono": "cerrar", "etiqueta": _("Quitar %(concepto)s", concepto=l["concepto"]),
                           "accion": url, "ocultos": [("csrf_token", csrf)], "tipo_boton": "submit",
                           "form_attrs": {"hx-post": url, "hx-target": "#expensas-contenido", "hx-swap": "innerHTML"}})
        filas.append({"celdas": celdas})
    return filas


def _columnas_gastos(editable: bool) -> list[dict]:
    cols = [{"texto": _("Rubro")}, {"texto": _("Concepto")}, {"texto": _("Factura")},
            {"texto": _("Monto"), "alineacion": "right"}]
    return cols + ([{"texto": _("Quitar"), "sr_only": True}] if editable else [])


def _por_rubro(lineas: list[dict], total: Decimal) -> list[dict]:
    montos: dict[str, Decimal] = {}
    cantidad: dict[str, int] = {}
    for l in lineas:
        montos[l["rubro"]] = montos.get(l["rubro"], exp.CERO) + l["monto"]
        cantidad[l["rubro"]] = cantidad.get(l["rubro"], 0) + 1
    salida = []
    for nombre, monto in sorted(montos.items(), key=lambda kv: -kv[1]):
        parte = float(monto / total * 100) if total else 0.0
        salida.append({"nombre": rubro(nombre), "valor": pesos(monto),
                       "detalle": ngettext("%(num)d gasto", "%(num)d gastos", cantidad[nombre]),
                       "porcentaje": round(parte, 1), "porcentaje_texto": porcentaje(parte)})
    return salida


def _saldo(saldo: Decimal) -> dict:
    if saldo > 0:
        return {"tipo": "badge", "texto": _("Debe %(monto)s", monto=pesos(saldo)), "variante": "danger"}
    if saldo < 0:
        return {"tipo": "badge", "texto": _("A favor %(monto)s", monto=pesos(-saldo)), "variante": "ok"}
    return {"tipo": "badge", "texto": _("Al día"), "variante": "ok"}


def _filas_cuentas(cuentas: list[dict]) -> list[dict]:
    return [{"celdas": [
        {"tipo": "enlace", "texto": c["unidad"], "href": f"/expensas/unidades/{c['unidad_id']}", "fuerte": True},
        {"valor": ", ".join(c["vecinos"]) or _("Sin vecinos cargados"), "apagado": not c["vecinos"], "envolver": True},
        {"valor": porcentaje(c["coeficiente"] * 100), "mono": True, "alineacion": "right"},
        {"valor": pesos(c["del_periodo"]) if c["del_periodo"] is not None else "—", "mono": True,
         "alineacion": "right"},
        _saldo(c["saldo"]),
    ]} for c in cuentas]


def _columnas_cuentas() -> list[dict]:
    return [{"texto": _("Unidad")}, {"texto": _("Vecinos")}, {"texto": _("Coeficiente"), "alineacion": "right"},
            {"texto": _("Expensa del período"), "alineacion": "right"}, {"texto": _("Saldo")}]


def _filas_reparto(cuentas: list[dict], partes: dict[str, Decimal]) -> list[dict]:
    return [{"celdas": [
        {"valor": c["unidad"], "fuerte": True},
        {"valor": porcentaje(c["coeficiente"] * 100), "mono": True, "alineacion": "right"},
        {"valor": pesos(partes.get(c["unidad_id"], exp.CERO)), "mono": True, "alineacion": "right"},
    ]} for c in cuentas]


def _metricas_emitida(liq: dict, anterior: dict | None, cuentas: list[dict]) -> list[dict]:
    """Las cuatro métricas de una liquidación emitida (`estado`: el badge opcional de metric_tile)."""
    variacion, nota_variacion = _variacion(liq["total"], anterior["total"] if anterior else None)
    deudoras = [c for c in cuentas if c["saldo"] > 0]
    deuda = sum((c["saldo"] for c in deudoras), exp.CERO)
    return [
        {"etiqueta": _("Total del período"), "valor": pesos(liq["total"]),
         "nota": _("Emitida el %(fecha)s", fecha=fecha(liq["fecha_emision"])), "estado": None},
        {"etiqueta": _("Respecto del mes anterior"), "valor": variacion, "nota": nota_variacion, "estado": None},
        {"etiqueta": _("Vencimiento"), "valor": fecha(liq["vencimiento"]),
         "nota": ngettext("Se reparte entre %(num)d unidad", "Se reparte entre %(num)d unidades", len(cuentas)),
         "estado": None},
        {"etiqueta": _("Deuda del edificio"), "valor": pesos(deuda),
         "nota": _("Suma de los saldos de todas las cuentas"),
         "estado": ({"texto": ngettext("%(num)d unidad debe", "%(num)d unidades deben", len(deudoras)),
                     "variante": "danger"} if deudoras else {"texto": _("Todas al día"), "variante": "ok"})},
    ]


def _form_gasto(form: dict | None) -> dict:
    return form or {"rubro": "", "concepto": "", "monto": "", "proveedor": "", "fecha_factura": ""}


def contexto(sesion: Sesion, consorcio_id: str, periodo: str | None = None, *, form_gasto: dict | None = None,
             error_gasto: str | None = None, error_emision: str | None = None, abrir_emision: bool = False,
             form_emision: dict | None = None) -> dict:
    """El contexto de /expensas. `periodo`: el elegido ('AAAA-MM'); sin él (o si no existe), el borrador
    si hay uno y, si no, la última liquidación emitida."""
    edificio = padron.consorcio(sesion, consorcio_id)
    lista = panel_exp.periodos(sesion, consorcio_id)
    claves = [p["periodo"] for p in lista]
    if periodo not in claves:
        en_borrador = next((p["periodo"] for p in lista if p["estado"] == exp.BORRADOR), None)
        periodo = en_borrador or (claves[0] if claves else None)
    liq = panel_exp.liquidacion(sesion, consorcio_id, periodo) if periodo else None
    hay_borrador = any(p["estado"] == exp.BORRADOR for p in lista)
    proximo = panel_exp.proximo_periodo(sesion, consorcio_id)
    ctx = {
        "seccion": "edificios",
        "consorcio_id": consorcio_id,
        "subnav": subnav_edificio(consorcio_id),
        "edificio_nombre": edificio["nombre"],
        "periodos_nav": _navegacion(lista),
        "periodo": periodo,
        "liq": liq,
        "titulo_periodo": frase_periodo(periodo) if periodo else None,
        "puede_preparar": not hay_borrador,
        "puede_reabrir": not hay_borrador,
        "texto_preparar": _("Preparar la liquidación de %(periodo)s", periodo=frase_periodo(proximo)),
        "es_borrador": bool(liq and liq["estado"] == exp.BORRADOR),
        "rubros_opciones": [("", _("Elegí el rubro"))] + [(r, rubro(r)) for r in exp.RUBROS],
        "form_gasto": _form_gasto(form_gasto),
        "error_gasto": error_gasto,
        "error_emision": error_emision,
        "abrir_emision": abrir_emision,
    }
    if liq is None:
        return ctx
    cuentas = panel_exp.cuentas(sesion, consorcio_id, liq["liq_id"])
    ctx.update({
        "columnas_gastos": _columnas_gastos(ctx["es_borrador"]),
        "filas_gastos": lambda csrf: _filas_gastos(liq["lineas"], csrf if ctx["es_borrador"] else None),
        "pie_gastos": _("Total: %(monto)s", monto=pesos(liq["total"])),
        "por_rubro": _por_rubro(liq["lineas"], liq["total"]),
    })
    if not ctx["es_borrador"]:
        emitidas = [p["periodo"] for p in lista if p["estado"] == exp.EMITIDA]
        indice = emitidas.index(periodo)
        anterior = (panel_exp.liquidacion(sesion, consorcio_id, emitidas[indice + 1])
                    if indice + 1 < len(emitidas) else None)
        ctx.update({
            "metricas": _metricas_emitida(liq, anterior, cuentas),
            "columnas_cuentas": _columnas_cuentas(),
            "filas_cuentas": _filas_cuentas(cuentas),
        })
        return ctx
    hoy = panel_exp.hoy()
    try:
        partes = panel_exp.reparto(sesion, consorcio_id, liq["total"]) if liq["lineas"] else {}
        error_reparto = None
    except DatoInvalido as e:
        partes, error_reparto = {}, str(e)
    ctx.update({
        "resumen_borrador": [
            (_("Total"), pesos(liq["total"])),
            (_("Gastos"), str(len(liq["lineas"]))),
            (_("Unidades"), str(len(cuentas))),
        ],
        "columnas_reparto": [{"texto": _("Unidad")}, {"texto": _("Coeficiente"), "alineacion": "right"},
                             {"texto": _("Le toca"), "alineacion": "right"}],
        "filas_reparto": _filas_reparto(cuentas, partes) if partes else [],
        "error_reparto": error_reparto,
        "puede_emitir": bool(liq["lineas"]) and error_reparto is None,
        "form_emision": form_emision or {"fecha_emision": f"{hoy:%Y-%m-%d}",
                                         "vencimiento": f"{exp.vencimiento_sugerido(hoy):%Y-%m-%d}"},
    })
    return ctx


def _accion_movimiento(m: exp.Movimiento, unidad_id: str, csrf: str) -> dict:
    """Un pago vigente se puede anular; el resto de los movimientos no tiene acción."""
    if m.tipo != exp.PAGO or m.anulado:
        return {"valor": ""}
    url = f"/expensas/unidades/{unidad_id}/pagos/{m.id}/anular"
    return {"tipo": "icono", "icono": "cerrar",
            "etiqueta": _("Anular el pago de %(monto)s del %(fecha)s", monto=pesos(m.haber), fecha=fecha(m.fecha)),
            "accion": url, "ocultos": [("csrf_token", csrf)], "tipo_boton": "submit"}


def _filas_movimientos(movs: list[exp.Movimiento], unidad_id: str, csrf: str) -> list[dict]:
    # La más nueva arriba: es lo que la administración busca primero.
    return [{"celdas": [
        {"valor": fecha(m.fecha), "mono": True},
        {"valor": _("%(concepto)s (anulado)", concepto=m.concepto) if m.anulado else m.concepto,
         "envolver": True, "apagado": m.anulado},
        {"valor": pesos(m.debe) if m.debe else "—", "mono": True, "alineacion": "right", "apagado": not m.debe},
        {"valor": pesos(m.haber) if m.haber else "—", "mono": True, "alineacion": "right",
         "apagado": not m.haber or m.anulado},
        {"valor": pesos(m.saldo), "mono": True, "alineacion": "right", "fuerte": True},
        _accion_movimiento(m, unidad_id, csrf),
    ]} for m in reversed(movs)]


def contexto_unidad(sesion: Sesion, consorcio_id: str, unidad_id: str, *, form_pago: dict | None = None,
                    error_pago: str | None = None, form_ajuste: dict | None = None, error_ajuste: str | None = None,
                    error_movimientos: str | None = None) -> dict:
    edificio = padron.consorcio(sesion, consorcio_id)
    u = panel_exp.unidad(sesion, consorcio_id, unidad_id)
    movs = panel_exp.movimientos(sesion, consorcio_id, unidad_id)
    cuenta = next(c for c in panel_exp.cuentas(sesion, consorcio_id) if c["unidad_id"] == unidad_id)
    saldo = movs[-1].saldo if movs else exp.CERO
    hoy: date = panel_exp.hoy()
    return {
        "seccion": "edificios",
        "consorcio_id": consorcio_id,
        "edificio_nombre": edificio["nombre"],
        "unidad": u,
        "vecinos_texto": ", ".join(cuenta["vecinos"]) or _("Sin vecinos cargados"),
        "resumen": [
            (_("Saldo"), _saldo(saldo)["texto"]),
            (_("Coeficiente"), porcentaje(u["coeficiente"] * 100)),
            (_("Vecinos"), ", ".join(cuenta["vecinos"]) or _("Sin vecinos cargados")),
        ],
        "columnas_movimientos": [{"texto": _("Fecha")}, {"texto": _("Concepto")},
                                 {"texto": _("Debe"), "alineacion": "right"},
                                 {"texto": _("Haber"), "alineacion": "right"},
                                 {"texto": _("Saldo"), "alineacion": "right"},
                                 {"texto": _("Anular"), "sr_only": True}],
        "filas_movimientos": lambda csrf: _filas_movimientos(movs, unidad_id, csrf),
        "hay_movimientos": bool(movs),
        "error_movimientos": error_movimientos,
        "form_pago": form_pago or {"monto": f"{saldo:.2f}".replace(".", ",") if saldo > 0 else "",
                                   "fecha": f"{hoy:%Y-%m-%d}"},
        "error_pago": error_pago,
        "opciones_sentido": [(exp.CARGO, _("Cargo (suma a la deuda)")), (exp.CREDITO, _("Crédito (resta)"))],
        "form_ajuste": form_ajuste or {"sentido": exp.CARGO, "monto": "", "fecha": f"{hoy:%Y-%m-%d}", "motivo": ""},
        "error_ajuste": error_ajuste,
    }
