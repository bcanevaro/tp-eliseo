"""Edificio activo y edificios: POST /edificio-activo (FR-006 a FR-008), GET /edificios (FR-075,
FR-076), GET/POST /edificios/nuevo y /edificios (FR-083), y ficha del edificio /edificios/{id}
(datos, unidades, reparto y baja, FR-077 a FR-084)."""
from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from starlette.responses import RedirectResponse, Response

from eliseo.cuentas import Sesion
from eliseo.panel import padron, servicio
from eliseo.web import corte, formularios, i18n, sesion as ses
from eliseo.web.i18n import _, ngettext
from eliseo.web.plantillas import render
from eliseo.web.sesion import sesion_actual

router = APIRouter()


def _columnas_unidades(con_contadores: bool) -> list[dict]:
    cols = [
        {"texto": _("Piso (0 = PB)")},
        {"texto": _("Depto")},
        {"texto": _("Coeficiente")},
    ]
    if con_contadores:
        cols.extend([{"texto": _("Vecinos")}, {"texto": _("Casos")}])
    cols.append({"texto": _("Quitar"), "sr_only": True, "alineacion": "right"})
    return cols


def _fila_unidad(
    fila: dict,
    *,
    indice: int | None,
    con_contadores: bool,
    permitir_quitar: bool,
) -> dict:
    piso = str(fila.get("piso", ""))
    depto = str(fila.get("depto", ""))
    coef = str(fila.get("coeficiente", ""))
    uid = fila.get("unidad_id") or ""
    if indice is not None:
        etiqueta = fila.get("unidad") or (f"{piso}{depto}" if piso or depto else str(indice + 1))
        id_piso = f"u-piso-{indice}"
        id_depto = f"u-depto-{indice}"
        id_coef = f"u-coef-{indice}"
        lbl_piso = _("Piso de %(u)s", u=etiqueta)
        lbl_depto = _("Depto de %(u)s", u=etiqueta)
        lbl_coef = _("Coeficiente de %(u)s", u=etiqueta)
    else:
        id_piso = id_depto = id_coef = None
        lbl_piso = _("Piso")
        lbl_depto = _("Depto")
        lbl_coef = _("Coeficiente")

    celdas: list[dict] = [
        {
            "tipo": "campo",
            "nombre": "piso",
            "etiqueta": lbl_piso,
            "valor": piso,
            "id": id_piso,
            "tamano": "corto",
            "attrs": {"inputmode": "numeric"},
        },
        {
            "tipo": "campo",
            "nombre": "depto",
            "etiqueta": lbl_depto,
            "valor": depto,
            "id": id_depto,
            "tamano": "corto",
        },
        {
            "tipo": "campo",
            "nombre": "coeficiente",
            "etiqueta": lbl_coef,
            "valor": coef,
            "id": id_coef,
            "tamano": "mono",
            "attrs": {"inputmode": "decimal", "data-coef-input": ""},
        },
    ]
    if con_contadores:
        celdas.append({"tipo": "texto", "valor": fila.get("vecinos", 0)})
        celdas.append({"tipo": "texto", "valor": fila.get("casos", 0)})
    if permitir_quitar:
        celdas.append({
            "tipo": "icono",
            "icono": "cerrar",
            "etiqueta": _("Quitar unidad"),
            "alineacion": "right",
            "attrs": {"data-tabla-quitar": ""},
        })
    else:
        celdas.append({"tipo": "texto", "valor": "", "alineacion": "right"})
    return {"ocultos": [("unidad_id", uid)], "celdas": celdas}


def _reparto(filas: list[dict]) -> dict:
    """Calcula segmentos y total para `coefficient_bar` a partir de las filas de unidades."""
    segmentos = []
    suma = Decimal("0")
    for idx, f in enumerate(filas):
        c = formularios.decimal_seguro(f.get("coeficiente"))
        if c is None or c <= 0:
            continue
        suma += c
        peso_num = c * Decimal("100")
        peso = f"{peso_num:.4f}".rstrip("0").rstrip(".") or "0"
        etiqueta = f.get("unidad") or f"{f.get('piso', '')}{f.get('depto', '')}" or str(idx + 1)
        segmentos.append({
            "etiqueta": etiqueta,
            "peso": peso,
            "valor_texto": i18n.decimal4(c),
        })
    ok = abs(suma - Decimal("1")) <= padron.TOLERANCIA_COEFICIENTES
    return {
        "segmentos": segmentos,
        "total_texto": i18n.decimal4(suma),
        "total_ok": ok,
    }


