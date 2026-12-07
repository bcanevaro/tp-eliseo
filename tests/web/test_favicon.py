"""Favicon del panel: el <head> lo apunta (SVG, ICO y el ícono del iPhone) y /favicon.ico responde sin
sesión, porque los navegadores lo piden por su cuenta."""


def test_head_apunta_al_favicon(cliente, cliente_admin):
    for r in (cliente.get("/ingreso"), cliente_admin.get("/")):
        assert '<link rel="icon" href="/static/img/favicon.svg" type="image/svg+xml">' in r.text
        assert '<link rel="icon" href="/favicon.ico" sizes="48x48">' in r.text
        assert '<link rel="apple-touch-icon" href="/static/img/apple-touch-icon.png">' in r.text


def test_los_archivos_se_sirven_sin_sesion(cliente):
    r = cliente.get("/favicon.ico", follow_redirects=False)
    assert r.status_code == 200 and r.headers["content-type"] == "image/x-icon"
    assert r.content[:4] == b"\x00\x00\x01\x00"   # cabecera de un .ico
    assert r.headers["cache-control"] == "public, max-age=86400"
    svg = cliente.get("/static/img/favicon.svg")
    assert svg.status_code == 200 and "<svg" in svg.text and "#6d35e8" in svg.text
    png = cliente.get("/static/img/apple-touch-icon.png")
    assert png.status_code == 200 and png.content[:8] == b"\x89PNG\r\n\x1a\n"
