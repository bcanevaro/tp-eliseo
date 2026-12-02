"""Bandeja (spec panel-web FR-020 a FR-029): VC-020 a VC-027, más BR-003 para sus fragmentos.

La fixture `bandeja_demo` siembra un elemento de cada grupo en Rivadavia 4520; sin ella, la bandeja
de la siembra de demo está vacía. VC-025 verifica acá el detalle y la URL; la celda `selected` del
corte llega con el corte, en la iteración 4 (tests/web/test_corte.py).
"""
import re

HX = {"HX-Request": "true"}
ORDEN = ["URGENCIA", "PENDIENTE", "SIN_FUENTE", "HABLAR", "INCOMPLETO"]
GRUPOS = ["urgencias", "pendientes", "sin_fuente", "hablar", "incompletos"]


def _contadores(html: str) -> list[tuple[str, str, bool]]:
    """(href, cantidad, activo) de cada filter_tile, en orden."""
    return [(href, n, bool(activo)) for href, activo, n in re.findall(
        r'<a class="c-filter-tile(?: c-filter-tile--active)?" href="([^"]*)"( aria-current="true")?[^>]*>\s*'
        r'<span class="c-filter-tile__cantidad">(\d+)</span>', html)]


def _lista(html: str) -> str:
    inicio = html.index('id="bandeja-filas"')
    return html[inicio:html.index("</section>", inicio)]


def _sin_chat():
    from eliseo import cuentas
    from scripts.seed_db import cuenta_demo

    assert not cuentas.chat_avisos(cuentas.autenticar(*cuenta_demo()).administracion_id)


def _vincular_chat():
    from eliseo import cuentas
    from scripts.seed_db import cuenta_demo

    sesion = cuentas.autenticar(*cuenta_demo())
    assert cuentas.vincular_chat_avisos(cuentas.generar_codigo_avisos(sesion), "chat-avisos-1")


def test_item_trae_la_unidad(bandeja_demo):
    """§7.4: servicio.Item.unidad_id, la unidad del caso o de la derivación."""
    from eliseo.panel import servicio
    from tests.cuentas_demo import sesion_demo

    grupos = servicio.bandeja(sesion_demo(), "R4520")
    assert [i.unidad_id for g, _ in servicio.GRUPOS for i in grupos[g]] == [
        "R4520-2A", "R4520-4B", "R4520-6A", "R4520-3A", "R4520-1B"]


def test_vc020_orden_de_los_grupos_y_contadores(cliente_admin, bandeja_demo, bandeja_html):
    filas, _, _ = bandeja_html
    r = cliente_admin.get("/")
    assert r.status_code == 200
    assert filas(r.text) == [bandeja_demo[k] for k in ORDEN]
    # FR-022: un contador por grupo, cada uno con 1; ninguno activo.
    assert _contadores(r.text) == [(f"/?grupo={g}", "1", False) for g in GRUPOS]
    assert "5 cosas esperan una persona" in r.text
    # FR-020: franja, lista, corte (hueco hasta la iteración 4) y detalle.
    for pieza in ('class="c-summary-band"', 'id="bandeja-lista"', 'id="bandeja-corte"', 'id="bandeja-detalle"'):
        assert pieza in r.text
    # Cada fila con su badge y su unidad.
    lista = _lista(r.text)
    for badge, unidad in [("urgente", "2°A"), ("pendiente", "4°B"), ("consulta", "6°A"), ("persona", "3°A"),
                          ("incompleto", "1°B")]:
        assert f'class="c-badge c-badge--{badge} c-badge--sm"' in lista
        assert f">{unidad}</span>" in lista


def test_vc021_filtrar_por_un_grupo(cliente_admin, bandeja_demo, bandeja_html):
    filas, _, _ = bandeja_html
    r = cliente_admin.get("/?grupo=urgencias")
    assert filas(r.text) == [bandeja_demo["URGENCIA"]]
    contadores = _contadores(r.text)
    # El contador activo queda marcado y activarlo de nuevo vuelve a todos ("/").
    assert contadores[0] == ("/", "1", True)
    assert all(not activo for _, _, activo in contadores[1:])
    assert "Solo urgencias" in r.text
    assert re.search(r'<a class="c-button c-button--secondary" href="/"><span class="c-button__texto">Ver todo</span>',
                     r.text)

    r = cliente_admin.get("/")
    assert filas(r.text) == [bandeja_demo[k] for k in ORDEN]
    assert ">Ver todo<" not in r.text
    # Un grupo desconocido no filtra.
    assert filas(cliente_admin.get("/?grupo=otro").text) == [bandeja_demo[k] for k in ORDEN]


