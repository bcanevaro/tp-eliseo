"""Spec consumo-llm: registro de cada llamada al LLM y resumen por administración. Sin red ni LLM real."""
from datetime import date, datetime, timezone
from typing import TypedDict

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph

from eliseo import consumo
from eliseo.panel import consumo as panel_consumo
from eliseo.plataforma import escritura
from eliseo.plataforma.db import get_conn
from eliseo.schemas import Caso, ReclamoBorrador

DEMO = "administracion-mendez"


def _sesion(administracion_id=DEMO):
    from eliseo.cuentas import Sesion

    return Sesion(admin_id=1, administracion_id=administracion_id, administracion="X", email="x@x", nombre="X")


def _filas(conn=None):
    return [dict(f) for f in (conn or get_conn()).execute("SELECT * FROM consumo_llm ORDER BY id").fetchall()]


def _consumo(dia: str, **kw):
    """Una llamada registrada a las 15 h de Buenos Aires de `dia`."""
    datos = {"componente": "intake", "modelo": "gpt-4.1-mini", "tokens_entrada": 1000, "tokens_salida": 100,
             "costo_usd": 0.00056, "consorcio_id": "R4520"} | kw
    escritura.registrar_consumo(get_conn(), ahora=datetime.fromisoformat(f"{dia}T18:00:00+00:00"), **datos)


# ---------------------------------------------------------------- precios y costo

def test_costo_por_millon_de_tokens():
    assert consumo.costo_usd("gpt-4.1", 1000, 500) == pytest.approx((1000 * 2.0 + 500 * 8.0) / 1e6)
    assert consumo.costo_usd("openai/gpt-4.1-mini-2025-04-14", 1_000_000, 0) == pytest.approx(0.40)
    assert consumo.costo_usd("modelo-desconocido", 1000, 1000) is None


def test_precios_desde_el_entorno(monkeypatch):
    monkeypatch.setenv("ELISEO_PRECIOS_LLM", '{"openai/gpt-5.4-mini": [0.25, 2.0], "gpt-4.1": [1, 1]}')
    assert consumo.costo_usd("gpt-5.4-mini", 1_000_000, 1_000_000) == pytest.approx(2.25)
    assert consumo.costo_usd("gpt-4.1", 1_000_000, 0) == pytest.approx(1.0)
    monkeypatch.setenv("ELISEO_PRECIOS_LLM", "esto no es json")
    assert consumo.costo_usd("gpt-4.1", 1_000_000, 0) == pytest.approx(2.0)  # cae a los precios por defecto


def test_supuesto_configurable(monkeypatch):
    monkeypatch.setenv("ELISEO_SUPUESTO_COSTO_UF", "0.05")
    assert consumo.supuesto_costo_uf_mes() == 0.05
    for valor in ("", "dos centavos"):
        monkeypatch.setenv("ELISEO_SUPUESTO_COSTO_UF", valor)
        assert consumo.supuesto_costo_uf_mes() == 0.02


# ---------------------------------------------------------------- registro

def test_llamada_de_una_conversacion(db_path):
    consumo.registrar("intake", "openai/gpt-4.1-mini", consumo.Uso(1200, 80),
                      {"thread_id": "+5491100000402:R4520", "eliseo_turno": "t-1"})
    (f,) = _filas()
    assert (f["administracion_id"], f["consorcio_id"], f["turno"], f["caso_id"]) == (DEMO, "R4520", "t-1", None)
    assert (f["componente"], f["modelo"], f["tokens_entrada"], f["tokens_salida"]) == ("intake", "gpt-4.1-mini", 1200, 80)
    assert f["costo_usd"] == pytest.approx((1200 * 0.40 + 80 * 1.60) / 1e6)
    assert f["dia"] == datetime.now(panel_consumo.ZONA).date().isoformat()


def test_llamada_del_analisis_de_un_caso(db_path):
    caso = escritura.registrar_caso(get_conn(), Caso(consorcio_id="R4520", unidad_id="R4520-4B",
                                                    reclamo=ReclamoBorrador(descripcion="Humedad")))
    consumo.registrar("mediador", "gpt-4.1", consumo.Uso(5000, 900), {"thread_id": f"caso:{caso.caso_id}"})
    (f,) = _filas()
    assert (f["administracion_id"], f["consorcio_id"], f["caso_id"], f["turno"]) == (DEMO, "R4520", caso.caso_id, None)


