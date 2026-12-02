"""Ingreso y salida (spec panel-web, VC-001 a VC-005)."""
import re

from eliseo.web.sesion import COOKIE

ERROR = "Email o contraseña incorrectos"


def test_vc001_sin_sesion_redirige_al_ingreso(cliente):
    r = cliente.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/ingreso"

    r = cliente.get("/", headers={"HX-Request": "true"}, follow_redirects=False)
    assert r.status_code == 204
    assert r.headers["HX-Redirect"] == "/ingreso"


def test_vc001_ingreso_y_estaticos_no_piden_sesion(cliente):
    assert cliente.get("/ingreso").status_code == 200
    assert cliente.get("/static/css/tokens.css").status_code == 200
    assert cliente.get("/static/js/htmx.min.js").status_code == 200


def test_vc002_ingreso_correcto_redirige_a_la_bandeja(cliente, ingresar):
    r = ingresar(cliente)
    assert r.status_code == 303
    assert r.headers["location"] == "/"
    assert cliente.cookies.get(COOKIE)

    r = cliente.get("/")
    assert r.status_code == 200
    # La bandeja de Rivadavia 4520: selector, franja de resumen, lista, hueco del corte y detalle.
    assert 'class="c-app-header"' in r.text
    assert 'class="c-building-picker__nombre">Consorcio Rivadavia 4520<' in r.text
    assert "Laura Méndez" in r.text
    assert 'class="p-bandeja" id="bandeja"' in r.text
    assert 'class="c-summary-band"' in r.text and 'id="bandeja-filas"' in r.text and 'id="bandeja-detalle"' in r.text
    assert 'class="c-section-header__titulo">Consorcio Rivadavia 4520<' in r.text.split('id="bandeja-corte"', 1)[1]


def test_vc002_con_sesion_el_ingreso_va_a_la_bandeja(cliente_admin):
    r = cliente_admin.get("/ingreso", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/"


def _valor_input(html: str, nombre: str) -> str | None:
    m = re.search(rf'<input[^>]*name="{nombre}"[^>]*>', html)
    assert m, f"no está el campo {nombre}"
    valor = re.search(r'value="([^"]*)"', m.group(0))
    return valor.group(1) if valor else None


def test_vc003_credenciales_invalidas(fabrica_clientes, ingresar):
    respuestas = []
    for email, password in [("admin@demo.eliseo.test", "otra-clave"), ("nadie@demo.eliseo.test", "eliseo-demo")]:
        c = fabrica_clientes()
        r = ingresar(c, email=email, password=password)
        assert r.status_code == 200
        assert ERROR in r.text
        assert _valor_input(r.text, "email") == email
        assert _valor_input(r.text, "password") in (None, "")
        assert "set-cookie" not in r.headers
        assert not c.cookies.get(COOKIE)
        respuestas.append(r.text.replace(email, "EMAIL"))
    # El mismo texto en los dos casos: no dice qué falló.
    assert respuestas[0] == respuestas[1]


def test_vc004_salir_borra_la_sesion(cliente_admin, fabrica_clientes, post_csrf):
    cookie_anterior = cliente_admin.cookies.get(COOKIE)
    r = post_csrf(cliente_admin, "/salir", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/ingreso"
    assert not cliente_admin.cookies.get(COOKIE)

    # Volver con la cookie de antes: ya no sirve.
    otro = fabrica_clientes()
    otro.cookies.set(COOKIE, cookie_anterior)
    r = otro.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/ingreso"


def test_vc004_las_paginas_autenticadas_no_se_guardan_en_cache(cliente_admin):
    assert cliente_admin.get("/").headers["Cache-Control"] == "no-store"


def test_vc004_salir_desde_htmx(cliente_admin, post_csrf):
    r = post_csrf(cliente_admin, "/salir", headers={"HX-Request": "true"}, follow_redirects=False)
    assert r.status_code == 204
    assert r.headers["HX-Redirect"] == "/ingreso"
    assert cliente_admin.get("/", follow_redirects=False).status_code == 303


def test_vc004_salir_sin_token_no_cierra_la_sesion(cliente_admin):
    r = cliente_admin.post("/salir", follow_redirects=False)
    assert r.status_code == 403
    assert cliente_admin.get("/", follow_redirects=False).status_code == 200


def test_vc005_cuenta_borrada(cliente_admin, conn, datos_sesion):
    admin_id = datos_sesion(cliente_admin)["admin_id"]
    conn.execute("DELETE FROM administradores WHERE admin_id = ?", (admin_id,))

    r = cliente_admin.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/ingreso"
    assert f"{COOKIE}=null" in r.headers["set-cookie"]
    assert not cliente_admin.cookies.get(COOKIE)


# ------------------------------------------------------------------ infraestructura que usan las iteraciones siguientes

def test_csrf_por_encabezado(cliente_admin, datos_sesion):
    token = datos_sesion(cliente_admin)["csrf"]
    r = cliente_admin.post("/salir", headers={"X-CSRF-Token": token, "HX-Request": "true"})
    assert r.status_code == 204


def test_csrf_equivocado_da_403(cliente_admin):
    r = cliente_admin.post("/salir", data={"csrf_token": "otro"}, follow_redirects=False)
    assert r.status_code == 403
    assert "La página venció." in r.text


def test_el_layout_trae_el_token_para_htmx(cliente_admin, datos_sesion):
    html = cliente_admin.get("/").text
    assert f'<meta name="csrf-token" content="{datos_sesion(cliente_admin)["csrf"]}">' in html


def test_navegacion_simulador_solo_en_demo(cliente_admin, monkeypatch):
    assert 'href="/simulador"' not in cliente_admin.get("/").text
    monkeypatch.setenv("ELISEO_DEMO", "1")
    assert 'href="/simulador"' in cliente_admin.get("/").text


def test_toast_despues_de_una_redireccion(app_web, cliente_admin, post_csrf):
    from fastapi import Depends, Request
    from starlette.responses import RedirectResponse

    from eliseo.web.sesion import sesion_actual, toast_despues

    def accion(request: Request, _=Depends(sesion_actual)):
        toast_despues(request, "Edificio creado.")
        return RedirectResponse("/", status_code=303)

    app_web.add_api_route("/_prueba/accion", accion, methods=["POST"])
    r = post_csrf(cliente_admin, "/_prueba/accion")  # sigue la redirección
    assert r.status_code == 200
    assert '<p class="c-toast__item">Edificio creado.</p>' in r.text
    assert "Edificio creado." not in cliente_admin.get("/").text  # un solo uso


def test_fragmento_con_hx_request(cliente_admin, cliente):
    r = cliente_admin.get("/", headers={"HX-Request": "true"})
    assert r.status_code == 200
    assert "<html" not in r.text and 'class="p-bandeja"' in r.text
    r = cliente.get("/ingreso", headers={"HX-Request": "true"})
    assert "<html" not in r.text and 'class="p-ingreso"' in r.text
