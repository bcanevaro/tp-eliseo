"""Edificio activo (spec panel-web FR-006 a FR-011, BR-002): VC-006 a VC-011."""
import pytest

NOMBRES_MENDEZ = ["Consorcio Acoyte 455", "Consorcio Corrientes 1200", "Consorcio Rivadavia 4520"]


def _cambiar(c, post_csrf, consorcio_id, origen, **kw):
    return post_csrf(c, "/edificio-activo", {"consorcio_id": consorcio_id, "origen": origen},
                     follow_redirects=False, **kw)


# ------------------------------------------------------------------ VC-006 (FR-006)

def test_vc006_selector_con_los_edificios_de_la_administracion(edificios_extra, cliente_admin, picker):
    _, opciones = picker
    r = cliente_admin.get("/")
    assert r.status_code == 200
    assert opciones(r.text) == NOMBRES_MENDEZ  # por nombre, sin Avenida de Mayo 900 (Pereyra)
    assert 'class="c-building-picker"' in r.text
    for pagina in ("/edificios", "/consumo", "/configuracion", "/vecinos"):
        assert opciones(cliente_admin.get(pagina).text) == NOMBRES_MENDEZ, pagina


def test_vc006_la_otra_administracion_ve_solo_lo_suyo(edificios_extra, fabrica_clientes, ingresar, picker):
    _, opciones = picker
    c = fabrica_clientes()
    assert ingresar(c, *edificios_extra["CUENTA_PEREYRA"]).status_code == 303
    assert opciones(c.get("/").text) == ["Consorcio Avenida de Mayo 900"]


def test_vc006_selector_marca_el_activo_y_lleva_csrf_y_origen(edificios_extra, cliente_admin):
    html = cliente_admin.get("/vecinos").text
    assert 'aria-haspopup="listbox"' in html and 'role="listbox"' in html
    assert html.count('aria-selected="true"') == 1
    assert 'name="origen" value="/vecinos"' in html
    assert 'name="csrf_token"' in html


# ------------------------------------------------------------------ VC-007 (FR-007, BR-002)

def test_vc007_desde_vecinos_recarga_vecinos(edificios_extra, cliente_admin, post_csrf, picker,
                                              edificio_en_sesion):
    actual, _ = picker
    r = _cambiar(cliente_admin, post_csrf, edificios_extra["CORRIENTES"], "/vecinos")
    assert r.status_code == 303 and r.headers["location"] == "/vecinos"
    assert edificio_en_sesion(cliente_admin) == edificios_extra["CORRIENTES"]
    assert actual(cliente_admin.get("/vecinos").text) == "Consorcio Corrientes 1200"


def test_vc007_desde_un_caso_va_a_la_bandeja(edificios_extra, cliente_admin, post_csrf):
    r = _cambiar(cliente_admin, post_csrf, edificios_extra["CORRIENTES"], "/casos/12")
    assert r.status_code == 303 and r.headers["location"] == "/"


def test_vc007_desde_una_ficha_va_a_la_ficha_del_elegido(edificios_extra, cliente_admin, post_csrf):
    r = _cambiar(cliente_admin, post_csrf, edificios_extra["CORRIENTES"], f"/edificios/{edificios_extra['ACOYTE']}")
    assert r.status_code == 303 and r.headers["location"] == f"/edificios/{edificios_extra['CORRIENTES']}"
    # /edificios/nuevo no es una ficha: se queda ahí.
    r = _cambiar(cliente_admin, post_csrf, edificios_extra["ACOYTE"], "/edificios/nuevo")
    assert r.headers["location"] == "/edificios/nuevo"


def test_vc007_edificio_de_otra_administracion_da_404_sin_cambiar(edificios_extra, cliente_admin, post_csrf,
                                                                    edificio_en_sesion):
    cliente_admin.get("/")
    antes = edificio_en_sesion(cliente_admin)
    for ajeno in (edificios_extra["AVENIDA"], "NO-EXISTE"):
        r = _cambiar(cliente_admin, post_csrf, ajeno, "/vecinos")
        assert r.status_code == 404
        assert "No existe" in r.text
        assert edificio_en_sesion(cliente_admin) == antes


def test_vc007_con_htmx_responde_hx_redirect(edificios_extra, cliente_admin, post_csrf):
    r = _cambiar(cliente_admin, post_csrf, edificios_extra["CORRIENTES"], "/documentos",
                 headers={"HX-Request": "true"})
    assert r.status_code == 204
    assert r.headers["HX-Redirect"] == "/documentos"


