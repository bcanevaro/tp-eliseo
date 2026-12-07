"""Sesión, CSRF y avisos de un solo uso de la capa web (spec panel-web, FR-001 a FR-005, BR-004, NFR-009).

La sesión vive en una cookie firmada (`SesionMiddleware`, sobre el `SessionMiddleware` de Starlette)
con tres claves: `admin_id`, `sid` (id de esta sesión) y `csrf` (token de esta sesión). Además, la app
guarda en memoria qué `sid` siguen abiertos (`app.state.sesiones`): "Salir" lo borra, y una cookie
copiada de antes deja de servir aunque su firma siga siendo válida (FR-004).
"""
from __future__ import annotations

import hmac
import json
import re
import secrets
import time

from fastapi import Depends, Request
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.middleware.sessions import SessionMiddleware
from starlette.responses import Response
from starlette.types import Message, Receive, Scope, Send

from eliseo import cuentas
from eliseo.panel import servicio

COOKIE = "eliseo_sesion"
DURACION = 12 * 60 * 60  # NFR-009: vence a las 12 h sin uso
LARGO_MINIMO_SECRETO = 32
HOSTS_LOCALES = {"localhost", "127.0.0.1", "::1", "[::1]"}
# BR-004: todo POST lleva token, salvo el ingreso (todavía no hay sesión) y la selección de vecino,
# que no modifica nada (§7.5).
POST_SIN_CSRF = {"/ingreso", "/vecinos/seleccion", "/telegram/webhook"}
ENCABEZADO_CSRF = "X-CSRF-Token"
CAMPO_CSRF = "csrf_token"


class SinSesion(Exception):
    """No hay sesión válida: la app responde con 303 a /ingreso (o 204 + HX-Redirect)."""


class CsrfInvalido(Exception):
    """POST sin token CSRF válido: 403 sin ejecutar nada."""


class SinEdificio(Exception):
    """La administración no tiene edificios activos: la página dibuja "Bienvenida" (FR-009)."""


def es_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request", "").lower() == "true"


# ------------------------------------------------------------------ cookie

def _host(scope: Scope) -> str:
    for nombre, valor in scope.get("headers", []):
        if nombre == b"host":
            host = valor.decode("latin-1").strip().lower()
            if host.startswith("["):
                return host.split("]")[0] + "]"
            return host.rsplit(":", 1)[0] if ":" in host else host
    servidor = scope.get("server")
    return (servidor[0] if servidor else "").lower()


