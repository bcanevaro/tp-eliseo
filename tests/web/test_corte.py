"""Corte del edificio en la bandeja (spec panel-web §4.3, FR-030 a FR-038): VC-030 a VC-037,
más la parte del corte de VC-025 (celda `selected` sincronizada con la lista).

VC-038 (scroll horizontal en 375 px con >8 deptos) se verifica con Playwright en la iteración 12.
"""
from decimal import Decimal
import re

HX = {"HX-Request": "true"}


def _bloque_corte(html: str) -> str:
    inicio = html.index('id="bandeja-corte"')
    fin = html.find('id="bandeja-detalle"', inicio)
    return html[inicio:fin] if fin != -1 else html[inicio:]


def _celdas(html: str) -> list[dict]:
    """Extrae cada `<a class="c-unit-cell ...">` del corte con sus clases, href, aria-label y cuerpo."""
    patron = re.compile(
        r'<a class="(c-unit-cell[^"]*)"\s+href="([^"]*)"(?:\s+aria-label="([^"]*)")?([^>]*)>(.*?)</a>',
        re.S,
    )
    out = []
    for clases, href, aria, resto, cuerpo in patron.findall(_bloque_corte(html)):
        et = re.search(r'class="c-unit-cell__etiqueta">([^<]*)<', cuerpo)
        sub = re.search(r'class="c-unit-cell__subtitulo">([^<]*)<', cuerpo)
        cant = re.search(r'class="c-unit-cell__cantidad">([^<]*)<', cuerpo)
        out.append({
            "clases": clases.split(),
            "href": href.replace("&amp;", "&"),
            "aria": aria,
            "resto": resto,
            "etiqueta": et.group(1) if et else "",
            "subtitulo": sub.group(1) if sub else None,
            "cantidad": cant.group(1) if cant else None,
        })
    return out


def _celda(html: str, etiqueta: str) -> dict:
    return next(c for c in _celdas(html) if c["etiqueta"] == etiqueta)


def _alta_edificio_y_activar(cliente_admin, post_csrf, nombre: str, unidades_espec: list[tuple[int, str]]):
    from eliseo.panel import padron
    from eliseo.panel.padron import UnidadNueva
    from eliseo.plataforma.db import get_conn
    from tests.cuentas_demo import sesion_demo

    n = len(unidades_espec)
    base = (Decimal("1") / n).quantize(Decimal("0.0001"))
    resto = Decimal("1") - base * (n - 1)
    lista = [
        UnidadNueva(piso=p, depto=d, coeficiente=resto if i == n - 1 else base)
        for i, (p, d) in enumerate(unidades_espec)
    ]
    conn = get_conn()
    cid = padron.alta_consorcio(sesion_demo(), nombre, "Calle 123, CABA", "911", lista, conn=conn)
    r = post_csrf(cliente_admin, "/edificio-activo", {"consorcio_id": cid, "origen": "/"}, follow_redirects=False)
    assert r.status_code == 303
    return cid


def test_vc030_filas_descendentes_columnas_alfabeticas_y_hueco(cliente_admin, post_csrf):
    """VC-030: pisos 1–6 × A, B → 6 filas de 6° a 1° y columnas A, B; edificio sin 3°B → hueco no activable."""
    html = cliente_admin.get("/").text
    corte = _bloque_corte(html)
    etiquetas_fila = re.findall(r'class="c-building-elevation__piso-etiqueta">([^<]+)<', corte)
    assert etiquetas_fila == ["6°", "5°", "4°", "3°", "2°", "1°", "PB"]
    deptos = re.findall(r'class="c-building-elevation__depto">([^<]+)<', corte)
    assert deptos == ["A", "B"]
    assert [c["etiqueta"] for c in _celdas(html)] == [
        "6°A", "6°B", "5°A", "5°B", "4°A", "4°B", "3°A", "3°B", "2°A", "2°B", "1°A", "1°B",
    ]
    assert "c-building-elevation__hueco" not in corte

    # Edificio al que le falta 3°B: deja un hueco no activable en esa posición.
    _alta_edificio_y_activar(
        cliente_admin, post_csrf, "Consorcio Hueco 3B",
        [(1, "A"), (1, "B"), (2, "A"), (2, "B"), (3, "A")],
    )
    html_hueco = cliente_admin.get("/").text
    corte_hueco = _bloque_corte(html_hueco)
    # En la fila 3° hay 3°A y luego un hueco (<span>, no <a>).
    filas_celdas = re.findall(r'<div class="c-building-elevation__celdas">(.*?)</div>', corte_hueco, re.S)
    assert len(filas_celdas) == 3
    assert "3°A" in filas_celdas[0]
    assert '<span class="c-building-elevation__hueco" aria-hidden="true"></span>' in filas_celdas[0]
    assert "3°B" not in filas_celdas[0]
    assert len(_celdas(html_hueco)) == 5


