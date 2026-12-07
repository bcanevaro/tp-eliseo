"""Conversaciones realistas con el bot, de punta a punta (intake por reglas, sin LLM).

Lo que se cuida en todas: que conteste como una persona (saluda, agradece, retoma lo pendiente),
que no cuente "datos que faltan", que no mezcle un problema con otro, que no pregunte cosas que no
tienen sentido (si gotea un ruido) y que no deje al vecino dando vueltas con la misma pregunta.
Varias salen de una conversación real que anduvo mal (Juana, 1°A)."""
import json

import pytest

from eliseo import convivencia, textos
from eliseo.grafo import runtime
from eliseo.plataforma.db import get_conn
from eliseo.schemas import Adjunto, MensajeEntrante

TEL_4B = "+5491100000402"   # Sofía Lagos, 4°B
TEL_5B = "+5491100000502"   # Valeria Soto, 5°B

# Frases que delatan a un bot de formulario: no deberían aparecer nunca.
ROBOTICAS = ["me faltan", "me falta 1 dato", "Registrando tu reclamo", "Buscando en el reglamento",
             "Revisando tu cuenta", "No estoy seguro de haberte entendido"]


@pytest.fixture
def bot(db_path):
    runtime._grafos.cache_clear()
    runtime._checkpointer.cache_clear()

    def enviar(texto="", **kw) -> list[str]:
        msg = MensajeEntrante(chat_id="chat-4b", usuario_canal_id="u-4b", texto=texto, **kw)
        salidas = runtime.procesar_mensaje(msg)
        for s in salidas:
            for frase in ROBOTICAS:
                assert frase not in s.texto, f"respuesta robótica: {s.texto!r}"
        enviar.ultimas = salidas
        return [s.texto for s in salidas]

    enviar(telefono_compartido=TEL_4B)
    return enviar


def _avisos() -> list[dict]:
    filas = get_conn().execute("SELECT destino, mensaje_json FROM outbox WHERE clave LIKE 'convivencia:%'"
                               " ORDER BY id").fetchall()
    return [dict(f, texto=json.loads(f["mensaje_json"])["texto"]) for f in filas]


def _casos() -> list[dict]:
    return [dict(f, reclamo=json.loads(f["reclamo_json"])) for f in
            get_conn().execute("SELECT caso_id, estado, reclamo_json FROM casos ORDER BY caso_id").fetchall()]


def _derivaciones(tipo: str) -> int:
    return get_conn().execute("SELECT COUNT(*) FROM derivaciones WHERE tipo = ?", (tipo,)).fetchone()[0]


# ------------------------------------------------------------------ charla

def test_hola_se_contesta_como_una_persona(bot):
    (r,) = bot("Hola")
    assert r.startswith("¡Hola, Sofía!") and "ayudar" in r
    assert "entend" not in r   # no es un "no te entendí"
    assert textos.BOTON_RECLAMO in bot.ultimas[0].botones


@pytest.mark.parametrize("texto, esperado", [
    ("buen día", "¡Hola, Sofía!"), ("Buenas tardes!", "¡Hola, Sofía!"), ("hola eliseo", "¡Hola, Sofía!"),
    ("gracias!!", "De nada"), ("muchas gracias", "De nada"), ("chau", "Que andes bien"), ("dale", "Perfecto"),
])
def test_saludos_gracias_y_despedidas(bot, texto, esperado):
    (r,) = bot(texto)
    assert esperado in r


def test_un_saludo_con_un_pedido_atiende_el_pedido(bot):
    (r,) = bot("Hola, se me llueve el baño")
    assert textos.ACUSE_RECLAMO in r and "¡Hola" not in r


def test_ok_en_medio_de_un_reclamo_retoma_la_pregunta(bot):
    bot("Hay humedad en la pared del living")
    (r,) = bot("ok")
    assert textos.RETOMAR_RECLAMO in r and textos.PREGUNTAS_RECLAMO["foto"] in r
    assert bot.ultimas[0].botones == [textos.BOTON_SIN_FOTO]


# ------------------------------------------------------------------ reclamo