def test_llamada_fuera_del_grafo_queda_sin_administracion(db_path):
    consumo.registrar("intake", "gpt-4.1-mini", consumo.Uso(10, 1), None)
    consumo.registrar("intake", "gpt-4.1-mini", consumo.Uso(10, 1), {"thread_id": "sin-identificar:telegram:9"})
    assert [f["administracion_id"] for f in _filas()] == [None, None]


def test_el_dia_es_el_de_buenos_aires(db_path):
    # 01:30 UTC del 6 de diciembre son las 22:30 del 5 en Buenos Aires.
    escritura.registrar_consumo(get_conn(), componente="intake", modelo="gpt-4.1-mini", tokens_entrada=1,
                                tokens_salida=1, costo_usd=0.0, consorcio_id="R4520",
                                ahora=datetime(2026, 12, 6, 1, 30, tzinfo=timezone.utc))
    assert _filas()[0]["dia"] == "2026-12-05"


def test_un_error_al_escribir_no_frena_la_respuesta(db_path, caplog):
    class ConexionRota:
        def execute(self, *a, **k):
            raise RuntimeError("base caída")

    consumo.registrar("intake", "gpt-4.1-mini", consumo.Uso(10, 1), {"thread_id": "+549:R4520"}, conn=ConexionRota())
    assert "No se pudo registrar el consumo" in caplog.text


def test_el_callback_toma_el_contexto_del_grafo(db_path):
    """La metadata de LangGraph (thread_id, eliseo_turno) llega al callback adjunto al modelo."""
    modelo = GenericFakeChatModel(
        messages=iter([AIMessage(content="ok", usage_metadata={"input_tokens": 300, "output_tokens": 20, "total_tokens": 320})]),
        callbacks=consumo.callbacks("documental", "gpt-4.1"))

    class Estado(TypedDict):
        x: str

    def nodo(_):
        modelo.invoke("hola")
        return {"x": "listo"}

    g = StateGraph(Estado)
    g.add_node("documental", nodo)
    g.add_edge(START, "documental")
    g.add_edge("documental", END)
    g.compile().invoke({"x": ""}, {"configurable": {"thread_id": "+5491100000402:R4520"},
                                    "metadata": {"eliseo_turno": "turno-7"}})
    (f,) = _filas()
    assert (f["componente"], f["consorcio_id"], f["turno"], f["tokens_entrada"]) == ("documental", "R4520", "turno-7", 300)


def test_respuesta_sin_tokens_no_registra(db_path):
    modelo = GenericFakeChatModel(messages=iter([AIMessage(content="ok")]), callbacks=consumo.callbacks("intake", "x"))
    modelo.invoke("hola")
    assert _filas() == []


def test_cada_modelo_de_llm_py_lleva_su_componente(monkeypatch):
    from eliseo import llm

    monkeypatch.setenv("LLM_SERVICE_URL", "http://proxy.invalido")
    monkeypatch.setenv("LLM_API_KEY", "x")
    monkeypatch.setenv("LLM_MODEL", "gpt-4.1")
    monkeypatch.setenv("LLM_MODEL_FAST", "gpt-4.1-mini")
    monkeypatch.setenv("LLM_MODEL_REASONING", "")
    for modelo, componente, nombre in [(llm.get_fast_model(componente="intake"), "intake", "gpt-4.1-mini"),
                                       (llm.get_model(componente="gastos"), "gastos", "gpt-4.1"),
                                       (llm.get_reasoning_model(), "mediador", "gpt-4.1")]:
        (cb,) = modelo.callbacks
        assert isinstance(cb, consumo.RegistroConsumo) and (cb.componente, cb.modelo) == (componente, nombre)
    monkeypatch.setenv("ELISEO_REGISTRAR_CONSUMO", "0")
    assert not llm.get_model(componente="gastos").callbacks


def test_los_agentes_nombran_su_componente():
    """Cada llamada al LLM del proyecto dice quién la hace (si no, el panel mostraría "otro")."""
    from pathlib import Path
    import re

    raiz = Path(__file__).resolve().parents[1] / "eliseo"
    llamadas = [(p.relative_to(raiz), m.group(0)) for p in raiz.rglob("*.py") if p.name != "llm.py"
                for m in re.finditer(r"llm\.get_\w+_?model\(.*", p.read_text(encoding="utf-8"))]
    assert llamadas
    # get_reasoning_model solo lo usa el Mediador y su componente por defecto es "mediador".
    sin_componente = [l for l in llamadas if "componente=" not in l[1] and "get_reasoning_model" not in l[1]]
    assert not sin_componente, sin_componente


# ---------------------------------------------------------------- resumen del panel