def test_vc031_pb_con_y_sin_unidades_en_piso_0(cliente_admin, post_csrf):
    """VC-031: con unidad en piso 0 → fila 'PB' con esa unidad; sin piso 0 → franja 'PB' sin texto."""
    # Rivadavia 4520 no tiene piso 0 → franja neutra sin texto adicional.
    corte_sin = _bloque_corte(cliente_admin.get("/").text)
    franja = re.search(r'<div class="c-building-elevation__pb"[^>]*>(.*?)</div>', corte_sin, re.S)
    assert franja and franja.group(1).strip() == ""
    assert "Hall" not in corte_sin and "portería" not in corte_sin

    # Edificio con piso 0 → fila PB con la unidad, sin franja neutra aparte.
    _alta_edificio_y_activar(
        cliente_admin, post_csrf, "Consorcio Planta Baja",
        [(0, "A"), (1, "A"), (1, "B")],
    )
    html_pb = cliente_admin.get("/").text
    corte_pb = _bloque_corte(html_pb)
    assert "c-building-elevation__pb" not in corte_pb
    etiquetas_fila = re.findall(r'class="c-building-elevation__piso-etiqueta">([^<]+)<', corte_pb)
    assert etiquetas_fila == ["1°", "PB"]
    assert any(c["etiqueta"] == "PBA" for c in _celdas(html_pb))


def test_vc032_y_vc034_prioridad_contador_y_activar_celda(cliente_admin, bandeja_demo, bandeja_html):
    """VC-032 + VC-034: unidad con urgencia + incompleto → estado urgente y contador '2'; activar
    la celda selecciona la urgencia. Unidad con 1 elemento → sin contador."""
    from eliseo.plataforma import escritura
    from eliseo.plataforma.db import get_conn
    from eliseo.schemas import Caso, ReclamoBorrador

    # R4520-2A ya tiene URGENCIA en bandeja_demo; sumamos un reclamo incompleto en la misma unidad.
    escritura.registrar_caso(
        get_conn(),
        Caso(consorcio_id="R4520", unidad_id="R4520-2A", reclamo=ReclamoBorrador(descripcion="Mancha chica")),
    )
    html = cliente_admin.get(f"/?sel={bandeja_demo['PENDIENTE']}").text
    c2a = _celda(html, "2°A")
    assert "c-unit-cell--urgente" in c2a["clases"]
    assert c2a["cantidad"] == "2"
    assert c2a["subtitulo"] == "Urgencia"
    assert c2a["href"] == f"/?sel={bandeja_demo['URGENCIA']}"

    # Unidad con un solo elemento (4°B) → sin contador.
    c4b = _celda(html, "4°B")
    assert "c-unit-cell--pendiente" in c4b["clases"]
    assert c4b["cantidad"] is None

    # VC-034: activar la celda 2°A (vía hx-get) selecciona la urgencia.
    m = re.search(r'hx-get="([^"]*)"', c2a["resto"])
    assert m
    url_hx = m.group(1).replace("&amp;", "&")
    assert url_hx == f"/bandeja/detalle?sel={bandeja_demo['URGENCIA']}"
    r = cliente_admin.get(url_hx, headers=HX)
    assert r.status_code == 200
    _, fila_elegida, detalle = bandeja_html
    assert fila_elegida(r.text) == bandeja_demo["URGENCIA"]
    assert "Hay mucho olor a gas" in detalle(r.text)
    assert "c-unit-cell--selected" in _celda(r.text, "2°A")["clases"]


def test_vc033_unidad_sin_elementos_con_y_sin_vecinos(cliente_admin, bandeja_demo, edificios_extra, post_csrf):
    """VC-033: sin elementos con vecino → etiqueta + nombre; sin vecinos → solo la etiqueta."""
    # Con edificios_extra el primero por nombre es Acoyte 455: 1°A tiene a Inés Acosta; 1°B no tiene vecinos.
    html_ac = cliente_admin.get("/").text
    c1a = _celda(html_ac, "1°A")
    assert "c-unit-cell--vacia" in c1a["clases"]
    assert c1a["subtitulo"] == "Inés Acosta"

    c1b = _celda(html_ac, "1°B")
    assert "c-unit-cell--vacia" in c1b["clases"]
    assert c1b["subtitulo"] is None

    # Rivadavia 4520: 5°A no tiene elementos en bandeja_demo y tiene vecino sembrado.
    post_csrf(cliente_admin, "/edificio-activo",
              {"consorcio_id": edificios_extra["RIVADAVIA"], "origen": "/"}, follow_redirects=False)
    html = cliente_admin.get("/").text
    c5a = _celda(html, "5°A")
    assert "c-unit-cell--vacia" in c5a["clases"]
    assert c5a["subtitulo"] and c5a["subtitulo"] != "5°A"


