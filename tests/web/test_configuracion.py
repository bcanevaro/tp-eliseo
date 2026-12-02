"""Configuración (spec panel-web FR-105, FR-106): VC-105 y VC-106 (y VC-137 para "Cerrar sesión")."""
import hashlib
import re
from pathlib import Path

PATRON_COMANDO = re.compile(r"/admin ([A-Z0-9]{8})<")


def _vincular_chat_demo():
    from eliseo import cuentas
    from scripts.seed_db import cuenta_demo

    sesion = cuentas.autenticar(*cuenta_demo())
    assert cuentas.vincular_chat_avisos(cuentas.generar_codigo_avisos(sesion), "chat-avisos-1")


def _cuenta_y_cerrar_sesion(html: str):
    assert "Laura Méndez" in html
    assert "admin@demo.eliseo.test" in html
    assert "Administración Méndez" in html
    assert 'class="c-definition-list"' in html
    # "Cerrar sesión": POST /salir con la variante destructive (BR-041, VC-137).
    form = re.search(r'<form class="p-configuracion__salir" method="post" action="/salir">(.*?)</form>', html, re.S)
    assert form, "falta el formulario de Cerrar sesión"
    assert 'name="csrf_token"' in form.group(1)
    assert re.search(r'class="c-button c-button--destructive" type="submit">\s*'
                     r'<span class="c-button__texto">Cerrar sesión</span>', form.group(1))


def test_vc105_sin_chat_vinculado(cliente_admin):
    r = cliente_admin.get("/configuracion")
    assert r.status_code == 200
    assert 'class="p-configuracion"' in r.text
    assert "Sin vincular" in r.text
    assert "Vincular chat de avisos" in r.text and "Cambiar de chat" not in r.text
    _cuenta_y_cerrar_sesion(r.text)
    assert 'aria-current="page"' in r.text.split('class="c-app-header__cuenta"', 1)[1].split("</a>", 1)[0]


def test_vc105_con_chat_vinculado(cliente_admin):
    _vincular_chat_demo()
    r = cliente_admin.get("/configuracion")
    assert "Vinculado" in r.text
    assert "Cambiar de chat" in r.text and "Vincular chat de avisos" not in r.text
    _cuenta_y_cerrar_sesion(r.text)


def test_vc105_cerrar_sesion_sale(cliente_admin, post_csrf):
    r = post_csrf(cliente_admin, "/salir", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/ingreso"
    assert cliente_admin.get("/configuracion", follow_redirects=False).status_code == 303


def _codigos_sin_usar(conn):
    return [f["codigo_hash"] for f in conn.execute(
        "SELECT codigo_hash FROM codigos_vinculacion WHERE administracion_id = 'administracion-mendez' AND usado = 0")]


def test_vc106_generar_codigo(cliente_admin, post_csrf, conn):
    antes = _codigos_sin_usar(conn)
    r = post_csrf(cliente_admin, "/configuracion/codigo-avisos")
    assert r.status_code == 200
    assert "<html" in r.text  # sin HTMX: la página entera
    m = PATRON_COMANDO.search(r.text)
    assert m, "no aparece /admin <código>"
    codigo = m.group(1)
    assert not set(codigo) & set("0O1I")
    assert "El código sirve una sola vez y vence a los 15 minutos." in r.text
    assert 'class="c-code-box"' in r.text
    nuevos = set(_codigos_sin_usar(conn)) - set(antes)
    assert nuevos == {hashlib.sha256(codigo.encode()).hexdigest()}


def test_vc106_con_htmx_devuelve_solo_el_codigo(cliente_admin, post_csrf):
    pagina = cliente_admin.get("/configuracion").text
    assert 'hx-post="/configuracion/codigo-avisos"' in pagina and 'hx-target="#codigo-avisos"' in pagina
    assert 'id="codigo-avisos"' in pagina
    r = post_csrf(cliente_admin, "/configuracion/codigo-avisos", headers={"HX-Request": "true"})
    assert r.status_code == 200
    assert "<html" not in r.text
    assert 'id="codigo-avisos"' in r.text
    assert PATRON_COMANDO.search(r.text)


def test_vc106_sin_csrf_no_genera(cliente_admin, conn):
    antes = _codigos_sin_usar(conn)
    r = cliente_admin.post("/configuracion/codigo-avisos")
    assert r.status_code == 403
    assert _codigos_sin_usar(conn) == antes


def test_vc106_el_codigo_se_selecciona_con_un_clic():
    css = (Path(__file__).resolve().parents[2] / "eliseo" / "web" / "static" / "css" / "components"
           / "code_box.css").read_text(encoding="utf-8")
    assert "user-select: all" in css
