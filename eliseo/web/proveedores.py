"""Presentación de los proveedores del edificio (#proveedores en /documentos; change proveedores-y-presupuestos).

`contexto` arma lo que necesita `partials/documentos_proveedores.html`: la tabla y el formulario, que
sirve para agregar o, con `editando`, para editar un proveedor.
"""
from __future__ import annotations

from eliseo import proveedores as prov
from eliseo.cuentas import Sesion
from eliseo.panel import proveedores as panel_prov
from eliseo.web.i18n import _

# Los rubros pasan por _() para el .po (son los mismos de eliseo.proveedores.RUBROS).
_RUBROS = {
    "Aire acondicionado": _("Aire acondicionado"), "Plomería": _("Plomería"), "Gas": _("Gas"),
    "Electricidad": _("Electricidad"), "Cerrajería": _("Cerrajería"), "Ascensores": _("Ascensores"),
    "Portero eléctrico": _("Portero eléctrico"), "Impermeabilización": _("Impermeabilización"),
    "Albañilería y pintura": _("Albañilería y pintura"), "Vidriería": _("Vidriería"),
    "Fumigación": _("Fumigación"), "Electrodomésticos": _("Electrodomésticos"), "Limpieza": _("Limpieza"),
    "Otro": _("Otro"),
}


def rubro(nombre: str) -> str:
    return _RUBROS.get(nombre, nombre)


def _fila(p: dict, csrf: str) -> dict:
    url = f"/proveedores/{p['id']}"
    return {"celdas": [
        {"tipo": "badge", "texto": rubro(p["rubro"]), "variante": "neutral"},
        {"valor": p["nombre"], "fuerte": True},
        {"valor": p["telefono"], "mono": True},
        {"valor": p["notas"] or "", "apagado": True, "envolver": True},
        {"tipo": "boton", "texto": _("Editar"), "variante": "ghost", "href": f"{url}/editar", "alineacion": "right",
         "attrs": {"hx-get": f"{url}/editar", "hx-target": "#proveedores", "hx-swap": "outerHTML",
                   "aria-label": _("Editar %(nombre)s", nombre=p["nombre"])}},
        {"tipo": "icono", "icono": "cerrar", "etiqueta": _("Quitar %(nombre)s", nombre=p["nombre"]),
         "accion": f"{url}/quitar", "ocultos": [("csrf_token", csrf)], "tipo_boton": "submit",
         "form_attrs": {"hx-post": f"{url}/quitar", "hx-target": "#proveedores", "hx-swap": "outerHTML"}},
    ]}


def contexto(sesion: Sesion, consorcio_id: str, *, editando: int | None = None, form: dict | None = None,
             error_proveedor: str | None = None) -> dict:
    lista = panel_prov.listar(sesion, consorcio_id)
    actual = next((p for p in lista if p["id"] == editando), None) if editando else None
    if form is None:
        form = {k: (actual or {}).get(k) or "" for k in ("rubro", "nombre", "telefono", "notas")}
    return {
        "proveedores": lista,
        "columnas_proveedores": [{"texto": _("Rubro")}, {"texto": _("Proveedor")}, {"texto": _("Teléfono")},
                                 {"texto": _("Notas")}, {"texto": _("Editar"), "sr_only": True},
                                 {"texto": _("Quitar"), "sr_only": True}],
        # Una función: la plantilla la llama con su `csrf` (el formulario de quitar lo necesita sin JS).
        "filas_proveedores": lambda csrf: [_fila(p, csrf) for p in lista],
        "opciones_rubro": [("", _("Elegí el rubro"))] + [(r, rubro(r)) for r in prov.rubros()],
        "form_proveedor": form,
        "editando_proveedor": actual,
        "error_proveedor": error_proveedor,
    }
