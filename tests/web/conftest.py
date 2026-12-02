"""Fixtures de la capa web (spec panel-web).

- `app_web`: la app de `crear_app()` sobre un SQLite temporal sembrado como en `tests/conftest.py`
  (fixture `db_path`), con `ELISEO_SESSION_SECRET` de prueba y `ELISEO_DEMO=0`.
- `cliente`: un `TestClient` sin sesión, con base `http://localhost` (ahí la cookie no lleva
  `Secure`, así el cliente la manda por http).
- `cliente_admin`: un `TestClient` ya ingresado con la cuenta de demo (`admin@demo.eliseo.test`).
- `post_csrf(cliente, url, data=None, **kw)`: POST con el token CSRF de la sesión del cliente.
- `ingresar(cliente, email=None, password=None)`: POST /ingreso (por defecto, la cuenta de demo).
- `datos_sesion(cliente)`: el contenido de la cookie de sesión (admin_id, sid, csrf, uso).
  (Los tres son fixtures que devuelven la función.)
- `nuevo_cliente()` (fixture `fabrica_clientes`): otro cliente sin sesión sobre la misma app.
- `edificios_extra`: siembra Acoyte 455 y Corrientes 1200 (Administración Méndez), la Administración
  Pereyra con Avenida de Mayo 900 y una administración sin edificios; devuelve ids y cuentas.
- `edificio_en_sesion(cliente)`: el edificio activo guardado en la cookie; `picker`: (nombre que
  muestra el selector, lista de opciones) a partir del HTML.

VC-124 (BR-005): todo cliente de estas fixtures registra cada URL que pide, y al terminar cada
test se verifica que ninguna tenga un teléfono ni un `@`.
"""
import base64
import json
import re

import pytest
from fastapi.testclient import TestClient

SECRETO_PRUEBA = "secreto-de-prueba-del-panel-web-0123456789"
BASE_URL = "http://localhost"
PATRON_DATO_PERSONAL = re.compile(r"\+?\d{10,}|@")

URLS_PEDIDAS: list[str] = []


class ClienteRegistrado(TestClient):
    """TestClient que anota cada URL pedida (VC-124)."""

    def request(self, method, url, *args, **kwargs):
        respuesta = super().request(method, url, *args, **kwargs)
        URLS_PEDIDAS.append(str(respuesta.request.url))
        for anterior in respuesta.history:
            URLS_PEDIDAS.append(str(anterior.request.url))
        return respuesta


def urls_con_datos_personales(urls) -> list[str]:
    return [u for u in urls if PATRON_DATO_PERSONAL.search(u)]


@pytest.fixture(autouse=True)
def sin_datos_personales_en_urls():
    """VC-124: corre en cada test de tests/web/."""
    inicio = len(URLS_PEDIDAS)
    yield
    malas = urls_con_datos_personales(URLS_PEDIDAS[inicio:])
    assert not malas, f"URLs con teléfono o email (BR-005): {malas}"


@pytest.fixture
def app_web(db_path, monkeypatch):
    monkeypatch.setenv("ELISEO_SESSION_SECRET", SECRETO_PRUEBA)
    monkeypatch.setenv("ELISEO_DEMO", "0")
    from eliseo.web.app import crear_app

    return crear_app()


@pytest.fixture
def fabrica_clientes(app_web):
    def nuevo_cliente(base_url: str = BASE_URL) -> ClienteRegistrado:
        return ClienteRegistrado(app_web, base_url=base_url)

    return nuevo_cliente


@pytest.fixture
def cliente(fabrica_clientes):
    return fabrica_clientes()


def ingresar(c: TestClient, email: str | None = None, password: str | None = None):
    from scripts.seed_db import cuenta_demo

    demo_email, demo_password = cuenta_demo()
    return c.post("/ingreso", data={"email": email or demo_email, "password": password or demo_password},
                  follow_redirects=False)


@pytest.fixture
def cliente_admin(fabrica_clientes):
    c = fabrica_clientes()
    r = ingresar(c)
    assert r.status_code == 303, r.text
    return c


def datos_sesion(c: TestClient) -> dict:
    """El contenido de la cookie de sesión del cliente (firmada, no cifrada)."""
    from eliseo.web.sesion import COOKIE

    valor = c.cookies.get(COOKIE)
    if not valor:
        return {}
    carga = valor.split(".", 1)[0]
    return json.loads(base64.b64decode(carga))


