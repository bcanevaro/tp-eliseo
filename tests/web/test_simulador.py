"""Tests del simulador de vecino (spec panel-web §4.12, VC-110 a VC-113)."""
import pytest

from eliseo import cuentas, textos
from eliseo.grafo import runtime
from eliseo.panel import padron, servicio
from eliseo.plataforma import escritura
from eliseo.plataforma.db import get_conn
from eliseo.schemas import MensajeSaliente
from scripts.seed_db import cuenta_demo

TEL_4B = "+5491100000402"


@pytest.fixture
def modo_demo(monkeypatch):
    monkeypatch.setenv("ELISEO_DEMO", "1")
    runtime._grafos.cache_clear()
    runtime._checkpointer.cache_clear()


# ------------------------------------------------------------------ VC-110 (FR-110)

def test_vc110_sin_modo_demo_devuelve_404_y_oculta_navegacion(cliente_admin, post_csrf, monkeypatch):
    monkeypatch.setenv("ELISEO_DEMO", "0")
    r_nav = cliente_admin.get("/")
    assert r_nav.status_code == 200
    assert 'href="/simulador"' not in r_nav.text
    assert ">Simulador<" not in r_nav.text

    assert cliente_admin.get("/simulador").status_code == 404
    assert post_csrf(cliente_admin, "/simulador/mensaje", {"telefono": TEL_4B, "texto": "hola"}).status_code == 404


# ------------------------------------------------------------------ VC-111 (FR-111)

def test_vc111_abrir_simulador_y_elegir_4b_muestra_saludo(cliente_admin, modo_demo):
    r_nav = cliente_admin.get("/")
    assert 'href="/simulador"' in r_nav.text

    sesion = cuentas.autenticar(*cuenta_demo())
    vecinos = servicio.vecinos(sesion, "R4520")
    idx_4b = next(i for i, v in enumerate(vecinos) if v["unidad"] == "4°B")

    r = cliente_admin.get(f"/simulador?vecino={idx_4b}")
    assert r.status_code == 200
    assert "Sofía" in r.text and "4°B" in r.text
    assert "c-chat-bubble--bot" in r.text
    # Los botones de inicio del bot aparecen como respuestas rápidas
    assert textos.BOTON_RECLAMO in r.text
    assert textos.BOTON_REGLAMENTO in r.text


# ------------------------------------------------------------------ VC-112 (FR-112)

def test_vc112_enviar_mensaje_rapida_foto_y_outbox(cliente_admin, post_csrf, modo_demo):
    assert cliente_admin.get("/simulador").status_code == 200

    # 1. Mensaje escrito
    r1 = post_csrf(
        cliente_admin,
        "/simulador/mensaje",
        {"telefono": TEL_4B, "texto": "Hay humedad en el techo del baño"},
        headers={"HX-Request": "true"},
    )
    assert r1.status_code == 200
    assert "<html" not in r1.text
    assert "c-chat-bubble--vecino" in r1.text
    assert "Hay humedad en el techo del baño" in r1.text
    # El runtime en modo sin LLM repregunta datos faltantes del reclamo (gotea / desde cuándo / foto)
    assert "¿" in r1.text

    # 2. Completar datos y "Mandar foto"
    post_csrf(
        cliente_admin,
        "/simulador/mensaje",
        {"telefono": TEL_4B, "texto": "gotea desde hace una semana"},
        headers={"HX-Request": "true"},
    )
    r_foto = post_csrf(
        cliente_admin,
        "/simulador/mensaje",
        {"telefono": TEL_4B, "accion": "foto"},
        headers={"HX-Request": "true"},
    )
    assert r_foto.status_code == 200
    assert "(foto)" in r_foto.text
    assert "#" in r_foto.text

    # 3. Respuesta rápida ("Hablar con la administración")
    r_rap = post_csrf(
        cliente_admin,
        "/simulador/mensaje",
        {"telefono": TEL_4B, "texto": textos.BOTON_HABLAR},
        headers={"HX-Request": "true"},
    )
    assert r_rap.status_code == 200
    assert textos.DERIVADO_HABLAR in r_rap.text

    # 4. Outbox para ese vecino: aparece al final, con "De la administración:" cuando corresponde
    escritura.encolar_mensaje(
        get_conn(),
        f"vecino:{TEL_4B}",
        MensajeSaliente(texto="Coordinamos plomero para el martes.", de_la_administracion=True),
        clave="sim-outbox-admin",
    )
    escritura.encolar_mensaje(
        get_conn(),
        f"vecino:{TEL_4B}",
        MensajeSaliente(texto="Recordatorio automático del bot.", de_la_administracion=False),
        clave="sim-outbox-bot",
    )
    r_out = cliente_admin.get("/simulador")
    assert r_out.status_code == 200
    assert "c-chat-bubble--administracion" in r_out.text
    assert "De la administración:" in r_out.text
    assert "Coordinamos plomero para el martes." in r_out.text
    assert "Recordatorio automático del bot." in r_out.text
    # La outbox aparece después de los mensajes de la conversación
    assert r_out.text.index(textos.DERIVADO_HABLAR) < r_out.text.index("Coordinamos plomero para el martes.")


