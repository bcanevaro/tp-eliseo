"""Jinja de la capa web: el entorno (con `jinja2.ext.i18n` y los filtros de `i18n`) y `render`."""
from __future__ import annotations

from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from eliseo.config import env
from eliseo.web import i18n, sesion as ses

PRODUCTO = "Eliseo"  # nombre de la marca: un dato, no se traduce
DIR_PLANTILLAS = Path(__file__).resolve().parent / "templates"


def crear_entorno() -> Environment:
    entorno = Environment(loader=FileSystemLoader(DIR_PLANTILLAS), autoescape=select_autoescape(["html"]),
                          extensions=["jinja2.ext.i18n"], undefined=StrictUndefined,
                          trim_blocks=True, lstrip_blocks=True)
    entorno.install_gettext_callables(gettext=i18n.traducciones().gettext,
                                      ngettext=i18n.traducciones().ngettext, newstyle=True)
    entorno.filters.update(i18n.FILTROS)
    entorno.globals.update(lang=i18n.lang(), producto=PRODUCTO)
    return entorno


def modo_demo() -> bool:
    return env("ELISEO_DEMO", default="0") == "1"


def render(request: Request, plantilla: str, contexto: dict | None = None, status_code: int = 200,
           headers: dict | None = None):
    """Dibuja `plantilla` con el contexto común de la capa web.

    Agrega: `es_htmx` (el layout dibuja solo el bloque `contenido`), `pagina` (el nombre del archivo
    de la página: elige `static/css/pages/<pagina>.css`), `sesion` y `csrf` si el pedido pasó por
    `sesion_actual`, `demo`, el `toast` pendiente de una redirección y, para el selector de la
    barra, `edificios` (lista de `servicio.consorcios`) y `edificio` (el `consorcio_id` activo)."""
    templates: Jinja2Templates = request.app.state.templates
    sesion = getattr(request.state, "sesion", None)
    if sesion and not hasattr(request.state, "edificio"):
        ses.edificio_activo(request, sesion)
    base = {
        "edificios": (getattr(request.state, "edificios", None) or []) if sesion else [],
        "edificio": getattr(request.state, "edificio", None) if sesion else None,
        "origen": request.url.path,
        "es_htmx": ses.es_htmx(request),
        "pagina": Path(plantilla).stem,
        "sesion": sesion,
        "csrf": ses.token_csrf(request) if sesion else "",
        "demo": modo_demo(),
        "seccion": None,
        "toast": ses.tomar_toast(request) if sesion else None,
    }
    base.update(contexto or {})
    return templates.TemplateResponse(request, plantilla, base, status_code=status_code, headers=headers)
