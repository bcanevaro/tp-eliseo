"""Presentación del seguimiento de un caso (eliseo/panel/seguimiento.py) en la página del caso:
el plan como checklist, los mensajes a los involucrados con su historial y el cierre manual.

`contexto(sesion, caso_id, ...)` arma lo que dibujan `partials/caso_seguimiento.html`,
`partials/caso_plan.html`, `partials/caso_mensajes.html` y `partials/caso_cierre.html`; lo usan la
página del caso (`rutas/casos.py`) y las rutas del seguimiento (`rutas/seguimiento.py`).
"""
from __future__ import annotations

from eliseo.cuentas import Sesion
from eliseo.panel import seguimiento
from eliseo.schemas import EstadoCaso
from eliseo.web import presupuestos as presupuestos_web
from eliseo.web import i18n
from eliseo.web.i18n import _, ngettext


def _detalle_paso(p: seguimiento.Paso) -> str | None:
    if p.hecho and p.hecho_por:
        return _("Hecho por %(autor)s · %(cuando)s", autor=p.hecho_por, cuando=i18n.fecha_hora(p.hecho_en))
    if p.origen != "ia":
        return _("Agregado por %(autor)s", autor=p.origen)
    return None


def _destinatarios(destinatarios: list[dict]) -> list[dict]:
    salida = []
    for d in destinatarios:
        if d.get("enviado"):
            etiqueta = _("%(nombre)s (%(unidad)s): enviado", nombre=d["nombre"], unidad=d["unidad"])
        else:
            etiqueta = _("%(nombre)s (%(unidad)s): pendiente, todavía no vinculó Telegram",
                         nombre=d["nombre"], unidad=d["unidad"])
        salida.append({"etiqueta": etiqueta, "enviado": bool(d.get("enviado"))})
    return salida


def _historial(seg: seguimiento.Seguimiento) -> list[dict]:
    salida = []
    for e in seg.entradas:
        cuando = i18n.fecha_hora(e["creado"])
        if e["tipo"] == "cierre":
            titulo = _("Caso cerrado por %(autor)s · %(cuando)s", autor=e["autor"], cuando=cuando)
        else:
            titulo = _("Mensaje de %(autor)s · %(cuando)s", autor=e["autor"], cuando=cuando)
        salida.append({"tipo": e["tipo"], "titulo": titulo, "texto": e["texto"],
                       "destinatarios": _destinatarios(e["destinatarios"])})
    return list(reversed(salida))  # lo más reciente arriba


def _opciones(seg: seguimiento.Seguimiento) -> list[dict]:
    opciones = []
    for i in seg.involucrados:
        detalle = i.unidad if i.caso_id == seg.caso.caso_id else _("%(unidad)s · reclamo #%(n)s", unidad=i.unidad,
                                                                        n=i.caso_id)
        opciones.append({"valor": i.telefono, "texto": i.nombre, "detalle": detalle,
                         "aviso": None if i.vinculado else _("Sin Telegram")})
    return opciones


def mensaje_cierre_por_defecto() -> str:
    return _("Ya quedó solucionado el problema que nos reportaste. Gracias por avisarnos; "
             "si vuelve a pasar, escribinos por acá.")


def contexto(sesion: Sesion, caso_id: int, *, editando: int | None = None, texto_paso: str = "",
             error_plan: str | None = None, form_mensaje: dict | None = None, error_mensaje: str | None = None,
             error_elegidos: str | None = None, form_cierre: dict | None = None,
             error_cierre: str | None = None, form_presupuesto: dict | None = None,
             error_presupuesto: str | None = None) -> dict:
    seg = seguimiento.vista(sesion, caso_id)
    pasos = [{"id": p.id, "texto": p.texto, "hecho": p.hecho, "detalle": _detalle_paso(p)} for p in seg.pasos]
    cierres = [e for e in seg.entradas if e["tipo"] == "cierre"]
    pendientes = len(seg.pasos) - seg.hechos
    todos = [i.telefono for i in seg.involucrados]
    return {
        "seg": seg,
        "pasos_vista": pasos,
        "progreso": (_("%(hechos)s de %(total)s pasos hechos", hechos=seg.hechos, total=len(seg.pasos))
                     if seg.pasos else None),
        "progreso_hechos": seg.hechos,
        "progreso_total": len(seg.pasos),
        "editando": editando,
        "texto_paso": texto_paso,
        "error_plan": error_plan,
        "mostrar_plan": bool(seg.pasos) or seg.plan_editable or not seg.es_principal,
        "mostrar_mensajes": seg.es_principal and (seg.en_curso or bool(seg.entradas)),
        "historial_seguimiento": _historial(seg),
        "opciones_involucrados": _opciones(seg),
        "form_mensaje": form_mensaje or {"texto": "", "telefonos": todos, "lote": seguimiento.nuevo_lote()},
        "error_mensaje": error_mensaje,
        "error_elegidos": error_elegidos,
        "form_cierre": form_cierre or {"mensaje": mensaje_cierre_por_defecto(), "lote": seguimiento.nuevo_lote()},
        "error_cierre": error_cierre,
        "aviso_pendientes": (ngettext("Queda %(num)d paso del plan sin tildar.",
                                      "Quedan %(num)d pasos del plan sin tildar.", pendientes)
                             if pendientes else None),
        "cerrado": seg.caso.estado is EstadoCaso.CERRADO,
        "cierre_titulo": (_("Cerrado por %(autor)s · %(cuando)s", autor=cierres[-1]["autor"],
                            cuando=i18n.fecha_hora(cierres[-1]["creado"])) if cierres else None),
        # Presupuestos y su votación (change proveedores-y-presupuestos).
        **presupuestos_web.contexto(sesion, caso_id, seg, form=form_presupuesto, error=error_presupuesto),
    }