def token_csrf(c: TestClient) -> str:
    return datos_sesion(c).get("csrf", "")


def post_csrf(c: TestClient, url: str, data: dict | None = None, **kwargs):
    """POST con el token CSRF de la sesión en el campo `csrf_token`."""
    return c.post(url, data={**(data or {}), "csrf_token": token_csrf(c)}, **kwargs)


# ------------------------------------------------------------------ edificios extra (iteración 2)

# Lo que siembra `edificios_extra`, además de Rivadavia 4520 (R4520) de la siembra de demo.
# Por nombre, la Administración Méndez queda: Acoyte 455, Corrientes 1200, Rivadavia 4520.
ACOYTE = "ACOYTE-455"           # "Consorcio Acoyte 455": 1°A, 1°B, 2°A (falta 2°B), 1 vecino
CORRIENTES = "CORRIENTES-1200"  # "Consorcio Corrientes 1200": 4 pisos × A, B (8 unidades), 2 vecinos, 1 caso
AVENIDA = "AVENIDA-DE-MAYO-900"  # "Consorcio Avenida de Mayo 900", de la Administración Pereyra
CUENTA_PEREYRA = ("pereyra@eliseo.test", "clave-pereyra-1")  # cuenta de la otra administración
CUENTA_VACIA = ("vacia@eliseo.test", "clave-vacia-1")  # cuenta de una administración sin edificios


def _unidades(pisos: int, deptos: str, sin: tuple = ()):
    from eliseo.panel.padron import UnidadNueva

    posiciones = [(p, d) for p in range(1, pisos + 1) for d in deptos if (p, d) not in sin]
    coef = 1 / len(posiciones)
    us = [UnidadNueva(piso=p, depto=d, coeficiente=f"{coef:.4f}") for p, d in posiciones]
    us[-1].coeficiente = f"{1 - float(f'{coef:.4f}') * (len(us) - 1):.4f}"
    return us


@pytest.fixture
def edificios_extra(db_path):
    """Dos edificios más de la Administración Méndez (Acoyte 455 y Corrientes 1200, con vecinos y un
    caso en Corrientes 4°B), una Administración Pereyra con su cuenta y "Consorcio Avenida de Mayo 900",
    y una administración sin edificios con su cuenta. Todo por los módulos de servicio (`padron`,
    `cuentas`, `escritura`). Devuelve un dict con los ids (ACOYTE, CORRIENTES, AVENIDA, RIVADAVIA,
    CASO_CORRIENTES) y las cuentas (email, contraseña) CUENTA_PEREYRA y CUENTA_VACIA."""
    from eliseo import cuentas
    from eliseo.panel import padron
    from eliseo.plataforma import escritura
    from eliseo.plataforma.db import get_conn
    from eliseo.schemas import Caso, ReclamoBorrador
    from scripts.seed_db import cuenta_demo

    conn = get_conn()
    demo = cuentas.autenticar(*cuenta_demo(), conn=conn)
    acoyte = padron.alta_consorcio(demo, "Consorcio Acoyte 455", "Acoyte 455, CABA", "911",
                                   _unidades(2, "AB", sin=((2, "B"),)), conn=conn)
    padron.alta_vecino(demo, f"{acoyte}-1A", "Inés Acosta", "+5491166660001", conn=conn)
    corrientes = padron.alta_consorcio(demo, "Consorcio Corrientes 1200", "Av. Corrientes 1200, CABA", "911",
                                       _unidades(4, "AB"), conn=conn)
    padron.alta_vecino(demo, f"{corrientes}-4B", "Bruno Cáceres", "+5491166660002", conn=conn)
    padron.alta_vecino(demo, f"{corrientes}-3A", "Carla Díaz", "+5491166660003", conn=conn)
    caso = escritura.registrar_caso(conn, Caso(consorcio_id=corrientes, unidad_id=f"{corrientes}-4B",
                                               reclamo=ReclamoBorrador(descripcion="Humedad en el techo del baño")))

    aid = cuentas.crear_administracion("Administración Pereyra", conn)
    cuentas.crear_administrador(aid, CUENTA_PEREYRA[0], "Pedro Pereyra", CUENTA_PEREYRA[1], conn, con_supabase=False)
    pereyra = cuentas.autenticar(*CUENTA_PEREYRA, conn=conn)
    avenida = padron.alta_consorcio(pereyra, "Consorcio Avenida de Mayo 900", "Av. de Mayo 900, CABA", "911",
                                    _unidades(1, "A"), conn=conn)

    vacia = cuentas.crear_administracion("Administración Vacía", conn)
    cuentas.crear_administrador(vacia, CUENTA_VACIA[0], "Vera Vacía", CUENTA_VACIA[1], conn, con_supabase=False)
    assert (acoyte, corrientes, avenida) == (ACOYTE, CORRIENTES, AVENIDA)
    return {"ACOYTE": acoyte, "CORRIENTES": corrientes, "AVENIDA": avenida, "RIVADAVIA": "R4520",
            "CASO_CORRIENTES": caso.caso_id, "CUENTA_PEREYRA": CUENTA_PEREYRA, "CUENTA_VACIA": CUENTA_VACIA}


