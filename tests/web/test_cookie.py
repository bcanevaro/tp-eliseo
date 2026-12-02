"""Cookie de sesión y arranque sin secreto (spec panel-web, NFR-009; parte de VC-140)."""
import base64
import json
import os
import time

import itsdangerous
import pytest

from eliseo.web.sesion import COOKIE, DURACION


def _set_cookie(respuesta) -> str:
    valores = [v for v in respuesta.headers.get_list("set-cookie") if v.startswith(COOKIE + "=")]
    assert len(valores) == 1, respuesta.headers
    return valores[0]


def _atributos(set_cookie: str) -> dict[str, str]:
    partes = [p.strip() for p in set_cookie.split(";")[1:]]
    return {p.split("=", 1)[0].lower(): (p.split("=", 1)[1] if "=" in p else "") for p in partes}


def test_cookie_httponly_lax_12h_sin_secure_en_localhost(cliente, ingresar):
    attrs = _atributos(_set_cookie(ingresar(cliente)))
    assert "httponly" in attrs
    assert attrs["samesite"].lower() == "lax"
    assert attrs["max-age"] == str(12 * 60 * 60) == str(DURACION)
    assert attrs["path"] == "/"
    assert "secure" not in attrs


@pytest.mark.parametrize("base_url", ["https://panel.eliseo.example", "http://panel.eliseo.example"])
def test_cookie_secure_fuera_de_localhost(fabrica_clientes, ingresar, base_url):
    attrs = _atributos(_set_cookie(ingresar(fabrica_clientes(base_url))))
    assert "secure" in attrs
    assert "httponly" in attrs
    assert attrs["samesite"].lower() == "lax"


def test_cookie_se_renueva_en_cada_respuesta(cliente_admin):
    r = cliente_admin.get("/")
    assert r.status_code == 200
    assert _atributos(_set_cookie(r))["max-age"] == str(DURACION)


def _firmar_con_edad(datos: dict, segundos: int) -> str:
    class Viejo(itsdangerous.TimestampSigner):
        def get_timestamp(self):
            return int(time.time()) - segundos

    return Viejo(os.environ["ELISEO_SESSION_SECRET"]).sign(base64.b64encode(json.dumps(datos).encode())).decode()


def test_cookie_vence_a_las_12_horas_sin_uso(cliente_admin, fabrica_clientes, datos_sesion):
    datos = datos_sesion(cliente_admin)

    reciente = fabrica_clientes()
    reciente.cookies.set(COOKIE, _firmar_con_edad(datos, DURACION - 60))
    assert reciente.get("/", follow_redirects=False).status_code == 200

    vieja = fabrica_clientes()
    vieja.cookies.set(COOKIE, _firmar_con_edad(datos, DURACION + 60))
    r = vieja.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/ingreso"


def test_cookie_firmada_con_otro_secreto_no_sirve(cliente_admin, fabrica_clientes, datos_sesion):
    falsa = itsdangerous.TimestampSigner("otro-secreto-" + "x" * 40).sign(
        base64.b64encode(json.dumps(datos_sesion(cliente_admin)).encode())).decode()
    c = fabrica_clientes()
    c.cookies.set(COOKIE, falsa)
    assert c.get("/", follow_redirects=False).status_code == 303


@pytest.mark.parametrize("secreto", [None, "", "corto", "x" * 31])
def test_no_arranca_sin_secreto_valido(db_path, monkeypatch, secreto):
    from eliseo.web.app import crear_app

    if secreto is None:
        # El .env ya se cargó (config._cargar corre una vez): borrarla del entorno alcanza.
        monkeypatch.delenv("ELISEO_SESSION_SECRET", raising=False)
    else:
        monkeypatch.setenv("ELISEO_SESSION_SECRET", secreto)
    with pytest.raises(RuntimeError, match="ELISEO_SESSION_SECRET"):
        crear_app()


def test_arranca_con_secreto_de_32(db_path, monkeypatch):
    from eliseo.web.app import crear_app

    monkeypatch.setenv("ELISEO_SESSION_SECRET", "x" * 32)
    assert crear_app() is not None
