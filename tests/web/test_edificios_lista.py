"""Lista de edificios (spec panel-web FR-075, FR-076): VC-075 y VC-076."""
import re


def _tarjetas(html: str) -> list[dict]:
    tarjetas = []
    for bloque in html.split('<div class="c-building-card">')[1:]:
        tarjetas.append({
            "href": re.search(r'href="([^"]+)"', bloque).group(1),
            "nombre": re.search(r'c-building-card__nombre">([^<]*)<', bloque).group(1),
            "direccion": re.search(r'c-building-card__direccion">([^<]*)<', bloque).group(1),
            "detalle": re.search(r'c-building-card__detalle">([^<]*)<', bloque).group(1),
            "pisos": bloque.split("c-building-card__textos")[0].count('class="c-building-elevation__piso'),
            "huecos": bloque.split("c-building-card__textos")[0].count("c-building-elevation__piso--hueco"),
            "columnas": re.search(r"--columnas: (\d+)", bloque).group(1),
        })
    return tarjetas


def test_vc075_una_tarjeta_por_edificio_activo(edificios_extra, cliente_admin):
    r = cliente_admin.get("/edificios")
    assert r.status_code == 200
    assert 'class="p-edificios"' in r.text
    tarjetas = _tarjetas(r.text)
    assert [(t["nombre"], t["direccion"], t["detalle"]) for t in tarjetas] == [
        ("Consorcio Acoyte 455", "Acoyte 455, CABA", "3 unidades · 1 vecino en el padrón"),
        ("Consorcio Corrientes 1200", "Av. Corrientes 1200, CABA", "8 unidades · 2 vecinos en el padrón"),
        ("Consorcio Rivadavia 4520", "Rivadavia 4520, CABA", "12 unidades · 12 vecinos en el padrón"),
    ]
    assert "Avenida de Mayo" not in r.text.split('<main id="contenido"', 1)[1]
    # El botón "Nuevo edificio" a la derecha del título.
    assert re.search(r'<a class="c-button c-button--primary" href="/edificios/nuevo"[^>]*>\s*'
                     r'<span class="c-button__texto">Nuevo edificio</span>', r.text)


def test_vc075_miniatura_por_pisos_y_deptos(edificios_extra, cliente_admin):
    acoyte, corrientes, rivadavia = _tarjetas(cliente_admin.get("/edificios").text)
    # Acoyte: 2 pisos × A, B con 2°B faltante → 4 posiciones, 1 hueco.
    assert (acoyte["columnas"], acoyte["pisos"], acoyte["huecos"]) == ("2", 4, 1)
    assert (corrientes["columnas"], corrientes["pisos"], corrientes["huecos"]) == ("2", 8, 0)
    assert (rivadavia["columnas"], rivadavia["pisos"], rivadavia["huecos"]) == ("2", 12, 0)
    assert 'class="c-building-elevation c-building-elevation--compact"' in cliente_admin.get("/edificios").text


def test_vc075_con_htmx_es_fragmento(edificios_extra, cliente_admin):
    r = cliente_admin.get("/edificios", headers={"HX-Request": "true"})
    assert r.status_code == 200
    assert "<html" not in r.text and 'class="p-edificios"' in r.text


def test_vc075_sin_edificios_la_pagina_abre(edificios_extra, fabrica_clientes, ingresar):
    c = fabrica_clientes()
    ingresar(c, *edificios_extra["CUENTA_VACIA"])
    r = c.get("/edificios")
    assert r.status_code == 200
    assert 'class="c-building-card"' not in r.text
    assert 'href="/edificios/nuevo"' in r.text


def test_vc076_activar_una_tarjeta_abre_la_ficha_y_activa_el_edificio(edificios_extra, cliente_admin, picker,
                                                                       edificio_en_sesion):
    actual, _ = picker
    tarjetas = _tarjetas(cliente_admin.get("/edificios").text)
    corrientes = next(t for t in tarjetas if t["nombre"] == "Consorcio Corrientes 1200")
    assert corrientes["href"] == f"/edificios/{edificios_extra['CORRIENTES']}"
    r = cliente_admin.get(corrientes["href"])
    assert r.status_code == 200
    assert 'class="p-edificio"' in r.text
    assert actual(r.text) == "Consorcio Corrientes 1200"
    assert edificio_en_sesion(cliente_admin) == edificios_extra["CORRIENTES"]


def test_grilla_del_corte():
    from eliseo.web.corte import grilla

    us = [{"piso": 1, "depto": "B"}, {"piso": 2, "depto": "A"}, {"piso": 1, "depto": "A"}, {"piso": 0, "depto": "A"}]
    g = grilla(us)
    assert g["deptos"] == ["A", "B"]
    assert [f["piso"] for f in g["filas"]] == [2, 1, 0]
    assert g["filas"][0]["celdas"] == [us[1], None]
    assert g["filas"][1]["celdas"] == [us[2], us[0]]
    assert grilla([]) == {"deptos": [], "filas": []}
