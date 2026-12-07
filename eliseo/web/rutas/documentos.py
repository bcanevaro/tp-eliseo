"""Documentos del edificio activo: reglamento, actas y otros documentos (spec panel-web §4.10, FR-095 a FR-103).

- `GET /documentos`: lista, avisos (FR-096, FR-097) y bloque de subida con revisión previa.
- `GET /documentos/plantilla/{tipo}` y `GET /documentos/{doc_id}/original`: descargas que devuelven
  el archivo tanto con `HX-Request` como sin él (BR-003).
- `POST /documentos/revisar`: valida un `.md` en multipart (422 con errores y su línea si falla) y
  guarda los bytes en memoria del proceso (`app.state.revisiones`) ligados a `(sid, revision_id)`.
- `POST /documentos/confirmar`: guarda e indexa el archivo revisado (con progreso, BR-042).
- `POST /documentos/{doc_id}/baja`: da de baja un acta u otro documento tras `confirm_dialog` (BR-040, BR-041).
- `POST /documentos/reintentar`: reintenta la indexación de los documentos activos (BR-042).
"""
from __future__ import annotations

import re
import secrets
import time
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.responses import RedirectResponse, Response

from eliseo import documentos as docs
from eliseo.cuentas import Sesion
from eliseo.panel import documentos as panel_docs
from eliseo.panel import padron
from eliseo.web import i18n, sesion as ses
from eliseo.web.i18n import _, ngettext
from eliseo.web.navegacion import subnav_edificio
from eliseo.web.plantillas import render
from eliseo.web import proveedores as proveedores_web
from eliseo.web.sesion import requiere_edificio, sesion_actual

router = APIRouter()

TTL_REVISION = 30 * 60  # 30 minutos en memoria del proceso
MAX_REVISIONES_POR_SESION = 5
_TIPOS = {"reglamento": "Reglamento", "acta": "Acta", "otro": "Otro"}


def _nombre_tipo(tipo: str) -> str:
    return {"Reglamento": _("Reglamento"), "Acta": _("Acta")}.get(tipo) or _("Otro documento")


class RevisionesPendientes:
    """Archivos revisados a la espera de confirmación (en memoria del proceso, un solo worker §7.6).

    Evita guardar el archivo en la cookie (~4 KB) y conserva los bytes exactos para `original()`.
    """

    def __init__(self) -> None:
        self._items: dict[tuple[str, str], dict] = {}

    def _limpiar(self) -> None:
        ahora = time.time()
        for clave in [k for k, v in self._items.items() if ahora - v["creado"] > TTL_REVISION]:
            del self._items[clave]

    def guardar(
        self,
        sid: str,
        consorcio_id: str,
        tipo: str,
        contenido: bytes,
        nombre_archivo: str,
        ref: str,
        fecha: str | None = None,
    ) -> str:
        self._limpiar()
        del_sid = sorted(
            ((k, v["creado"]) for k, v in self._items.items() if k[0] == sid),
            key=lambda par: par[1],
        )
        while len(del_sid) >= MAX_REVISIONES_POR_SESION:
            vieja, _ = del_sid.pop(0)
            self._items.pop(vieja, None)
        rid = secrets.token_urlsafe(16)
        self._items[(sid, rid)] = {
            "consorcio_id": consorcio_id,
            "tipo": tipo,
            "contenido": contenido,
            "nombre_archivo": nombre_archivo,
            "ref": ref,
            "fecha": fecha,
            "creado": time.time(),
        }
        return rid

    def obtener(self, sid: str, revision_id: str, consorcio_id: str) -> dict | None:
        self._limpiar()
        item = self._items.get((sid, revision_id))
        if item is None or item["consorcio_id"] != consorcio_id:
            return None
        return item

    def borrar(self, sid: str, revision_id: str) -> None:
        self._items.pop((sid, revision_id), None)


def _revisiones(request: Request) -> RevisionesPendientes:
    if not hasattr(request.app.state, "revisiones"):
        request.app.state.revisiones = RevisionesPendientes()
    return request.app.state.revisiones


def _normalizar_tipo(valor: str | None) -> str:
    return _TIPOS.get((valor or "").strip().lower(), "Reglamento")


def _nombre_seguro(nombre: str) -> str:
    limpio = re.sub(r'["\r\n\\]', "_", nombre).strip()
    return limpio or "documento.md"