def edificio_en_sesion(c: TestClient) -> str | None:
    """El edificio activo guardado en la cookie de sesión del cliente."""
    return datos_sesion(c).get("edificio")


def picker_actual(html: str) -> str | None:
    """El nombre que muestra el selector de edificio de la barra (o None si no hay selector)."""
    m = re.search(r'class="c-building-picker__nombre">([^<]*)<', html)
    return m.group(1) if m else None


def picker_opciones(html: str) -> list[str]:
    """Los nombres de las opciones del selector, en orden."""
    return re.findall(r'class="c-building-picker__opcion-nombre">([^<]*)<', html)


# Los helpers también como fixtures (los tests no importan conftest).
@pytest.fixture(name="edificio_en_sesion")
def _edificio_en_sesion():
    return edificio_en_sesion


@pytest.fixture(name="picker")
def _picker():
    """(picker_actual, picker_opciones)."""
    return picker_actual, picker_opciones


@pytest.fixture(name="post_csrf")
def _post_csrf():
    return post_csrf


@pytest.fixture(name="ingresar")
def _ingresar():
    return ingresar


@pytest.fixture(name="datos_sesion")
def _datos_sesion():
    return datos_sesion


@pytest.fixture(name="registro_urls")
def _registro_urls():
    """(lista de URLs pedidas, función que devuelve las que tienen datos personales)."""
    return URLS_PEDIDAS, urls_con_datos_personales


# ------------------------------------------------------------------ bandeja (iteración 3)

TEXTO_URGENCIA = "Hay mucho olor a gas en el palier del segundo."
TEXTO_SIN_FUENTE = "¿Puedo poner un split en el balcón?"
TEXTO_HABLAR = "Quiero hablar con alguien por la deuda de expensas."
TEXTO_PENDIENTE = "Humedad en el techo del baño, gotea."
TEXTO_INCOMPLETO = "Ruido fuerte en el ascensor."