def test_vc035_activar_celda_sin_elementos_muestra_detalle_de_unidad(cliente_admin, bandeja_demo, bandeja_html):
    """VC-035: activar celda sin elementos (sel=unidad-<id>) muestra unidad, vecinos,
    'Nada pendiente en esta unidad' y enlace a la ficha del edificio."""
    from eliseo.panel import padron
    from eliseo.plataforma.db import get_conn
    from tests.cuentas_demo import sesion_demo

    # Sumamos un segundo vecino a 5°A para confirmar que lista todos los registrados.
    padron.alta_vecino(sesion_demo(), "R4520-5A", "Esteban Molina", "+5491155559999", conn=get_conn())

    html = cliente_admin.get("/").text
    c5a = _celda(html, "5°A")
    assert c5a["href"] == "/?sel=unidad-R4520-5A"

    _, fila_elegida, detalle = bandeja_html
    # Por HTMX (/bandeja/detalle) y por página entera (/?sel=unidad-R4520-5A).
    for r in (
        cliente_admin.get("/bandeja/detalle?sel=unidad-R4520-5A", headers=HX),
        cliente_admin.get("/?sel=unidad-R4520-5A"),
    ):
        assert r.status_code == 200
        det = detalle(r.text)
        assert "5°A" in det
        assert "Esteban Molina" in det
        assert "Nada pendiente en esta unidad" in det
        assert 'href="/edificios/R4520"' in det
        assert fila_elegida(r.text) is None
        c5a_sel = _celda(r.text, "5°A")
        assert "c-unit-cell--selected" in c5a_sel["clases"]
        assert 'aria-current="true"' in c5a_sel["resto"]


def test_vc036_unidad_de_arriba_para_caso_y_ultimo_piso(cliente_admin, bandeja_demo):
    """VC-036: caso en 4°B con 5°B existente → 5°B tiene variante `arriba`; caso en el último piso
    (6°B) → ninguna celda tiene `arriba`. Una derivación tampoco marca unidad de arriba."""
    from eliseo.plataforma import escritura
    from eliseo.plataforma.db import get_conn
    from eliseo.schemas import Caso, ReclamoBorrador

    # Caso por aprobar en 4°B → 5°B es Unidad de arriba.
    html = cliente_admin.get(f"/?sel={bandeja_demo['PENDIENTE']}").text
    assert "c-unit-cell--selected" in _celda(html, "4°B")["clases"]
    c5b = _celda(html, "5°B")
    assert "c-unit-cell--arriba" in c5b["clases"]
    assert c5b["subtitulo"] == "Unidad de arriba"
    assert sum("c-unit-cell--arriba" in c["clases"] for c in _celdas(html)) == 1

    # Derivación en 2°A → ninguna celda tiene `arriba`.
    html_der = cliente_admin.get(f"/?sel={bandeja_demo['URGENCIA']}").text
    assert not any("c-unit-cell--arriba" in c["clases"] for c in _celdas(html_der))

    # Caso en el último piso (6°B) → ninguna celda tiene `arriba`.
    caso_top = escritura.registrar_caso(
        get_conn(),
        Caso(consorcio_id="R4520", unidad_id="R4520-6B", reclamo=ReclamoBorrador(descripcion="Gotera terraza")),
    )
    html_top = cliente_admin.get(f"/?sel=caso-{caso_top.caso_id}").text
    assert "c-unit-cell--selected" in _celda(html_top, "6°B")["clases"]
    assert not any("c-unit-cell--arriba" in c["clases"] for c in _celdas(html_top))


