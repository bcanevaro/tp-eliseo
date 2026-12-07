"""Atención humana (eliseo/atencion.py): cuando la administración le escribe a un vecino que pidió hablar,
toma la conversación; el bot no contesta hasta que la administración la termina."""
import json
from datetime import timedelta

import pytest

from eliseo import atencion, textos
from eliseo.grafo import runtime
from eliseo.plataforma import lectura
from eliseo.plataforma.db import get_conn
from eliseo.schemas import Adjunto, MensajeEntrante

TEL_4B = "+5491100000402"   # Sofía Lagos, 4°B


@pytest.fixture
def bot(db_path):
    runtime._grafos.cache_clear()
    runtime._checkpointer.cache_clear()

    def enviar(texto="", **kw) -> list[str]:
        msg = MensajeEntrante(chat_id="chat-4b", usuario_canal_id="u-4b", texto=texto, **kw)
        return [s.texto for s in runtime.procesar_mensaje(msg)]

    enviar(telefono_compartido=TEL_4B)
    return enviar


def _pedido() -> dict:
    return dict(get_conn().execute("SELECT * FROM derivaciones WHERE tipo = 'hablar_con_admin'").fetchone())


def _salientes(destino: str) -> list[dict]:
    filas = get_conn().execute("SELECT mensaje_json FROM outbox WHERE destino = ? ORDER BY id", (destino,)).fetchall()
    return [json.loads(f["mensaje_json"]) for f in filas]


def _chat(derivacion_id: int) -> list[tuple[str, str]]:
    return [(m["de"], m["texto"]) for m in atencion.mensajes(get_conn(), derivacion_id)]


def test_mientras_espera_contesta_el_bot_y_todo_queda_en_el_chat(bot):
    bot("se me llueve el baño")
    (r,) = bot(textos.BOTON_HABLAR)
    assert r == textos.DERIVADO_HABLAR
    (r,) = bot("hola")
    assert "Sofía" in r   # todavía contesta el bot
    d = _pedido()
    assert _chat(d["id"]) == [("vecino", textos.BOTON_HABLAR), ("eliseo", textos.DERIVADO_HABLAR),
                              ("vecino", "hola"), ("eliseo", r)]
    # Lo de antes del pedido queda como contexto en el pedido.
    previa = json.loads(d["detalle_json"])["conversacion"]
    assert {"de": "vecino", "texto": "se me llueve el baño"} in previa


def test_la_administracion_toma_la_conversacion_y_el_bot_se_calla(bot):
    bot(textos.BOTON_HABLAR)
    d = _pedido()
    atencion.escribir(get_conn(), d, "Hola Sofía, soy Laura de la administración. ¿En qué te ayudo?", "laura@x")
    (al_vecino,) = [m for m in _salientes(f"vecino:{TEL_4B}") if m.get("de_la_administracion")]
    assert al_vecino["texto"].startswith("Hola Sofía, soy Laura")

    assert bot("se me llueve el baño, ¿pueden mandar a alguien?") == []   # el bot no contesta
    assert bot(adjuntos=[Adjunto(tipo="foto", file_id="f1")]) == []
    assert bot(textos.BOTON_HABLAR) == []   # no abre otro pedido
    chat = _chat(d["id"])
    assert chat[-3:] == [("vecino", "se me llueve el baño, ¿pueden mandar a alguien?"),
                         ("vecino", "(mandó una foto)"), ("vecino", textos.BOTON_HABLAR)]
    assert atencion.no_leidos(get_conn(), [d["id"]])[d["id"]]["cantidad"] == 3
    assert get_conn().execute("SELECT COUNT(*) FROM derivaciones").fetchone()[0] == 1
    assert get_conn().execute("SELECT COUNT(*) FROM casos").fetchone()[0] == 0   # no arrancó un reclamo

    # Cada mensaje le llega al chat de avisos de la administración.
    avisos = [m["texto"] for m in _salientes("admin:R4520")]
    assert len(avisos) == 3 and avisos[0].startswith("💬 Sofía Lagos (4°B) te escribió:")


def test_al_terminar_vuelve_el_bot(bot):
    bot(textos.BOTON_HABLAR)
    d = _pedido()
    atencion.escribir(get_conn(), d, "Listo, mañana pasa el plomero.", "laura@x")
    atencion.terminar(get_conn(), d, "laura@x")
    assert _salientes(f"vecino:{TEL_4B}")[-1]["texto"] == textos.CONVERSACION_TERMINADA
    assert _pedido()["estado"] == "conversación terminada por laura@x"
    (r,) = bot("gracias!")
    assert "De nada" in r   # contesta el bot otra vez
    (r,) = bot(textos.BOTON_HABLAR)
    assert r == textos.DERIVADO_HABLAR   # un pedido nuevo


