"""Padrón de vecinos del edificio activo (spec panel-web §4.8, FR-085 a FR-088, BR-005).

El teléfono identifica al vecino siempre en campos ocultos de formularios POST, nunca en la URL.
`POST /vecinos/seleccion` no modifica datos y está exento de CSRF (`sesion.POST_SIN_CSRF`, §7.5).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.responses import RedirectResponse

from eliseo.cuentas import Sesion
from eliseo.panel import padron, servicio
from eliseo.web import formularios, sesion as ses
from eliseo.web.i18n import _, ngettext
from eliseo.web.plantillas import render
from eliseo.web.sesion import requiere_edificio, sesion_actual

router = APIRouter()


def _columnas_vecinos() -> list[dict]:
    return [
        {"texto": _("Unidad")},
        {"texto": _("Nombre")},
        {"texto": _("Teléfono")},
        {"texto": _("Editar"), "sr_only": True, "alineacion": "right"},
    ]


def _filas_vecinos(vecinos: list[dict], *, telefono_seleccionado: str | None = None) -> list[dict]:
    return [
        {
            "celdas": [
                {"tipo": "texto", "valor": v["unidad"], "fuerte": True},
                {"tipo": "texto", "valor": v["nombre"]},
                {"tipo": "texto", "valor": v["telefono"], "mono": True},
                {
                    "tipo": "icono",
                    "icono": "chevron",
                    "etiqueta": _("Editar o dar de baja a %(nombre)s", nombre=v["nombre"]),
                    "alineacion": "right",
                    "accion": "/vecinos/seleccion",
                    "ocultos": [("telefono", v["telefono"])],
                    "activo": v["telefono"] == telefono_seleccionado,
                    "form_attrs": {
                        "hx-post": "/vecinos/seleccion",
                        "hx-target": "#vecinos-panel",
                        "hx-swap": "outerHTML",
                    },
                },
            ],
        }
        for v in vecinos
    ]


def _campo_error_vecino(mensaje: str) -> str | None:
    """Asocia el `DatoInvalido` del servicio al campo correspondiente del formulario."""
    m = mensaje.lower()
    if "nombre" in m:
        return "nombre"
    if "celular" in m or "teléfono" in m or "telefono" in m:
        return "telefono"
    if "unidad" in m:
        return "unidad_id"
    return None


def _buscar_vecino(sesion: Sesion, consorcio_id: str, telefono: str) -> dict:
    for v in servicio.vecinos(sesion, consorcio_id):
        if v["telefono"] == telefono:
            return v
    raise HTTPException(status_code=404)


def _validar_unidad_del_edificio(sesion: Sesion, consorcio_id: str, unidad_id: str) -> None:
    if not unidad_id:
        raise padron.DatoInvalido("Falta elegir la unidad.")
    ids = {u["unidad_id"] for u in padron.unidades(sesion, consorcio_id)}
    if unidad_id not in ids:
        raise HTTPException(status_code=404)


def _subnav_edificio(consorcio_id: str) -> list[dict]:
    return [
        {"id": "datos", "texto": _("Datos y unidades"), "href": f"/edificios/{consorcio_id}"},
        {"id": "vecinos", "texto": _("Vecinos"), "href": f"/edificios/{consorcio_id}/vecinos"},
        {"id": "documentos", "texto": _("Documentos"), "href": f"/edificios/{consorcio_id}/documentos"},
    ]


def _etiqueta_piso(piso: int) -> str:
    return _("PB") if piso == 0 else _("Piso %(n)d", n=piso)


def _contexto_vecinos(
    sesion: Sesion,
    consorcio_id: str,
    *,
    piso: str = "",
    q: str = "",
    alta_form: dict | None = None,
    alta_errores: dict[str, str] | None = None,
    alta_error: str | None = None,
    edicion_vecino: dict | None = None,
    edicion_errores: dict[str, str] | None = None,
    edicion_error: str | None = None,
) -> dict:
    datos_edificio = padron.consorcio(sesion, consorcio_id)
    lista = servicio.vecinos(sesion, consorcio_id)
    unidades = padron.unidades(sesion, consorcio_id)
    piso_por_unidad = {u["unidad_id"]: u["piso"] for u in unidades}
    pisos_distintos = sorted({u["piso"] for u in unidades})
    pisos_validos = {str(p) for p in pisos_distintos}
    piso_norm = piso.strip() if piso.strip() in pisos_validos else ""
    termino = q.strip()
    termino_low = termino.lower()

    filtrados = [
        v for v in lista
        if (not piso_norm or str(piso_por_unidad.get(v["unidad_id"], "")) == piso_norm)
        and (not termino_low or termino_low in f"{v['unidad']} {v['nombre']}".lower())
    ]

    unidades_opciones = [(u["unidad_id"], u["unidad"]) for u in unidades]
    alta = alta_form if alta_form is not None else {
        "nombre": "",
        "unidad_id": unidades[0]["unidad_id"] if unidades else "",
        "telefono": "",
    }
    tel_sel = edicion_vecino["telefono_actual"] if edicion_vecino is not None else None
    filtros = [
        {
            "nombre": "piso",
            "etiqueta": _("Piso"),
            "valor": piso_norm,
            "opciones": [("", _("Todos"))] + [(str(p), _etiqueta_piso(p)) for p in pisos_distintos],
        },
    ] if len(pisos_distintos) > 1 else []
    hay_filtros = bool(piso_norm or termino)
    pie_tabla = _("Mostrando %(n)d de %(total)d", n=len(filtrados), total=len(lista)) if lista else None
    return {
        "seccion": "edificios",
        "consorcio_id": consorcio_id,
        "subnav": _subnav_edificio(consorcio_id),
        "edificio_nombre": datos_edificio["nombre"],
        "titulo_padron": ngettext("%(num)d vecino", "%(num)d vecinos", len(lista)),
        "columnas_vecinos": _columnas_vecinos(),
        "filas_vecinos": _filas_vecinos(filtrados, telefono_seleccionado=tel_sel),
        "hay_vecinos": bool(lista),
        "filtros_vecinos": filtros,
        "q_vecinos": termino,
        "limpiar_vecinos": "/vecinos" if hay_filtros else None,
        "pie_vecinos": pie_tabla,
        "unidades_opciones": unidades_opciones,
        "modo_panel": "edicion" if edicion_vecino is not None else "alta",
        "alta_form": alta,
        "alta_errores": alta_errores or {},
        "alta_error": alta_error,
        "edicion_vecino": edicion_vecino,
        "edicion_errores": edicion_errores or {},
        "edicion_error": edicion_error,
    }


def _respuesta_actualizada(request: Request, sesion: Sesion, consorcio_id: str, toast: str):
    if ses.es_htmx(request):
        ctx = _contexto_vecinos(sesion, consorcio_id)
        resp = render(request, "partials/vecinos_contenido.html", ctx)
        return ses.disparar_toast(resp, toast)
    ses.toast_despues(request, toast)
    return RedirectResponse("/vecinos", status_code=303)


@router.get("/vecinos")
def pagina(
    request: Request,
    piso: str = "",
    q: str = "",
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """FR-085: padrón de vecinos del edificio activo y formulario para agregar."""
    return render(request, "pages/vecinos.html", _contexto_vecinos(sesion, consorcio_id, piso=piso, q=q))


@router.post("/vecinos/seleccion")
async def seleccionar(
    request: Request,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """FR-087 / BR-005: devuelve el formulario de edición del vecino elegido (teléfono en POST)."""
    form = await request.form()
    telefono = str(form.get("telefono") or "").strip()
    vecino = _buscar_vecino(sesion, consorcio_id, telefono)
    edicion = {
        "telefono_actual": vecino["telefono"],
        "nombre_original": vecino["nombre"],
        "unidad_etiqueta": vecino["unidad"],
        "nombre": vecino["nombre"],
        "unidad_id": vecino["unidad_id"],
        "telefono": vecino["telefono"],
    }
    ctx = _contexto_vecinos(sesion, consorcio_id, edicion_vecino=edicion)
    plantilla = "partials/vecinos_panel.html" if ses.es_htmx(request) else "pages/vecinos.html"
    return render(request, plantilla, ctx)


@router.post("/vecinos")
async def agregar(
    request: Request,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """FR-086: alta de vecino; los rechazos del servicio responden 422 junto al campo."""
    form = await request.form()
    nombre = str(form.get("nombre") or "")
    unidad_id = str(form.get("unidad_id") or "").strip()
    telefono = str(form.get("telefono") or "")
    alta_form = {"nombre": nombre, "unidad_id": unidad_id, "telefono": telefono}
    try:
        _validar_unidad_del_edificio(sesion, consorcio_id, unidad_id)
        padron.alta_vecino(sesion, unidad_id, nombre, telefono)
    except padron.DatoInvalido as exc:
        ctx = _contexto_vecinos(sesion, consorcio_id, alta_form=alta_form)
        return formularios.error_dato_invalido(
            request,
            exc,
            plantilla_parcial="partials/vecinos_panel.html",
            plantilla_pagina="pages/vecinos.html",
            contexto=ctx,
            clave_error="alta_error",
            campo=_campo_error_vecino(str(exc)),
            clave_errores="alta_errores",
            retarget="#vecinos-panel",
            reswap="outerHTML",
        )
    return _respuesta_actualizada(request, sesion, consorcio_id, _("%(nombre)s agregado.", nombre=nombre.strip()))


@router.post("/vecinos/edicion")
async def editar(
    request: Request,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """FR-087: guarda cambios de nombre, unidad o celular de un vecino."""
    form = await request.form()
    telefono_actual = str(form.get("telefono_actual") or "").strip()
    nombre = str(form.get("nombre") or "")
    unidad_id = str(form.get("unidad_id") or "").strip()
    telefono = str(form.get("telefono") or "")
    vecino = _buscar_vecino(sesion, consorcio_id, telefono_actual)
    edicion = {
        "telefono_actual": vecino["telefono"],
        "nombre_original": vecino["nombre"],
        "unidad_etiqueta": vecino["unidad"],
        "nombre": nombre,
        "unidad_id": unidad_id,
        "telefono": telefono,
    }
    try:
        _validar_unidad_del_edificio(sesion, consorcio_id, unidad_id)
        padron.editar_vecino(sesion, telefono_actual, nombre, unidad_id, telefono)
    except padron.DatoInvalido as exc:
        ctx = _contexto_vecinos(sesion, consorcio_id, edicion_vecino=edicion)
        return formularios.error_dato_invalido(
            request,
            exc,
            plantilla_parcial="partials/vecinos_panel.html",
            plantilla_pagina="pages/vecinos.html",
            contexto=ctx,
            clave_error="edicion_error",
            campo=_campo_error_vecino(str(exc)),
            clave_errores="edicion_errores",
            retarget="#vecinos-panel",
            reswap="outerHTML",
        )
    return _respuesta_actualizada(request, sesion, consorcio_id, _("Vecino actualizado."))


@router.post("/vecinos/baja")
async def dar_de_baja(
    request: Request,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """FR-087 / BR-040: da de baja un vecino (confirmado desde confirm_dialog)."""
    form = await request.form()
    telefono = str(form.get("telefono") or "").strip()
    vecino = _buscar_vecino(sesion, consorcio_id, telefono)
    padron.baja_vecino(sesion, telefono)
    return _respuesta_actualizada(
        request,
        sesion,
        consorcio_id,
        _("%(nombre)s dado de baja.", nombre=vecino["nombre"]),
    )