def test_vc007_origen_de_otro_sitio_va_a_la_bandeja(edificios_extra, cliente_admin, post_csrf):
    for origen in ("//otro.example/x", "https://otro.example/", "", "\\\\otro"):
        r = _cambiar(cliente_admin, post_csrf, edificios_extra["CORRIENTES"], origen)
        assert r.headers["location"] == "/", origen


def test_vc007_sin_csrf_no_cambia(edificios_extra, cliente_admin, edificio_en_sesion):
    cliente_admin.get("/")
    antes = edificio_en_sesion(cliente_admin)
    r = cliente_admin.post("/edificio-activo", data={"consorcio_id": edificios_extra["CORRIENTES"], "origen": "/"},
                           follow_redirects=False)
    assert r.status_code == 403
    assert edificio_en_sesion(cliente_admin) == antes


# ------------------------------------------------------------------ VC-008 (FR-008)

def test_vc008_sesion_nueva_activa_el_primero_por_nombre(edificios_extra, cliente_admin, picker, edificio_en_sesion):
    actual, _ = picker
    assert edificio_en_sesion(cliente_admin) is None  # recién ingresado, nada guardado
    assert actual(cliente_admin.get("/").text) == "Consorcio Acoyte 455"
    assert edificio_en_sesion(cliente_admin) == edificios_extra["ACOYTE"]


def test_vc008_reingresar_vuelve_al_primero(edificios_extra, cliente_admin, post_csrf, ingresar, picker):
    actual, _ = picker
    _cambiar(cliente_admin, post_csrf, edificios_extra["CORRIENTES"], "/")
    assert ingresar(cliente_admin).status_code == 303
    assert actual(cliente_admin.get("/").text) == "Consorcio Acoyte 455"


def test_vc008_sin_edificios_extra_es_rivadavia(cliente_admin, picker):
    actual, opciones = picker
    html = cliente_admin.get("/").text
    assert actual(html) == "Consorcio Rivadavia 4520"
    assert opciones(html) == ["Consorcio Rivadavia 4520"]


# ------------------------------------------------------------------ VC-009 (FR-009)

@pytest.fixture
def cliente_vacio(edificios_extra, fabrica_clientes, ingresar):
    c = fabrica_clientes()
    assert ingresar(c, *edificios_extra["CUENTA_VACIA"]).status_code == 303
    return c


@pytest.mark.parametrize("ruta", ["/", "/casos", "/vecinos", "/documentos", "/consumo"])
def test_vc009_sin_edificios_solo_bienvenida(cliente_vacio, ruta):
    r = cliente_vacio.get(ruta)
    assert r.status_code == 200
    assert 'class="p-bienvenida"' in r.text
    assert "Bienvenida" in r.text
    assert 'href="/edificios/nuevo"' in r.text
    # Ningún otro contenido: ni la página de la sección ni el selector de edificio.
    for otra in ('class="p-bandeja"', 'class="p-en-construccion"', 'class="c-building-picker"'):
        assert otra not in r.text
    contenido = r.text.split('<main id="contenido" class="l-app__main">', 1)[1].split("</main>", 1)[0]
    assert contenido.count('class="c-button c-button--') == 1


def test_vc009_bienvenida_con_htmx_es_fragmento(cliente_vacio):
    r = cliente_vacio.get("/casos", headers={"HX-Request": "true"})
    assert r.status_code == 200
    assert "<html" not in r.text and 'class="p-bienvenida"' in r.text


@pytest.mark.parametrize("ruta,raiz", [("/edificios", "p-edificios"), ("/configuracion", "p-configuracion"),
                                       ("/edificios/nuevo", "p-edificio-nuevo")])
def test_vc009_edificios_y_configuracion_abren_normal(cliente_vacio, ruta, raiz):
    r = cliente_vacio.get(ruta)
    assert r.status_code == 200
    assert f'class="{raiz}"' in r.text
    assert 'class="p-bienvenida"' not in r.text


# ------------------------------------------------------------------ VC-010 (FR-010)

