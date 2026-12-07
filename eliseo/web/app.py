"""Panel web de la administración (spec panel-web): FastAPI + Jinja + HTMX.

Levantar:  ELISEO_SESSION_SECRET=... uvicorn eliseo.web.app:crear_app --factory --workers 1 --port 8000
"""
from __future__ import annotations

import hashlib
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from eliseo.config import env
from eliseo.panel import servicio
from eliseo.web import i18n, plantillas, sesion as ses
from eliseo.web.i18n import _

log = logging.getLogger(__name__)

DIR_WEB = Path(__file__).resolve().parent
DIR_STATIC = DIR_WEB / "static"
DIR_COMPONENTES_CSS = DIR_STATIC / "css" / "components"
COMPONENTES_CSS = DIR_STATIC / "css" / "components.css"


def texto_error_500() -> str:
    """El texto de FR-115 y FR-116 (página y toast)."""
    return _("Algo falló. Probá de nuevo en un momento.")


def generar_components_css() -> str:
    """BR-023: `static/css/components.css` = `static/css/components/*.css` concatenados en orden
    alfabético. Se genera en cada arranque; está en `.gitignore` y no se edita a mano."""
    contenido = "".join(p.read_text(encoding="utf-8") for p in sorted(DIR_COMPONENTES_CSS.glob("*.css")))
    COMPONENTES_CSS.write_text(contenido, encoding="utf-8")
    return contenido


# ------------------------------------------------------------------ middlewares

class Cabeceras:
    """`Server-Timing: app;dur=<ms>` en cada respuesta (§7.6, NFR-001) y `Cache-Control: no-store`
    en todo lo que no es estático, así volver atrás después de salir no muestra datos (FR-004)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        inicio = time.perf_counter()
        estatico = scope["path"].startswith("/static/") or scope["path"] == "/favicon.ico"

        async def enviar(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.append("Server-Timing", f"app;dur={(time.perf_counter() - inicio) * 1000:.1f}")
                if not estatico:
                    headers["Cache-Control"] = "no-store"
            await send(message)

        # Cada consorcio se valida contra la base una vez por pedido (ver `servicio.recordar_permisos`).
        with servicio.recordar_permisos():
            await self.app(scope, receive, enviar)


class Errores:
    """FR-115 y FR-116: una excepción no prevista se registra con un id y responde 500.

    Va por dentro del middleware de sesión (para saber si hay sesión y elegir layout) y por fuera
    de las rutas. Sin HTMX dibuja la página de error con el id; con HTMX responde 500 sin cuerpo
    para reemplazar y con `HX-Trigger` del toast."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        empezada = False

        async def enviar(message: Message) -> None:
            nonlocal empezada
            if message["type"] == "http.response.start":
                empezada = True
            await send(message)

        try:
            await self.app(scope, receive, enviar)
        except Exception:
            id_error = uuid.uuid4().hex[:8]
            log.exception("Error no previsto [%s] en %s %s", id_error, scope.get("method"), scope.get("path"))
            if empezada:
                raise
            request = Request(scope, receive)
            response = respuesta_error_500(request, id_error)
            await response(scope, receive, send)


def respuesta_error_500(request: Request, id_error: str) -> Response:
    if ses.es_htmx(request):
        return ses.disparar_toast(Response(status_code=500), texto_error_500())
    try:
        sesion = ses.sesion_opcional(request)
        if sesion:
            ses.edificio_activo(request, sesion)
    except Exception:  # la falla puede ser la misma base: página pública
        request.state.sesion = None
        request.state.edificios, request.state.edificio = [], None
    return plantillas.render(request, "pages/error.html",
                             {"titulo": texto_error_500(), "texto": None, "id_error": id_error, "codigo": 500, "origen": "/"},
                             status_code=500)


# ------------------------------------------------------------------ manejadores

def _sin_sesion(request: Request, _exc: ses.SinSesion) -> Response:
    return ses.respuesta_sin_sesion(request)


def _csrf_invalido(request: Request, _exc: ses.CsrfInvalido) -> Response:
    if ses.es_htmx(request):
        return ses.disparar_toast(Response(status_code=403), _("La página venció. Recargala y probá de nuevo."))
    ses.sesion_opcional(request)
    return plantillas.render(request, "pages/error.html",
                             {"titulo": _("La página venció."), "texto": _("Recargala y probá de nuevo."),
                              "id_error": None, "codigo": 403, "origen": "/"}, status_code=403)


def _sin_edificio(request: Request, _exc: ses.SinEdificio) -> Response:
    """FR-009: una página que depende del edificio, sin edificios, muestra solo "Bienvenida"."""
    seccion = request.url.path.strip("/").split("/", 1)[0] or "bandeja"
    return plantillas.render(request, "pages/bienvenida.html", {"seccion": seccion})


def _no_encontrado(request: Request, _exc: servicio.NoEncontrado) -> Response:
    """FR-010: el servicio no distingue "no existe" de "es de otra administración": 404."""
    return _http(request, StarletteHTTPException(status_code=404))


def _http(request: Request, exc: StarletteHTTPException) -> Response:
    """404 (FR-010) y el resto de los errores HTTP con la misma página."""
    if exc.status_code == 404:
        titulo, texto = _("No existe"), _("Lo que buscás no existe o no es de tu administración.")
    elif exc.status_code == 405:
        titulo, texto = _("No existe"), _("Esta dirección no acepta ese pedido.")
    else:
        titulo, texto = texto_error_500(), None
    if ses.es_htmx(request):
        return ses.disparar_toast(Response(status_code=exc.status_code), titulo)
    ses.sesion_opcional(request)
    return plantillas.render(request, "pages/error.html",
                             {"titulo": titulo, "texto": texto, "id_error": None, "codigo": exc.status_code, "origen": "/"},
                             status_code=exc.status_code, headers=getattr(exc, "headers", None))


