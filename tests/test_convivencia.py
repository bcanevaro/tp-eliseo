"""Quejas de convivencia (eliseo/convivencia.py): aviso directo a la unidad, hasta 3 por unidad y tipo
en 30 días; la cuarta queja pasa a la administración. Solo ruido, objetos en el pasillo, agua del balcón
y cochera."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from eliseo import convivencia
from eliseo.grafo import runtime
from eliseo.plataforma import escritura, lectura
from eliseo.plataforma.db import get_conn
from eliseo.schemas import Intent, MensajeEntrante

TEL_4B = "+5491100000402"   # Sofía, 4°B: la que se queja
TEL_5B = "+5491100000502"   # 5°B: la unidad de arriba
T0 = datetime(2026, 12, 6, 23, 0, tzinfo=timezone.utc)


@pytest.fixture
def sofia(db_path):
    return lectura.identidad_por_telefono(get_conn(), TEL_4B)


def _unidad(etiqueta: str) -> dict:
    f = get_conn().execute("SELECT unidad_id, unidad, piso, depto FROM unidades WHERE consorcio_id = 'R4520'"
                           " AND unidad = ?", (etiqueta,)).fetchone()
    return dict(f)


def _salientes(prefijo="convivencia:") -> list[dict]:
    filas = get_conn().execute("SELECT destino, mensaje_json, clave FROM outbox WHERE clave LIKE ? ORDER BY id",
                               (prefijo + "%",)).fetchall()
    return [dict(f, texto=json.loads(f["mensaje_json"])["texto"]) for f in filas]


# ------------------------------------------------------------------ detección

@pytest.mark.parametrize("texto, tipo", [
    ("los del 5B tienen la música altísima", "ruido"),
    ("el perro de arriba ladra todo el día", "ruido"),
    ("dejaron bicis y bolsas de basura en el pasillo", "objetos_pasillo"),
    ("me cae agua del balcón de arriba cuando riegan", "agua_balcon"),
    ("hay un auto en la cochera que me bloquea", "cochera"),
    ("tengo una mancha de humedad que viene de arriba", None),
    ("¿se puede hacer ruido después de las 22?", None),
    ("el de arriba está con obra y hace ruido", None),
])
def test_detecta_solo_los_4_casos(texto, tipo):
    assert convivencia.detectar_tipo(texto) == tipo


# ------------------------------------------------------------------ unidad

@pytest.mark.parametrize("texto, esperada", [
    ("los del 5°B", "5°B"), ("el 5b", "5°B"), ("piso 5 depto B", "5°B"), ("5to B", "5°B"),
    ("el de arriba", "5°B"), ("los de abajo", "3°B"), ("el de al lado", "4°A"),
    ("el 9°Z", None), ("yo, el 4B", None), ("un vecino", None),
])
def test_resuelve_la_unidad(sofia, texto, esperada):
    u = convivencia.resolver_unidad(get_conn(), sofia, texto)
    assert (u["unidad"] if u else None) == esperada


# ------------------------------------------------------------------ tope y ventana

def test_tres_avisos_y_la_cuarta_va_a_la_administracion(sofia):
    conn, arriba = get_conn(), _unidad("5°B")
    for n in range(3):
        r = convivencia.registrar_queja(conn, sofia, arriba, "ruido", "música fuerte", ahora=T0 + timedelta(days=n))
        assert r.accion == "avisado" and r.avisos_previos == n
        assert "5°B" in r.respuesta and "baje el volumen" in r.respuesta

    avisos = _salientes()
    assert [a["destino"] for a in avisos] == [f"vecino:{TEL_5B}"] * 3
    assert "ruidos fuertes desde tu unidad (5°B)" in avisos[0]["texto"]
    assert "va a intervenir la administración" not in avisos[1]["texto"]
    assert "va a intervenir la administración" in avisos[2]["texto"]   # el tercero avisa que es el último
    assert "4°B" not in "".join(a["texto"] for a in avisos) and "Sofía" not in avisos[0]["texto"]  # anónimo

    r = convivencia.registrar_queja(conn, sofia, arriba, "ruido", "otra vez la música", ahora=T0 + timedelta(days=3))
    assert r.accion == "derivado" and r.derivacion_id
    assert len(_salientes()) == 3   # no hay cuarto aviso
    d = conn.execute("SELECT * FROM derivaciones WHERE id = ?", (r.derivacion_id,)).fetchone()
    assert d["tipo"] == "hablar_con_admin" and d["telefono"] == TEL_4B and "5°B" in d["texto"]
    detalle = json.loads(d["detalle_json"])["convivencia"]
    assert detalle["tipo"] == "ruido" and detalle["unidad"] == "5°B" and len(detalle["avisos"]) == 3

    # Mientras la administración no la resuelve, las quejas siguientes no abren otra derivación.
    r = convivencia.registrar_queja(conn, sofia, arriba, "ruido", "sigue", ahora=T0 + timedelta(days=4))
    assert r.accion == "ya_derivado"
    assert conn.execute("SELECT COUNT(*) FROM derivaciones").fetchone()[0] == 1


def test_el_mismo_episodio_no_gasta_avisos(sofia):
    conn, arriba = get_conn(), _unidad("5°B")
    assert convivencia.registrar_queja(conn, sofia, arriba, "ruido", "fiesta", ahora=T0).accion == "avisado"
    r = convivencia.registrar_queja(conn, sofia, arriba, "ruido", "sigue la fiesta", ahora=T0 + timedelta(minutes=40))
    assert r.accion == "repetido"
    assert convivencia.registrar_queja(conn, sofia, arriba, "ruido", "y sigue", ahora=T0 + timedelta(hours=2)).accion \
        == "avisado"
    assert len(_salientes()) == 2


def test_los_avisos_de_hace_mas_de_30_dias_no_cuentan(sofia):
    conn, arriba = get_conn(), _unidad("5°B")
    for n in range(3):
        convivencia.registrar_queja(conn, sofia, arriba, "ruido", "música", ahora=T0 + timedelta(days=n))
    r = convivencia.registrar_queja(conn, sofia, arriba, "ruido", "música", ahora=T0 + timedelta(days=31, hours=12))  # solo queda el del día 2
    assert r.accion == "avisado" and r.avisos_previos == 1


def test_cada_tipo_tiene_su_propio_tope(sofia):
    conn, arriba = get_conn(), _unidad("5°B")
    for n in range(3):
        convivencia.registrar_queja(conn, sofia, arriba, "ruido", "música", ahora=T0 + timedelta(days=n))
    r = convivencia.registrar_queja(conn, sofia, arriba, "agua_balcon", "riegan", ahora=T0 + timedelta(days=3))
    assert r.accion == "avisado"
    assert "cae agua desde el balcón" in _salientes()[-1]["texto"]


def test_el_aviso_les_llega_a_todos_los_vecinos_de_la_unidad(sofia):
    conn, arriba = get_conn(), _unidad("5°B")
    conn.execute("INSERT INTO vecinos (telefono, unidad_id, nombre) VALUES ('+5491100000599', ?, 'Otro')",
                 (arriba["unidad_id"],))
    convivencia.registrar_queja(conn, sofia, arriba, "objetos_pasillo", "bicis", ahora=T0)
    assert {a["destino"] for a in _salientes()} == {f"vecino:{TEL_5B}", "vecino:+5491100000599"}


def test_unidad_sin_vecinos_va_a_la_administracion(sofia):
    conn, arriba = get_conn(), _unidad("5°B")
    conn.execute("DELETE FROM vecinos WHERE unidad_id = ?", (arriba["unidad_id"],))
    r = convivencia.registrar_queja(conn, sofia, arriba, "cochera", "auto mal estacionado", ahora=T0)
    assert r.accion == "sin_vecinos" and r.derivacion_id and not _salientes()


# ------------------------------------------------------------------ de punta a punta (grafo)

@pytest.fixture
def bot(db_path):
    runtime._grafos.cache_clear()
    runtime._checkpointer.cache_clear()

    def enviar(texto="", usuario="u-4b", **kw) -> list[str]:
        msg = MensajeEntrante(chat_id=f"chat-{usuario}", usuario_canal_id=usuario, texto=texto, **kw)
        return [s.texto for s in runtime.procesar_mensaje(msg)]

    enviar(telefono_compartido=TEL_4B)
    return enviar


def test_bot_avisa_a_la_unidad_que_nombra(bot):
    (resp,) = bot("Los del 5°B tienen la música altísima")
    assert resp == convivencia.RESPUESTA_AVISADO.format(unidad="5°B", pedido="baje el volumen")
    assert [a["destino"] for a in _salientes()] == [f"vecino:{TEL_5B}"]
    assert get_conn().execute("SELECT COUNT(*) FROM casos").fetchone()[0] == 0   # no se registra un reclamo


def test_bot_pregunta_la_unidad_si_no_la_dice(bot):
    (resp,) = bot("hay bicis y bolsas tiradas en el pasillo")
    assert resp == convivencia.PEDIR_UNIDAD and not _salientes()
    (resp,) = bot("el 3A")
    assert "3°A" in resp and "despeje el pasillo" in resp
    assert len(_salientes()) == 1


def test_bot_deriva_si_tampoco_entiende_la_unidad(bot):
    bot("me cae agua del balcón cuando riegan las plantas")
    (resp,) = bot("ni idea quién es")
    assert resp == convivencia.SIN_UNIDAD and not _salientes()
    d = get_conn().execute("SELECT detalle_json FROM derivaciones").fetchone()
    assert json.loads(d["detalle_json"])["convivencia"]["motivo"] == "sin_unidad"


def test_bot_cuarta_queja_va_a_la_administracion(bot, monkeypatch):
    reloj = iter(T0 + timedelta(hours=2 * n) for n in range(10))
    real = convivencia.registrar_queja
    monkeypatch.setattr(convivencia, "registrar_queja",
                        lambda *a, **kw: real(*a, **{**kw, "ahora": next(reloj)}))
    for _ in range(3):
        (resp,) = bot("el perro del 5B no para de ladrar")
        assert resp.startswith("Listo")
    (resp,) = bot("el perro del 5B no para de ladrar")
    assert "se lo pasé a la administración" in resp
    assert len(_salientes()) == 3


def test_en_una_urgencia_no_se_manda_aviso(bot):
    bot("sale humo del 5B y tienen la música fuerte")
    assert not _salientes()


def test_contrato_exige_la_queja_si_hay_convivencia():
    from eliseo.schemas import ResultadoIntake

    with pytest.raises(ValueError):
        ResultadoIntake(intent=Intent.CONVIVENCIA)


# ------------------------------------------------------------------ intake con LLM

def test_intake_llm_con_convivencia_avisa_a_la_unidad(bot, monkeypatch):
    from eliseo import intake as intake_mod
    from eliseo.schemas import QuejaConvivencia, ResultadoIntake

    class Modelo:
        def with_structured_output(self, schema):
            return self

        def invoke(self, mensajes):
            return ResultadoIntake(intent=Intent.CONVIVENCIA, convivencia=QuejaConvivencia(
                tipo="agua_balcon", unidad="el de arriba", descripcion="me cae agua de las plantas"))

    monkeypatch.setenv("INTAKE_MODO", "llm")
    monkeypatch.setattr(intake_mod, "_modelo", lambda: Modelo())
    (resp,) = bot("me cae agua de las plantas")
    assert "5°B" in resp and "revise de dónde cae el agua" in resp
    assert "cae agua desde el balcón" in _salientes()[0]["texto"]


def test_el_prompt_v2_del_intake_describe_solo_los_4_casos():
    from eliseo.prompts import cargar

    texto = cargar("intake")
    assert "CONVIVENCIA" in texto
    for tipo in convivencia.TIPOS:
        assert f'"{tipo}"' in texto


# ------------------------------------------------------------------ unidad por el nombre de un vecino

@pytest.mark.parametrize("texto, esperada", [
    ("la de Valeria Soto pone la música al palo", "5°B"),
    ("los Vidal tienen la música fuerte", "6°A"),
    ("valeria tiene la musica fuerte", "5°B"),          # nombre de pila al empezar, en minúscula
    ("la familia correa deja bolsas", "6°B"),           # apellido con "familia" antes
    ("el perro sin correa ladra todo el día", None),     # "correa" suelta no es la de Paula Correa
    ("una queja clara", None),
    ("la de Sofía Lagos", None),                         # es ella misma
])
def test_resuelve_la_unidad_por_el_nombre(sofia, texto, esperada):
    u = convivencia.resolver_unidad(get_conn(), sofia, texto)
    assert (u["unidad"] if u else None) == esperada
    if u:
        assert u["nombrado"]


def test_la_de_valeria_perez_alcanza_con_el_nombre_si_hay_una_sola_valeria(sofia):
    """Valeria (en mayúscula) nombra a la única Valeria del edificio aunque el apellido no coincida."""
    assert convivencia.unidades_por_nombre(get_conn(), sofia, "la de Valeria Pérez")[0]["unidad"] == "5°B"


def test_bot_por_nombre_avisa_sin_decir_la_unidad(bot):
    (resp,) = bot("La de Valeria Soto tiene la música altísima")
    assert resp == convivencia.RESPUESTA_AVISADO.format(unidad="de Valeria Soto", pedido="baje el volumen")
    assert "5°B" not in resp
    (aviso,) = _salientes()
    assert aviso["destino"] == f"vecino:{TEL_5B}" and "(5°B)" in aviso["texto"]


def test_bot_nombre_de_dos_unidades_pregunta_el_piso(bot):
    get_conn().execute("INSERT INTO vecinos (telefono, unidad_id, nombre) VALUES ('+5491100000999', 'R4520-2A',"
                       " 'Valeria Ríos')")
    get_conn().commit()
    (resp,) = bot("Valeria deja bolsas de basura en el pasillo")
    assert resp == convivencia.PEDIR_PISO_NOMBRE and not _salientes()
    assert "2°A" not in resp and "5°B" not in resp   # no cuenta quién vive dónde
    (resp,) = bot("en el quinto piso")
    assert "de Valeria Soto" in resp and "despeje el pasillo" in resp
    assert [a["destino"] for a in _salientes()] == [f"vecino:{TEL_5B}"]


def test_bot_pregunta_la_unidad_y_contestan_con_un_nombre(bot):
    (resp,) = bot("hay bicis y bolsas tiradas en el pasillo")
    assert resp == convivencia.PEDIR_UNIDAD
    (resp,) = bot("son de los Vidal")
    assert "de Ernesto Vidal" in resp and len(_salientes()) == 1
