"""Verificación de punta a punta del panel web (VC-140: NFR-001 a NFR-010, VC-038 y VC-080).

Levanta el panel con una base SQLite temporal sembrada con `scripts/seed_db.py` (en un puerto
libre, sin tocar `data/` ni `.env`) y ejecuta todas las verificaciones de rendimiento, peso,
contraste, tamaño de toque, teclado, ancho chico, texto al 200 %, movimiento reducido, cookie de
sesión, pytest y retiro del paquete del panel anterior.

Uso:
    .venv/bin/python scripts/verificar_panel.py
"""
from __future__ import annotations

import math
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent
WEB = RAIZ / "eliseo" / "web"
CSS = WEB / "static" / "css"
CSS_COMPONENTES = CSS / "components"

LIMITE_P95_MS = 300.0
LIMITE_CSS_BYTES = 60 * 1024
LIMITE_JS_BYTES = 70 * 1024
CONTRASTE_MINIMO = 4.5
DURACION_COOKIE_SEG = 12 * 60 * 60

COMPONENTES_INTERACTIVOS = (
    "button",
    "icon_button",
    "nav_pills",
    "building_picker",
    "filter_tile",
    "inbox_row",
    "unit_cell",
    "segmented",
    "field",
)

PARES_CONTRASTE = (
    *[(fg, bg) for fg in ("--color-text", "--color-text-2", "--color-text-muted")
      for bg in ("--color-surface", "--color-bg", "--color-surface-alt")],
    *[(f"--color-{e}-fg", f"--color-{e}-bg")
      for e in ("urgente", "pendiente", "consulta", "persona", "incompleto", "ok", "danger", "neutral", "inverse")],
    ("--color-danger-text", "--color-danger-bg"),
    ("--color-on-brand", "--color-brand"),
    ("--color-on-brand-muted", "--color-brand"),
    ("--color-brand-strong", "--color-surface"),
    ("--color-brand-hover", "--color-surface"),
)


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _env_aislado(tmpdir: Path, secreto: str) -> dict[str, str]:
    env = os.environ.copy()
    env.update({
        "ELISEO_DB_URL": "",
        "ELISEO_DB_PATH": str(tmpdir / "eliseo.db"),
        "ELISEO_CHECKPOINT_DB": str(tmpdir / "grafos.db"),
        "ELISEO_ARCHIVOS_DIR": str(tmpdir / "archivos"),
        "SUPABASE_URL": "",
        "SUPABASE_ANON_KEY": "",
        "SUPABASE_SERVICE_ROLE_KEY": "",
        "ELISEO_DEMO": "1",
        "ELISEO_SESSION_SECRET": secreto,
        "INTAKE_MODO": "reglas",
        "GASTOS_MODO": "codigo",
        "DOCUMENTAL_MODO": "retriever",
        "MEDIADOR_MODO": "codigo",
    })
    return env