def _columnas_documentos() -> list[dict]:
    return [
        {"texto": _("Tipo")},
        {"texto": _("Referencia")},
        {"texto": _("Fecha")},
        {"texto": _("Estado")},
        {"texto": _("Búsqueda")},
        {"texto": _("Subido por")},
        {"texto": _("Acciones"), "sr_only": True, "alineacion": "right"},
    ]


def _estado_badge(estado: str) -> tuple[str, str]:
    if estado == "activo":
        return _("Vigente"), "ok"
    if estado == "reemplazado":
        return _("Reemplazado"), "neutral"
    return _("De baja"), "neutral"


def _filas_documentos(lista: list[dict]) -> list[dict]:
    filas = []
    for d in lista:
        etiqueta_estado, variante_estado = _estado_badge(d["estado"])
        if d["estado"] == "activo":
            celda_indexado = {
                "tipo": "badge",
                "texto": _("Indexado") if d["indexado"] else _("Pendiente de indexar"),
                "variante": "ok" if d["indexado"] else "pendiente",
            }
        else:
            celda_indexado = {"tipo": "texto", "valor": "—", "apagado": True}

        autor = d["subido_por"] or "—"
        cuando = i18n.fecha_hora(d["creado"]) if d.get("creado") else ""
        subido_texto = _("%(autor)s · %(cuando)s", autor=autor, cuando=cuando) if cuando else autor

        botones = [
            {
                "texto": _("Original"),
                "variante": "secondary",
                "href": f"/documentos/{d['doc_id']}/original",
            }
        ]
        if d["estado"] == "activo" and d["tipo"] != "Reglamento":
            botones.append(
                {
                    "texto": _("Dar de baja"),
                    "variante": "destructive",
                    "tipo_boton": "button",
                    "attrs": {"data-abre-dialogo": f"dialogo-baja-doc-{d['doc_id']}"},
                }
            )

        filas.append(
            {
                "celdas": [
                    {"tipo": "texto", "valor": _nombre_tipo(d["tipo"]), "fuerte": True},
                    {"tipo": "texto", "valor": d["ref"], "mono": True},
                    {"tipo": "texto", "valor": i18n.fecha(d["fecha"]) or (d["fecha"] or "—")},
                    {"tipo": "badge", "texto": etiqueta_estado, "variante": variante_estado},
                    celda_indexado,
                    {"tipo": "texto", "valor": subido_texto, "apagado": True},
                    {"tipo": "botones", "botones": botones, "alineacion": "right"},
                ],
            }
        )
    return filas


def _pasos_subida(tipo: str, en_revision: bool) -> list[dict]:
    tipo_txt = _nombre_tipo(tipo)
    if en_revision:
        return [
            {"texto": _("1. Tipo: %(tipo)s", tipo=tipo_txt), "estado": "completo"},
            {"texto": _("2. Archivo"), "estado": "completo"},
            {"texto": _("3. Revisar y guardar"), "estado": "activo"},
        ]
    return [
        {"texto": _("1. Tipo: %(tipo)s", tipo=tipo_txt), "estado": "activo"},
        {"texto": _("2. Archivo"), "estado": "activo"},
        {"texto": _("3. Revisar y guardar"), "estado": "pendiente"},
    ]


def _url_docs(cat: str = "", estado: str = "", q: str = "") -> str:
    params = {k: v for k, v in (("cat", cat), ("estado", estado), ("q", q)) if v}
    return f"/documentos?{urlencode(params)}" if params else "/documentos"