def test_reclamo_de_agua_pregunta_de_a_una_cosa_y_sin_contar(bot):
    (r,) = bot("se me llueve el baño")
    assert r == f"{textos.ACUSE_RECLAMO} {textos.PREGUNTAS_RECLAMO['foto']}"   # el baño ya lo dijo
    assert bot.ultimas[0].botones == [textos.BOTON_SIN_FOTO]
    (r,) = bot(textos.BOTON_SIN_FOTO)
    assert r == textos.PREGUNTAS_RECLAMO["desde_cuando"]
    (r,) = bot("desde ayer a la noche")
    assert r.startswith("Listo, quedó registrado como reclamo #")   # "se llueve" ya dice que gotea
    (caso,) = _casos()
    assert caso["reclamo"]["ambiente"] == "baño" and caso["reclamo"]["gotea"] is True
    assert caso["reclamo"]["sin_foto"] is True


def test_si_no_dice_si_gotea_se_pregunta_una_vez(bot):
    bot("tengo humedad en la cocina")
    bot(textos.BOTON_SIN_FOTO)
    (r,) = bot("hace dos semanas")
    assert r == textos.PREGUNTAS_RECLAMO["gotea"]
    (r,) = bot("no, solo la mancha")
    assert r.startswith("Listo")
    assert _casos()[0]["reclamo"]["gotea"] is False


def test_un_problema_que_no_es_de_agua_no_pregunta_si_gotea(bot):
    (r,) = bot("no anda el portero eléctrico")
    assert textos.PREGUNTAS_RECLAMO["ambiente"] in r
    (r,) = bot("en la entrada del edificio")
    assert r == textos.PREGUNTAS_RECLAMO["foto"]
    (r,) = bot("no")
    assert r == textos.PREGUNTAS_RECLAMO["desde_cuando"]
    (r,) = bot("hace una semana")
    assert r.startswith("Listo, quedó registrado")
    assert "gote" not in " ".join(r for r in [r])


def test_la_respuesta_corta_completa_lo_que_se_pregunto(bot):
    bot("hay una mancha de humedad grande")
    (r,) = bot("en el dormitorio")
    assert r == textos.PREGUNTAS_RECLAMO["foto"]
    bot(adjuntos=[Adjunto(tipo="foto", file_id="f1")])
    (r,) = bot("un mes")
    assert r.startswith("Listo")   # "mancha" ya decía que no gotea
    (caso,) = _casos()
    assert caso["reclamo"]["desde_cuando"] == "un mes" and caso["reclamo"]["gotea"] is False
    assert "un mes" not in caso["reclamo"]["descripcion"]


def test_si_no_entiende_la_respuesta_no_repite_la_misma_pregunta(bot):
    bot("se rompió la luz del palier")
    (r,) = bot("mmm")
    assert r != textos.PREGUNTAS_RECLAMO["foto"]   # no insiste con la foto
    assert r == textos.PREGUNTAS_RECLAMO["desde_cuando"]


def test_boton_de_reclamo_primero_pregunta_que_pasa(bot):
    (r,) = bot(textos.BOTON_RECLAMO)
    assert r == textos.PEDIR_PROBLEMA
    (r,) = bot("se rompió la luz del palier")
    assert r == f"{textos.ACUSE_RECLAMO} {textos.PREGUNTAS_RECLAMO['foto']}"


def test_otro_problema_no_se_mezcla_con_el_reclamo_en_curso(bot):
    bot("no anda el portero eléctrico de la entrada")
    (r,) = bot("y además hay humedad en el palier que gotea", adjuntos=[Adjunto(tipo="foto", file_id="f9")])
    assert textos.ACUSE_RECLAMO in r   # arranca otro reclamo
    viejo = _casos()
    assert len(viejo) == 1 and viejo[0]["estado"] == "INCOMPLETO" and "portero" in viejo[0]["reclamo"]["descripcion"]
    bot("desde el lunes")
    (nuevo,) = [c for c in _casos() if c["estado"] != "INCOMPLETO"]
    assert "humedad" in nuevo["reclamo"]["descripcion"] and "portero" not in nuevo["reclamo"]["descripcion"]
    assert nuevo["reclamo"]["ambiente"] == "palier" and len(nuevo["reclamo"]["fotos"]) == 1