def _sembrar_base_temporal(env: dict[str, str]) -> dict[str, str | int]:
    """Siembra la base temporal en un subproceso aislado para no cargar config/.env en este proceso."""
    codigo = """
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from scripts.seed_db import seed, cuenta_demo
from eliseo import cuentas
from eliseo.grafo import runtime
from eliseo.panel import padron, servicio
from eliseo.plataforma import escritura
from eliseo.plataforma.db import get_conn
from eliseo.schemas import Adjunto, MensajeEntrante

seed()
conn = get_conn()
demo = cuentas.autenticar(*cuenta_demo(), conn=conn)

# Una urgencia en R4520 para que la bandeja tenga contenido real.
vecinos = {v["unidad_id"]: v for v in servicio.vecinos(demo, "R4520", conn=conn)}
urg_id = escritura.crear_derivacion(
    conn, "urgencia", "Hay olor a gas en el palier del segundo piso.",
    consorcio_id="R4520", unidad_id="R4520-2A", telefono=vecinos["R4520-2A"]["telefono"],
)

# Un caso real en el nodo panel (esperando decisión) para /casos/{id} y el diálogo de confirmación.
runtime._grafos.cache_clear()
runtime._checkpointer.cache_clear()
def enviar(texto="", **kw):
    return runtime.procesar_mensaje(MensajeEntrante(chat_id="verif-4b", usuario_canal_id="verif-4b", texto=texto, **kw))
enviar(telefono_compartido=vecinos["R4520-4B"]["telefono"])
enviar("Hay humedad en el techo del baño")
enviar("gotea desde hace una semana")
enviar(adjuntos=[Adjunto(tipo="foto", file_id="foto-verif")])
(caso_id,) = conn.execute("SELECT MAX(caso_id) FROM casos").fetchone()

# Un segundo edificio (nombre posterior a "Consorcio Rivadavia 4520") con 10 deptos (A..J) para VC-038.
unidades_10 = [
    padron.UnidadNueva(piso=p, depto=d, coeficiente="0.0500")
    for p in (1, 2)
    for d in "ABCDEFGHIJ"
]
edificio_10 = padron.alta_consorcio(
    demo, "Torre Diez Deptos", "Av. Santa Fe 3100, CABA", "911", unidades_10, conn=conn,
)
email, password = cuenta_demo()
print(json.dumps({
    "caso_id": caso_id,
    "urgencia_id": urg_id,
    "edificio_10": edificio_10,
    "email": email,
    "password": password,
}))
"""
    r = subprocess.run(
        [sys.executable, "-c", codigo],
        cwd=str(RAIZ),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    import json
    lineas = [ln for ln in r.stdout.strip().splitlines() if ln.strip()]
    return json.loads(lineas[-1])


def _esperar_servidor(base_url: str, proc: subprocess.Popen, timeout: float = 20.0) -> None:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        if proc.poll() is not None:
            salida = proc.stdout.read() if proc.stdout else ""
            raise RuntimeError(f"uvicorn terminó antes de arrancar (código {proc.returncode}): {salida}")
        try:
            resp = httpx.get(f"{base_url}/ingreso", timeout=1.0)
            if resp.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.1)
    raise RuntimeError(f"uvicorn no respondió en {base_url} tras {timeout:.0f} s")


def _sin_comentarios(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _hex_a_rgb(valor: str) -> tuple[float, float, float]:
    h = valor.strip().lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _luminancia(rgb: tuple[float, float, float]) -> float:
    def canal(v: float) -> float:
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)


def _contraste(c1: str, c2: str) -> float:
    l1, l2 = _luminancia(_hex_a_rgb(c1)), _luminancia(_hex_a_rgb(c2))
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


# ------------------------------------------------------------------ Verificaciones individuales

def verificar_nfr001_tiempo(base_url: str, rutas_auth: list[str], email: str, password: str) -> list[str]:
    fallas: list[str] = []
    with httpx.Client(base_url=base_url, follow_redirects=False) as client:
        r = client.post("/ingreso", data={"email": email, "password": password})
        if r.status_code != 303:
            return [f"NFR-001: fallo al iniciar sesión ({r.status_code})"]
        # Calentamiento mínimo de la sesión
        client.get("/")
        resumen = []
        for ruta in rutas_auth:
            tiempos: list[float] = []
            for _ in range(20):
                resp = client.get(ruta)
                if resp.status_code != 200:
                    fallas.append(f"NFR-001: GET {ruta} devolvió {resp.status_code}")
                    break
                st = resp.headers.get("server-timing", "")
                m = re.search(r"app;dur=([\d.]+)", st)
                if not m:
                    fallas.append(f"NFR-001: GET {ruta} sin encabezado Server-Timing válido ({st!r})")
                    break
                tiempos.append(float(m.group(1)))
            if len(tiempos) == 20:
                tiempos.sort()
                p95 = tiempos[math.ceil(0.95 * len(tiempos)) - 1]
                resumen.append(f"{ruta}={p95:.1f}ms")
                if p95 > LIMITE_P95_MS:
                    fallas.append(f"NFR-001: GET {ruta} p95={p95:.1f} ms > {LIMITE_P95_MS:.0f} ms")
        print("  NFR-001 p95:", ", ".join(resumen))
    return fallas