def test_periodos():
    d = date(2026, 3, 15)
    assert (panel_consumo.periodo("30d", d).desde, panel_consumo.periodo("30d", d).dias) == (date(2026, 2, 14), 30)
    assert (panel_consumo.periodo("mes", d).desde, panel_consumo.periodo("mes", d).dias) == (date(2026, 3, 1), 15)
    anterior = panel_consumo.periodo("anterior", d)
    assert (anterior.desde, anterior.hasta) == (date(2026, 2, 1), date(2026, 2, 28))
    assert panel_consumo.periodo("cualquiera", d).clave == "30d"


def test_resumen_del_periodo(db_path):
    caso = escritura.registrar_caso(get_conn(), Caso(consorcio_id="R4520", unidad_id="R4520-4B",
                                                    reclamo=ReclamoBorrador(descripcion="Humedad")))
    _consumo("2026-12-01", turno="a", costo_usd=0.001)
    _consumo("2026-12-01", turno="a", componente="redaccion", costo_usd=0.001)
    _consumo("2026-12-03", turno="b", componente="gastos", modelo="gpt-4.1", costo_usd=0.004)
    _consumo("2026-12-04", caso_id=caso.caso_id, componente="mediador", modelo="gpt-4.1", costo_usd=0.02)
    _consumo("2026-12-04", turno="c", modelo="modelo-sin-precio", costo_usd=None)
    _consumo("2026-11-20", turno="viejo", costo_usd=1.0)  # fuera del período "mes"

    r = panel_consumo.resumen(_sesion(), "mes", dia=date(2026, 12, 5))
    assert r.llamadas == 5 and r.sin_precio == 1
    assert r.costo_usd == pytest.approx(0.026)
    assert (r.consultas, r.costo_por_consulta) == (3, pytest.approx(0.006 / 3))
    assert (r.casos, r.costo_por_caso) == (1, pytest.approx(0.02))
    assert [d.dia.day for d in r.por_dia] == [1, 2, 3, 4, 5]
    assert [round(d.costo_usd, 3) for d in r.por_dia] == [0.002, 0.0, 0.004, 0.02, 0.0]
    assert [c.clave for c in r.por_componente][0] == "mediador"
    assert {m.clave: m.precio_entrada for m in r.por_modelo}["modelo-sin-precio"] is None
    # 12 unidades en Rivadavia 4520; 5 días del período llevados a 30.
    assert r.unidades == 12
    assert r.costo_uf_mes == pytest.approx(0.026 / 12 * 30 / 5)
    assert r.dentro_del_supuesto is True


def test_cada_administracion_ve_solo_lo_suyo(db_path):
    _consumo("2026-12-02", costo_usd=0.5)
    escritura.registrar_consumo(get_conn(), componente="intake", modelo="gpt-4.1-mini", tokens_entrada=1,
                                tokens_salida=1, costo_usd=9.0, consorcio_id=None,
                                ahora=datetime(2026, 12, 2, 18, tzinfo=timezone.utc))
    otra = panel_consumo.resumen(_sesion("administracion-pereyra"), "mes", dia=date(2026, 12, 5))
    propia = panel_consumo.resumen(_sesion(), "mes", dia=date(2026, 12, 5))
    assert not otra.hay_datos and otra.costo_usd == 0
    assert propia.costo_usd == pytest.approx(0.5)  # la llamada sin administración no se suma a nadie


def test_por_edificio_incluye_los_activos_sin_consumo(db_path):
    r = panel_consumo.resumen(_sesion(), "30d", dia=date(2026, 12, 5))
    assert [(e.nombre, e.costo_usd, e.unidades) for e in r.por_edificio] == [("Consorcio Rivadavia 4520", 0.0, 12)]
    assert not r.hay_datos and r.costo_uf_mes == 0.0


def test_resumen_de_un_edificio(db_path):
    _consumo("2026-12-02", costo_usd=0.5)
    r = panel_consumo.resumen(_sesion(), "mes", dia=date(2026, 12, 5), consorcio_id="R4520")
    otro = panel_consumo.resumen(_sesion(), "mes", dia=date(2026, 12, 5), consorcio_id="NO-EXISTE")
    assert r.costo_usd == pytest.approx(0.5) and r.unidades == 12
    assert not otro.hay_datos and otro.unidades == 0 and otro.por_edificio == []


def test_supuesto_superado(db_path):
    _consumo("2026-12-05", costo_usd=3.0)
    r = panel_consumo.resumen(_sesion(), "30d", dia=date(2026, 12, 5))
    assert r.costo_uf_mes == pytest.approx(3.0 / 12) and r.dentro_del_supuesto is False
