"""Comunicados de la administración a los vecinos (eliseo/panel/comunicados.py)."""
import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from eliseo import consumo
from eliseo.panel import comunicados, servicio
from eliseo.panel.padron import DatoInvalido
from eliseo.plataforma import escritura
from eliseo.plataforma.db import get_conn
from tests.cuentas_demo import sesion_demo


def _outbox_comunicados():
    filas = get_conn().execute(
        "SELECT destino, mensaje_json, clave FROM outbox WHERE clave LIKE 'comunicado:%' ORDER BY id").fetchall()
    return [dict(f) for f in filas]


def test_a_todo_el_edificio_encola_una_copia_por_vecino(db_path):
    s = sesion_demo()
    prev = comunicados.enviar(s, "R4520", "  Mañana se corta el agua de 9 a 13.  ")
    vecinos = servicio.vecinos(s, "R4520")
    filas = _outbox_comunicados()
    assert len(prev.destinatarios) == len(vecinos) == len(filas) == 12
    assert {f["destino"] for f in filas} == {f"vecino:{v['telefono']}" for v in vecinos}
    mensaje = escritura.outbox_pendientes(get_conn())[0][2]
    assert mensaje.texto == "Mañana se corta el agua de 9 a 13."
    assert mensaje.de_la_administracion is True


def test_a_vecinos_elegidos_y_personalizado(db_path):
    s = sesion_demo()
    v1, v2 = servicio.vecinos(s, "R4520")[:2]
    prev = comunicados.enviar(s, "R4520", "Hola {nombre}, la unidad {unidad} tiene una encomienda.",
                              telefonos=[v1["telefono"], v2["telefono"]])
    assert [d.telefono for d in prev.destinatarios] == [v1["telefono"], v2["telefono"]]
    textos = {d: m.texto for _, d, m in escritura.outbox_pendientes(get_conn())}
    assert textos[f"vecino:{v1['telefono']}"] == f"Hola {comunicados.nombre_de_pila(v1['nombre'])}, la unidad {v1['unidad']} tiene una encomienda."
    assert textos[f"vecino:{v2['telefono']}"].startswith(f"Hola {comunicados.nombre_de_pila(v2['nombre'])},")
    assert prev.ejemplo == textos[f"vecino:{v1['telefono']}"]


def test_el_mismo_lote_no_se_envia_dos_veces(db_path):
    s, lote = sesion_demo(), comunicados.nuevo_lote()
    comunicados.enviar(s, "R4520", "Aviso", lote=lote)
    comunicados.enviar(s, "R4520", "Aviso", lote=lote)
    assert len(_outbox_comunicados()) == 12


def test_vista_previa_no_encola_y_marca_quien_no_tiene_telegram(db_path):
    s = sesion_demo()
    v = servicio.vecinos(s, "R4520")[0]
    escritura.vincular_canal(get_conn(), "telegram", "u-1", v["telefono"], chat_id="chat-1")
    prev = comunicados.vista_previa(s, "R4520", "Aviso")
    assert len(prev.sin_telegram) == 11
    assert v["telefono"] not in {d.telefono for d in prev.sin_telegram}
    assert _outbox_comunicados() == []


@pytest.mark.parametrize("texto, telefonos, error", [
    ("   ", None, "Falta el mensaje."),
    ("x" * (comunicados.MAX_CARACTERES + 1), None, "máximo"),
    ("Aviso", [], "Elegí al menos un vecino."),
])
def test_rechaza_datos_invalidos(db_path, texto, telefonos, error):
    with pytest.raises(DatoInvalido, match=error):
        comunicados.enviar(sesion_demo(), "R4520", texto, telefonos=telefonos)
    assert _outbox_comunicados() == []


def test_un_vecino_de_otro_edificio_no_existe(db_path):
    with pytest.raises(servicio.NoEncontrado):
        comunicados.enviar(sesion_demo(), "R4520", "Aviso", telefonos=["+5491199999999"])
    with pytest.raises(servicio.NoEncontrado):
        comunicados.enviar(sesion_demo(), "OTRO-EDIFICIO", "Aviso")


def test_mejorar_redaccion_usa_el_modelo_y_registra_el_consumo(db_path, monkeypatch):
    monkeypatch.setenv("ELISEO_REGISTRAR_CONSUMO", "1")
    respuesta = AIMessage(content='"Hola {nombre}:\n\nLes avisamos que mañana se corta el agua."',
                          usage_metadata={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120})
    modelo = GenericFakeChatModel(messages=iter([respuesta]), callbacks=consumo.callbacks("comunicados", "gpt-4.1-mini"))
    texto = comunicados.mejorar_redaccion(sesion_demo(), "R4520", "hola {nombre} mañana cortan el agua", modelo=modelo)
    assert texto == "Hola {nombre}:\n\nLes avisamos que mañana se corta el agua."
    fila = get_conn().execute("SELECT componente, consorcio_id, administracion_id FROM consumo_llm").fetchone()
    assert dict(fila) == {"componente": "comunicados", "consorcio_id": "R4520",
                          "administracion_id": "administracion-mendez"}


def test_mejorar_redaccion_si_falla_el_modelo(db_path):
    class Roto:
        def invoke(self, *a, **kw):
            raise TimeoutError("proxy caído")

    with pytest.raises(comunicados.ErrorIA):
        comunicados.mejorar_redaccion(sesion_demo(), "R4520", "aviso", modelo=Roto())


def test_saluda_con_el_nombre_de_pila():
    assert comunicados.nombre_de_pila("Juana mendonca") == "Juana"
    assert comunicados.nombre_de_pila("sofía Pérez") == "Sofía"
    assert comunicados.nombre_de_pila("") == ""
