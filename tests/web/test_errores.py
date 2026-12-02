"""Errores no previstos y "No existe" (spec panel-web, VC-115, VC-116 y el 404 de VC-010)."""
import json
import logging
import re

import pytest

from eliseo.panel import padron

TEXTO_500 = "Algo falló. Probá de nuevo en un momento."


@pytest.fixture
def app_con_falla_publica(app_web):
    def falla():
        raise RuntimeError("falla forzada en ruta pública")

    app_web.add_api_route("/_prueba/falla-publica", falla, methods=["GET"])
    return app_web


def _id_error(html: str) -> str:
    m = re.search(r"Código del error: ([0-9a-f]{8})", html)
    assert m, "la página no muestra el id del error"
    return m.group(1)


def _explotar(*_args, **_kwargs):
    raise RuntimeError("falla forzada en padron.consorcio")


def test_vc115_error_no_previsto_con_sesion(cliente_admin, monkeypatch, caplog):
    monkeypatch.setattr(padron, "consorcio", _explotar)
    with caplog.at_level(logging.ERROR, logger="eliseo.web.app"):
        r = cliente_admin.get("/edificios/R4520")
    assert r.status_code == 500
    assert TEXTO_500 in r.text
    assert "<html" in r.text
    assert 'class="c-app-header"' in r.text  # layout app: hay sesión
    id_error = _id_error(r.text)
    assert any(id_error in registro.getMessage() and registro.exc_info for registro in caplog.records)


def test_vc115_error_no_previsto_sin_sesion(app_con_falla_publica, cliente, caplog):
    with caplog.at_level(logging.ERROR, logger="eliseo.web.app"):
        r = cliente.get("/_prueba/falla-publica")
    assert r.status_code == 500
    assert TEXTO_500 in r.text
    assert 'class="c-app-header"' not in r.text  # layout público
    assert 'class="l-publico"' in r.text
    assert any(_id_error(r.text) in registro.getMessage() for registro in caplog.records)


def test_vc116_error_no_previsto_en_htmx(cliente_admin, monkeypatch):
    monkeypatch.setattr(padron, "consorcio", _explotar)
    r = cliente_admin.get("/edificios/R4520", headers={"HX-Request": "true"})
    assert r.status_code == 500
    assert "<html" not in r.text
    assert r.text == ""  # nada para reemplazar: el fragmento anterior queda en pantalla
    assert json.loads(r.headers["HX-Trigger"]) == {"toast": {"mensaje": TEXTO_500}}


def test_vc116_htmx_no_reemplaza_con_5xx_y_si_con_422():
    from eliseo.web.app import DIR_STATIC

    js = (DIR_STATIC / "js" / "app.js").read_text(encoding="utf-8")
    assert '{ code: "422", swap: true' in js
    assert '{ code: "[45]..", swap: false' in js
    assert js.index('"422"') < js.index('"[45].."')


@pytest.mark.parametrize("con_sesion", [False, True])
def test_vc010_ruta_inexistente_da_no_existe(con_sesion, cliente, cliente_admin):
    c = cliente_admin if con_sesion else cliente
    r1 = c.get("/no-existe-esta-ruta")
    r2 = c.get("/tampoco/esta")
    assert r1.status_code == r2.status_code == 404
    assert "No existe" in r1.text
    assert r1.text == r2.text
    assert ('class="c-app-header"' in r1.text) is con_sesion