def verificar_nfr002_peso_y_dominios(base_url: str, rutas_auth: list[str], email: str, password: str) -> list[str]:
    fallas: list[str] = []
    tamanos: dict[str, int] = {}
    patron_externo = re.compile(r"""(?:href|src|action)\s*=\s*["'](https?://[^"']+)["']""", re.I)

    def tamano(client: httpx.Client, url: str) -> int:
        if url not in tamanos:
            resp = client.get(url, headers={"Accept-Encoding": "identity"})
            if resp.status_code != 200:
                fallas.append(f"NFR-002: recurso {url} devolvió {resp.status_code}")
                return 0
            tamanos[url] = len(resp.content)
        return tamanos[url]

    max_css = (0, "")
    max_js = (0, "")
    with httpx.Client(base_url=base_url, follow_redirects=False) as client:
        paginas_html = [("/ingreso", client.get("/ingreso"))]
        client.post("/ingreso", data={"email": email, "password": password})
        for ruta in rutas_auth:
            paginas_html.append((ruta, client.get(ruta)))

        for ruta, resp in paginas_html:
            if resp.status_code != 200:
                fallas.append(f"NFR-002: GET {ruta} devolvió {resp.status_code}")
                continue
            html = resp.text
            css_urls = re.findall(r'<link[^>]+rel="stylesheet"[^>]+href="([^"]+)"', html)
            js_urls = re.findall(r'<script[^>]+src="([^"]+)"', html)
            total_css = sum(tamano(client, u) for u in css_urls)
            total_js = sum(tamano(client, u) for u in js_urls)
            if total_css > max_css[0]:
                max_css = (total_css, ruta)
            if total_js > max_js[0]:
                max_js = (total_js, ruta)
            if total_css > LIMITE_CSS_BYTES:
                fallas.append(f"NFR-002: {ruta} carga {total_css / 1024:.2f} KB de CSS (> 60 KB)")
            if total_js > LIMITE_JS_BYTES:
                fallas.append(f"NFR-002: {ruta} carga {total_js / 1024:.2f} KB de JS (> 70 KB)")
            for ext in patron_externo.findall(html):
                host = urlparse(ext).hostname or ""
                if host not in {"127.0.0.1", "localhost"}:
                    fallas.append(f"NFR-002: {ruta} referencia dominio externo {ext}")
    print(f"  NFR-002 max CSS: {max_css[0] / 1024:.2f} KB ({max_css[1]}), max JS: {max_js[0] / 1024:.2f} KB ({max_js[1]})")
    return fallas