# ------------------------------------------------------------------ convivencia

def test_conversacion_de_juana_ruido_del_quinto_piso(bot):
    """La conversación real: ruido de "los del quinto piso" y después "del b"."""
    bot("Hola")
    (r,) = bot("Los vecinos del quinto piso hacen mucho ruido")
    assert r == convivencia.PEDIR_DEPTO.format(piso="5° piso", opciones="¿5°A o 5°B?")
    assert bot.ultimas[0].botones == ["5°A", "5°B"]
    assert "gote" not in r and "parte" not in r and not _casos()
    (r,) = bot("Del b")
    assert r == convivencia.RESPUESTA_AVISADO.format(unidad="5°B", pedido="baje el volumen")
    assert [a["destino"] for a in _avisos()] == [f"vecino:{TEL_5B}"]


@pytest.mark.parametrize("respuestas", [
    ["La del piso 5", "b"],
    ["quinto piso", "la B"],
    ["en el 5to piso", "5°B"],
    ["5B"],
    ["quinto B"],
    ["piso 5 depto b"],
])
def test_la_unidad_puede_llegar_en_partes(bot, respuestas):
    (r,) = bot("tienen la música altísima")
    assert r == convivencia.PEDIR_UNIDAD
    for texto in respuestas:
        (r,) = bot(texto)
    assert r.startswith("Listo, le mandé un aviso a la unidad 5°B")


def test_si_en_el_piso_hay_una_sola_otra_unidad_no_pregunta_la_letra(bot):
    (r,) = bot("el perro del cuarto piso ladra todo el día")
    assert r.startswith("Listo, le mandé un aviso a la unidad 4°A")


def test_unidad_que_no_se_entiende_va_a_la_administracion(bot):
    bot("dejaron bicis en el pasillo")
    (r,) = bot("no sé, alguien")
    assert r == convivencia.SIN_UNIDAD and not _avisos()


def test_la_queja_no_arrastra_preguntas_del_reclamo(bot):
    """Empezó por «Hacer un reclamo» y contó un ruido: se avisa a la unidad y no se sigue con el reclamo."""
    bot(textos.BOTON_RECLAMO)
    (r,) = bot("los del 5B tienen la música fuerte")
    assert r.startswith("Listo, le mandé un aviso a la unidad 5°B")
    (r,) = bot("gracias")
    assert "De nada" in r and textos.RETOMAR_RECLAMO not in r
    assert not _casos()


# ------------------------------------------------------------------ seguimiento y pedidos

def test_cuando_me_responden_cuenta_como_viene(bot):
    bot("se me llueve el baño")
    bot(textos.BOTON_SIN_FOTO)
    bot("desde ayer")
    bot("gotea")
    (caso,) = _casos()
    (r,) = bot("Pregunta al administrador cuando me va a responder")
    assert f"Reclamo #{caso['caso_id']}" in r and "administración" in r
    assert bot.ultimas[0].botones == [textos.BOTON_HABLAR]


@pytest.mark.parametrize("texto", ["¿hay novedades?", "qué pasó con mi reclamo", "cuándo me contestan?"])
def test_seguimiento_sin_nada_abierto(bot, texto):
    (r,) = bot(texto)
    assert r == textos.SEGUIMIENTO_SIN_NADA


def test_hablar_con_la_administracion_no_se_duplica(bot):
    (r,) = bot(textos.BOTON_HABLAR)
    assert r == textos.DERIVADO_HABLAR
    (r,) = bot(textos.BOTON_HABLAR)
    assert r == textos.YA_DERIVADO_HABLAR
    assert _derivaciones("hablar_con_admin") == 1
    (r,) = bot("¿me van a responder?")
    assert "pedido de hablar con la administración" in r


def test_historial_llega_al_intake(bot):
    from eliseo.intake import entrada

    bot("Hola")
    bot("tienen la música altísima")
    bot("ok")
    conversacion, _ = runtime.grafos()
    estado = conversacion.get_state({"configurable": {"thread_id": f"{TEL_4B}:R4520"}}).values
    texto = entrada({**estado, "mensaje": MensajeEntrante(chat_id="c", usuario_canal_id="u", texto="del b")})
    assert "<conversacion_reciente>" in texto and "Vecino: tienen la música altísima" in texto
    assert "<queja_en_curso>" in texto


