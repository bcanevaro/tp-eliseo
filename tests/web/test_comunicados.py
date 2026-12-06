"""Comunicados desde el panel (/comunicados): a todo el edificio, a vecinos elegidos y con IA."""
from eliseo.panel import comunicados, servicio
from eliseo.plataforma.db import get_conn
from tests.cuentas_demo import sesion_demo

HX = {"HX-Request": "true"}


def _encolados() -> int:
    return get_conn().execute("SELECT COUNT(*) FROM outbox WHERE clave LIKE 'comunicado:%'").fetchone()[0]


def test_la_pagina_lista_los_vecinos_y_esta_en_la_subnav(cliente_admin):
    r = cliente_admin.get("/comunicados")
    assert r.status_code == 200
    assert 'class="p-comunicados"' in r.text
    assert "Todo el edificio (12 vecinos)" in r.text
    assert r.text.count('class="c-check-list__input"') == 12
    assert 'href="/edificios/R4520/comunicados"' in r.text
    assert cliente_admin.get("/vecinos").text.count('href="/edificios/R4520/comunicados"') == 1


def test_vista_previa_abre_el_dialogo_y_no_encola(cliente_admin, post_csrf):
    r = post_csrf(cliente_admin, "/comunicados/vista-previa",
                  {"mensaje": "Hola {nombre}, mañana fumigan.", "destinatarios": "todos"}, headers=HX)
    assert r.status_code == 200
    assert 'id="dialogo-comunicado"' in r.text
    assert "¿Enviar el comunicado a 12 vecinos?" in r.text
    primero = servicio.vecinos(sesion_demo(), "R4520")[0]
    assert f"Hola {primero['nombre'].split()[0]}, mañana fumigan." in r.text
    assert _encolados() == 0


def test_confirmar_envia_a_los_elegidos(cliente_admin, post_csrf):
    v1, v2 = servicio.vecinos(sesion_demo(), "R4520")[:2]
    datos = {"mensaje": "Reunión el jueves.", "destinatarios": "elegidos", "lote": comunicados.nuevo_lote(),
             "telefonos": [v1["telefono"], v2["telefono"]]}
    r = post_csrf(cliente_admin, "/comunicados", datos, headers=HX)
    assert r.status_code == 200
    assert "Comunicado enviado a 2 vecinos." in r.headers["HX-Trigger"].encode().decode("unicode_escape")
    assert _encolados() == 2
    post_csrf(cliente_admin, "/comunicados", datos, headers=HX)  # doble clic: mismo lote
    assert _encolados() == 2


def test_sin_mensaje_o_sin_elegidos_responde_422(cliente_admin, post_csrf):
    r = post_csrf(cliente_admin, "/comunicados/vista-previa", {"mensaje": " ", "destinatarios": "todos"}, headers=HX)
    assert r.status_code == 422 and "Falta el mensaje." in r.text
    r = post_csrf(cliente_admin, "/comunicados/vista-previa", {"mensaje": "Hola", "destinatarios": "elegidos"},
                  headers=HX)
    assert r.status_code == 422 and "Elegí al menos un vecino." in r.text
    assert _encolados() == 0


def test_enviar_sin_csrf_se_rechaza(cliente_admin):
    r = cliente_admin.post("/comunicados", data={"mensaje": "Hola", "destinatarios": "todos"})
    assert r.status_code == 403
    assert _encolados() == 0


def test_mejorar_con_ia_y_volver_a_mi_version(cliente_admin, post_csrf, monkeypatch):
    monkeypatch.setattr(comunicados, "mejorar_redaccion",
                        lambda sesion, cid, texto, **kw: "Estimados vecinos: mañana se corta el agua.")
    r = post_csrf(cliente_admin, "/comunicados/mejorar", {"mensaje": "mañana cortan agua"}, headers=HX)
    assert r.status_code == 200
    assert 'id="comunicado-mensaje"' in r.text
    assert "Estimados vecinos: mañana se corta el agua." in r.text
    assert 'name="original" value="mañana cortan agua"' in r.text

    r = post_csrf(cliente_admin, "/comunicados/restaurar",
                  {"mensaje": "Estimados vecinos: mañana se corta el agua.", "original": "mañana cortan agua"},
                  headers=HX)
    assert ">mañana cortan agua</textarea>" in r.text
    assert 'name="original"' not in r.text


def test_mejorar_con_ia_muestra_el_error_si_falla(cliente_admin, post_csrf, monkeypatch):
    def falla(*a, **kw):
        raise comunicados.ErrorIA("No se pudo mejorar el texto con IA. Probá de nuevo en un rato.")

    monkeypatch.setattr(comunicados, "mejorar_redaccion", falla)
    r = post_csrf(cliente_admin, "/comunicados/mejorar", {"mensaje": "mañana cortan agua"}, headers=HX)
    assert r.status_code == 200
    assert "No se pudo mejorar el texto con IA" in r.text
    assert ">mañana cortan agua</textarea>" in r.text