def _contexto_documentos(
    sesion: Sesion,
    consorcio_id: str,
    *,
    tipo: str = "Reglamento",
    cat: str = "",
    estado: str = "",
    q: str = "",
    errores_revision: list[str] | None = None,
    revision: dict | None = None,
    error_baja: str | None = None,
    **proveedores,
) -> dict:
    """`proveedores`: lo que va a `eliseo.web.proveedores.contexto` (editando, form, error_proveedor)."""
    datos_edificio = padron.consorcio(sesion, consorcio_id)
    lista = panel_docs.listar(sesion, consorcio_id)
    activos = [d for d in lista if d["estado"] == "activo"]
    tiene_reglamento = any(d["tipo"] == "Reglamento" for d in activos)
    hay_sin_indexar = any(not d["indexado"] for d in activos)
    bajables = [{**d, "es_acta": d["tipo"] == "Acta"} for d in activos if d["tipo"] != "Reglamento"]

    cat_norm = cat.strip().lower()
    if cat_norm not in ("reglamento", "acta", "otro"):
        cat_norm = ""
    estado_norm = estado.strip().lower()
    if estado_norm not in ("activo", "historico"):
        estado_norm = ""
    termino = q.strip()
    termino_low = termino.lower()

    n_reg = sum(1 for d in lista if d["tipo"] == "Reglamento")
    n_act = sum(1 for d in lista if d["tipo"] == "Acta")
    n_otros = sum(1 for d in lista if d["tipo"] == "Otro")
    tabs = [
        {"texto": _("Todos"), "cantidad": len(lista), "href": _url_docs("", estado_norm, termino), "activo": not cat_norm},
        {"texto": _("Reglamento"), "cantidad": n_reg, "href": _url_docs("reglamento", estado_norm, termino), "activo": cat_norm == "reglamento"},
        {"texto": _("Actas"), "cantidad": n_act, "href": _url_docs("acta", estado_norm, termino), "activo": cat_norm == "acta"},
        {"texto": _("Otros"), "cantidad": n_otros, "href": _url_docs("otro", estado_norm, termino), "activo": cat_norm == "otro"},
    ]
    filtrados = [
        d for d in lista
        if (not cat_norm or d["tipo"].lower() == cat_norm)
        and (not estado_norm or (d["estado"] == "activo" if estado_norm == "activo" else d["estado"] != "activo"))
        and (not termino_low or termino_low in f"{d['tipo']} {d['ref']} {d.get('subido_por') or ''}".lower())
    ]
    filtros = [
        {
            "nombre": "estado",
            "etiqueta": _("Estado"),
            "valor": estado_norm,
            "opciones": [
                ("", _("Todos")),
                ("activo", _("Vigentes")),
                ("historico", _("Históricos")),
            ],
        },
    ]
    hay_filtros = bool(cat_norm or estado_norm or termino)
    pie_tabla = _("Mostrando %(n)d de %(total)d", n=len(filtrados), total=len(lista)) if lista else None

    tipo_norm = _normalizar_tipo(tipo)
    plantilla_href = f"/documentos/plantilla/{tipo_norm.lower()}"
    textos_plantilla = {
        "Reglamento": _("Descargar plantilla de reglamento"),
        "Acta": _("Descargar plantilla de acta"),
        "Otro": _("Descargar plantilla de otro documento"),
    }
    plantilla_texto = textos_plantilla[tipo_norm]
    return {
        "seccion": "edificios",
        "consorcio_id": consorcio_id,
        "subnav": subnav_edificio(consorcio_id),
        "edificio_nombre": datos_edificio["nombre"],
        "columnas_documentos": _columnas_documentos(),
        "filas_documentos": _filas_documentos(filtrados),
        "hay_documentos": bool(lista),
        "tabs_docs": tabs,
        "filtros_docs": filtros,
        "q_docs": termino,
        "ocultos_docs": [("cat", cat_norm)] if cat_norm else [],
        "limpiar_docs": "/documentos" if hay_filtros else None,
        "pie_docs": pie_tabla,
        "documentos_bajables": bajables,
        "sin_reglamento": not tiene_reglamento,
        "hay_sin_indexar": hay_sin_indexar,
        "error_baja": error_baja,
        "tipo": tipo_norm,
        "tipos_documento": [
            ("Reglamento", _("Reglamento")),
            ("Acta", _("Acta")),
            ("Otro", _("Otro")),
        ],
        "plantilla_href": plantilla_href,
        "plantilla_texto": plantilla_texto,
        "plantilla_attrs": {
            "data-plantilla-enlace": "",
            "data-href-reglamento": "/documentos/plantilla/reglamento",
            "data-href-acta": "/documentos/plantilla/acta",
            "data-href-otro": "/documentos/plantilla/otro",
            "data-texto-reglamento": textos_plantilla["Reglamento"],
            "data-texto-acta": textos_plantilla["Acta"],
            "data-texto-otro": textos_plantilla["Otro"],
        },
        "pasos_subida": _pasos_subida(tipo_norm, revision is not None),
        "errores_revision": errores_revision or [],
        "revision": revision,
        **proveedores_web.contexto(sesion, consorcio_id, **proveedores),
    }


