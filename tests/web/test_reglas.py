"""Reglas de la capa web que valen para todo el paquete (spec panel-web §5 y §8 "Reglas").

Son chequeos estáticos sobre `eliseo/web/` que corren en cada iteración: VC-120, VC-124 (el
registro de URLs vive en conftest.py), VC-125 (a) y (b), VC-126 a VC-135, VC-137 (la parte de la bandeja)
y VC-139 (toast por HX-Trigger y de un solo uso después de redirigir). VC-125 (c), que exige
todos los componentes de §7.2, se activa en la iteración 11 (`COMPONENTES_SPEC`).
"""
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import pytest

from eliseo import cuentas
from eliseo.panel import documentos as panel_docs
from eliseo.panel import padron, servicio
from scripts.seed_db import cuenta_demo

RAIZ = Path(__file__).resolve().parents[2]
WEB = RAIZ / "eliseo" / "web"
PLANTILLAS = WEB / "templates"
COMPONENTES = PLANTILLAS / "components"
CSS = WEB / "static" / "css"
CSS_COMPONENTES = CSS / "components"
CSS_PAGINAS = CSS / "pages"
RUTAS = WEB / "rutas"

# BR-022: los únicos CSS de componentes que pueden usar --color-brand*.
COMPONENTES_CON_MARCA = {
    "button", "icon_button", "nav_pills", "building_picker", "filter_tile", "inbox_row", "unit_cell",
    "segmented", "field", "breadcrumbs", "avatar", "app_header", "summary_band", "brand_panel",
}
# §7.2, para VC-125 (c) en la iteración 11.
COMPONENTES_SPEC = {
    "app_header", "building_picker", "nav_pills", "button", "icon_button", "icon", "badge", "avatar", "card",
    "section_header", "summary_band", "filter_tile", "inbox_row", "building_elevation", "unit_cell", "legend",
    "definition_list", "data_table", "field", "segmented", "confirm_dialog", "toast", "alert", "empty_state",
    "breadcrumbs", "stepper", "spinner", "citation", "hypothesis_card", "chat_bubble", "brand_panel",
    "code_box", "coefficient_bar",
}


def kebab(nombre: str) -> str:
    return nombre.replace("_", "-")


def plantillas(*carpetas: str) -> list[Path]:
    bases = [PLANTILLAS / c for c in carpetas] if carpetas else [PLANTILLAS]
    return sorted(p for b in bases for p in b.rglob("*.html"))


def componentes() -> list[str]:
    return sorted(p.stem for p in COMPONENTES.glob("*.html"))


def css_fuera_de_tokens() -> list[Path]:
    return sorted(p for p in CSS.rglob("*.css") if p.name not in {"tokens.css", "components.css"})


# ------------------------------------------------------------------ un parser de CSS mínimo

