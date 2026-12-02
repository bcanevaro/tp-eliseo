"""Padrón de vecinos (/vecinos, spec panel-web §4.8, FR-085 a FR-088, BR-005): VC-085 a VC-088."""
import json
import re

from eliseo import cuentas
from eliseo.panel import padron, servicio
from scripts.seed_db import cuenta_demo


def _sesion_demo():
    return cuentas.autenticar(*cuenta_demo())


# ------------------------------------------------------------------ VC-085 (FR-085)

def test_vc085_lista_los_12_vecinos_con_unidad_nombre_telefono_y_chevron(cliente_admin):
    r = cliente_admin.get("/vecinos")
    assert r.status_code == 200
    assert 'class="p-vecinos"' in r.text
    assert "12 vecinos" in r.text

    cuerpo = r.text.split('<tbody class="c-data-table__cuerpo"', 1)[1].split("</tbody>", 1)[0]
    filas = re.findall(r'<tr class="c-data-table__fila"', cuerpo)
    assert len(filas) == 12

    vecinos_bd = servicio.vecinos(_sesion_demo(), "R4520")
    assert len(vecinos_bd) == 12
    for v in vecinos_bd:
        assert v["unidad"] in cuerpo
        assert v["nombre"] in cuerpo
        assert v["telefono"] in cuerpo
        assert f'aria-label="Editar o dar de baja a {v["nombre"]}"' in cuerpo
        assert f'value="{v["telefono"]}"' in cuerpo

    assert 'action="/vecinos"' in r.text
    assert "Agregar vecino" in r.text


def test_vc085_edificio_sin_vecinos_muestra_estado_vacio(edificios_extra, fabrica_clientes, ingresar):
    c = fabrica_clientes()
    assert ingresar(c, *edificios_extra["CUENTA_PEREYRA"]).status_code == 303
    r = c.get("/vecinos")
    assert r.status_code == 200
    assert 'class="c-empty-state"' in r.text
    assert "Este edificio todavía no tiene vecinos." in r.text
    assert 'action="/vecinos"' in r.text


# ------------------------------------------------------------------ VC-086 (FR-086, FR-118)