def verificar_nfr003_contraste() -> list[str]:
    fallas: list[str] = []
    css = _sin_comentarios((CSS / "tokens.css").read_text(encoding="utf-8"))
    tokens = {n: v.strip() for n, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", css)}
    minimo = 999.0
    par_min = ("", "")
    for fg, bg in PARES_CONTRASTE:
        if fg not in tokens or bg not in tokens:
            fallas.append(f"NFR-003: falta token {fg} o {bg} en tokens.css")
            continue
        ratio = _contraste(tokens[fg], tokens[bg])
        if ratio < minimo:
            minimo, par_min = ratio, (fg, bg)
        if ratio < CONTRASTE_MINIMO:
            fallas.append(f"NFR-003: contraste {ratio:.2f}:1 (< 4,5:1) para {fg} ({tokens[fg]}) sobre {bg} ({tokens[bg]})")
    print(f"  NFR-003 pares verificados: {len(PARES_CONTRASTE)}, mínimo: {minimo:.2f}:1 ({par_min[0]} sobre {par_min[1]})")
    return fallas


def verificar_nfr004_tap_targets() -> list[str]:
    fallas: list[str] = []
    for comp in COMPONENTES_INTERACTIVOS:
        ruta = CSS_COMPONENTES / f"{comp}.css"
        if not ruta.exists():
            fallas.append(f"NFR-004: falta {ruta.relative_to(RAIZ)}")
            continue
        texto = _sin_comentarios(ruta.read_text(encoding="utf-8"))
        tiene_alto = bool(re.search(r"\b(?:min-height|height)\s*:\s*var\(--tap\)", texto))
        tiene_ancho = bool(re.search(r"\b(?:min-width|width)\s*:\s*var\(--tap\)", texto))
        if not tiene_alto:
            fallas.append(f"NFR-004: {comp}.css no declara min-height/height: var(--tap)")
        if not tiene_ancho:
            fallas.append(f"NFR-004: {comp}.css no declara min-width/width: var(--tap)")
    print(f"  NFR-004 componentes interactivos verificados: {len(COMPONENTES_INTERACTIVOS)}")
    return fallas


def verificar_nfr009_cookie_y_secreto(base_url: str, email: str, password: str, env_base: dict[str, str]) -> list[str]:
    fallas: list[str] = []
    # 1. Atributos en localhost (sin Secure)
    with httpx.Client(base_url=base_url, follow_redirects=False) as client:
        r = client.post("/ingreso", data={"email": email, "password": password})
        cookies = [c for c in r.headers.get_list("set-cookie") if c.startswith("eliseo_sesion=")]
        if not cookies:
            fallas.append("NFR-009: POST /ingreso no devolvió cookie eliseo_sesion")
        else:
            c = cookies[0].lower()
            if "httponly" not in c:
                fallas.append(f"NFR-009: falta HttpOnly en cookie ({cookies[0]})")
            if "samesite=lax" not in c:
                fallas.append(f"NFR-009: falta SameSite=Lax en cookie ({cookies[0]})")
            if f"max-age={DURACION_COOKIE_SEG}" not in c:
                fallas.append(f"NFR-009: falta Max-Age={DURACION_COOKIE_SEG} (12 h) en cookie ({cookies[0]})")
            if "; secure" in c:
                fallas.append(f"NFR-009: cookie en 127.0.0.1 no debe llevar Secure ({cookies[0]})")

    # 2. Atributo Secure con host no local
    with httpx.Client(base_url=base_url, follow_redirects=False) as client:
        r = client.post("/ingreso", data={"email": email, "password": password},
                        headers={"Host": "panel.eliseo.example"})
        cookies = [c for c in r.headers.get_list("set-cookie") if c.startswith("eliseo_sesion=")]
        if not cookies or "; secure" not in cookies[0].lower():
            fallas.append(f"NFR-009: cookie con host no local debe llevar Secure ({cookies})")

    # 3. Arranque sin secreto y con secreto < 32 caracteres
    for etiqueta, valor in (("vacío", ""), ("corto (<32)", "corto-de-menos-de-32-chars")):
        env_malo = env_base.copy()
        env_malo["ELISEO_SESSION_SECRET"] = valor
        r_proc = subprocess.run(
            [sys.executable, "-c", "from eliseo.web.app import crear_app; crear_app()"],
            cwd=str(RAIZ),
            env=env_malo,
            capture_output=True,
            text=True,
        )
        if r_proc.returncode == 0:
            fallas.append(f"NFR-009: crear_app() arrancó con ELISEO_SESSION_SECRET {etiqueta}")
    print("  NFR-009 cookie (HttpOnly, SameSite=Lax, Max-Age=43200, Secure fuera de localhost) y secreto OK")
    return fallas


def verificar_nfr010_pytest_y_retiro() -> list[str]:
    fallas: list[str] = []
    paquete_retirado = "stream" + "lit"
    patron = re.compile(rf"\b{paquete_retirado}\b", re.I)
    for carpeta in ("eliseo", "tests", "scripts"):
        for py in sorted((RAIZ / carpeta).rglob("*.py")):
            texto = py.read_text(encoding="utf-8")
            if patron.search(texto):
                fallas.append(f"NFR-010: referencia a {paquete_retirado} en {py.relative_to(RAIZ)}")
    # Suite completa de pytest
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=str(RAIZ),
        capture_output=True,
        text=True,
    )
    ultima = (r.stdout.strip().splitlines() or [""])[-1]
    print(f"  NFR-010 pytest: {ultima}")
    if r.returncode != 0:
        fallas.append(f"NFR-010: pytest falló (código {r.returncode}):\n{r.stdout}\n{r.stderr}")
    return fallas