def test_si_la_administracion_no_escribe_por_un_dia_vuelve_el_bot(bot):
    bot(textos.BOTON_HABLAR)
    d = _pedido()
    atencion.escribir(get_conn(), d, "Te escribo en un rato.", "laura@x")
    assert atencion.atendida(get_conn(), d["id"])
    assert not atencion.atendida(get_conn(), d["id"], ahora=atencion._ahora() + timedelta(hours=25))


def test_mensaje_vacio_no_se_manda(bot):
    bot(textos.BOTON_HABLAR)
    with pytest.raises(ValueError):
        atencion.escribir(get_conn(), _pedido(), "   ", "laura@x")


def test_la_queja_de_convivencia_derivada_no_es_una_conversacion(bot):
    sofia = lectura.identidad_por_telefono(get_conn(), TEL_4B)
    from eliseo import convivencia

    convivencia.derivar_sin_unidad(get_conn(), sofia, "ruido", "música fuerte")
    assert atencion.pedido_abierto(get_conn(), sofia) is None


def _salidas(texto: str) -> list:
    return runtime.procesar_mensaje(MensajeEntrante(chat_id="chat-4b", usuario_canal_id="u-4b", texto=texto))


def test_con_un_pedido_abierto_no_se_ofrece_otro(bot):
    from eliseo.canal.telegram import botones

    (r,) = _salidas("hola")
    assert r.boton_hablar   # sin pedido, el teclado ofrece hablar con la administración
    (r,) = _salidas(textos.BOTON_HABLAR)
    assert r.texto == textos.DERIVADO_HABLAR and not r.boton_hablar
    (r,) = _salidas("¿falta mucho?")
    assert not r.boton_hablar and [textos.BOTON_HABLAR] not in botones(r)
    (r,) = _salidas(textos.BOTON_HABLAR)
    assert r.texto == textos.YA_DERIVADO_HABLAR   # no abre otro: se suma al chat del mismo pedido
    d = _pedido()
    assert get_conn().execute("SELECT COUNT(*) FROM derivaciones").fetchone()[0] == 1
    assert ("vecino", textos.BOTON_HABLAR) in _chat(d["id"])[2:]

    # Los mensajes de la administración sacan el teclado; al terminar, el botón vuelve.
    atencion.escribir(get_conn(), d, "Hola Sofía, ¿en qué te ayudo?", "laura@x")
    escrito = [m for m in _salidas_outbox() if m.get("de_la_administracion")][-1]
    assert escrito["boton_hablar"] is False
    atencion.terminar(get_conn(), d, "laura@x")
    assert _salidas_outbox()[-1]["boton_hablar"] is True
    (r,) = _salidas("gracias")
    assert r.boton_hablar


def _salidas_outbox() -> list[dict]:
    return _salientes(f"vecino:{TEL_4B}")


# ---------------------------------------------------------------- queja contra la administración
# (spec quejas-administracion; el intake corre en modo reglas, ver conftest)

QUEJA = "La administradora es una inútil, hace un mes que nadie me contesta"


def test_queja_abre_un_pedido_de_hablar_sin_repreguntar(bot):
    (r,) = bot(QUEJA)
    assert r == textos.QUEJA_DERIVADA
    assert textos.REPREGUNTA not in r
    d = _pedido()
    assert d["texto"] == QUEJA
    assert json.loads(d["detalle_json"])["motivo"] == "queja"
    # La queja y la respuesta quedan en el chat del pedido, a la vista de la administración.
    assert _chat(d["id"]) == [("vecino", QUEJA), ("eliseo", textos.QUEJA_DERIVADA)]


def test_queja_con_un_pedido_abierto_no_abre_otro_y_queda_en_ese_chat(bot):
    bot(textos.BOTON_HABLAR)
    (r,) = bot("¿Nadie piensa contestarme? La administración es un desastre")
    assert r == textos.QUEJA_YA_DERIVADA
    assert get_conn().execute("SELECT COUNT(*) FROM derivaciones").fetchone()[0] == 1
    assert ("vecino", "¿Nadie piensa contestarme? La administración es un desastre") in _chat(_pedido()["id"])


def test_queja_y_reclamo_en_el_mismo_mensaje_van_por_las_dos_ramas(bot):
    salidas = bot("La administración no hace nada y se me llueve el baño")
    assert textos.QUEJA_DERIVADA in salidas
    assert any(textos.PREGUNTAS_RECLAMO["foto"] in s for s in salidas)   # el reclamo pide el dato que falta
    assert _pedido()["texto"] == "La administración no hace nada y se me llueve el baño"


def test_seguimiento_sin_reproche_no_abre_pedido(bot):
    (r,) = bot("¿Hay novedades de mi reclamo?")
    assert r != textos.QUEJA_DERIVADA
    assert get_conn().execute("SELECT COUNT(*) FROM derivaciones").fetchone()[0] == 0