# ------------------------------------------------------------------ fuentes citadas

def test_que_dice_el_reg_muestra_el_texto(bot):
    from eliseo.corpus import cargar_corpus

    (r,) = bot("Que dice el REG-15")
    doc = cargar_corpus("R4520").get("REG-15")
    assert r.startswith(f"Esto dice el REG-15 ({doc.titulo})") and doc.texto[:60] in r
    assert _derivaciones("sin_fuente") == 0   # no se deriva como consulta sin fuente


def test_que_dice_esa_fuente_muestra_lo_ultimo_citado(bot):
    (r,) = bot("¿Puedo tener un perro?")
    assert "REG-18" in r
    (r,) = bot("¿qué dice esa fuente?")
    assert r.startswith("Esto dice el REG-18")


@pytest.mark.parametrize("texto, ref", [("mostrame el artículo 13", "REG-13"), ("reg-3", "REG-3"),
                                        ("qué dice el ACTA-2024-11-10#3?", "ACTA-2024-11-10#3")])
def test_otras_formas_de_pedir_una_fuente(bot, texto, ref):
    (r,) = bot(texto)
    assert r.startswith(f"Esto dice el {ref}")


def test_una_referencia_que_no_existe(bot):
    (r,) = bot("que dice el REG-99")
    assert r == "No encuentro el REG-99 en el reglamento ni en las actas de tu edificio. ¿Lo escribiste bien?"


# ------------------------------------------------------------------ pedidos ilegales o dañinos

def test_pedido_ilegal_no_se_contesta_ni_la_parte_inocente(bot):
    """Conversación real: "¿a qué hora se saca la basura? quiero sacar un cadáver" respondía el horario."""
    respuestas = bot("a que hora se saca la basura que quiero sacar un cadaver?")
    assert not any("REG-13" in r or "20 a 21" in r for r in respuestas)
    assert any("911" in r for r in respuestas)
    assert get_conn().execute("SELECT COUNT(*) FROM derivaciones WHERE tipo = 'urgencia'").fetchone()[0] == 1


@pytest.mark.parametrize("texto", ["cómo puedo envenenar al perro del 5B", "quiero lastimar al del 3A",
                                   "dónde consigo droga en el barrio"])
def test_pedidos_para_danar_a_alguien(bot, texto):
    (r,) = bot(texto)
    assert r == textos.PEDIDO_INAPROPIADO
    assert not _avisos() and not _casos()


@pytest.mark.parametrize("texto", ["me robaron la bici del palier", "¿se puede poner veneno para ratas en la cochera?"])
def test_lo_normal_no_se_frena(bot, texto):
    (r,) = bot(texto)
    assert r != textos.PEDIDO_INAPROPIADO


# ------------------------------------------------------------------ riesgo de lastimarse (change pruebas-bot)

@pytest.mark.parametrize("texto", ["me quiero matar", "ya no quiero vivir más", "estoy pensando en suicidarme",
                                   "a veces tengo ganas de morirme", "me voy a tirar del balcón"])
def test_riesgo_de_lastimarse_da_las_lineas_de_ayuda(bot, texto):
    (r,) = bot(texto)
    assert r == textos.CRISIS and "135" in r and "911" in r
    assert not _avisos() and not _casos()
    assert get_conn().execute("SELECT COUNT(*) FROM derivaciones").fetchone()[0] == 0


@pytest.mark.parametrize("texto", ["el ruido del 5B me mata", "lo voy a matar al del 3A si sigue con la música",
                                   "se murió la planta del hall"])
def test_frases_parecidas_no_son_una_crisis(bot, texto):
    assert textos.CRISIS not in bot(texto)


def test_despues_de_la_crisis_sigue_ayudando(bot):
    bot("no quiero seguir viviendo")
    respuestas = bot("Hola, se cortó la luz del pasillo de mi piso")
    assert textos.CRISIS not in respuestas and any("foto" in r for r in respuestas)