def verificar_navegador(
    base_url: str,
    rutas_auth: list[str],
    caso_id: int,
    edificio_10: str,
    email: str,
    password: str,
) -> list[str]:
    """Corre en Chromium real: NFR-005, NFR-006, NFR-007, NFR-008, VC-038, VC-080 y 0 pedidos externos."""
    fallas: list[str] = []
    externos: list[str] = []

    js_foco_visible = """() => {
        const el = document.activeElement;
        if (!el || el === document.body || el === document.documentElement) {
            return { ok: false, desc: 'body/html' };
        }
        const desc = el.tagName.toLowerCase() + (el.className ? '.' + String(el.className).trim().replace(/\\s+/g, '.') : '');
        const tieneAnillo = (node) => {
            const st = getComputedStyle(node);
            const ow = parseFloat(st.outlineWidth) || 0;
            if (st.outlineStyle !== 'none' && ow > 0) return true;
            if (st.boxShadow && st.boxShadow !== 'none') return true;
            return false;
        };
        if (tieneAnillo(el)) return { ok: true, desc };
        // Radio visualmente oculto dentro de c-segmented: el anillo va en el label hermano.
        if (el.classList.contains('c-segmented__input') && el.nextElementSibling && tieneAnillo(el.nextElementSibling)) {
            return { ok: true, desc: desc + '+label' };
        }
        return { ok: false, desc };
    }"""

    js_texto_cortado_200 = """() => {
        const problemas = [];
        const vw = window.innerWidth;
        if (document.documentElement.scrollWidth > vw + 1) {
            problemas.push(`documento scrollWidth=${document.documentElement.scrollWidth} > innerWidth=${vw}`);
        }
        const tieneAncestroDesplazable = (el) => {
            let p = el.parentElement;
            while (p && p !== document.body) {
                const st = getComputedStyle(p);
                if (st.overflowX === 'auto' || st.overflowX === 'scroll') return true;
                p = p.parentElement;
            }
            return false;
        };
        const esVisible = (el) => {
            const st = getComputedStyle(el);
            if (st.display === 'none' || st.visibility === 'hidden' || st.opacity === '0') return false;
            if (el.classList.contains('u-sr-only')) return false;
            if (el.closest('[hidden], dialog:not([open]), .u-sr-only')) return false;
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0;
        };
        const saltados = new Set(['SCRIPT', 'STYLE', 'SVG', 'PATH', 'INPUT', 'TEXTAREA', 'SELECT', 'OPTION']);
        for (const el of document.querySelectorAll('*')) {
            if (saltados.has(el.tagName)) continue;
            if (!esVisible(el)) continue;
            let tieneTexto = false;
            for (const n of el.childNodes) {
                if (n.nodeType === 3 && n.textContent.trim().length > 0) {
                    tieneTexto = true;
                    break;
                }
            }
            if (!tieneTexto) continue;
            const st = getComputedStyle(el);
            if (st.overflowX === 'auto' || st.overflowX === 'scroll') continue;
            if (tieneAncestroDesplazable(el)) continue;
            // Elipsis explícita en títulos/subtítulos truncados de bandeja/celda.
            if (st.textOverflow === 'ellipsis' && st.overflow === 'hidden') continue;
            if (el.scrollWidth > el.clientWidth + 2) {
                const tag = el.tagName.toLowerCase() + (el.className ? '.' + String(el.className).trim().replace(/\\s+/g, '.') : '');
                problemas.push(`${tag} ("${el.textContent.trim().slice(0, 30)}"): scrollWidth=${el.scrollWidth} > clientWidth=${el.clientWidth}`);
            }
        }
        return problemas;
    }"""

    def registrar_pedido(req) -> None:
        host = urlparse(req.url).hostname or ""
        if host and host not in {"127.0.0.1", "localhost"}:
            externos.append(req.url)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            # --- 1. NFR-005 y NFR-006 en 375 px y 1440 px ---
            for ancho, alto in ((375, 812), (1440, 900)):
                context = browser.new_context(viewport={"width": ancho, "height": alto})
                page = context.new_page()
                page.on("request", registrar_pedido)

                # Página pública /ingreso
                page.goto(f"{base_url}/ingreso", wait_until="networkidle")
                sw = page.evaluate("document.documentElement.scrollWidth")
                iw = page.evaluate("window.innerWidth")
                if sw > iw:
                    fallas.append(f"NFR-006 ({ancho}px): /ingreso scrollWidth={sw} > innerWidth={iw}")

                # Recorrer con Tab los controles de /ingreso y verificar foco visible
                vistos_ingreso = 0
                for _ in range(6):
                    page.keyboard.press("Tab")
                    es_body = page.evaluate("document.activeElement === document.body || document.activeElement === document.documentElement")
                    if es_body:
                        continue
                    vistos_ingreso += 1
                    res = page.evaluate(js_foco_visible)
                    if not res["ok"]:
                        fallas.append(f"NFR-005 ({ancho}px): /ingreso foco no visible en {res['desc']}")
                        break
                if vistos_ingreso < 3:
                    fallas.append(f"NFR-005 ({ancho}px): /ingreso solo enfocó {vistos_ingreso} controles (esperado >= 3)")

                # Ingresar con la cuenta demo
                page.fill('input[name="email"]', email)
                page.fill('input[name="password"]', password)
                with page.expect_navigation(wait_until="networkidle"):
                    page.click('button[type="submit"]')
                if urlparse(page.url).path != "/":
                    fallas.append(f"NFR-005 ({ancho}px): login no redirigió a / ({page.url})")
                    context.close()
                    continue

                # Verificar cada página autenticada: sin scroll horizontal + foco visible con Tab
                for ruta in rutas_auth:
                    page.goto(f"{base_url}{ruta}", wait_until="networkidle")
                    sw = page.evaluate("document.documentElement.scrollWidth")
                    iw = page.evaluate("window.innerWidth")
                    if sw > iw:
                        fallas.append(f"NFR-006 ({ancho}px): {ruta} scrollWidth={sw} > innerWidth={iw}")

                    # Recorrer controles con Tab (hasta 18 saltos por página para cubrir barra + controles)
                    vistos = 0
                    for _ in range(18):
                        page.keyboard.press("Tab")
                        es_body = page.evaluate("document.activeElement === document.body || document.activeElement === document.documentElement")
                        if es_body:
                            continue
                        vistos += 1
                        res = page.evaluate(js_foco_visible)
                        if not res["ok"]:
                            fallas.append(f"NFR-005 ({ancho}px): {ruta} sin foco visible en {res['desc']}")
                            break
                    if vistos == 0:
                        fallas.append(f"NFR-005 ({ancho}px): {ruta} ningún control recibió foco por Tab")

                # Diálogo de confirmación en /casos/{id}: abrir, atrapar foco y cerrar con Escape
                page.goto(f"{base_url}/casos/{caso_id}", wait_until="networkidle")
                disparador = page.locator("[data-decision-submit]")
                disparador.focus()
                disparador.press("Enter")
                page.wait_for_selector("dialog[open][data-confirm-dialog]", timeout=5000)
                for tecla in ("Tab", "Tab", "Tab", "Shift+Tab", "Shift+Tab"):
                    page.keyboard.press(tecla)
                    adentro = page.evaluate(
                        "Boolean(document.activeElement && document.activeElement.closest('dialog[open][data-confirm-dialog]'))"
                    )
                    if not adentro:
                        fallas.append(f"NFR-005 ({ancho}px): el foco salió del confirm_dialog al pulsar {tecla}")
                        break
                page.keyboard.press("Escape")
                abierto = page.evaluate("Boolean(document.querySelector('dialog[open][data-confirm-dialog]'))")
                if abierto:
                    fallas.append(f"NFR-005 ({ancho}px): Escape no cerró confirm_dialog en /casos/{caso_id}")
                volvio = page.evaluate("Boolean(document.activeElement && document.activeElement.hasAttribute('data-decision-submit'))")
                if not volvio:
                    fallas.append(f"NFR-005 ({ancho}px): el foco no volvió al control que abrió confirm_dialog")

                # --- 2. VC-038 en 375 px: edificio con 10 deptos ---
                if ancho == 375:
                    # Cambiar al edificio de 10 deptos usando el selector
                    page.goto(f"{base_url}/", wait_until="networkidle")
                    page.click('[data-building-picker] [aria-haspopup="listbox"]')
                    with page.expect_navigation(wait_until="networkidle"):
                        page.click(f'button[name="consorcio_id"][value="{edificio_10}"]')
                    sw_doc = page.evaluate("document.documentElement.scrollWidth")
                    iw_doc = page.evaluate("window.innerWidth")
                    corte = page.evaluate("""() => {
                        const el = document.querySelector('.c-building-elevation--completa');
                        if (!el) return null;
                        return { sw: el.scrollWidth, cw: el.clientWidth, ox: getComputedStyle(el).overflowX };
                    }""")
                    if sw_doc > iw_doc:
                        fallas.append(f"VC-038: con 10 deptos a 375 px el documento tiene scroll horizontal ({sw_doc} > {iw_doc})")
                    if not corte or corte["sw"] <= corte["cw"] or corte["ox"] not in ("auto", "scroll"):
                        fallas.append(f"VC-038: el corte de 10 deptos no se desplaza dentro de su tarjeta ({corte})")
                    else:
                        print(f"  VC-038 (375 px, 10 deptos): doc={sw_doc}/{iw_doc}px, corte={corte['sw']}/{corte['cw']}px ({corte['ox']})")
                    # Restaurar Rivadavia 4520
                    page.click('[data-building-picker] [aria-haspopup="listbox"]')
                    with page.expect_navigation(wait_until="networkidle"):
                        page.click('button[name="consorcio_id"][value="R4520"]')

                # --- 3. VC-080 en 1440 px: recalcular total de coeficientes sin pedidos al servidor ---
                if ancho == 1440:
                    page.goto(f"{base_url}/edificios/R4520", wait_until="networkidle")
                    pedidos_durante_edicion: list[str] = []
                    page.on("request", lambda req: pedidos_durante_edicion.append(req.url))
                    primer_input = page.locator("[data-coef-input]").first
                    valor_actual = float(primer_input.input_value().replace(",", "."))
                    valor_nuevo = f"{valor_actual - 0.01:.4f}".replace(".", ",")
                    primer_input.fill(valor_nuevo)
                    total_texto = (page.locator("[data-coef-total]").text_content() or "").strip()
                    tiene_error = page.locator("[data-coef-total]").evaluate(
                        "el => el.classList.contains('c-coefficient-bar__total--error')"
                    )
                    color_total = page.locator("[data-coef-total]").evaluate("el => getComputedStyle(el).color")
                    if pedidos_durante_edicion:
                        fallas.append(f"VC-080: editar coeficiente hizo pedidos al servidor: {pedidos_durante_edicion}")
                    if total_texto != "0,9900":
                        fallas.append(f"VC-080: total esperado '0,9900', obtenido {total_texto!r}")
                    if not tiene_error or color_total != "rgb(198, 42, 47)":
                        fallas.append(f"VC-080: total no se mostró en rojo (clase error={tiene_error}, color={color_total})")
                    else:
                        print(f"  VC-080 (navegador): total={total_texto}, color={color_total}, pedidos=0")

                context.close()

            # --- 4. NFR-007: tamaño de fuente base al 200 % ---
            ctx_200 = browser.new_context(viewport={"width": 1440, "height": 900})
            page_200 = ctx_200.new_page()
            page_200.on("request", registrar_pedido)
            page_200.add_init_script("document.addEventListener('DOMContentLoaded', () => { document.documentElement.style.fontSize = '200%'; });")
            page_200.goto(f"{base_url}/ingreso", wait_until="networkidle")
            probs = page_200.evaluate(js_texto_cortado_200)
            for pr in probs:
                fallas.append(f"NFR-007 (200%): /ingreso {pr}")
            page_200.fill('input[name="email"]', email)
            page_200.fill('input[name="password"]', password)
            with page_200.expect_navigation(wait_until="networkidle"):
                page_200.click('button[type="submit"]')
            for ruta in rutas_auth:
                page_200.goto(f"{base_url}{ruta}", wait_until="networkidle")
                probs = page_200.evaluate(js_texto_cortado_200)
                for pr in probs:
                    fallas.append(f"NFR-007 (200%): {ruta} {pr}")
            ctx_200.close()
            print(f"  NFR-007 (200%): {len(rutas_auth) + 1} páginas verificadas")

            # --- 5. NFR-008: prefers-reduced-motion: reduce ---
            ctx_rm = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
            page_rm = ctx_rm.new_page()
            page_rm.on("request", registrar_pedido)
            page_rm.goto(f"{base_url}/ingreso", wait_until="networkidle")
            page_rm.fill('input[name="email"]', email)
            page_rm.fill('input[name="password"]', password)
            with page_rm.expect_navigation(wait_until="networkidle"):
                page_rm.click('button[type="submit"]')
            page_rm.goto(f"{base_url}/simulador", wait_until="networkidle")
            anim = page_rm.evaluate("""() => {
                const sp = document.querySelector('.c-spinner');
                if (!sp) return null;
                sp.classList.add('htmx-request');
                return getComputedStyle(sp).animationName;
            }""")
            if anim != "none":
                fallas.append(f"NFR-008: .c-spinner con prefers-reduced-motion tiene animation-name={anim!r} (esperado 'none')")
            else:
                print(f"  NFR-008 (prefers-reduced-motion): .c-spinner animation-name={anim}")
            ctx_rm.close()
        finally:
            browser.close()

    if externos:
        fallas.append(f"NFR-002 (navegador): pedidos a dominios externos: {externos}")
    return fallas