def _filas_desde_bd(unidades_bd: list[dict]) -> list[dict]:
    ordenadas = sorted(unidades_bd, key=lambda u: (-int(u["piso"]), str(u["depto"])))
    return [
        {
            "unidad_id": u["unidad_id"],
            "unidad": u["unidad"],
            "piso": str(u["piso"]),
            "depto": u["depto"],
            "coeficiente": i18n.decimal4(u["coeficiente"]),
            "vecinos": u["vecinos"],
            "casos": u["casos"],
        }
        for u in ordenadas
    ]


def _tabla_unidades_ctx(filas: list[dict], *, con_contadores: bool) -> dict:
    filas_tabla = [
        _fila_unidad(
            f,
            indice=i,
            con_contadores=con_contadores,
            permitir_quitar=(int(f.get("vecinos", 0)) == 0 and int(f.get("casos", 0)) == 0),
        )
        for i, f in enumerate(filas)
    ]
    plantilla = _fila_unidad(
        {"unidad_id": "", "piso": "", "depto": "", "coeficiente": "", "vecinos": 0, "casos": 0},
        indice=None,
        con_contadores=con_contadores,
        permitir_quitar=True,
    )
    return {
        "columnas_unidades": _columnas_unidades(con_contadores),
        "filas_unidades": filas_tabla,
        "fila_plantilla_unidades": plantilla,
        "reparto": _reparto(filas),
    }


def _contexto_ficha(
    sesion: Sesion,
    consorcio_id: str,
    *,
    datos_override: dict | None = None,
    filas_override: list[dict] | None = None,
    errores_datos: dict[str, str] | None = None,
    error_datos: str | None = None,
    error_unidades: str | None = None,
) -> dict:
    datos_bd = padron.consorcio(sesion, consorcio_id)
    unidades_bd = padron.unidades(sesion, consorcio_id)
    vecinos_bd = servicio.vecinos(sesion, consorcio_id)
    datos_form = datos_override if datos_override is not None else datos_bd
    if filas_override is not None:
        por_id = {u["unidad_id"]: u for u in unidades_bd}
        filas_datos = []
        for f in filas_override:
            actual = por_id.get(f.get("unidad_id"))
            filas_datos.append({
                **f,
                "unidad": actual["unidad"] if actual else "",
                "vecinos": actual["vecinos"] if actual else 0,
                "casos": actual["casos"] if actual else 0,
            })
    else:
        filas_datos = _filas_desde_bd(unidades_bd)

    detalle_resumen = _(
        "%(unidades)s · %(vecinos)s",
        unidades=ngettext("%(num)d unidad", "%(num)d unidades", len(unidades_bd)),
        vecinos=ngettext("%(num)d vecino en el padrón", "%(num)d vecinos en el padrón", len(vecinos_bd)),
    )
    subnav = [
        {"id": "datos", "texto": _("Datos y unidades"), "href": f"/edificios/{consorcio_id}"},
        {"id": "vecinos", "texto": _("Vecinos"), "href": f"/edificios/{consorcio_id}/vecinos"},
        {"id": "documentos", "texto": _("Documentos"), "href": f"/edificios/{consorcio_id}/documentos"},
    ]
    return {
        "seccion": "edificios",
        "consorcio_id": consorcio_id,
        "edificio_datos": datos_bd,
        "datos_form": datos_form,
        "detalle_resumen": detalle_resumen,
        "subnav": subnav,
        "errores_datos": errores_datos or {},
        "error_datos": error_datos,
        "error_unidades": error_unidades,
        **_tabla_unidades_ctx(filas_datos, con_contadores=True),
    }


@router.post("/edificio-activo")
async def cambiar_edificio(request: Request, sesion: Sesion = Depends(sesion_actual)):
    """FR-007: guarda el edificio elegido (si es de la administración, BR-002; si no, 404) y vuelve
    a la página de origen (campo oculto `origen`) según las reglas de `destino_tras_cambio`."""
    form = await request.form()
    consorcio_id = str(form.get("consorcio_id") or "")
    ses.activar_edificio(request, sesion, consorcio_id)
    destino = ses.destino_tras_cambio(str(form.get("origen") or "/"), consorcio_id)
    if ses.es_htmx(request):
        return Response(status_code=204, headers={"HX-Redirect": destino})
    return RedirectResponse(destino, status_code=303)