def test_vc037_leyenda_5_estados_y_aria_label_en_cada_celda(cliente_admin, bandeja_demo):
    """VC-037: leyenda con los 5 estados y cada celda activable con `aria-label` (etiqueta + estado)."""
    html = cliente_admin.get(f"/?sel={bandeja_demo['PENDIENTE']}").text
    corte = _bloque_corte(html)

    muestras = re.findall(r'class="c-legend__muestra c-legend__muestra--([a-z]+)"', corte)
    assert muestras == ["urgente", "pendiente", "consulta", "persona", "incompleto"]

    celdas = _celdas(html)
    assert len(celdas) == 12
    estados_posibles = (
        "Urgencia", "Dictamen por aprobar", "Consulta sin fuente",
        "Pide una persona", "Reclamo incompleto", "Unidad de arriba", "sin pendientes",
    )
    for c in celdas:
        assert c["aria"], f"falta aria-label en {c['etiqueta']}"
        assert c["etiqueta"] in c["aria"]
        assert any(e in c["aria"] for e in estados_posibles), c["aria"]


def test_vc025_corte_sincronizado_en_seleccion_y_refresco(cliente_admin, bandeja_demo):
    """VC-025 (parte del corte): elegir un elemento devuelve #bandeja-corte fuera de banda con la
    celda de su unidad `selected`; refrescar la lista también actualiza #bandeja-corte."""
    r = cliente_admin.get(f"/bandeja/detalle?sel={bandeja_demo['SIN_FUENTE']}", headers=HX)
    assert r.status_code == 200
    assert '<div class="p-bandeja__corte" id="bandeja-corte" hx-swap-oob="true">' in r.text
    assert "c-unit-cell--selected" in _celda(r.text, "6°A")["clases"]

    r_lista = cliente_admin.get(f"/bandeja/lista?sel={bandeja_demo['HABLAR']}", headers=HX)
    assert r_lista.status_code == 200
    assert '<div class="p-bandeja__corte" id="bandeja-corte" hx-swap-oob="true">' in r_lista.text
    assert "c-unit-cell--selected" in _celda(r_lista.text, "3°A")["clases"]


def test_mas_de_8_deptos_declara_columnas_para_scroll(cliente_admin, post_csrf):
    """FR-038 (estructura HTML): un edificio con 10 deptos (A–J) arma 10 columnas en el corte."""
    deptos = list("ABCDEFGHIJ")
    _alta_edificio_y_activar(
        cliente_admin, post_csrf, "Consorcio Ancho 10",
        [(p, d) for p in (1, 2) for d in deptos],
    )
    corte = _bloque_corte(cliente_admin.get("/").text)
    assert 'style="--columnas: 10"' in corte
    assert re.findall(r'class="c-building-elevation__depto">([^<]+)<', corte) == deptos


def _unidad(piso, depto):
    return {"unidad_id": f"X-{piso}{depto}", "piso": piso, "depto": depto, "unidad": f"{piso}°{depto}"}


def test_unidad_con_varios_vecinos_los_muestra_a_todos(cliente_admin, bandeja_demo):
    """Si en una unidad viven dos personas se ven las dos (una por línea); con más, "y N más"."""
    from eliseo.web import corte

    unidades = [_unidad(1, "A"), _unidad(1, "B"), _unidad(1, "C")]
    vecinos = [{"unidad_id": "X-1A", "nombre": "Ana Paz"}, {"unidad_id": "X-1A", "nombre": "Luis Paz"},
               *({"unidad_id": "X-1B", "nombre": n} for n in ("Sol", "Tomás", "Uma", "Vera"))]
    celdas = {c["etiqueta"]: c for c in corte.grilla_bandeja(unidades, vecinos, {})["filas"][0]["celdas"]}
    assert celdas["1°A"]["subtitulo"] == ["Ana Paz", "Luis Paz"]
    assert celdas["1°A"]["aria_label"] == "1°A, sin pendientes, Ana Paz y Luis Paz"
    assert celdas["1°B"]["subtitulo"] == ["Sol", "Tomás", "y 2 más"]
    assert celdas["1°B"]["aria_label"] == "1°B, sin pendientes, Sol, Tomás, Uma y Vera"
    assert celdas["1°C"]["subtitulo"] is None

    # En la página: una línea por vecino.
    from eliseo.panel import padron
    from tests.cuentas_demo import sesion_demo

    from eliseo.plataforma.db import get_conn

    padron.alta_vecino(sesion_demo(), "R4520-5A", "Marta Molina", "+5491100009999")
    get_conn().commit()
    html = cliente_admin.get("/").text
    cuerpo = re.search(r'aria-label="5°A, sin pendientes, ([^"]*)".*?</a>', _bloque_corte(html), re.S)
    assert cuerpo and cuerpo.group(1).endswith(" y Marta Molina")
    assert cuerpo.group(0).count('class="c-unit-cell__subtitulo"') == 2