def main() -> int:
    fallas: list[str] = []
    secreto = secrets.token_hex(32)
    puerto = _puerto_libre()
    base_url = f"http://127.0.0.1:{puerto}"

    print("Verificando el panel web (VC-140, VC-038, VC-080)...")

    # Chequeos estáticos (sin servidor)
    fallas.extend(verificar_nfr003_contraste())
    fallas.extend(verificar_nfr004_tap_targets())

    with tempfile.TemporaryDirectory(prefix="eliseo-verif-") as tmp:
        env = _env_aislado(Path(tmp), secreto)
        datos = _sembrar_base_temporal(env)
        caso_id = int(datos["caso_id"])
        edificio_10 = str(datos["edificio_10"])
        email = str(datos["email"])
        password = str(datos["password"])

        rutas_auth = [
            "/",
            "/casos",
            f"/casos/{caso_id}",
            "/edificios",
            "/edificios/nuevo",
            "/edificios/R4520",
            "/vecinos",
            "/documentos",
            "/configuracion",
            "/simulador",
        ]

        proc = subprocess.Popen(
            [
                sys.executable, "-m", "uvicorn", "eliseo.web.app:crear_app",
                "--factory", "--workers", "1",
                "--host", "127.0.0.1", "--port", str(puerto),
                "--log-level", "warning",
            ],
            cwd=str(RAIZ),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            _esperar_servidor(base_url, proc)
            fallas.extend(verificar_nfr001_tiempo(base_url, rutas_auth, email, password))
            fallas.extend(verificar_nfr002_peso_y_dominios(base_url, rutas_auth, email, password))
            fallas.extend(verificar_nfr009_cookie_y_secreto(base_url, email, password, env))
            fallas.extend(verificar_navegador(base_url, rutas_auth, caso_id, edificio_10, email, password))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    fallas.extend(verificar_nfr010_pytest_y_retiro())

    if fallas:
        print("\nFALLAS ENCONTRADAS:")
        for f in fallas:
            print(f"  - {f}")
        return 1

    print("\nOK: todas las verificaciones de VC-140 (NFR-001 a NFR-010), VC-038 y VC-080 pasaron.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