# ------------------------------------------------------------------ VC-113 (FR-113)

def test_vc113_conversacion_persiste_en_la_sesion_y_se_pierde_al_salir(
    cliente_admin, fabrica_clientes, ingresar, post_csrf, modo_demo,
):
    assert cliente_admin.get("/simulador").status_code == 200
    r = post_csrf(
        cliente_admin,
        "/simulador/mensaje",
        {"telefono": TEL_4B, "texto": "¿Puedo tener un perro?"},
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 200 and "REG-18" in r.text

    # Navegar a /casos y volver dentro de la misma sesión conserva la conversación
    assert cliente_admin.get("/casos").status_code == 200
    r_vuelta = cliente_admin.get("/simulador")
    assert r_vuelta.status_code == 200
    assert "¿Puedo tener un perro?" in r_vuelta.text
    assert "REG-18" in r_vuelta.text

    # Cerrar sesión y volver a entrar empieza una conversación limpia (sin el mensaje previo)
    post_csrf(cliente_admin, "/salir")
    nuevo = fabrica_clientes()
    ingresar(nuevo)
    r_nueva = nuevo.get("/simulador")
    assert r_nueva.status_code == 200
    assert "¿Puedo tener un perro?" not in r_nueva.text
    assert "Sofía" in r_nueva.text


# ------------------------------------------------------------------ BR-002 / BR-004 / sin vecinos

def test_simulador_csrf_y_aislamiento(cliente_admin, post_csrf, modo_demo):
    # Sin CSRF → 403 (BR-004)
    r_csrf = cliente_admin.post("/simulador/mensaje", data={"telefono": TEL_4B, "texto": "hola"})
    assert r_csrf.status_code == 403

    # Teléfono ajeno / inexistente en el edificio activo → 404 (BR-002)
    r_ajeno = post_csrf(cliente_admin, "/simulador/mensaje", {"telefono": "+5491199999999", "texto": "hola"})
    assert r_ajeno.status_code == 404

    # Edificio sin vecinos cargados → empty_state
    sesion = cuentas.autenticar(*cuenta_demo())
    nuevo_id = padron.alta_consorcio(
        sesion,
        "Consorcio Sin Vecinos",
        "Sin Vecinos 100",
        "911",
        [padron.UnidadNueva(piso=1, depto="A", coeficiente="1.0000")],
    )
    post_csrf(cliente_admin, "/edificio-activo", {"consorcio_id": nuevo_id, "origen": "/simulador"})
    r_vacio = cliente_admin.get("/simulador")
    assert r_vacio.status_code == 200
    assert "Este edificio todavía no tiene vecinos cargados." in r_vacio.text