def _sin_comentarios(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def reglas(css: str, contexto: tuple[str, ...] = ()):
    """Recorre el CSS y devuelve (selector, declaraciones, at-rules que lo contienen) por regla."""
    css = _sin_comentarios(css)
    i, n = 0, len(css)
    resultado = []
    while i < n:
        llave = css.find("{", i)
        if llave == -1:
            break
        prelude = css[i:llave].strip().split(";")[-1].strip()
        profundidad, j = 1, llave + 1
        while j < n and profundidad:
            profundidad += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
        cuerpo = css[llave + 1:j - 1]
        if prelude.startswith("@"):
            if "{" in cuerpo:
                resultado += reglas(cuerpo, contexto + (prelude,))
            else:
                resultado.append((prelude, cuerpo, contexto))
        else:
            resultado.append((prelude, cuerpo, contexto))
        i = j
    return resultado


def declaraciones(cuerpo: str) -> list[tuple[str, str]]:
    out = []
    for d in cuerpo.split(";"):
        if ":" in d:
            prop, valor = d.split(":", 1)
            out.append((prop.strip().lower(), valor.strip()))
    return out


# ------------------------------------------------------------------ VC-120 (BR-001)

def test_vc120_rutas_sin_sql():
    prohibido = re.compile(r"execute\(|\bSELECT\b|\bINSERT\b|\bUPDATE\b|\bDELETE\b")
    archivos = sorted(RUTAS.rglob("*.py"))
    assert archivos
    malos = [f"{p.relative_to(RAIZ)}: {m.group(0)}" for p in archivos
             for m in [prohibido.search(p.read_text(encoding="utf-8"))] if m]
    assert not malos, malos


# ------------------------------------------------------------------ VC-124 (BR-005)

def test_vc124_se_registran_las_urls_y_se_detectan_datos_personales(cliente, registro_urls):
    URLS_PEDIDAS, urls_con_datos_personales = registro_urls
    antes = len(URLS_PEDIDAS)
    cliente.get("/ingreso?x=1")
    assert URLS_PEDIDAS[antes:] == ["http://localhost/ingreso?x=1"]
    assert urls_con_datos_personales(["http://localhost/vecinos?tel=+5491155551234"])
    assert urls_con_datos_personales(["http://localhost/vecinos?email=laura%40mendez.com.ar".replace("%40", "@")])
    assert not urls_con_datos_personales(["http://localhost/casos/12?sel=caso-12"])


# ------------------------------------------------------------------ VC-125 (BR-010, BR-011)

def test_vc125a_cada_componente_define_su_macro():
    assert componentes()
    for nombre in componentes():
        texto = (COMPONENTES / f"{nombre}.html").read_text(encoding="utf-8")
        assert re.search(rf"{{%-?\s*macro\s+{nombre}\s*\(", texto), f"{nombre}.html no define el macro {nombre}"
        assert nombre == nombre.lower() and re.fullmatch(r"[a-z][a-z0-9_]*", nombre), f"{nombre}: snake_case"
        otros = [m for m in re.findall(r"{%-?\s*macro\s+(\w+)", texto) if m != nombre]
        assert all(m.startswith("_") for m in otros), f"{nombre}.html: macros auxiliares sin '_': {otros}"


def test_vc125b_un_css_por_componente_y_viceversa():
    css = sorted(p.stem for p in CSS_COMPONENTES.glob("*.css"))
    assert css == componentes()


@pytest.mark.skip(reason="VC-125 (c) se activa en la iteración 11, cuando existen todos los componentes")
def test_vc125c_existen_todos_los_componentes_de_la_spec():
    assert COMPONENTES_SPEC <= set(componentes())


# ------------------------------------------------------------------ VC-126 (BR-012)

def test_vc126_css_de_componente_solo_con_su_prefijo():
    malos = []
    for p in sorted(CSS_COMPONENTES.glob("*.css")):
        raiz = f".c-{kebab(p.stem)}"
        patron = re.compile(rf"^{re.escape(raiz)}(?![a-z0-9]|-[a-z0-9])")
        for selector, _, contexto in reglas(p.read_text(encoding="utf-8")):
            if selector.startswith("@"):
                continue
            if any(c.startswith("@keyframes") for c in contexto):
                continue
            for s in selector.split(","):
                if not patron.match(s.strip()):
                    malos.append(f"{p.name}: {s.strip()}")
        for nombre in re.findall(r"@keyframes\s+([\w-]+)", p.read_text(encoding="utf-8")):
            if not nombre.startswith(raiz[1:]):
                malos.append(f"{p.name}: @keyframes {nombre}")
    assert not malos, malos


def test_vc126_raiz_de_cada_plantilla_de_componente():
    for nombre in componentes():
        texto = (COMPONENTES / f"{nombre}.html").read_text(encoding="utf-8")
        assert re.search(rf"[\"']c-{kebab(nombre)}(?![a-z0-9]|-[a-z0-9])", texto), f"{nombre}.html sin la clase c-{kebab(nombre)}"


def test_vc126_cada_pagina_tiene_su_raiz_y_su_css():
    paginas = plantillas("pages")
    assert paginas
    for p in paginas:
        texto = p.read_text(encoding="utf-8")
        assert re.search(rf'class="p-{kebab(p.stem)}[\s"]', texto), f"{p.name} sin la raíz p-{kebab(p.stem)}"
        assert (CSS_PAGINAS / f"{p.stem}.css").exists(), f"falta static/css/pages/{p.stem}.css"


# ------------------------------------------------------------------ VC-127 (BR-013)

def test_vc127_paginas_parciales_y_layouts_sin_controles():
    malos = [f"{p.relative_to(PLANTILLAS)}: {m}" for p in plantillas("pages", "partials", "layouts")
             for m in re.findall(r"<(?:button|input|select|textarea)\b", p.read_text(encoding="utf-8"))]
    assert not malos, malos


# ------------------------------------------------------------------ VC-128 (BR-014)

def test_vc128_css_de_pagina_solo_ubica():
    prohibidas = re.compile(r"^(color|background.*|font.*|border.*|box-shadow)$")
    malos = [f"{p.name}: {prop}" for p in sorted(CSS_PAGINAS.glob("*.css"))
             for _, cuerpo, _ in reglas(p.read_text(encoding="utf-8"))
             for prop, _ in declaraciones(cuerpo) if prohibidas.match(prop)]
    assert not malos, malos


# ------------------------------------------------------------------ VC-129 (BR-015)

BLOQUES_PROHIBIDOS = [
    (0x0370, 0x03FF),  # griego (Σ…)
    (0x2190, 0x21FF),  # flechas
    (0x2200, 0x22FF),  # operadores matemáticos
    (0x2300, 0x23FF),  # técnicos
    (0x2500, 0x25FF),  # cajas y figuras geométricas
    (0x2600, 0x27BF),  # símbolos varios y dingbats (✓, ✗…)
    (0x27C0, 0x27FF),  # matemáticos y flechas suplementarias
    (0x2900, 0x2BFF),  # flechas, matemáticos y símbolos suplementarios
    (0x1F000, 0x1FAFF),  # emoji
]


def test_vc129_svg_solo_en_icon_y_sin_simbolos():
    malos = []
    for p in plantillas():
        texto = p.read_text(encoding="utf-8")
        if p != COMPONENTES / "icon.html" and "<svg" in texto:
            malos.append(f"{p.relative_to(PLANTILLAS)}: <svg")
        for ch in texto:
            if any(a <= ord(ch) <= b for a, b in BLOQUES_PROHIBIDOS) or ch in "️‍":
                malos.append(f"{p.relative_to(PLANTILLAS)}: U+{ord(ch):04X}")
    assert not malos, malos


# ------------------------------------------------------------------ VC-130 (BR-020, BR-021)

COLOR_LITERAL = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(")
ESPACIADO = re.compile(r"^(padding|margin|gap|row-gap|column-gap|border(-[a-z]+)*-radius)(-[a-z]+)*$")
VALOR_ESPACIADO_OK = re.compile(r"^(var\(--[\w-]+\)|0|-?\d+(\.\d+)?%|auto|!important)$")


def _tokens_de_valor(valor: str) -> list[str]:
    # Separa por espacios sin cortar dentro de paréntesis.
    tokens, actual, profundidad = [], "", 0
    for ch in valor:
        profundidad += {"(": 1, ")": -1}.get(ch, 0)
        if ch.isspace() and profundidad == 0:
            if actual:
                tokens.append(actual)
            actual = ""
        else:
            actual += ch
    return tokens + ([actual] if actual else [])


def test_vc130_variables_solo_en_tokens():
    malos = []
    for p in css_fuera_de_tokens():
        for selector, cuerpo, _ in reglas(p.read_text(encoding="utf-8")):
            if re.search(r"(^|,)\s*(:root|html)\s*($|,)", selector) and re.search(r"--[\w-]+\s*:", cuerpo):
                malos.append(f"{p.relative_to(CSS)}: {selector}")
    assert not malos, malos
    tokens = (CSS / "tokens.css").read_text(encoding="utf-8")
    assert re.search(r":root\s*{", tokens)


def test_vc130_sin_valores_sueltos():
    malos = []
    for p in css_fuera_de_tokens():
        for selector, cuerpo, _ in reglas(p.read_text(encoding="utf-8")):
            for prop, valor in declaraciones(cuerpo):
                donde = f"{p.relative_to(CSS)} {selector} {{ {prop}: {valor} }}"
                if COLOR_LITERAL.search(valor):
                    malos.append(donde)
                if prop == "font-size" and not re.fullmatch(r"var\(--text-[\w-]+\)", valor):
                    malos.append(donde)
                if prop == "font" and valor not in {"inherit", "unset", "initial"}:
                    malos.append(donde)
                if ESPACIADO.match(prop) and not all(VALOR_ESPACIADO_OK.match(t) for t in _tokens_de_valor(valor)):
                    malos.append(donde)
    assert not malos, malos


# ------------------------------------------------------------------ VC-131 (BR-022)

def test_vc131_violeta_solo_donde_corresponde():
    malos = []
    for p in css_fuera_de_tokens():
        texto = p.read_text(encoding="utf-8")
        if "--color-brand" not in texto:
            continue
        if p == CSS / "base.css":
            continue
        if p.parent != CSS_COMPONENTES or p.stem not in COMPONENTES_CON_MARCA:
            malos.append(str(p.relative_to(CSS)))
            continue
        if p.stem == "avatar":
            for selector, cuerpo, _ in reglas(texto):
                if "--color-brand" in cuerpo and not all(".c-avatar--selected" in s for s in selector.split(",")):
                    malos.append(f"avatar.css: {selector}")
    chat = CSS_COMPONENTES / "chat_bubble.css"
    if chat.exists():
        assert "--color-brand" not in chat.read_text(encoding="utf-8")
    assert not malos, malos


# ------------------------------------------------------------------ VC-132 (BR-023)

ORDEN_CSS = ["/static/css/tokens.css", "/static/css/base.css", "/static/css/components.css"]


def _hojas(html: str) -> list[str]:
    return re.findall(r'<link rel="stylesheet" href="([^"]+)"', html)


def test_vc132_cada_pagina_carga_los_4_css_en_orden(cliente, cliente_admin):
    paginas = {"ingreso": cliente.get("/ingreso"), "bandeja": cliente_admin.get("/"),
               "error": cliente.get("/no-existe")}
    for pagina, r in paginas.items():
        hojas = _hojas(r.text)
        assert hojas == ORDEN_CSS + [f"/static/css/pages/{pagina}.css"], (pagina, hojas)
        for hoja in hojas:
            assert cliente.get(hoja).status_code == 200, hoja


def test_vc132_components_css_se_genera_al_arrancar(app_web):
    from eliseo.web.app import COMPONENTES_CSS

    esperado = "".join(p.read_text(encoding="utf-8") for p in sorted(CSS_COMPONENTES.glob("*.css")))
    assert COMPONENTES_CSS.read_text(encoding="utf-8") == esperado
    ignorados = (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "eliseo/web/static/css/components.css" in ignorados


# ------------------------------------------------------------------ VC-133 (BR-030)

def _solo_texto(plantilla: str) -> str:
    t = re.sub(r"{#.*?#}", " ", plantilla, flags=re.S)
    t = re.sub(r"{{.*?}}", " ", t, flags=re.S)
    t = re.sub(r"{%.*?%}", " ", t, flags=re.S)
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"<[^>]*>", " ", t, flags=re.S)
    return re.sub(r"&[#\w]+;", " ", t)


def test_vc133_sin_texto_fijo_en_plantillas():
    malos = []
    for p in plantillas():
        sobrante = "".join(ch for ch in _solo_texto(p.read_text(encoding="utf-8"))
                           if not (ch.isspace() or unicodedata.category(ch).startswith("P")))
        if sobrante:
            malos.append(f"{p.relative_to(PLANTILLAS)}: {sobrante[:60]!r}")
    assert not malos, malos


def test_vc133_sin_bloques_trans():
    malos = [str(p.relative_to(PLANTILLAS)) for p in plantillas() if re.search(r"{%-?\s*trans", p.read_text(encoding="utf-8"))]
    assert not malos, malos


def test_vc133_atributos_de_texto_por_el_catalogo():
    atributo = re.compile(r'\b(aria-label|placeholder|title|alt)="([^"]*)"')
    malos = []
    for p in plantillas():
        for nombre, valor in atributo.findall(p.read_text(encoding="utf-8")):
            if re.sub(r"{{.*?}}|{%.*?%}", "", valor).strip():
                malos.append(f"{p.relative_to(PLANTILLAS)}: {nombre}=\"{valor}\"")
    assert not malos, malos


_LITERAL = re.compile(r"""(?P<antes>[\w.]*\(\s*)?(?P<q>["'])(?P<s>(?:(?!(?P=q)).)*)(?P=q)""", re.S)


def _parece_texto(s: str) -> bool:
    if not re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{2,}", s) or "<" in s:
        return False
    return bool(re.match(r"[A-ZÁÉÍÓÚÑ¿¡][a-záéíóúñ]", s) or re.search(r"[áéíóúñ¿¡]", s)
                or re.fullmatch(r"[a-záéíóúñ]+( [a-záéíóúñ]+)+[.!?]?", s))


def test_vc133_textos_dentro_de_expresiones_pasan_por_el_catalogo():
    """Un texto pasado como literal a un macro (`button("Guardar")`) también tiene que ir con `_()`."""
    malos = []
    for p in plantillas():
        texto = re.sub(r"{#.*?#}", " ", p.read_text(encoding="utf-8"), flags=re.S)
        for expr in re.findall(r"{{(.*?)}}|{%(.*?)%}", texto, flags=re.S):
            # ngettext("singular", "plural", n): los dos literales están en el catálogo.
            codigo = re.sub(r"""ngettext\(\s*(["']).*?\1\s*,\s*(["']).*?\2""", "ngettext(", expr[0] or expr[1],
                            flags=re.S)
            for m in _LITERAL.finditer(codigo):
                if _parece_texto(m.group("s")) and not re.search(r"(?:^|[^\w])(_|gettext|ngettext)\(\s*$",
                                                                  m.group("antes") or ""):
                    malos.append(f"{p.relative_to(PLANTILLAS)}: {m.group('s')[:50]!r}")
    assert not malos, malos


def test_vc133_extract_no_encuentra_mensajes_fuera_del_catalogo(tmp_path):
    from babel.messages.frontend import CommandLineInterface
    from babel.messages.pofile import read_po

    from eliseo.web.i18n import LOCALE, PO

    pot = tmp_path / "messages.pot"
    CommandLineInterface().run(["pybabel", "-q", "extract", "-F", str(RAIZ / "babel.cfg"), "-k", "_",
                                "-k", "ngettext:1,2", "-o", str(pot), str(RAIZ)])
    with pot.open("rb") as f:
        extraidos = {m.id for m in read_po(f) if m.id}
    with PO.open("rb") as f:
        catalogo = {m.id for m in read_po(f, locale=LOCALE) if m.id}
    assert extraidos, "pybabel extract no encontró mensajes"
    assert not extraidos - catalogo, f"faltan en el catálogo: {sorted(map(str, extraidos - catalogo))}"


# ------------------------------------------------------------------ VC-134 (BR-031)

def test_vc134_formatos_es_ar(cliente):
    from eliseo.web import i18n

    assert i18n.fecha_hora("2026-11-24T16:02") == "24/11/2026 16:02"
    assert i18n.fecha("2026-11-24T16:02") == "24/11/2026"
    assert i18n.decimal4(0.085) == "0,0850"
    assert i18n.decimal4("1") == "1,0000"
    ahora = datetime(2026, 11, 24, 16, 8)
    assert i18n.hace("2026-11-24 16:02:00", ahora=ahora) == "hace 6 min"
    assert '<html lang="es-AR">' in cliente.get("/ingreso").text


def test_vc134_filtros_disponibles_en_jinja(app_web):
    entorno = app_web.state.templates.env
    t = entorno.from_string("{{ f | fecha_hora }} {{ c | decimal4 }} {{ f | fecha }}")
    assert t.render(f="2026-11-24T16:02", c=0.085) == "24/11/2026 16:02 0,0850 24/11/2026"


# ------------------------------------------------------------------ VC-135 (BR-032)

def test_vc135_mensajes_del_servicio_tal_cual(app_web):
    from eliseo.panel.padron import DatoInvalido

    entorno = app_web.state.templates.env
    mensaje = str(DatoInvalido("Falta el nombre."))
    html = entorno.from_string(
        '{% from "components/alert.html" import alert %}{% from "components/field.html" import field %}'
        '{{ alert(m, tipo="danger") }}{{ field("nombre", "x", error=m) }}').render(m=mensaje)
    assert html.count(">Falta el nombre.<") == 2


# ------------------------------------------------------------------ tokens.css = spec §7.3 (BR-020)

def _tokens_de_la_spec() -> dict[str, str]:
    spec = (RAIZ / "docs" / "specs" / "panel-web.md").read_text(encoding="utf-8")
    seccion = spec.split("### 7.3", 1)[1].split("### 7.4", 1)[0]
    tokens = {n: v.strip() for n, v in re.findall(r"`(--[\w-]+) ([^`]+)`", seccion)}
    for estado, valores in re.findall(r"`([a-z]+) (#[0-9a-f]{6}(?: / #[0-9a-f]{6})*)`", seccion):
        for parte, valor in zip(("bg", "fg", "border"), valores.split(" / ")):
            tokens[f"--color-{estado}-{parte}"] = valor
    return tokens


def _tokens_del_css() -> dict[str, str]:
    css = _sin_comentarios((CSS / "tokens.css").read_text(encoding="utf-8"))
    return {n: re.sub(r"\s+", " ", v.strip()) for n, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", css)}


def test_tokens_css_coincide_con_la_spec():
    assert _tokens_del_css() == _tokens_de_la_spec()


# ------------------------------------------------------------------ VC-136..139 (BR-040..043)

def test_vc136_decision_pasa_por_confirm_dialog_y_derivaciones_no(
    cliente_admin, caso_esperando_decision, bandeja_demo, post_csrf,
):
    """VC-136 (parte iteración 6): decidir un caso abre confirm_dialog vía /vista-previa;
    responder o descartar una derivación ejecutan directo sin diálogo."""
    html_caso = cliente_admin.get(f"/casos/{caso_esperando_decision}").text
    assert f'action="/casos/{caso_esperando_decision}/vista-previa"' in html_caso
    assert f'action="/casos/{caso_esperando_decision}/decision"' not in html_caso

    r_prev = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/vista-previa",
        {"accion": "APROBAR"},
        headers={"HX-Request": "true"},
    )
    assert r_prev.status_code == 200
    assert '<dialog class="c-confirm-dialog"' in r_prev.text
    assert f'action="/casos/{caso_esperando_decision}/decision"' in r_prev.text

    html_der = cliente_admin.get(f"/?sel={bandeja_demo['URGENCIA']}").text
    assert f'action="/derivaciones/{bandeja_demo["URGENCIA_ID"]}/respuesta"' in html_der
    assert f'action="/derivaciones/{bandeja_demo["URGENCIA_ID"]}/descartar"' in html_der
    assert "c-confirm-dialog" not in html_der


def test_vc138_confirmar_decision_tiene_spinner_y_hx_disabled_elt(
    cliente_admin, caso_esperando_decision, post_csrf,
):
    """VC-138 (parte iteración 6): el botón Confirmar y enviar lleva hx-disabled-elt sobre sí mismo
    y un spinner con hx-indicator."""
    r = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/vista-previa",
        {"accion": "APROBAR"},
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 200
    m = re.search(
        r'<button\b([^>]*)><span class="c-button__texto">Confirmar y enviar</span>(.*?)</button>',
        r.text,
        re.S,
    )
    assert m, "No se encontró el botón Confirmar y enviar"
    attrs, interior = m.group(1), m.group(2)
    assert 'hx-disabled-elt="this"' in attrs
    assert 'hx-indicator="find .c-spinner"' in attrs
    assert 'class="c-spinner"' in interior


def test_vc137_marcar_como_resuelta_es_destructive(cliente_admin, bandeja_demo):
    """Parte de la iteración 3: "Marcar como resuelta sin responder". "Cerrar sesión" está en
    test_configuracion.py; "Dar de baja" llega con edificios, vecinos y documentos."""
    html = cliente_admin.get(f"/?sel={bandeja_demo['URGENCIA']}").text
    botones = re.findall(r'<button class="([^"]*)"[^>]*><span class="c-button__texto">Marcar como resuelta sin responder<', html)
    assert botones == ["c-button c-button--destructive"]


def test_vc139_responder_dispara_el_toast_por_hx_trigger(cliente_admin, bandeja_demo, post_csrf):
    import json

    r = post_csrf(cliente_admin, f"/derivaciones/{bandeja_demo['SIN_FUENTE_ID']}/respuesta", {"texto": "Hola."},
                  headers={"HX-Request": "true"})
    assert r.status_code == 200
    assert json.loads(r.headers["HX-Trigger"]) == {"toast": {"mensaje": "Respuesta encolada para el vecino."}}


def test_vc139_toast_de_un_solo_uso_despues_de_redirigir(cliente_admin, bandeja_demo, post_csrf):
    """VC-139 completo: crear un edificio (303 → ficha) muestra el toast en la página siguiente y
    no en la posterior."""
    r = post_csrf(
        cliente_admin,
        "/edificios",
        {
            "nombre": "Consorcio Toast 100",
            "direccion": "Toast 100, CABA",
            "telefono_emergencias": "911",
            "piso": "1",
            "depto": "A",
            "coeficiente": "1",
        },
        follow_redirects=False,
    )
    assert r.status_code == 303 and "HX-Trigger" not in r.headers
    destino = r.headers["location"]
    toast = '<p class="c-toast__item">Consorcio Toast 100 creado.</p>'
    assert toast in cliente_admin.get(destino).text
    assert toast not in cliente_admin.get(destino).text


def test_vc136_baja_de_edificio_pasa_por_confirm_dialog(cliente_admin):
    """VC-136 (parte iteración 7): dar de baja un edificio abre confirm_dialog antes de ejecutar."""
    html = cliente_admin.get("/edificios/R4520").text
    assert 'data-abre-dialogo="dialogo-baja-edificio"' in html
    assert '<dialog class="c-confirm-dialog" id="dialogo-baja-edificio"' in html
    assert 'action="/edificios/R4520/baja"' in html
    # Solo el formulario dentro del confirm_dialog apunta a /baja
    assert html.count('action="/edificios/R4520/baja"') == 1


def test_vc137_dar_de_baja_edificio_es_destructive(cliente_admin):
    """VC-137 (parte iteración 7): el botón Dar de baja del edificio usa la variante destructive."""
    html = cliente_admin.get("/edificios/R4520").text
    botones = re.findall(
        r'<button class="([^"]*)"[^>]*><span class="c-button__texto">Dar de baja<',
        html,
    )
    assert botones == ["c-button c-button--destructive"]


def test_vc124_urls_de_vecinos_no_llevan_datos_personales(cliente_admin, post_csrf, registro_urls):
    """VC-124 (parte iteración 8): ningún pedido del flujo de vecinos lleva teléfono ni @ en la URL."""
    URLS_PEDIDAS, urls_con_datos_personales = registro_urls
    antes = len(URLS_PEDIDAS)
    sesion = cuentas.autenticar(*cuenta_demo())
    v = servicio.vecinos(sesion, "R4520")[0]
    unidad_id = padron.unidades(sesion, "R4520")[0]["unidad_id"]

    assert cliente_admin.get("/vecinos").status_code == 200
    assert cliente_admin.post("/vecinos/seleccion", data={"telefono": v["telefono"]}, headers={"HX-Request": "true"}).status_code == 200
    assert post_csrf(
        cliente_admin,
        "/vecinos",
        {"nombre": "Prueba URL", "unidad_id": unidad_id, "telefono": "11 5555-2468"},
        headers={"HX-Request": "true"},
    ).status_code == 200
    assert post_csrf(
        cliente_admin,
        "/vecinos/edicion",
        {"telefono_actual": "+5491155552468", "nombre": "Prueba URL 2", "unidad_id": unidad_id, "telefono": "+5491155552468"},
        headers={"HX-Request": "true"},
    ).status_code == 200
    assert post_csrf(
        cliente_admin,
        "/vecinos/baja",
        {"telefono": "+5491155552468"},
        headers={"HX-Request": "true"},
    ).status_code == 200

    nuevas = URLS_PEDIDAS[antes:]
    assert len(nuevas) >= 5
    assert not urls_con_datos_personales(nuevas), nuevas


def test_vc136_baja_de_vecino_pasa_por_confirm_dialog(cliente_admin):
    """VC-136 (parte iteración 8): dar de baja un vecino abre confirm_dialog antes de ejecutar."""
    v = servicio.vecinos(cuentas.autenticar(*cuenta_demo()), "R4520")[0]
    r = cliente_admin.post("/vecinos/seleccion", data={"telefono": v["telefono"]}, headers={"HX-Request": "true"})
    assert r.status_code == 200
    assert 'data-abre-dialogo="dialogo-baja-vecino"' in r.text
    assert '<dialog class="c-confirm-dialog" id="dialogo-baja-vecino"' in r.text
    assert 'action="/vecinos/baja"' in r.text
    assert r.text.count('action="/vecinos/baja"') == 1


def test_vc137_dar_de_baja_vecino_es_destructive(cliente_admin):
    """VC-137 (parte iteración 8): el botón Dar de baja de un vecino usa la variante destructive."""
    v = servicio.vecinos(cuentas.autenticar(*cuenta_demo()), "R4520")[0]
    html = cliente_admin.post("/vecinos/seleccion", data={"telefono": v["telefono"]}, headers={"HX-Request": "true"}).text
    botones = re.findall(
        r'<button class="([^"]*)"[^>]*><span class="c-button__texto">Dar de baja<',
        html,
    )
    assert botones == ["c-button c-button--destructive"]


def test_vc122_una_ruta_dos_respuestas(cliente, cliente_admin, bandeja_demo, monkeypatch):
    """VC-122 (BR-003): páginas (documento completo sin HX-Request, fragmento con HX-Request),
    fragmentos (303 sin HX-Request) y descargas (mismo archivo con y sin HX-Request)."""
    hx = {"HX-Request": "true"}
    monkeypatch.setenv("ELISEO_DEMO", "1")

    # Página pública: /ingreso
    r_pub = cliente.get("/ingreso")
    r_pub_hx = cliente.get("/ingreso", headers=hx)
    assert r_pub.status_code == 200 and "<html" in r_pub.text
    assert r_pub_hx.status_code == 200 and "<html" not in r_pub_hx.text

    # Páginas autenticadas de BR-003
    caso_id = bandeja_demo["PENDIENTE_ID"]
    for ruta in ("/", "/casos", f"/casos/{caso_id}", "/edificios", "/edificios/nuevo",
                 "/edificios/R4520", "/vecinos", "/documentos", "/configuracion", "/simulador"):
        r_full = cliente_admin.get(ruta)
        r_frag = cliente_admin.get(ruta, headers=hx)
        assert r_full.status_code == 200 and "<html" in r_full.text, ruta
        assert r_frag.status_code == 200 and "<html" not in r_frag.text, ruta

    # Fragmentos GET sin HX-Request → 303 a la página equivalente
    r_det = cliente_admin.get("/bandeja/detalle?sel=caso-12", follow_redirects=False)
    assert r_det.status_code == 303 and r_det.headers["location"] == "/?sel=caso-12"
    r_lis = cliente_admin.get("/bandeja/lista?grupo=urgencias", follow_redirects=False)
    assert r_lis.status_code == 303 and r_lis.headers["location"] == "/?grupo=urgencias"

    # Descargas: devuelven el mismo archivo con y sin HX-Request
    doc_id = panel_docs.listar(cuentas.autenticar(*cuenta_demo()), "R4520")[0]["doc_id"]
    for ruta in ("/documentos/plantilla/acta", f"/documentos/{doc_id}/original"):
        r1 = cliente_admin.get(ruta)
        r2 = cliente_admin.get(ruta, headers=hx)
        assert r1.status_code == 200 and r2.status_code == 200
        assert r1.content == r2.content and len(r1.content) > 0
        assert r1.headers["content-disposition"] == r2.headers["content-disposition"]


def test_vc136_baja_de_acta_pasa_por_confirm_dialog(cliente_admin):
    """VC-136 (parte iteración 9): dar de baja un acta abre confirm_dialog antes de ejecutar."""
    actas = [d for d in panel_docs.listar(cuentas.autenticar(*cuenta_demo()), "R4520")
             if d["estado"] == "activo" and d["tipo"] == "Acta"]
    assert actas
    acta_id = actas[0]["doc_id"]
    html = cliente_admin.get("/documentos").text
    assert f'data-abre-dialogo="dialogo-baja-doc-{acta_id}"' in html
    assert f'<dialog class="c-confirm-dialog" id="dialogo-baja-doc-{acta_id}"' in html
    assert f'action="/documentos/{acta_id}/baja"' in html
    assert html.count(f'action="/documentos/{acta_id}/baja"') == 1


def test_vc137_dar_de_baja_acta_es_destructive(cliente_admin):
    """VC-137 (parte iteración 9): los botones Dar de baja de actas usan la variante destructive."""
    html = cliente_admin.get("/documentos").text
    botones = re.findall(
        r'<button class="([^"]*)"[^>]*><span class="c-button__texto">Dar de baja<',
        html,
    )
    assert botones and all(b == "c-button c-button--destructive" for b in botones)


def test_vc138_documentos_confirmar_y_reintentar_tienen_spinner_y_hx_disabled_elt(
    cliente_admin, post_csrf,
):
    """VC-138 (parte iteración 9): Reintentar indexación y Confirmar llevan hx-disabled-elt="this"
    y un spinner con hx-indicator."""
    # En la siembra demo los documentos arrancan con indexado=0 → aparece Reintentar indexación.
    html_docs = cliente_admin.get("/documentos").text
    m_reint = re.search(
        r'<button\b([^>]*)><span class="c-button__texto">Reintentar indexación</span>(.*?)</button>',
        html_docs,
        re.S,
    )
    assert m_reint, "No se encontró el botón Reintentar indexación"
    assert 'hx-disabled-elt="this"' in m_reint.group(1)
    assert 'hx-indicator="find .c-spinner"' in m_reint.group(1)
    assert 'class="c-spinner"' in m_reint.group(2)

    # Revisar un acta válida → aparece el botón Confirmar con progreso.
    acta_nueva = (
        "# Acta de Asamblea — 01/12/2026\n\n"
        "<!-- fecha: 2026-12-01 -->\n\n"
        "## ACTA-2026-12-01#1 · Firmantes\n"
        "Se designa a los firmantes del acta.\n"
    )
    r_rev = post_csrf(
        cliente_admin,
        "/documentos/revisar",
        {"tipo": "Acta"},
        files={"archivo": ("acta-2026.md", acta_nueva.encode("utf-8"), "text/markdown")},
        headers={"HX-Request": "true"},
    )
    assert r_rev.status_code == 200
    m_conf = re.search(
        r'<button\b([^>]*)><span class="c-button__texto">Confirmar</span>(.*?)</button>',
        r_rev.text,
        re.S,
    )
    assert m_conf, "No se encontró el botón Confirmar"
    assert 'hx-disabled-elt="this"' in m_conf.group(1)
    assert 'hx-indicator="find .c-spinner"' in m_conf.group(1)
    assert 'class="c-spinner"' in m_conf.group(2)


def test_vc138_simulador_enviar_tiene_spinner_y_hx_disabled_elt(cliente_admin, monkeypatch):
    """VC-138 (parte iteración 10): el botón Enviar del simulador lleva hx-disabled-elt="this"
    y un spinner con hx-indicator (BR-042)."""
    monkeypatch.setenv("ELISEO_DEMO", "1")
    html = cliente_admin.get("/simulador").text
    m = re.search(
        r'<button\b([^>]*)><span class="c-button__texto">Enviar</span>(.*?)</button>',
        html,
        re.S,
    )
    assert m, "No se encontró el botón Enviar en /simulador"
    assert 'hx-post="/simulador/mensaje"' in m.group(1)
    assert 'hx-disabled-elt="this"' in m.group(1)
    assert 'hx-indicator="find .c-spinner"' in m.group(1)
    assert 'class="c-spinner"' in m.group(2)