def _armar_revision(
    rev: docs.Revision,
    *,
    revision_id: str,
    tipo: str,
    nombre_archivo: str,
    reemplaza_reglamento: bool,
) -> dict:
    if tipo == "Reglamento":
        cantidad = ngettext("%(num)d artículo", "%(num)d artículos", len(rev.secciones))
    elif tipo == "Acta":
        cantidad = ngettext("%(num)d punto", "%(num)d puntos", len(rev.secciones))
    else:
        cantidad = ngettext("%(num)d sección", "%(num)d secciones", len(rev.secciones))
    columnas = [
        {"texto": _("Id")},
        {"texto": _("Título")},
        {"texto": _("Modifica")},
        {"texto": _("Texto")},
    ]
    filas = [
        {
            "celdas": [
                {"tipo": "texto", "valor": s.ref, "mono": True},
                {"tipo": "texto", "valor": s.titulo, "fuerte": True},
                {
                    "tipo": "texto",
                    "valor": f"{s.modifica} ({s.efecto})" if s.modifica else "—",
                    "apagado": not s.modifica,
                },
                {
                    "tipo": "texto",
                    "valor": (s.texto[:120] + "…") if len(s.texto) > 120 else s.texto,
                    "envolver": True,
                },
            ],
        }
        for s in rev.secciones
    ]
    return {
        "revision_id": revision_id,
        "tipo": tipo,
        "ref": rev.ref,
        "fecha": i18n.fecha(rev.fecha) or (rev.fecha or ""),
        "nombre_archivo": nombre_archivo,
        "cantidad": cantidad,
        "reemplaza_reglamento": reemplaza_reglamento,
        "columnas": columnas,
        "filas": filas,
    }


def _respuesta_actualizada(request: Request, sesion: Sesion, consorcio_id: str, toast: str):
    if ses.es_htmx(request):
        ctx = _contexto_documentos(sesion, consorcio_id)
        resp = render(request, "partials/documentos_contenido.html", ctx)
        return ses.disparar_toast(resp, toast)
    ses.toast_despues(request, toast)
    return RedirectResponse("/documentos", status_code=303)


def _respuesta_error_subida(
    request: Request,
    sesion: Sesion,
    consorcio_id: str,
    *,
    tipo: str,
    errores: list[str],
    retarget: bool = False,
):
    ctx = _contexto_documentos(sesion, consorcio_id, tipo=tipo, errores_revision=errores)
    if ses.es_htmx(request):
        resp = render(request, "partials/documentos_subida.html", ctx, status_code=422)
        if retarget:
            resp.headers["HX-Retarget"] = "#documentos-subida"
            resp.headers["HX-Reswap"] = "outerHTML"
        return resp
    return render(request, "pages/documentos.html", ctx, status_code=422)