@pytest.fixture
def bandeja_demo(db_path):
    """Un elemento de cada grupo en Rivadavia 4520 (R4520), escrito con `escritura` como lo dejarían
    el bot y el grafo: urgencia en 2°A, caso por aprobar en 4°B (dictamen versión 1, 2 hipótesis,
    verificador ok, recomendación inspección), consulta sin fuente en 6°A, pedido de hablar en 3°A y
    reclamo incompleto en 1°B (ambiente "ascensor", sin desde ni gotea, 0 fotos). Devuelve un dict
    con las claves de `sel` (URGENCIA, PENDIENTE, SIN_FUENTE, HABLAR, INCOMPLETO), los ids
    (`*_ID`) y los vecinos de cada unidad (`VECINOS`: unidad_id → {nombre, telefono, unidad})."""
    from eliseo.panel import servicio
    from eliseo.plataforma import escritura
    from eliseo.plataforma.db import get_conn
    from eliseo.schemas import Caso, Dictamen, EstadoCaso, ReclamoBorrador
    from tests.cuentas_demo import sesion_demo

    conn = get_conn()
    vecinos = {v["unidad_id"]: v for v in servicio.vecinos(sesion_demo(), "R4520", conn=conn)}

    def derivacion(tipo, texto, unidad):
        return escritura.crear_derivacion(conn, tipo, texto, consorcio_id="R4520", unidad_id=f"R4520-{unidad}",
                                          telefono=vecinos[f"R4520-{unidad}"]["telefono"])

    urgencia = derivacion("urgencia", TEXTO_URGENCIA, "2A")
    sin_fuente = derivacion("sin_fuente", TEXTO_SIN_FUENTE, "6A")
    hablar = derivacion("hablar_con_admin", TEXTO_HABLAR, "3A")
    pendiente = escritura.registrar_caso(conn, Caso(
        consorcio_id="R4520", unidad_id="R4520-4B", estado=EstadoCaso.PENDIENTE_APROBACION,
        reclamo=ReclamoBorrador(descripcion=TEXTO_PENDIENTE, ambiente="baño", gotea=True))).caso_id
    escritura.guardar_dictamen(conn, pendiente, Dictamen.model_validate({
        "hechos": ["Hay humedad en el techo del baño del 4°B."],
        "hipotesis": [
            {"id": "A", "responsable": "unidad", "descripcion": "Pérdida en el baño del 5°B.", "citas": ["REG-15"],
             "confirmaria": "Una inspección del 5°B."},
            {"id": "B", "responsable": "consorcio", "descripcion": "Filtración de la columna.", "citas": ["REG-15"],
             "confirmaria": "Una inspección de la columna."},
        ],
        "recomendacion": {"tipo": "inspeccion", "accion": "Mandar un plomero a revisar el 5°B."},
        "mensaje_vecino": "Vamos a mandar un plomero.",
    }), verificacion={"ok": True, "fallas": []})
    incompleto = escritura.registrar_caso(conn, Caso(
        consorcio_id="R4520", unidad_id="R4520-1B",
        reclamo=ReclamoBorrador(descripcion=TEXTO_INCOMPLETO, ambiente="ascensor"))).caso_id
    return {"URGENCIA": f"derivacion-{urgencia}", "SIN_FUENTE": f"derivacion-{sin_fuente}",
            "HABLAR": f"derivacion-{hablar}", "PENDIENTE": f"caso-{pendiente}", "INCOMPLETO": f"caso-{incompleto}",
            "URGENCIA_ID": urgencia, "SIN_FUENTE_ID": sin_fuente, "HABLAR_ID": hablar,
            "PENDIENTE_ID": pendiente, "INCOMPLETO_ID": incompleto, "VECINOS": vecinos}


HX = {"HX-Request": "true"}


def filas(html: str) -> list[str]:
    """Las claves de `sel` de las filas de la bandeja, en orden."""
    return re.findall(r'<a class="c-inbox-row[^"]*" href="/\?(?:grupo=[a-z_]+&amp;)?sel=([a-z]+-\d+)"', html)


def fila_elegida(html: str) -> str | None:
    """La clave de la fila marcada como elegida (aria-current), o None."""
    m = re.search(r'<a class="c-inbox-row c-inbox-row--selected" href="/\?(?:grupo=[a-z_]+&amp;)?sel=([a-z]+-\d+)"'
                  r' aria-current="true"', html)
    return m.group(1) if m else None


def detalle(html: str) -> str:
    """El HTML del panel de detalle (#bandeja-detalle)."""
    inicio = html.index('id="bandeja-detalle"')
    return html[inicio:html.index("</section>", inicio)]


@pytest.fixture(name="bandeja_html")
def _bandeja_html():
    """(filas, fila_elegida, detalle): helpers para leer la bandeja del HTML."""
    return filas, fila_elegida, detalle


# ------------------------------------------------------------------ caso en el nodo panel (iteración 5)

@pytest.fixture
def caso_esperando_decision(db_path):
    """Un caso en R4520 (4°B, Sofía Lagos) que pasó por el grafo sin LLM y quedó esperando
    decisión en el nodo `panel` (`esperando_decision=True`, estado `PENDIENTE_APROBACION`).
    Devuelve su `caso_id` (int). Reutilizable en las iteraciones 5 y 6."""
    from eliseo.grafo import runtime
    from eliseo.plataforma.db import get_conn
    from eliseo.schemas import Adjunto, MensajeEntrante

    runtime._grafos.cache_clear()
    runtime._checkpointer.cache_clear()

    def enviar(texto="", **kw):
        msg = MensajeEntrante(chat_id="chat-u-4b", usuario_canal_id="u-4b", texto=texto, **kw)
        return runtime.procesar_mensaje(msg)

    enviar(telefono_compartido="+5491100000402")
    enviar("Hay humedad en el techo del baño")
    enviar("gotea desde hace una semana")
    enviar(adjuntos=[Adjunto(tipo="foto", file_id="f1")])
    (caso_id,) = get_conn().execute("SELECT MAX(caso_id) FROM casos").fetchone()
    return caso_id