def test_vc021_filtro_con_htmx_devuelve_la_bandeja_sin_layout(cliente_admin, bandeja_demo, bandeja_html):
    filas, _, _ = bandeja_html
    r = cliente_admin.get("/?grupo=hablar", headers=HX)
    assert r.status_code == 200
    assert "<html" not in r.text and r.text.lstrip().startswith('<div class="p-bandeja" id="bandeja">')
    assert filas(r.text) == [bandeja_demo["HABLAR"]]
    # Los contadores piden la página con HTMX y reemplazan #bandeja.
    assert 'hx-target="#bandeja" hx-swap="outerHTML" hx-push-url="true" hx-get="/?grupo=urgencias"' in r.text


def test_vc022_grupo_vacio_nada_pendiente(cliente_admin, bandeja_html):
    filas, _, detalle = bandeja_html
    r = cliente_admin.get("/?grupo=urgencias")
    assert r.status_code == 200
    assert filas(r.text) == []
    assert 'class="c-empty-state__titulo">Nada pendiente<' in _lista(r.text)


def test_vc023_aviso_sin_chat_de_avisos(cliente_admin, bandeja_demo):
    _sin_chat()
    r = cliente_admin.get("/")
    aviso = re.search(r'<div class="c-alert c-alert--warning".*?</div>\s*</div>', r.text, re.S)
    assert aviso and "chat de avisos" in aviso.group(0)
    assert '<a class="c-alert__accion" href="/configuracion">' in aviso.group(0)

    _vincular_chat()
    assert "c-alert--warning" not in cliente_admin.get("/").text


def test_vc023_sin_urgencias_no_hay_aviso(cliente_admin, bandeja_demo, post_csrf):
    post_csrf(cliente_admin, f"/derivaciones/{bandeja_demo['URGENCIA_ID']}/descartar", follow_redirects=False)
    assert "c-alert--warning" not in cliente_admin.get("/").text


def test_vc024_refresco_cada_30s_con_la_pestana_visible(cliente_admin, bandeja_demo, bandeja_html):
    filas, fila_elegida, _ = bandeja_html
    sel = bandeja_demo["HABLAR"]
    r = cliente_admin.get(f"/?grupo=hablar&sel={sel}")
    disparador = re.search(r'<div class="p-bandeja__refresco" ([^>]*)>', r.text)
    assert disparador, "falta el disparador del refresco"
    attrs = disparador.group(1)
    assert "hx-trigger=\"every 30s [document.visibilityState === 'visible']\"" in attrs
    assert f'hx-get="/bandeja/lista?grupo=hablar&amp;sel={sel}"' in attrs
    assert 'hx-target="#bandeja-filas"' in attrs and 'hx-swap="innerHTML"' in attrs

    # El pedido del refresco conserva el filtro y la selección, y trae los contadores fuera de banda.
    r = cliente_admin.get(f"/bandeja/lista?grupo=hablar&sel={sel}", headers=HX)
    assert r.status_code == 200 and "<html" not in r.text
    assert filas(r.text) == [sel] and fila_elegida(r.text) == sel
    assert f'hx-get="/bandeja/lista?grupo=hablar&amp;sel={sel}"' in r.text
    assert '<div class="p-bandeja__resumen" id="bandeja-resumen" hx-swap-oob="true">' in r.text
    assert 'id="bandeja-detalle"' not in r.text


def test_vc024_sin_sel_el_refresco_conserva_el_primero(cliente_admin, bandeja_demo):
    r = cliente_admin.get("/")
    assert f'hx-get="/bandeja/lista?sel={bandeja_demo["URGENCIA"]}"' in r.text


