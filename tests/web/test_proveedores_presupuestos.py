"""Proveedores del edificio en /documentos y presupuestos con votación en la página del caso (change
proveedores-y-presupuestos). Cada ruta responde el bloque por HTMX y redirige (303) o dibuja la página
entera sin HTMX; los errores, 422."""
import pytest

from eliseo import presupuestos as pres
from eliseo.panel import proveedores as panel_prov
from eliseo.panel import servicio
from eliseo.plataforma.db import get_conn
from eliseo.schemas import AccionAdmin, DecisionAdmin, Identidad
from tests.cuentas_demo import sesion_demo

HX = {"HX-Request": "true"}
PDF = b"%PDF-1.4 presupuesto"


@pytest.fixture
def caso_en_curso(caso_esperando_decision):
    servicio.decidir(sesion_demo(), caso_esperando_decision, DecisionAdmin(accion=AccionAdmin.APROBAR, admin_id="x"))
    return caso_esperando_decision


# ---------------------------------------------------------------- proveedores

def test_documentos_muestra_los_proveedores(cliente_admin):
    panel_prov.guardar(sesion_demo(), "R4520", rubro="Gas", nombre="Gas Norte", telefono="11 4000-0000")
    html = cliente_admin.get("/documentos").text
    assert 'id="proveedores"' in html and "Proveedores para llamar" in html
    assert "Gas Norte" in html and "11 4000-0000" in html