def test_vc086_agregar_vecino_normaliza_telefono(cliente_admin, post_csrf):
    unidades = padron.unidades(_sesion_demo(), "R4520")
    unidad_id = unidades[0]["unidad_id"]

    r = post_csrf(
        cliente_admin,
        "/vecinos",
        {"nombre": "Ana Torres", "unidad_id": unidad_id, "telefono": "11 5555-1234"},
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 200
    assert json.loads(r.headers["HX-Trigger"]) == {"toast": {"mensaje": "Ana Torres agregado."}}
    assert "+5491155551234" in r.text
    assert "Ana Torres" in r.text

    telefonos = {v["telefono"]: v for v in servicio.vecinos(_sesion_demo(), "R4520")}
    assert "+5491155551234" in telefonos
    assert telefonos["+5491155551234"]["nombre"] == "Ana Torres"


def test_vc086_celular_invalido_devuelve_422_junto_al_campo_y_conserva_lo_escrito(cliente_admin, post_csrf):
    unidades = padron.unidades(_sesion_demo(), "R4520")
    unidad_id = unidades[0]["unidad_id"]

    r = post_csrf(
        cliente_admin,
        "/vecinos",
        {"nombre": "Juan Pérez", "unidad_id": unidad_id, "telefono": "123"},
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 422
    assert r.headers["HX-Retarget"] == "#vecinos-panel"
    assert r.headers["HX-Reswap"] == "outerHTML"
    m = re.search(r'<p class="c-field__error" id="alta-telefono-error">([^<]+)</p>', r.text)
    assert m and "celular argentino válido" in m.group(1)
    assert 'value="Juan Pérez"' in r.text
    assert 'value="123"' in r.text


def test_vc086_telefono_ya_registrado_devuelve_422_con_mensaje_del_servicio(cliente_admin, post_csrf):
    vecinos_bd = servicio.vecinos(_sesion_demo(), "R4520")
    existente = vecinos_bd[0]

    r = post_csrf(
        cliente_admin,
        "/vecinos",
        {"nombre": "Otra Persona", "unidad_id": existente["unidad_id"], "telefono": existente["telefono"]},
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 422
    assert '<p class="c-field__error" id="alta-telefono-error">Ese teléfono ya está registrado.</p>' in r.text
    assert 'value="Otra Persona"' in r.text


def test_vc086_nombre_vacio_devuelve_422_junto_al_campo_nombre(cliente_admin, post_csrf):
    unidades = padron.unidades(_sesion_demo(), "R4520")

    r = post_csrf(
        cliente_admin,
        "/vecinos",
        {"nombre": "   ", "unidad_id": unidades[0]["unidad_id"], "telefono": "11 5555-9999"},
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 422
    assert '<p class="c-field__error" id="alta-nombre-error">Falta el nombre.</p>' in r.text
    assert 'value="11 5555-9999"' in r.text


def test_vc086_agregar_sin_htmx_redirige_con_toast(cliente_admin, post_csrf):
    unidades = padron.unidades(_sesion_demo(), "R4520")
    r = post_csrf(
        cliente_admin,
        "/vecinos",
        {"nombre": "Diego Sosa", "unidad_id": unidades[0]["unidad_id"], "telefono": "11 5555-4321"},
        follow_redirects=False,
    )
    assert r.status_code == 303 and r.headers["location"] == "/vecinos"
    html = cliente_admin.get("/vecinos").text
    assert "Diego Sosa agregado." in html
    assert "+5491155554321" in html


# ------------------------------------------------------------------ VC-087 (FR-087, BR-005)

def test_vc087_seleccionar_fila_muestra_formulario_de_edicion_sin_csrf(cliente_admin):
    vecinos_bd = servicio.vecinos(_sesion_demo(), "R4520")
    v = vecinos_bd[0]

    # POST /vecinos/seleccion no modifica nada y no exige CSRF (§7.5).
    r = cliente_admin.post("/vecinos/seleccion", data={"telefono": v["telefono"]}, headers={"HX-Request": "true"})
    assert r.status_code == 200
    assert "<html" not in r.text
    assert 'action="/vecinos/edicion"' in r.text
    assert f'name="telefono_actual" value="{v["telefono"]}"' in r.text
    assert f'value="{v["nombre"]}"' in r.text
    assert "Guardar cambios" in r.text
    assert "Dar de baja" in r.text
    assert 'data-abre-dialogo="dialogo-baja-vecino"' in r.text
    assert 'action="/vecinos/baja"' in r.text

    # Sin HTMX devuelve la página completa con el formulario de edición abierto.
    r_full = cliente_admin.post("/vecinos/seleccion", data={"telefono": v["telefono"]})
    assert r_full.status_code == 200
    assert "<html" in r_full.text
    assert 'action="/vecinos/edicion"' in r_full.text


def test_vc087_guardar_cambio_de_unidad_lo_refleja_en_la_base(cliente_admin, post_csrf):
    sesion = _sesion_demo()
    vecinos_bd = servicio.vecinos(sesion, "R4520")
    unidades = padron.unidades(sesion, "R4520")
    v = vecinos_bd[0]
    otra_unidad = next(u for u in unidades if u["unidad_id"] != v["unidad_id"])

    r = post_csrf(
        cliente_admin,
        "/vecinos/edicion",
        {
            "telefono_actual": v["telefono"],
            "nombre": v["nombre"],
            "unidad_id": otra_unidad["unidad_id"],
            "telefono": v["telefono"],
        },
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 200
    assert json.loads(r.headers["HX-Trigger"]) == {"toast": {"mensaje": "Vecino actualizado."}}

    actualizado = next(x for x in servicio.vecinos(sesion, "R4520") if x["telefono"] == v["telefono"])
    assert actualizado["unidad_id"] == otra_unidad["unidad_id"]


def test_vc087_editar_con_celular_invalido_devuelve_422_y_conserva_lo_escrito(cliente_admin, post_csrf):
    v = servicio.vecinos(_sesion_demo(), "R4520")[0]

    r = post_csrf(
        cliente_admin,
        "/vecinos/edicion",
        {
            "telefono_actual": v["telefono"],
            "nombre": "Nombre Editado",
            "unidad_id": v["unidad_id"],
            "telefono": "999",
        },
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 422
    assert r.headers["HX-Retarget"] == "#vecinos-panel"
    assert '<p class="c-field__error" id="editar-telefono-error">' in r.text
    assert 'value="Nombre Editado"' in r.text
    assert 'value="999"' in r.text
    assert f'name="telefono_actual" value="{v["telefono"]}"' in r.text


def test_vc087_dar_de_baja_con_confirmacion_elimina_el_vecino(cliente_admin, post_csrf):
    sesion = _sesion_demo()
    vecinos_bd = servicio.vecinos(sesion, "R4520")
    v = vecinos_bd[-1]

    r = post_csrf(
        cliente_admin,
        "/vecinos/baja",
        {"telefono": v["telefono"]},
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 200
    assert json.loads(r.headers["HX-Trigger"]) == {"toast": {"mensaje": f"{v['nombre']} dado de baja."}}
    assert v["telefono"] not in r.text

    restantes = {x["telefono"] for x in servicio.vecinos(sesion, "R4520")}
    assert v["telefono"] not in restantes
    assert len(restantes) == len(vecinos_bd) - 1


# ------------------------------------------------------------------ VC-088 (FR-088)

def test_vc088_texto_de_mudanzas_y_bajas(cliente_admin):
    html = cliente_admin.get("/vecinos").text
    assert "Mudanzas y bajas" in html
    assert "incompleto" in html
    assert "volver a compartir su contacto" in html


# ------------------------------------------------------------------ BR-002, BR-003, BR-004

def test_vecinos_br003_con_y_sin_htmx(cliente_admin):
    completo = cliente_admin.get("/vecinos")
    fragmento = cliente_admin.get("/vecinos", headers={"HX-Request": "true"})
    assert completo.status_code == fragmento.status_code == 200
    assert "<html" in completo.text
    assert "<html" not in fragmento.text and 'class="p-vecinos"' in fragmento.text


def test_vecinos_csrf_en_modificaciones(cliente_admin):
    sesion = _sesion_demo()
    v = servicio.vecinos(sesion, "R4520")[0]
    antes = len(servicio.vecinos(sesion, "R4520"))

    assert cliente_admin.post("/vecinos", data={"nombre": "X", "unidad_id": v["unidad_id"], "telefono": "11 5555-7777"}).status_code == 403
    assert cliente_admin.post("/vecinos/edicion", data={"telefono_actual": v["telefono"], "nombre": "X", "unidad_id": v["unidad_id"], "telefono": v["telefono"]}).status_code == 403
    assert cliente_admin.post("/vecinos/baja", data={"telefono": v["telefono"]}).status_code == 403
    assert len(servicio.vecinos(sesion, "R4520")) == antes


def test_vecinos_aislamiento_entre_administraciones(edificios_extra, fabrica_clientes, ingresar, post_csrf):
    v_rivadavia = servicio.vecinos(_sesion_demo(), "R4520")[0]
    pereyra = fabrica_clientes()
    assert ingresar(pereyra, *edificios_extra["CUENTA_PEREYRA"]).status_code == 303

    assert pereyra.post("/vecinos/seleccion", data={"telefono": v_rivadavia["telefono"]}).status_code == 404
    assert post_csrf(
        pereyra,
        "/vecinos/edicion",
        {
            "telefono_actual": v_rivadavia["telefono"],
            "nombre": "Hack",
            "unidad_id": v_rivadavia["unidad_id"],
            "telefono": v_rivadavia["telefono"],
        },
    ).status_code == 404
    assert post_csrf(pereyra, "/vecinos/baja", {"telefono": v_rivadavia["telefono"]}).status_code == 404
    assert post_csrf(
        pereyra,
        "/vecinos",
        {"nombre": "Intruso", "unidad_id": v_rivadavia["unidad_id"], "telefono": "11 5555-8888"},
    ).status_code == 404