@router.get("/documentos")
def pagina(
    request: Request,
    tipo: str = "Reglamento",
    cat: str = "",
    estado: str = "",
    q: str = "",
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """FR-095 a FR-100: lista de documentos, avisos y bloque de subida."""
    return render(
        request,
        "pages/documentos.html",
        _contexto_documentos(sesion, consorcio_id, tipo=tipo, cat=cat, estado=estado, q=q),
    )


@router.get("/documentos/plantilla/{tipo}")
def descargar_plantilla(tipo: str, _sesion: Sesion = Depends(sesion_actual)):
    """FR-100 / BR-003: descarga la plantilla de reglamento, acta u otro documento (igual con y sin HX-Request)."""
    tipo_norm = _TIPOS.get(tipo.strip().lower())
    if not tipo_norm:
        raise HTTPException(status_code=404)
    contenido = docs.PLANTILLA[tipo_norm].encode("utf-8")
    nombre = f"plantilla-{tipo_norm.lower()}.md"
    return Response(
        content=contenido,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


@router.get("/documentos/{doc_id}/original")
def descargar_original(doc_id: int, sesion: Sesion = Depends(sesion_actual)):
    """FR-098 / BR-003: descarga el archivo original del documento (igual con y sin HX-Request)."""
    nombre, contenido = panel_docs.original(sesion, doc_id)
    return Response(
        content=contenido,
        media_type="application/pdf" if contenido[:5] == b"%PDF-" else "text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{_nombre_seguro(nombre)}"'},
    )


@router.post("/documentos/revisar")
async def revisar(
    request: Request,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """FR-101, FR-102: valida el archivo subido y devuelve errores (422) o la vista previa (200)."""
    form = await request.form()
    tipo = _normalizar_tipo(str(form.get("tipo") or "Reglamento"))
    archivo = form.get("archivo")
    if archivo is None or not hasattr(archivo, "read"):
        return _respuesta_error_subida(
            request, sesion, consorcio_id, tipo=tipo,
            errores=[_("Elegí un archivo PDF o Markdown (.md) para revisar.")],
        )
    contenido = await archivo.read()
    nombre_archivo = (getattr(archivo, "filename", None) or "").strip() or f"{tipo.lower()}.md"
    if not contenido:
        return _respuesta_error_subida(
            request, sesion, consorcio_id, tipo=tipo,
            errores=[_("El archivo está vacío.")],
        )

    # La fecha del formulario solo se usa con un PDF que no la dice (eliseo.pdf_documentos).
    fecha = str(form.get("fecha") or "").strip() or None
    rev = panel_docs.revisar(sesion, consorcio_id, tipo, contenido, fecha=fecha, nombre_archivo=nombre_archivo)
    if not rev.ok:
        return _respuesta_error_subida(
            request, sesion, consorcio_id, tipo=tipo,
            errores=[str(e) for e in rev.errores],
        )

    sid = request.session.get("sid", "")
    rid = _revisiones(request).guardar(sid, consorcio_id, tipo, contenido, nombre_archivo, rev.ref or tipo.upper(),
                                       fecha=fecha)
    lista = panel_docs.listar(sesion, consorcio_id)
    tiene_reglamento = any(d["estado"] == "activo" and d["tipo"] == "Reglamento" for d in lista)
    vista = _armar_revision(
        rev,
        revision_id=rid,
        tipo=tipo,
        nombre_archivo=nombre_archivo,
        reemplaza_reglamento=tipo == "Reglamento" and tiene_reglamento,
    )
    ctx = _contexto_documentos(sesion, consorcio_id, tipo=tipo, revision=vista)
    plantilla = "partials/documentos_subida.html" if ses.es_htmx(request) else "pages/documentos.html"
    return render(request, plantilla, ctx)


@router.post("/documentos/confirmar")
async def confirmar(
    request: Request,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """FR-103 / BR-042: guarda e indexa el documento previamente revisado."""
    form = await request.form()
    revision_id = str(form.get("revision_id") or "").strip()
    sid = request.session.get("sid", "")
    pendiente = _revisiones(request).obtener(sid, revision_id, consorcio_id)
    if pendiente is None:
        return _respuesta_error_subida(
            request, sesion, consorcio_id, tipo="Reglamento",
            errores=[_("La revisión venció. Volvé a subir el archivo.")],
            retarget=True,
        )
    try:
        panel_docs.confirmar(
            sesion,
            consorcio_id,
            pendiente["tipo"],
            pendiente["contenido"],
            pendiente["nombre_archivo"],
            fecha=pendiente.get("fecha"),
        )
    except docs.DocumentoInvalido as exc:
        _revisiones(request).borrar(sid, revision_id)
        return _respuesta_error_subida(
            request, sesion, consorcio_id, tipo=pendiente["tipo"],
            errores=[str(e) for e in exc.revision.errores],
            retarget=True,
        )
    _revisiones(request).borrar(sid, revision_id)
    return _respuesta_actualizada(
        request, sesion, consorcio_id,
        _("%(ref)s guardado: el bot ya lo usa.", ref=pendiente["ref"]),
    )


@router.post("/documentos/{doc_id}/baja")
def dar_de_baja(
    request: Request,
    doc_id: int,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """FR-099 / BR-040: da de baja un acta u otro documento activo."""
    lista = panel_docs.listar(sesion, consorcio_id)
    ref = next((d["ref"] for d in lista if d["doc_id"] == doc_id), str(doc_id))
    try:
        panel_docs.dar_de_baja(sesion, consorcio_id, doc_id)
    except ValueError as exc:
        ctx = _contexto_documentos(sesion, consorcio_id, error_baja=str(exc))
        plantilla = "partials/documentos_contenido.html" if ses.es_htmx(request) else "pages/documentos.html"
        return render(request, plantilla, ctx, status_code=422)
    return _respuesta_actualizada(
        request, sesion, consorcio_id,
        _("%(ref)s dado de baja.", ref=ref),
    )


@router.post("/documentos/reintentar")
def reintentar_indexacion(
    request: Request,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    """FR-097 / BR-042: reintenta indexar los documentos activos del edificio."""
    ok = panel_docs.reintentar_indexacion(sesion, consorcio_id)
    toast = _("Documentos indexados.") if ok else _("No se pudo indexar: probá más tarde.")
    return _respuesta_actualizada(request, sesion, consorcio_id, toast)