def test_vc010_ficha_de_otra_administracion_o_inexistente(edificios_extra, cliente_admin, edificio_en_sesion):
    cliente_admin.get("/")
    antes = edificio_en_sesion(cliente_admin)
    ajena = cliente_admin.get(f"/edificios/{edificios_extra['AVENIDA']}")
    inexistente = cliente_admin.get("/edificios/NO-EXISTE")
    assert ajena.status_code == inexistente.status_code == 404
    assert "No existe" in ajena.text
    assert ajena.text == inexistente.text
    assert edificio_en_sesion(cliente_admin) == antes


# ------------------------------------------------------------------ VC-011 (FR-011)

def test_vc011_abrir_la_ficha_activa_su_edificio(edificios_extra, cliente_admin, post_csrf, picker,
                                                   edificio_en_sesion):
    actual, _ = picker
    _cambiar(cliente_admin, post_csrf, edificios_extra["RIVADAVIA"], "/")
    assert actual(cliente_admin.get("/").text) == "Consorcio Rivadavia 4520"

    r = cliente_admin.get(f"/edificios/{edificios_extra['CORRIENTES']}")
    assert r.status_code == 200
    assert actual(r.text) == "Consorcio Corrientes 1200"
    assert "Consorcio Corrientes 1200" in r.text.split('<main id="contenido"', 1)[1]
    assert edificio_en_sesion(cliente_admin) == edificios_extra["CORRIENTES"]
    # La página siguiente sigue con ese edificio y lista sus vecinos.
    html_vecinos = cliente_admin.get("/vecinos").text
    assert actual(html_vecinos) == "Consorcio Corrientes 1200"
    assert "Bruno Cáceres" in html_vecinos and "Carla Díaz" in html_vecinos


@pytest.fixture
def ruta_caso_de_prueba(app_web):
    """Hasta que exista GET /casos/{id} (iteración 5): una ruta que hace lo mismo que hará esa,
    leer el caso y llamar a `activar_edificio_de` con el `Caso`."""
    from fastapi import Depends, Request

    from eliseo.plataforma import escritura
    from eliseo.plataforma.db import get_conn
    from eliseo.web import sesion as ses
    from eliseo.web.plantillas import render

    def caso(request: Request, caso_id: int, sesion=Depends(ses.sesion_actual)):
        ses.activar_edificio_de(request, sesion, escritura.obtener_caso(get_conn(), caso_id))
        return render(request, "pages/bienvenida.html", {})

    app_web.add_api_route("/_prueba/casos/{caso_id}", caso, methods=["GET"])


def test_vc011_abrir_un_caso_activa_su_edificio(edificios_extra, ruta_caso_de_prueba, cliente_admin, post_csrf,
                                                 picker, edificio_en_sesion):
    actual, _ = picker
    _cambiar(cliente_admin, post_csrf, edificios_extra["RIVADAVIA"], "/")
    r = cliente_admin.get(f"/_prueba/casos/{edificios_extra['CASO_CORRIENTES']}")
    assert r.status_code == 200
    assert actual(r.text) == "Consorcio Corrientes 1200"
    assert edificio_en_sesion(cliente_admin) == edificios_extra["CORRIENTES"]
    assert actual(cliente_admin.get("/vecinos").text) == "Consorcio Corrientes 1200"


def test_vc011_un_caso_de_otra_administracion_no_cambia_nada(edificios_extra, ruta_caso_de_prueba,
                                                               fabrica_clientes, ingresar, edificio_en_sesion):
    c = fabrica_clientes()
    ingresar(c, *edificios_extra["CUENTA_PEREYRA"])
    c.get("/")
    antes = edificio_en_sesion(c)
    r = c.get(f"/_prueba/casos/{edificios_extra['CASO_CORRIENTES']}")
    assert r.status_code == 404
    assert edificio_en_sesion(c) == antes


# ------------------------------------------------------------------ las funciones de sesion.py

def test_destino_tras_cambio():
    from eliseo.web.sesion import destino_tras_cambio

    assert destino_tras_cambio("/vecinos", "B") == "/vecinos"
    assert destino_tras_cambio("/?grupo=urgencias&sel=caso-3", "B") == "/"
    assert destino_tras_cambio("/casos/12", "B") == "/"
    assert destino_tras_cambio("/casos", "B") == "/casos"
    assert destino_tras_cambio("/edificios/A", "B") == "/edificios/B"
    assert destino_tras_cambio("/edificios", "B") == "/edificios"
    assert destino_tras_cambio("/edificios/nuevo", "B") == "/edificios/nuevo"
    assert destino_tras_cambio(None, "B") == "/"