# ------------------------------------------------------------------ la app

RUTA_WEBHOOK = "/telegram/webhook"


def secreto_webhook(token: str) -> str:
    """El secreto que Telegram manda en cada update (`X-Telegram-Bot-Api-Secret-Token`).

    Sale del secreto de sesión y del token, así no hay otra variable que cargar."""
    base = f"{env('ELISEO_SESSION_SECRET', default='')}:{token}".encode()
    return hashlib.sha256(base).hexdigest()


def url_webhook() -> str | None:
    """URL pública del panel + RUTA_WEBHOOK. Render la da sola en RENDER_EXTERNAL_URL."""
    base = env("ELISEO_URL_PUBLICA", default="") or env("RENDER_EXTERNAL_URL", default="")
    return base.rstrip("/") + RUTA_WEBHOOK if base else None


@asynccontextmanager
async def _ciclo(app: FastAPI):
    """Con ELISEO_BOT_EN_PANEL=1, el bot de Telegram corre en este mismo proceso (deploy en el plan
    gratis de Render, que no tiene workers). Con TELEGRAM_MODO=webhook, Telegram le manda los
    mensajes al panel y cada uno despierta al servicio si estaba dormido.
    Si el bot no arranca, el panel sigue funcionando."""
    bot = None
    app.state.bot = None
    app.state.secreto_webhook = None
    if env("ELISEO_BOT_EN_PANEL", default="0") == "1":
        from eliseo.canal import bot as bot_telegram

        # uvicorn solo configura sus propios loggers: sin esto no se ve "Bot @… listo" ni la outbox.
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
        logging.getLogger("httpx").setLevel(logging.WARNING)
        token = env("TELEGRAM_BOT_TOKEN", default="")
        url = url_webhook() if env("TELEGRAM_MODO", default="polling") == "webhook" else None
        if env("TELEGRAM_MODO", default="polling") == "webhook" and not url:
            log.warning("TELEGRAM_MODO=webhook sin ELISEO_URL_PUBLICA ni RENDER_EXTERNAL_URL: uso polling")
        if not token:
            log.warning("ELISEO_BOT_EN_PANEL=1 sin TELEGRAM_BOT_TOKEN: el bot no arranca")
        else:
            secreto = secreto_webhook(token) if url else None
            try:
                bot = await bot_telegram.iniciar_en_proceso(token, webhook_url=url, secreto=secreto)
                app.state.bot, app.state.secreto_webhook = bot, secreto
            except Exception:  # noqa: BLE001 — un token malo no tiene que tirar el panel
                log.exception("No arrancó el bot dentro del panel")
    try:
        yield
    finally:
        if bot is not None:
            await bot_telegram.detener(bot)


def crear_app() -> FastAPI:
    """La app del panel. Falla al arrancar sin `ELISEO_SESSION_SECRET` de 32 caracteres o más."""
    secreto = ses.validar_secreto(env("ELISEO_SESSION_SECRET", default=""))
    generar_components_css()
    i18n.compilar_catalogo()
    i18n.cargar()

    app = FastAPI(title="Eliseo · Panel", docs_url=None, redoc_url=None, openapi_url=None,
                  dependencies=[Depends(ses.verificar_csrf)], lifespan=_ciclo)
    app.state.templates = Jinja2Templates(env=plantillas.crear_entorno())
    app.state.sesiones = ses.SesionesAbiertas()

    app.add_exception_handler(ses.SinSesion, _sin_sesion)
    app.add_exception_handler(ses.CsrfInvalido, _csrf_invalido)
    app.add_exception_handler(ses.SinEdificio, _sin_edificio)
    app.add_exception_handler(servicio.NoEncontrado, _no_encontrado)
    app.add_exception_handler(StarletteHTTPException, _http)

    # El último que se agrega queda por fuera: Cabeceras → Sesión → Errores → rutas.
    app.add_middleware(Errores)
    app.add_middleware(ses.SesionMiddleware, secret_key=secreto)
    app.add_middleware(Cabeceras)

    app.mount("/static", StaticFiles(directory=DIR_STATIC), name="static")

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> FileResponse:
        """Los navegadores lo piden por su cuenta, sin sesión (el <head> apunta además al SVG).
        Se regenera con scripts/generar_favicon.py."""
        return FileResponse(DIR_STATIC / "img" / "favicon.ico", media_type="image/x-icon",
                            headers={"Cache-Control": "public, max-age=86400"})

    from eliseo.web.rutas import (casos, comunicados, configuracion, consumo, documentos, edificios, expensas, grupos,
                                  historial, ingreso, inicio, presupuestos, proveedores, redaccion, seguimiento, simulador,
                                  telegram, vecinos)

    app.state.revisiones = documentos.RevisionesPendientes()
    app.state.simulador = simulador.ConversacionesSimulador()

    # Una ruta nueva: un módulo en rutas/ con `router = APIRouter()` y una línea acá.
    for modulo in (ingreso, inicio, historial, casos, seguimiento, presupuestos, proveedores, grupos, edificios, vecinos, expensas, comunicados, redaccion, documentos,
                   consumo, configuracion, simulador, telegram):
        app.include_router(modulo.router)
    return app
