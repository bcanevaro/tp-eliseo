"""Sección Edificios (spec panel-web FR-075, FR-076): con un edificio activo, /edificios abre su ficha;
sin edificios, la página invita a cargar el primero."""
import re


def test_edificios_redirige_a_la_ficha_del_activo(edificios_extra, cliente_admin, edificio_en_sesion):
    cliente_admin.get("/")
    activo = edificio_en_sesion(cliente_admin)
    r = cliente_admin.get("/edificios", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/edificios/{activo}"


def test_edificios_con_htmx_responde_hx_redirect(edificios_extra, cliente_admin, edificio_en_sesion):
    cliente_admin.get("/")
    r = cliente_admin.get("/edificios", headers={"HX-Request": "true"}, follow_redirects=False)
    assert r.status_code == 204 and r.headers["HX-Redirect"] == f"/edificios/{edificio_en_sesion(cliente_admin)}"


def test_la_pestana_edificio_apunta_a_la_ficha_del_activo(edificios_extra, cliente_admin, edificio_en_sesion):
    html = cliente_admin.get("/vecinos").text
    activo = edificio_en_sesion(cliente_admin)
    assert re.search(rf'c-nav-pills__item[^"]*" href="/edificios/{activo}"[^>]*>Edificio<', html)
    # El botón de alta de edificio, al lado del selector.
    assert re.search(r'<a class="c-icon-button[^"]*" href="/edificios/nuevo" aria-label="Nuevo edificio"', html)


def test_sin_edificios_la_pagina_abre(edificios_extra, fabrica_clientes, ingresar):
    c = fabrica_clientes()
    ingresar(c, *edificios_extra["CUENTA_VACIA"])
    r = c.get("/edificios")
    assert r.status_code == 200
    assert 'class="p-edificios"' in r.text
    assert "Todavía no hay edificios" in r.text
    assert 'href="/edificios/nuevo"' in r.text


def test_grilla_del_corte():
    from eliseo.web.corte import grilla

    us = [{"piso": 1, "depto": "B"}, {"piso": 2, "depto": "A"}, {"piso": 1, "depto": "A"}, {"piso": 0, "depto": "A"}]
    g = grilla(us)
    assert g["deptos"] == ["A", "B"]
    assert [f["piso"] for f in g["filas"]] == [2, 1, 0]
    assert g["filas"][0]["celdas"] == [us[1], None]
    assert g["filas"][1]["celdas"] == [us[2], us[0]]
    assert grilla([]) == {"deptos": [], "filas": []}