@router.get("/edificios")
def lista(request: Request, q: str = "", sesion: Sesion = Depends(sesion_actual)):
    """FR-075: una tarjeta por edificio activo con nombre, dirección, unidades y vecinos."""
    tarjetas_todas = []
    for c in ses.edificios(request, sesion):
        datos = padron.consorcio(sesion, c["consorcio_id"])
        unidades = padron.unidades(sesion, c["consorcio_id"])
        vecinos = servicio.vecinos(sesion, c["consorcio_id"])
        tarjetas_todas.append({
            "consorcio_id": c["consorcio_id"],
            "nombre": datos["nombre"],
            "direccion": datos["direccion"],
            "unidades": len(unidades),
            "vecinos": len(vecinos),
            "detalle": _("%(unidades)s · %(vecinos)s",
                         unidades=ngettext("%(num)d unidad", "%(num)d unidades", len(unidades)),
                         vecinos=ngettext("%(num)d vecino en el padrón", "%(num)d vecinos en el padrón",
                                          len(vecinos))),
            "grilla": corte.grilla(unidades),
        })
    termino = q.strip().lower()
    tarjetas = (
        [t for t in tarjetas_todas if termino in t["nombre"].lower() or termino in t["direccion"].lower()]
        if termino else tarjetas_todas
    )
    return render(request, "pages/edificios.html", {
        "seccion": "edificios",
        "tarjetas": tarjetas,
        "hay_edificios": bool(tarjetas_todas),
        "q": q.strip(),
        "limpiar_href": "/edificios" if termino else None,
    })


def _contexto_nuevo(
    *,
    datos_form: dict | None = None,
    filas_unidades: list[dict] | None = None,
    errores_datos: dict[str, str] | None = None,
    error_general: str | None = None,
) -> dict:
    datos = datos_form or {"nombre": "", "direccion": "", "telefono_emergencias": ""}
    filas = filas_unidades if filas_unidades is not None else [
        {"unidad_id": "", "piso": "1", "depto": "A", "coeficiente": "1,0000", "vecinos": 0, "casos": 0},
    ]
    return {
        "seccion": "edificios",
        "datos_form": datos,
        "errores_datos": errores_datos or {},
        "error_general": error_general,
        **_tabla_unidades_ctx(filas, con_contadores=False),
    }


@router.get("/edificios/nuevo")
def nuevo(request: Request, sesion: Sesion = Depends(sesion_actual)):
    """FR-083: formulario para dar de alta un edificio con una fila inicial 1°A (1,0000)."""
    return render(request, "pages/edificio_nuevo.html", _contexto_nuevo())


@router.post("/edificios")
async def crear(request: Request, sesion: Sesion = Depends(sesion_actual)):
    """FR-083: crea el edificio, lo deja activo y redirige a su ficha con toast de un solo uso."""
    form = await request.form()
    nombre = str(form.get("nombre") or "")
    direccion = str(form.get("direccion") or "")
    tel = str(form.get("telefono_emergencias") or "")
    filas_crudas = formularios.leer_filas_unidades(form)
    datos_form = {"nombre": nombre, "direccion": direccion, "telefono_emergencias": tel}

    try:
        unidades_nuevas = formularios.a_unidades_nuevas(filas_crudas)
        cid = padron.alta_consorcio(sesion, nombre, direccion, tel, unidades_nuevas)
    except padron.DatoInvalido as exc:
        campo = formularios.campo_error_consorcio(str(exc))
        ctx = _contexto_nuevo(datos_form=datos_form, filas_unidades=filas_crudas)
        return formularios.error_dato_invalido(
            request,
            exc,
            plantilla_parcial="partials/edificio_nuevo_form.html",
            plantilla_pagina="pages/edificio_nuevo.html",
            contexto=ctx,
            clave_error="error_general",
            campo=campo,
            clave_errores="errores_datos",
        )

    request.session[ses.CLAVE_EDIFICIO] = cid
    if hasattr(request.state, "edificios"):
        delattr(request.state, "edificios")
    ses.toast_despues(request, _("%(nombre)s creado.", nombre=nombre.strip()))
    destino = f"/edificios/{cid}"
    if ses.es_htmx(request):
        return Response(status_code=204, headers={"HX-Redirect": destino})
    return RedirectResponse(destino, status_code=303)


@router.get("/edificios/{consorcio_id}")
def ficha(request: Request, consorcio_id: str, sesion: Sesion = Depends(sesion_actual)):
    """Ficha del edificio (FR-077, FR-084). FR-011: abrirla deja ese edificio como activo.
    FR-010: de otra administración o inexistente → 404 (`servicio.NoEncontrado`)."""
    ctx = _contexto_ficha(sesion, consorcio_id)
    ses.activar_edificio_de(request, sesion, ctx["edificio_datos"])
    return render(request, "pages/edificio.html", ctx)