def test_agregar_editar_y_quitar_un_proveedor(cliente_admin, post_csrf):
    datos = {"rubro": "Aire acondicionado", "nombre": "Frío Sur", "telefono": "11 4555-1234", "notas": ""}
    r = post_csrf(cliente_admin, "/proveedores", datos, headers=HX)
    assert r.status_code == 200 and "<html" not in r.text and r.text.lstrip().startswith('<section class="p-documentos__proveedores"')
    assert "Frío Sur" in r.text and "Agregaste a Frío Sur." in r.headers["HX-Trigger"].encode().decode("unicode_escape")
    (p,) = panel_prov.listar(sesion_demo(), "R4520")

    r = cliente_admin.get(f"/proveedores/{p['id']}/editar", headers=HX)
    assert r.status_code == 200 and 'value="Frío Sur"' in r.text and "Guardar cambios" in r.text
    r = post_csrf(cliente_admin, f"/proveedores/{p['id']}", {**datos, "nombre": "Frío Sur SRL"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/documentos#proveedores"
    assert panel_prov.listar(sesion_demo(), "R4520")[0]["nombre"] == "Frío Sur SRL"

    r = post_csrf(cliente_admin, f"/proveedores/{p['id']}/quitar", headers=HX)
    assert r.status_code == 200 and panel_prov.listar(sesion_demo(), "R4520") == []


def test_proveedor_invalido_da_422_con_el_error(cliente_admin, post_csrf):
    r = post_csrf(cliente_admin, "/proveedores", {"rubro": "", "nombre": "X", "telefono": "1"}, headers=HX)
    assert r.status_code == 422 and "Elegí el rubro." in r.text and 'value="X"' in r.text
    r = post_csrf(cliente_admin, "/proveedores", {"rubro": "Gas", "nombre": "", "telefono": "11 4000-0000"})
    assert r.status_code == 422 and "<html" in r.text and "Escribí el nombre del proveedor." in r.text


def test_proveedor_de_otro_edificio_no_existe(cliente_admin, post_csrf):
    r = post_csrf(cliente_admin, "/proveedores/999/quitar", headers=HX)
    assert r.status_code == 404


# ---------------------------------------------------------------- presupuestos

def _mandar(cliente, post_csrf, caso_id, archivo=PDF, **extra):
    datos = {"descripcion": "Cambio de la montante", "proveedor": "Plomería Rossi", "monto": "120.000",
             "paga": "consorcio", "lote": "b" * 32, **extra}
    return post_csrf(cliente, f"/casos/{caso_id}/presupuestos", datos, headers=HX,
                     files={"archivo": ("presupuesto.pdf", archivo, "application/pdf")})


def test_la_pagina_del_caso_tiene_el_formulario_de_presupuesto(cliente_admin, caso_en_curso):
    html = cliente_admin.get(f"/casos/{caso_en_curso}").text
    assert 'id="caso-presupuestos"' in html and "Mandar a votar" in html
    assert 'enctype="multipart/form-data"' in html


def test_el_caso_pendiente_no_tiene_presupuestos(cliente_admin, caso_esperando_decision):
    assert 'id="caso-presupuestos"' not in cliente_admin.get(f"/casos/{caso_esperando_decision}").text


def test_mandar_a_votar_y_ver_el_porcentaje(cliente_admin, caso_en_curso, post_csrf):
    r = _mandar(cliente_admin, post_csrf, caso_en_curso)
    assert r.status_code == 200 and r.text.lstrip().startswith('<div id="caso-presupuestos">')
    assert "enviado a votar" in r.headers["HX-Trigger"]
    assert 'id="caso-mensajes" hx-swap-oob="outerHTML"' in r.text  # el historial suma el envío
    (p,) = pres.del_caso(get_conn(), caso_en_curso)
    assert "En votación" in r.text and "Votaron" in r.text and "0 de 12 unidades" in r.text
    assert 'role="meter"' in r.text and 'aria-valuenow="0.0"' in r.text
    # El 4°B vota por Telegram: el bloque muestra el porcentaje.
    pres.votar(get_conn(), Identidad(telefono="+5491100000402", unidad_id="R4520-4B", unidad="4°B",
                                     consorcio_id="R4520", nombre="Sofía"), p["id"], True)
    html = cliente_admin.get(f"/casos/{caso_en_curso}/presupuestos", headers=HX).text
    assert "8,3% (1 de 12)" in html and "Aprueba" in html
    assert "Todavía no alcanza la mayoría absoluta" in html
    # Con una votación abierta no se manda otro.
    assert "Mandar a votar" not in html and "Hay un presupuesto en votación" in html


def test_presupuesto_invalido_da_422(cliente_admin, caso_en_curso, post_csrf):
    r = _mandar(cliente_admin, post_csrf, caso_en_curso, archivo=b"hola")
    assert r.status_code == 422 and "tiene que ser un PDF o una foto" in r.text
    assert 'value="Cambio de la montante"' in r.text  # no se pierde lo escrito
    r = _mandar(cliente_admin, post_csrf, caso_en_curso, monto="gratis")
    assert r.status_code == 422 and "Escribí el monto en pesos" in r.text


def test_cerrar_la_votacion_y_descargar_el_archivo(cliente_admin, caso_en_curso, post_csrf):
    _mandar(cliente_admin, post_csrf, caso_en_curso)
    (p,) = pres.del_caso(get_conn(), caso_en_curso)
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/presupuestos/{p['id']}/cerrar", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/casos/{caso_en_curso}#caso-presupuestos"
    assert pres.obtener(get_conn(), p["id"])["estado"] == "rechazado"
    html = cliente_admin.get(f"/casos/{caso_en_curso}").text
    assert "No aprobado" in html and "Mandar a votar" in html
    r = cliente_admin.get(f"/casos/{caso_en_curso}/presupuestos/{p['id']}/archivo")
    assert r.status_code == 200 and r.content == PDF and r.headers["content-type"] == "application/pdf"


def test_csrf_y_aislamiento(cliente_admin, caso_en_curso):
    r = cliente_admin.post(f"/casos/{caso_en_curso}/presupuestos", data={"paga": "consorcio"}, headers=HX)
    assert r.status_code == 403
    assert cliente_admin.get(f"/casos/{caso_en_curso}/presupuestos/999/archivo").status_code == 404


def _votar_todos(caso_id, pid):
    conn = get_conn()
    for f in conn.execute("SELECT v.unidad_id, u.unidad, MIN(v.telefono) AS telefono FROM votos_presupuesto v"
                          " JOIN unidades u USING (unidad_id) WHERE v.presupuesto_id = ? GROUP BY v.unidad_id, u.unidad",
                          (pid,)).fetchall():
        pres.votar(conn, Identidad(telefono=f["telefono"] or "+540", unidad_id=f["unidad_id"], unidad=f["unidad"],
                                   consorcio_id="R4520", nombre="X"), pid, True)


def test_aprobado_pasa_a_las_expensas_y_se_puede_volver_a_sumar(cliente_admin, caso_en_curso, post_csrf):
    """Al cerrar aprobado, el bloque dice en qué liquidación quedó; si se saca del borrador, ofrece sumarlo."""
    _mandar(cliente_admin, post_csrf, caso_en_curso)
    (p,) = pres.del_caso(get_conn(), caso_en_curso)
    _votar_todos(caso_en_curso, p["id"])
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/presupuestos/{p['id']}/cerrar", headers=HX)
    toast = r.headers["HX-Trigger"].encode().decode("unicode_escape")
    assert "quedó aprobado. Se sumó como gasto a la liquidación de noviembre de 2026." in toast
    assert "Está como gasto en la liquidación de noviembre de 2026." in r.text
    assert 'href="/expensas?periodo=2026-11"' in r.text and "Sumar a las expensas" not in r.text
    # En /expensas, el gasto enlaza al presupuesto del caso.
    html = cliente_admin.get("/expensas?periodo=2026-11").text
    assert f"Presupuesto {p['id']}: Cambio de la montante" in html
    assert f'href="/casos/{caso_en_curso}/presupuestos/{p["id"]}/archivo"' in html
    # Se saca del borrador: queda sin cobrar y el botón lo vuelve a sumar.
    from eliseo import expensas as exp
    linea = next(l for l in exp.borrador(get_conn(), "R4520")["lineas"] if l["presupuesto_id"] == p["id"])
    post_csrf(cliente_admin, f"/expensas/gastos/{linea['id']}/quitar", headers=HX)
    html = cliente_admin.get(f"/casos/{caso_en_curso}/presupuestos", headers=HX).text
    assert "todavía no está en las expensas" in html and "Sumar a las expensas" in html
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/presupuestos/{p['id']}/cobrar", headers=HX)
    assert r.status_code == 200 and "Está como gasto en la liquidación" in r.text
    r = post_csrf(cliente_admin, f"/casos/{caso_en_curso}/presupuestos/{p['id']}/cobrar", headers=HX)
    assert r.status_code == 422 and "ya está en las expensas" in r.text

