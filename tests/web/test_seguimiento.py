"""Seguimiento de un caso en la página del caso (change seguimiento-casos): plan como checklist
editable, mensajes a los involucrados con su historial y cierre manual. Cada ruta responde el bloque
por HTMX y redirige (303) o dibuja la página entera sin HTMX."""
import json
import re

import pytest

from eliseo.panel import seguimiento, servicio
from eliseo.plataforma.db import get_conn
from eliseo.schemas import AccionAdmin, DecisionAdmin, EstadoCaso
from tests.cuentas_demo import sesion_demo

HX = {"HX-Request": "true"}


@pytest.fixture
def caso_en_curso(caso_esperando_decision):
    """El caso de 4°B aprobado: en curso, con el plan que armó el Planificador (modo reglas)."""
    servicio.decidir(sesion_demo(), caso_esperando_decision, DecisionAdmin(accion=AccionAdmin.APROBAR, admin_id="x"))
    return caso_esperando_decision


def _pasos(caso_id):
    return seguimiento.vista(sesion_demo(), caso_id).pasos


def test_la_pagina_del_caso_en_curso_muestra_plan_mensajes_y_cierre(cliente_admin, caso_en_curso):
    r = cliente_admin.get(f"/casos/{caso_en_curso}")
    assert r.status_code == 200
    html = r.text
    assert "Aprobado · en curso" in html
    assert 'id="caso-plan"' in html and "Plan para solucionarlo" in html
    assert "0 de 6 pasos hechos" in html
    for p in _pasos(caso_en_curso):
        assert p.texto in html
    assert 'id="caso-mensajes"' in html and "Mensajes a los involucrados" in html
    assert "Cerrar el caso" in html and 'id="dialogo-cerrar-caso"' in html
    # Con el caso decidido, el plan va antes que el dictamen.
    assert html.index('id="caso-plan"') < html.index("Mensaje propuesto al vecino")


def test_el_caso_pendiente_muestra_el_plan_propuesto_sin_mensajes_ni_cierre(cliente_admin, caso_esperando_decision):
    html = cliente_admin.get(f"/casos/{caso_esperando_decision}").text
    assert 'id="caso-plan"' in html and "Agregar paso" in html
    assert 'id="caso-mensajes"' not in html and "dialogo-cerrar-caso" not in html


def test_tildar_un_paso_con_y_sin_htmx(cliente_admin, caso_en_curso, post_csrf):
    paso = _pasos(caso_en_curso)[0]
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/plan/{paso.id}/hecho", {"hecho": "1"}, headers=HX)
    assert r.status_code == 200 and "<html" not in r.text
    assert r.text.lstrip().startswith('<div id="caso-plan">')
    assert 'aria-pressed="true"' in r.text and "1 de 6 pasos hechos" in r.text
    assert "Hecho por admin" in r.text
    # El aviso de pasos sin tildar de la tarjeta de cierre se actualiza fuera de banda.
    assert 'id="caso-cierre" class="p-caso__cierre" hx-swap-oob="outerHTML"' in r.text

    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/plan/{paso.id}/hecho", {"hecho": "0"},
                  follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/casos/{caso_en_curso}#caso-plan"
    assert not _pasos(caso_en_curso)[0].hecho


def test_agregar_editar_mover_y_quitar_pasos(cliente_admin, caso_en_curso, post_csrf):
    base = f"/casos/{caso_en_curso}/plan"
    r = post_csrf(cliente_admin, base, {"texto": "Pedir un segundo presupuesto"}, headers=HX)
    assert r.status_code == 200 and "Pedir un segundo presupuesto" in r.text
    nuevo = _pasos(caso_en_curso)[-1]

    # Modo edición: la misma ruta da el bloque (HTMX) o la página entera.
    r = cliente_admin.get(f"{base}/{nuevo.id}/editar", headers=HX)
    assert r.status_code == 200 and "<html" not in r.text and 'id="paso-texto-' in r.text
    r = cliente_admin.get(f"{base}/{nuevo.id}/editar")
    assert r.status_code == 200 and "<html" in r.text and 'id="paso-texto-' in r.text

    r = post_csrf(cliente_admin, f"{base}/{nuevo.id}", {"texto": "Pedir dos presupuestos"}, headers=HX)
    assert r.status_code == 200 and "Pedir dos presupuestos" in r.text and 'id="paso-texto-' not in r.text

    post_csrf(cliente_admin, f"{base}/{nuevo.id}/mover", {"direccion": "arriba"}, headers=HX)
    assert _pasos(caso_en_curso)[-2].id == nuevo.id

    r = post_csrf(cliente_admin, f"{base}/{nuevo.id}/quitar", headers=HX)
    assert r.status_code == 200 and "Pedir dos presupuestos" not in r.text
    assert all(p.id != nuevo.id for p in _pasos(caso_en_curso))


def test_un_paso_vacio_da_422_con_el_error(cliente_admin, caso_en_curso, post_csrf):
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/plan", {"texto": "  "}, headers=HX)
    assert r.status_code == 422 and "Escribí el paso." in r.text and "<html" not in r.text
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/plan", {"texto": ""})
    assert r.status_code == 422 and "Escribí el paso." in r.text and "<html" in r.text


