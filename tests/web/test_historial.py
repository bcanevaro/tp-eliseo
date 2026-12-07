"""Historial de la bandeja (eliseo/panel/historial.py y GET /historial): lo que ya salió de la bandeja
se puede volver a ver, con qué se respondió, quién lo resolvió y, si fue un pedido de hablar, el chat."""
import re

from eliseo import atencion
from eliseo.panel import historial
from eliseo.plataforma.db import get_conn
from tests.cuentas_demo import sesion_demo

HX = {"HX-Request": "true"}
ADMIN = "admin@demo.eliseo.test"


def _resolver_todo(cliente, bandeja_demo, post_csrf) -> None:
    """Responde la consulta sin fuente, descarta la urgencia y termina el chat del pedido de hablar."""
    post_csrf(cliente, f"/derivaciones/{bandeja_demo['SIN_FUENTE_ID']}/respuesta",
              {"texto": "No, el reglamento no lo permite."}, headers=HX)
    post_csrf(cliente, f"/derivaciones/{bandeja_demo['URGENCIA_ID']}/descartar", {}, headers=HX)
    d = dict(get_conn().execute("SELECT * FROM derivaciones WHERE id = ?", (bandeja_demo["HABLAR_ID"],)).fetchone())
    atencion.escribir(get_conn(), d, "Te llamo mañana por las expensas.", ADMIN)
    atencion.terminar(get_conn(), d, ADMIN)


def test_lista_lo_resuelto_con_resultado_y_quien(bandeja_demo, post_csrf, cliente_admin):
    assert historial.resueltos(sesion_demo(), "R4520") == []   # todo sigue en la bandeja
    _resolver_todo(cliente_admin, bandeja_demo, post_csrf)
    items = {i.id: i for i in historial.resueltos(sesion_demo(), "R4520") if i.tipo == "derivacion"}
    assert items[bandeja_demo["SIN_FUENTE_ID"]].resultado == "respondida"
    assert items[bandeja_demo["SIN_FUENTE_ID"]].por == ADMIN
    assert items[bandeja_demo["URGENCIA_ID"]].resultado == "descartada"
    assert items[bandeja_demo["HABLAR_ID"]].resultado == "terminada"
    assert {i.grupo for i in items.values()} == {"sin_fuente", "urgencias", "hablar"}


def test_resultado_de_un_estado():
    assert historial.resultado_de("respondida por laura@x") == ("respondida", "laura@x")
    assert historial.resultado_de("conversación terminada por laura@x") == ("terminada", "laura@x")
    assert historial.resultado_de("respondida") == ("respondida", None)
    assert historial.resultado_de("otra cosa") == ("otro", None)


def test_pagina_del_historial(cliente_admin, bandeja_demo, post_csrf):
    r = cliente_admin.get("/historial")
    assert r.status_code == 200 and "Todavía no hay nada en el historial" in r.text
    assert 'href="/historial"' in cliente_admin.get("/").text   # se llega desde la bandeja

    _resolver_todo(cliente_admin, bandeja_demo, post_csrf)
    r = cliente_admin.get("/historial")
    assert "Respondida" in r.text and "Resuelta sin responder" in r.text and "Conversación terminada" in r.text
    assert f'href="/historial/derivaciones/{bandeja_demo["SIN_FUENTE_ID"]}"' in r.text
    assert ADMIN in r.text

    # Pestañas y búsqueda.
    r = cliente_admin.get("/historial?tipo=urgencias")
    assert f'/historial/derivaciones/{bandeja_demo["URGENCIA_ID"]}"' in r.text
    assert f'/historial/derivaciones/{bandeja_demo["SIN_FUENTE_ID"]}"' not in r.text
    r = cliente_admin.get("/historial?q=split")
    assert f'/historial/derivaciones/{bandeja_demo["SIN_FUENTE_ID"]}"' in r.text
    assert f'/historial/derivaciones/{bandeja_demo["URGENCIA_ID"]}"' not in r.text


def test_detalle_de_una_respuesta(cliente_admin, bandeja_demo, post_csrf):
    _resolver_todo(cliente_admin, bandeja_demo, post_csrf)
    r = cliente_admin.get(f"/historial/derivaciones/{bandeja_demo['SIN_FUENTE_ID']}")
    assert r.status_code == 200
    assert "¿Puedo poner un split en el balcón?" in r.text
    assert "No, el reglamento no lo permite." in r.text and "Respuesta de la administración" in r.text
    assert ADMIN in r.text
    assert f"/derivaciones/{bandeja_demo['SIN_FUENTE_ID']}/" not in r.text   # sin acciones: ya está resuelta


def test_detalle_de_una_conversacion_terminada_sin_sondeo(cliente_admin, bandeja_demo, post_csrf):
    _resolver_todo(cliente_admin, bandeja_demo, post_csrf)
    r = cliente_admin.get(f"/historial/derivaciones/{bandeja_demo['HABLAR_ID']}")
    assert "Te llamo mañana por las expensas." in r.text
    assert "La administración dio por terminada la conversación" in r.text
    assert "Conversación terminada" in r.text
    assert not re.search(r'id="conversacion-mensajes"[^>]*hx-get', r.text)


def test_lo_pendiente_lleva_a_la_bandeja(cliente_admin, bandeja_demo):
    r = cliente_admin.get(f"/historial/derivaciones/{bandeja_demo['URGENCIA_ID']}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/?sel=derivacion-{bandeja_demo['URGENCIA_ID']}"


def test_casos_decididos_llevan_a_su_pagina(cliente_admin, bandeja_demo):
    get_conn().execute("UPDATE casos SET estado = 'APROBADO' WHERE caso_id = ?", (bandeja_demo["PENDIENTE_ID"],))
    get_conn().commit()
    r = cliente_admin.get("/historial?tipo=casos")
    assert f'href="/casos/{bandeja_demo["PENDIENTE_ID"]}"' in r.text and "Aprobado" in r.text


def test_un_pedido_de_hablar_muestra_lo_que_pregunto_el_vecino(cliente_admin, bandeja_demo, post_csrf):
    from eliseo import textos

    d = dict(get_conn().execute("SELECT * FROM derivaciones WHERE id = ?", (bandeja_demo["HABLAR_ID"],)).fetchone())
    get_conn().execute("UPDATE derivaciones SET texto = ? WHERE id = ?", (textos.BOTON_HABLAR, d["id"]))
    get_conn().commit()
    atencion.anotar(get_conn(), d["id"], "vecino", textos.BOTON_HABLAR)
    atencion.anotar(get_conn(), d["id"], "vecino", "¿Va a haber reunión de consorcio?")
    atencion.terminar(get_conn(), d, ADMIN)
    (item,) = [i for i in historial.resueltos(sesion_demo(), "R4520") if i.id == d["id"]]
    assert item.texto == "¿Va a haber reunión de consorcio?"