def test_vc025_elegir_un_elemento(cliente_admin, bandeja_demo, bandeja_html):
    filas, fila_elegida, detalle = bandeja_html
    sel = bandeja_demo["SIN_FUENTE"]
    # La fila pide solo el detalle y cambia la URL a /?sel=<tipo>-<id>.
    r = cliente_admin.get("/")
    fila = re.search(rf'<a class="c-inbox-row" href="/\?sel={sel}"[^>]*>', r.text).group(0)
    assert f'hx-get="/bandeja/detalle?sel={sel}"' in fila
    assert 'hx-target="#bandeja-detalle"' in fila and f'hx-push-url="/?sel={sel}"' in fila

    r = cliente_admin.get(f"/bandeja/detalle?sel={sel}", headers=HX)
    assert r.status_code == 200 and "<html" not in r.text
    assert r.text.lstrip().startswith('<div class="p-bandeja__detalle" id="bandeja-detalle">')
    assert "balcón" in detalle(r.text)
    # Fuera de banda: las filas con la selección nueva (solo el contenido, se conserva el scroll).
    assert '<div id="bandeja-filas" hx-swap-oob="innerHTML">' in r.text
    assert fila_elegida(r.text) == sel
    assert f'hx-get="/bandeja/lista?sel={sel}"' in r.text


def test_vc025_fragmentos_sin_htmx_redirigen(cliente_admin, bandeja_demo):
    """BR-003 / VC-122: los GET de fragmento sin HX-Request van a la página equivalente."""
    r = cliente_admin.get("/bandeja/detalle?sel=caso-12", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/?sel=caso-12"
    r = cliente_admin.get("/bandeja/lista?grupo=hablar&sel=caso-12", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/?grupo=hablar&sel=caso-12"
    r = cliente_admin.get("/bandeja/lista", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"


def test_vc026_url_con_seleccion(cliente_admin, bandeja_demo, bandeja_html, post_csrf):
    filas, fila_elegida, detalle = bandeja_html
    sel, id_ = bandeja_demo["HABLAR"], bandeja_demo["HABLAR_ID"]
    r = cliente_admin.get(f"/?sel={sel}")
    assert r.status_code == 200
    assert fila_elegida(r.text) == sel
    assert "deuda de expensas" in detalle(r.text)

    post_csrf(cliente_admin, f"/derivaciones/{id_}/respuesta", {"texto": "Te llamamos mañana."}, follow_redirects=False)
    r = cliente_admin.get(f"/?sel={sel}")
    assert r.status_code == 200
    assert sel not in filas(r.text) and fila_elegida(r.text) is None
    assert "Elegí un elemento de la bandeja." in detalle(r.text)
    # Una sel con otro formato tampoco falla.
    r = cliente_admin.get("/?sel=cualquier-cosa")
    assert r.status_code == 200 and fila_elegida(r.text) is None


def test_vc026_sel_de_otro_grupo_sigue_elegida(cliente_admin, bandeja_demo, bandeja_html):
    """FR-028: si sigue pendiente, se muestra aunque el filtro sea de otro grupo."""
    _, _, detalle = bandeja_html
    r = cliente_admin.get(f"/?grupo=urgencias&sel={bandeja_demo['INCOMPLETO']}")
    assert "ascensor" in detalle(r.text)


def test_vc027_sin_sel_queda_elegido_el_primero(cliente_admin, bandeja_demo, bandeja_html):
    _, fila_elegida, detalle = bandeja_html
    r = cliente_admin.get("/")
    assert fila_elegida(r.text) == bandeja_demo["URGENCIA"]
    assert "olor a gas" in detalle(r.text)
    # Con un filtro, el primero del filtro.
    r = cliente_admin.get("/?grupo=pendientes")
    assert fila_elegida(r.text) == bandeja_demo["PENDIENTE"]


def test_vc027_bandeja_vacia_nada_pendiente(cliente_admin, bandeja_html):
    filas, fila_elegida, detalle = bandeja_html
    r = cliente_admin.get("/")
    assert filas(r.text) == [] and fila_elegida(r.text) is None
    assert 'class="c-empty-state__titulo">Nada pendiente<' in detalle(r.text)
    assert "Nada pendiente" in r.text.split('class="c-summary-band__titular">', 1)[1].split("<", 1)[0]


def test_bandeja_de_otro_edificio_activo(cliente_admin, edificios_extra, bandeja_demo, post_csrf, bandeja_html):
    """La bandeja es la del edificio activo: con Acoyte 455 (primero por nombre) está vacía."""
    filas, _, _ = bandeja_html
    assert filas(cliente_admin.get("/").text) == []
    post_csrf(cliente_admin, "/edificio-activo", {"consorcio_id": "R4520", "origen": "/"}, follow_redirects=False)
    assert len(filas(cliente_admin.get("/").text)) == 5