@router.get("/edificios/{consorcio_id}/vecinos")
def ir_a_vecinos(request: Request, consorcio_id: str, sesion: Sesion = Depends(sesion_actual)):
    datos = padron.consorcio(sesion, consorcio_id)
    ses.activar_edificio_de(request, sesion, datos)
    return RedirectResponse("/vecinos", status_code=303)


@router.get("/edificios/{consorcio_id}/documentos")
def ir_a_documentos(request: Request, consorcio_id: str, sesion: Sesion = Depends(sesion_actual)):
    datos = padron.consorcio(sesion, consorcio_id)
    ses.activar_edificio_de(request, sesion, datos)
    return RedirectResponse("/documentos", status_code=303)


@router.post("/edificios/{consorcio_id}/datos")
async def guardar_datos(request: Request, consorcio_id: str, sesion: Sesion = Depends(sesion_actual)):
    """FR-078: actualiza nombre, dirección y teléfono de emergencias."""
    padron.consorcio(sesion, consorcio_id)
    form = await request.form()
    nombre = str(form.get("nombre") or "")
    direccion = str(form.get("direccion") or "")
    tel = str(form.get("telefono_emergencias") or "")
    datos_form = {"nombre": nombre, "direccion": direccion, "telefono_emergencias": tel}

    try:
        padron.editar_consorcio(sesion, consorcio_id, nombre, direccion, tel)
    except padron.DatoInvalido as exc:
        campo = formularios.campo_error_consorcio(str(exc))
        ctx = _contexto_ficha(sesion, consorcio_id, datos_override=datos_form)
        return formularios.error_dato_invalido(
            request,
            exc,
            plantilla_parcial="partials/edificio_datos.html",
            plantilla_pagina="pages/edificio.html",
            contexto=ctx,
            clave_error="error_datos",
            campo=campo,
            clave_errores="errores_datos",
        )

    mensaje = _("Datos del edificio guardados.")
    if ses.es_htmx(request):
        ctx = _contexto_ficha(sesion, consorcio_id)
        resp = render(request, "partials/edificio_datos.html", ctx)
        ses.disparar_toast(resp, mensaje)
        return resp
    ses.toast_despues(request, mensaje)
    return RedirectResponse(f"/edificios/{consorcio_id}", status_code=303)


@router.post("/edificios/{consorcio_id}/unidades")
async def guardar_unidades(request: Request, consorcio_id: str, sesion: Sesion = Depends(sesion_actual)):
    """FR-079, FR-081, FR-118: guarda todas las unidades; error → 422 con lo escrito y mensaje."""
    padron.consorcio(sesion, consorcio_id)
    form = await request.form()
    filas_crudas = formularios.leer_filas_unidades(form)

    try:
        unidades_nuevas = formularios.a_unidades_nuevas(filas_crudas)
        padron.guardar_unidades(sesion, consorcio_id, unidades_nuevas)
    except padron.DatoInvalido as exc:
        ctx = _contexto_ficha(sesion, consorcio_id, filas_override=filas_crudas)
        return formularios.error_dato_invalido(
            request,
            exc,
            plantilla_parcial="partials/edificio_unidades.html",
            plantilla_pagina="pages/edificio.html",
            contexto=ctx,
            clave_error="error_unidades",
        )

    mensaje = _("Unidades guardadas.")
    if ses.es_htmx(request):
        ctx = _contexto_ficha(sesion, consorcio_id)
        resp = render(request, "partials/edificio_unidades_resultado.html", ctx)
        ses.disparar_toast(resp, mensaje)
        return resp
    ses.toast_despues(request, mensaje)
    return RedirectResponse(f"/edificios/{consorcio_id}", status_code=303)


@router.post("/edificios/{consorcio_id}/baja")
def dar_de_baja(request: Request, consorcio_id: str, sesion: Sesion = Depends(sesion_actual)):
    """FR-082: baja lógica del edificio, lo saca del selector y deja activo al primero restante."""
    datos = padron.consorcio(sesion, consorcio_id)
    padron.baja_consorcio(sesion, consorcio_id)
    request.session.pop(ses.CLAVE_EDIFICIO, None)
    if hasattr(request.state, "edificios"):
        delattr(request.state, "edificios")
    ses.toast_despues(request, _("%(nombre)s dado de baja.", nombre=datos["nombre"]))
    if ses.es_htmx(request):
        return Response(status_code=204, headers={"HX-Redirect": "/edificios"})
    return RedirectResponse("/edificios", status_code=303)