def test_armar_plan_con_ia_si_no_hay(cliente_admin, caso_en_curso, post_csrf):
    get_conn().execute("DELETE FROM pasos_caso WHERE caso_id = ?", (caso_en_curso,))
    html = cliente_admin.get(f"/casos/{caso_en_curso}").text
    assert "Armar plan con IA" in html
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/plan/generar", headers=HX)
    assert r.status_code == 200 and _pasos(caso_en_curso)
    assert "Plan armado" in json.loads(r.headers["HX-Trigger"])["toast"]["mensaje"]


def test_mensaje_a_los_involucrados(cliente_admin, caso_en_curso, post_csrf):
    html = cliente_admin.get(f"/casos/{caso_en_curso}").text
    lote = re.search(r'name="lote" value="([0-9a-f]{32})"', html.split('id="caso-mensajes"')[1]).group(1)
    datos = {"mensaje_seguimiento": "El jueves a las 10 pasa el plomero.", "telefonos": ["+5491100000402"],
             "lote": lote}
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/mensajes", datos, headers=HX)
    assert r.status_code == 200
    assert json.loads(r.headers["HX-Trigger"])["toast"]["mensaje"] == "Mensaje encolado para 1 vecino."
    assert "El jueves a las 10 pasa el plomero." in r.text and "Sofía Lagos (4°B)" in r.text
    # Doble clic con el mismo lote: no se registra dos veces.
    post_csrf(cliente_admin, f"/casos/{caso_en_curso}/mensajes", datos, headers=HX)
    assert len(seguimiento.vista(sesion_demo(), caso_en_curso).entradas) == 1


def test_mensaje_vacio_o_sin_destinatarios_da_422(cliente_admin, caso_en_curso, post_csrf):
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/mensajes",
                  {"mensaje_seguimiento": "", "telefonos": ["+5491100000402"]}, headers=HX)
    assert r.status_code == 422 and "Escribí el mensaje." in r.text
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/mensajes", {"mensaje_seguimiento": "Hola"}, headers=HX)
    assert r.status_code == 422 and "Elegí al menos un vecino." in r.text


def test_cerrar_el_caso(cliente_admin, caso_en_curso, post_csrf):
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/cerrar",
                  {"mensaje_cierre": "Ya quedó solucionado.", "lote": seguimiento.nuevo_lote()}, headers=HX)
    assert r.status_code == 200
    assert json.loads(r.headers["HX-Trigger"])["toast"]["mensaje"] == f"Caso #{caso_en_curso} cerrado."
    assert 'id="caso-encabezado" hx-swap-oob="outerHTML"' in r.text and "Cerrado" in r.text
    assert 'id="caso-seguimiento" class="p-caso__seguimiento" hx-swap-oob="outerHTML"' in r.text
    assert servicio.detalle_caso(sesion_demo(), caso_en_curso).caso.estado is EstadoCaso.CERRADO

    html = cliente_admin.get(f"/casos/{caso_en_curso}").text
    assert "Caso cerrado" in html and "Cerrado por admin" in html
    assert "Agregar paso" not in html and "dialogo-cerrar-caso" not in html
    assert "Ya quedó solucionado." in html  # el aviso de cierre queda en el historial

    # Un segundo cierre (doble clic) no hace nada: 422 con el aviso.
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/cerrar", {"mensaje_cierre": ""}, headers=HX)
    assert r.status_code == 422 and "El caso ya está cerrado." in r.text


def test_cerrar_sin_htmx_redirige_con_toast(cliente_admin, caso_en_curso, post_csrf):
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/cerrar", {"mensaje_cierre": ""}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/casos/{caso_en_curso}"
    assert f"Caso #{caso_en_curso} cerrado." in cliente_admin.get(r.headers["location"]).text


def test_csrf_y_aislamiento(cliente_admin, caso_en_curso, post_csrf, fabrica_clientes, ingresar, edificios_extra):
    paso = _pasos(caso_en_curso)[0]
    r = cliente_admin.post(f"/casos/{caso_en_curso}/plan/{paso.id}/hecho", data={"hecho": "1"})
    assert r.status_code == 403
    r = cliente_admin.post(f"/casos/{caso_en_curso}/cerrar", data={})
    assert r.status_code == 403

    otro = fabrica_clientes()
    ingresar(otro, *edificios_extra["CUENTA_PEREYRA"])
    assert otro.get(f"/casos/{caso_en_curso}/plan").status_code == 404
    for url, datos in ((f"/casos/{caso_en_curso}/plan/{paso.id}/hecho", {"hecho": "1"}),
                       (f"/casos/{caso_en_curso}/mensajes", {"mensaje_seguimiento": "Hola"}),
                       (f"/casos/{caso_en_curso}/cerrar", {})):
        assert post_csrf(otro, url, datos).status_code == 404, url
    assert not _pasos(caso_en_curso)[0].hecho
    assert servicio.detalle_caso(sesion_demo(), caso_en_curso).caso.estado is EstadoCaso.APROBADO


def test_aprobar_por_htmx_muestra_el_seguimiento_fuera_de_banda(cliente_admin, caso_esperando_decision, post_csrf):
    r = post_csrf(cliente_admin, f"/casos/{caso_esperando_decision}/decision",
                  {"accion": "APROBAR", "mensaje_final": "", "motivo": ""}, headers=HX)
    assert r.status_code == 200
    assert 'id="caso-cierre" class="p-caso__cierre" hx-swap-oob="outerHTML"' in r.text
    assert "Cerrar el caso" in r.text and 'id="caso-mensajes"' in r.text
