"""Fixtures de la capa web (spec panel-web).

- `app_web`: la app de `crear_app()` sobre un SQLite temporal sembrado como en `tests/conftest.py`
  (fixture `db_path`), con `ELISEO_SESSION_SECRET` de prueba y `ELISEO_DEMO=0`.
- `cliente`: un `TestClient` sin sesión, con base `http://localhost` (ahí la cookie no lleva
  `Secure`, así el cliente la manda por http).
- `cliente_admin`: un `TestClient` ya ingresado con la cuenta de demo (`admin@demo.eliseo.test`).
- `post_csrf(cliente, url, data=None, **kw)`: POST con el token CSRF de la sesión del cliente.
- `ingresar(cliente, email=None, password=None)`: POST /ingreso (por defecto, la cuenta de demo).
- `datos_sesion(cliente)`: el contenido de la cookie de sesión (admin_id, sid, csrf, uso).
  (Los tres son fixtures que devuelven la función.)
- `nuevo_cliente()` (fixture `fabrica_clientes`): otro cliente sin sesión sobre la misma app.

VC-124 (BR-005): todo cliente de estas fixtures registra cada URL que pide, y al terminar cada
test se verifica que ninguna tenga un teléfono ni un `@`.
"""
import base64
import json
import re

import pytest
from fastapi.testclient import TestClient

SECRETO_PRUEBA = "secreto-de-prueba-del-panel-web-0123456789"
BASE_URL = "http://localhost"
PATRON_DATO_PERSONAL = re.compile(r"\+?\d{10,}|@")

URLS_PEDIDAS: list[str] = []


class ClienteRegistrado(TestClient):
    """TestClient que anota cada URL pedida (VC-124)."""

    def request(self, method, url, *args, **kwargs):
        respuesta = super().request(method, url, *args, **kwargs)
        URLS_PEDIDAS.append(str(respuesta.request.url))
        for anterior in respuesta.history:
            URLS_PEDIDAS.append(str(anterior.request.url))
        return respuesta


def urls_con_datos_personales(urls) -> list[str]:
    return [u for u in urls if PATRON_DATO_PERSONAL.search(u)]


@pytest.fixture(autouse=True)
def sin_datos_personales_en_urls():
    """VC-124: corre en cada test de tests/web/."""
    inicio = len(URLS_PEDIDAS)
    yield
    malas = urls_con_datos_personales(URLS_PEDIDAS[inicio:])
    assert not malas, f"URLs con teléfono o email (BR-005): {malas}"


@pytest.fixture
def app_web(db_path, monkeypatch):
    monkeypatch.setenv("ELISEO_SESSION_SECRET", SECRETO_PRUEBA)
    monkeypatch.setenv("ELISEO_DEMO", "0")
    from eliseo.web.app import crear_app

    return crear_app()


@pytest.fixture
def fabrica_clientes(app_web):
    def nuevo_cliente(base_url: str = BASE_URL) -> ClienteRegistrado:
        return ClienteRegistrado(app_web, base_url=base_url)

    return nuevo_cliente


@pytest.fixture
def cliente(fabrica_clientes):
    return fabrica_clientes()


def ingresar(c: TestClient, email: str | None = None, password: str | None = None):
    from scripts.seed_db import cuenta_demo

    demo_email, demo_password = cuenta_demo()
    return c.post("/ingreso", data={"email": email or demo_email, "password": password or demo_password},
                  follow_redirects=False)


@pytest.fixture
def cliente_admin(fabrica_clientes):
    c = fabrica_clientes()
    r = ingresar(c)
    assert r.status_code == 303, r.text
    return c


def datos_sesion(c: TestClient) -> dict:
    """El contenido de la cookie de sesión del cliente (firmada, no cifrada)."""
    from eliseo.web.sesion import COOKIE

    valor = c.cookies.get(COOKIE)
    if not valor:
        return {}
    carga = valor.split(".", 1)[0]
    return json.loads(base64.b64decode(carga))


def token_csrf(c: TestClient) -> str:
    return datos_sesion(c).get("csrf", "")


def post_csrf(c: TestClient, url: str, data: dict | None = None, **kwargs):
    """POST con el token CSRF de la sesión en el campo `csrf_token`."""
    return c.post(url, data={**(data or {}), "csrf_token": token_csrf(c)}, **kwargs)


# Los helpers también como fixtures (los tests no importan conftest).
@pytest.fixture(name="post_csrf")
def _post_csrf():
    return post_csrf


@pytest.fixture(name="ingresar")
def _ingresar():
    return ingresar


@pytest.fixture(name="datos_sesion")
def _datos_sesion():
    return datos_sesion


@pytest.fixture(name="registro_urls")
def _registro_urls():
    """(lista de URLs pedidas, función que devuelve las que tienen datos personales)."""
    return URLS_PEDIDAS, urls_con_datos_personales