class SesionMiddleware(SessionMiddleware):
    """`SessionMiddleware` con `HttpOnly`, `SameSite=Lax`, 12 h y `Secure` salvo en localhost.

    Starlette decide `Secure` una vez para toda la app; acá se agrega al `Set-Cookie` según el host
    del pedido, así el mismo proceso sirve en `http://localhost` y detrás de HTTPS."""

    def __init__(self, app, secret_key: str):
        super().__init__(app, secret_key=secret_key, session_cookie=COOKIE, max_age=DURACION,
                         same_site="lax", https_only=False)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or _host(scope) in HOSTS_LOCALES:
            await super().__call__(scope, receive, send)
            return

        async def con_secure(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                cookies = headers.getlist("set-cookie")
                if any(c.startswith(COOKIE + "=") for c in cookies):
                    del headers["set-cookie"]
                    for c in cookies:
                        headers.append("set-cookie", c + "; secure" if c.startswith(COOKIE + "=") else c)
            await send(message)

        await super().__call__(scope, receive, con_secure)


def validar_secreto(secreto: str | None) -> str:
    """NFR-009: sin `ELISEO_SESSION_SECRET` de al menos 32 caracteres la app no arranca."""
    if not secreto or len(secreto) < LARGO_MINIMO_SECRETO:
        raise RuntimeError(
            f"Falta ELISEO_SESSION_SECRET o tiene menos de {LARGO_MINIMO_SECRETO} caracteres. "
            'Generá uno con: python -c "import secrets; print(secrets.token_hex(32))"')
    return secreto


# ------------------------------------------------------------------ sesiones abiertas (en memoria)

class SesionesAbiertas:
    """Los `sid` de las sesiones que no se cerraron, con su último uso. Vive en el proceso (un solo
    worker, §7.6): reiniciar el servidor cierra todas las sesiones."""

    def __init__(self) -> None:
        self._ultimo_uso: dict[str, float] = {}

    def abrir(self) -> str:
        sid = secrets.token_urlsafe(24)
        self._ultimo_uso[sid] = time.time()
        return sid

    def vigente(self, sid: str | None) -> bool:
        ahora = time.time()
        for viejo in [s for s, t in self._ultimo_uso.items() if ahora - t > DURACION]:
            del self._ultimo_uso[viejo]
        if not sid or sid not in self._ultimo_uso:
            return False
        self._ultimo_uso[sid] = ahora
        return True

    def cerrar(self, sid: str | None) -> None:
        self._ultimo_uso.pop(sid or "", None)


def _abiertas(request: Request) -> SesionesAbiertas:
    return request.app.state.sesiones


def iniciar(request: Request, sesion: cuentas.Sesion) -> None:
    """Crea la sesión después de `cuentas.autenticar` (FR-002). Rota `sid` y token CSRF."""
    anterior = request.session.get("sid")
    _abiertas(request).cerrar(anterior)
    request.session.clear()
    request.session.update({"admin_id": sesion.admin_id, "sid": _abiertas(request).abrir(),
                            "csrf": secrets.token_urlsafe(32), "uso": int(time.time())})


def cerrar(request: Request) -> None:
    """Borra la sesión (FR-004 y FR-005)."""
    _abiertas(request).cerrar(request.session.get("sid"))
    request.session.clear()


def sesion_actual(request: Request) -> cuentas.Sesion:
    """Dependencia de toda ruta autenticada: relee la cuenta en cada pedido (FR-005).

    Devuelve la `cuentas.Sesion` y la deja también en `request.state.sesion` (la usa el layout).
    Sin sesión, con la sesión cerrada o con la cuenta borrada, lanza `SinSesion` (FR-001)."""
    admin_id = request.session.get("admin_id")
    if not admin_id or not _abiertas(request).vigente(request.session.get("sid")):
        if request.session:
            cerrar(request)
        raise SinSesion()
    sesion = cuentas.sesion_de(int(admin_id))
    if sesion is None:
        cerrar(request)
        raise SinSesion()
    # Tocar la sesión hace que la cookie se vuelva a firmar: vence a las 12 h sin uso, no de corrido.
    request.session["uso"] = int(time.time())
    request.state.sesion = sesion
    return sesion


def sesion_opcional(request: Request) -> cuentas.Sesion | None:
    """La sesión si hay una válida, sin redirigir (para elegir layout en las páginas de error)."""
    try:
        return sesion_actual(request)
    except SinSesion:
        return None


def respuesta_sin_sesion(request: Request) -> Response:
    """FR-001: 303 a /ingreso; si el pedido es de HTMX, 204 con `HX-Redirect`."""
    if es_htmx(request):
        return Response(status_code=204, headers={"HX-Redirect": "/ingreso"})
    return Response(status_code=303, headers={"Location": "/ingreso"})


# ------------------------------------------------------------------ edificio activo (FR-006 a FR-011)

CLAVE_EDIFICIO = "edificio"
_RUTA_CASO = re.compile(r"^/casos/\d+/?$")
_RUTA_EDIFICIO = re.compile(r"^/edificios/(?!nuevo/?$)[^/]+/?$")
_RUTA_CUENTA = re.compile(r"^/expensas/unidades/[^/]+/?$")


def edificios(request: Request, sesion: cuentas.Sesion) -> list[dict]:
    """Los edificios activos de la administración (`servicio.consorcios`, por nombre), una vez
    por pedido: los usan el selector de la barra y la validación del edificio activo."""
    if getattr(request.state, "edificios", None) is None:
        request.state.edificios = servicio.consorcios(sesion)
    return request.state.edificios


def edificio_activo(request: Request, sesion: cuentas.Sesion = Depends(sesion_actual)) -> str | None:
    """Dependencia: el `consorcio_id` del edificio activo, o `None` si la administración no tiene
    edificios. El guardado en la sesión se valida en cada pedido contra `servicio.consorcios`
    (BR-002); si falta o ya no vale (baja, otra administración), es el primero por nombre (FR-008)."""
    ids = [c["consorcio_id"] for c in edificios(request, sesion)]
    guardado = request.session.get(CLAVE_EDIFICIO)
    activo = guardado if guardado in ids else (ids[0] if ids else None)
    if activo != guardado:
        if activo is None:
            request.session.pop(CLAVE_EDIFICIO, None)
        else:
            request.session[CLAVE_EDIFICIO] = activo
    request.state.edificio = activo
    return activo


def requiere_edificio(consorcio_id: str | None = Depends(edificio_activo)) -> str:
    """Dependencia de las páginas que dependen del edificio: devuelve el `consorcio_id` activo o,
    si la administración no tiene edificios, lanza `SinEdificio` y la app dibuja "Bienvenida"
    (FR-009). Uso: `consorcio_id: str = Depends(requiere_edificio)`."""
    if consorcio_id is None:
        raise SinEdificio()
    return consorcio_id


def activar_edificio(request: Request, sesion: cuentas.Sesion, consorcio_id: str) -> str:
    """Deja `consorcio_id` como edificio activo si es de la administración de la sesión (BR-002);
    si no, 404 sin cambiar nada (FR-010)."""
    if consorcio_id not in [c["consorcio_id"] for c in edificios(request, sesion)]:
        raise HTTPException(status_code=404)
    request.session[CLAVE_EDIFICIO] = consorcio_id
    request.state.edificio = consorcio_id
    return consorcio_id


def activar_edificio_de(request: Request, sesion: cuentas.Sesion, recurso) -> str:
    """FR-011: el edificio de un recurso ya leído con la sesión (un caso, un consorcio) pasa a ser
    el activo. `recurso`: un objeto con `.consorcio_id` (`Caso`), un dict con `"consorcio_id"`
    (`padron.consorcio`) o el id mismo. Devuelve el `consorcio_id`."""
    if isinstance(recurso, str):
        consorcio_id = recurso
    elif isinstance(recurso, dict):
        consorcio_id = recurso["consorcio_id"]
    else:
        consorcio_id = recurso.consorcio_id
    return activar_edificio(request, sesion, consorcio_id)


def destino_tras_cambio(origen: str | None, consorcio_id: str) -> str:
    """FR-007: a dónde va el navegador después de elegir otro edificio desde la página `origen`
    (su ruta, sin query). `/casos/{id}` → `/`; `/edificios/{id}` → la ficha del elegido;
    `/expensas/unidades/{id}` → `/expensas`; cualquier
    otra ruta del panel, ella misma. Una ruta que no es del panel (otro dominio) va a `/`."""
    ruta = (origen or "/").split("?", 1)[0].split("#", 1)[0]
    if not ruta.startswith("/") or ruta.startswith("//") or "\\" in ruta:
        return "/"
    if _RUTA_CASO.match(ruta):
        return "/"
    if _RUTA_EDIFICIO.match(ruta):
        return f"/edificios/{consorcio_id}"
    if _RUTA_CUENTA.match(ruta):  # la cuenta de una unidad del otro edificio no existe en este
        return "/expensas"
    return ruta


# ------------------------------------------------------------------ CSRF (BR-004)

def token_csrf(request: Request) -> str:
    """El token CSRF de la sesión (para el `<meta>` del layout y los formularios)."""
    token = request.session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf"] = token
    return token


async def verificar_csrf(request: Request) -> None:
    """Dependencia global de la app: todo POST (salvo `POST_SIN_CSRF`) trae el token de la sesión
    en el encabezado `X-CSRF-Token` o en el campo `csrf_token`; si no, `CsrfInvalido` (403)."""
    if request.method != "POST" or request.url.path in POST_SIN_CSRF:
        return
    esperado = request.session.get("csrf")
    recibido = request.headers.get(ENCABEZADO_CSRF)
    if not recibido and "form" in request.headers.get("content-type", ""):
        recibido = (await request.form()).get(CAMPO_CSRF)
    if not esperado or not isinstance(recibido, str) or not hmac.compare_digest(esperado, recibido):
        raise CsrfInvalido()


# ------------------------------------------------------------------ avisos (toast, BR-043)

EVENTO_TOAST = "toast"


def disparar_toast(response: Response, mensaje: str) -> Response:
    """Agrega a una respuesta de HTMX el encabezado que muestra el toast:
    `HX-Trigger: {"toast": {"mensaje": "<texto>"}}` (JSON en ASCII)."""
    response.headers["HX-Trigger"] = json.dumps({EVENTO_TOAST: {"mensaje": mensaje}}, ensure_ascii=True)
    return response


def toast_despues(request: Request, mensaje: str) -> None:
    """Guarda un toast para la próxima página que se dibuje (después de una redirección)."""
    request.session["toast"] = mensaje


def tomar_toast(request: Request) -> str | None:
    """El toast pendiente, que se borra al leerlo (lo llama `render`)."""
    return request.session.pop("toast", None) if "toast" in request.session else None
