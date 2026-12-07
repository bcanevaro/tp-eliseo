"""Ficha del edificio y alta de edificio (spec panel-web §4.7, VC-077 a VC-084 y VC-118)."""
from __future__ import annotations

import json
import re

from eliseo.panel import padron
from eliseo.plataforma import db
from eliseo.web.app import DIR_STATIC


def test_vc077_ficha_muestra_datos_y_unidades(cliente_admin, edificios_extra, edificio_en_sesion):
    r = cliente_admin.get(f"/edificios/{edificios_extra['ACOYTE']}")
    assert r.status_code == 200
    assert 'class="p-edificio"' in r.text
    # FR-011: abrir la ficha deja el edificio activo.
    assert edificio_en_sesion(cliente_admin) == edificios_extra["ACOYTE"]

    # Datos del edificio
    assert 'value="Consorcio Acoyte 455"' in r.text
    assert 'value="Acoyte 455, CABA"' in r.text
    assert 'value="911"' in r.text

    # 3 unidades sembradas: 1°A, 1°B, 2°A
    filas = re.findall(r'<tr class="c-data-table__fila"', r.text)
    # 3 filas en tbody + 1 fila en <template>
    assert len(filas) == 4
    assert 'value="0,3334"' in r.text
    assert 'value="0,3333"' in r.text
    assert ">Vecinos<" in r.text
    assert ">Casos<" in r.text


def test_vc078_guardar_datos_valido_y_vacio(cliente_admin, post_csrf):
    # Nombre válido → actualiza la base y dispara toast
    r = post_csrf(
        cliente_admin,
        "/edificios/R4520/datos",
        {
            "nombre": "Consorcio Rivadavia 4520 Renovado",
            "direccion": "Av. Rivadavia 4520, CABA",
            "telefono_emergencias": "911 · guardia",
        },
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 200
    assert json.loads(r.headers["HX-Trigger"]) == {"toast": {"mensaje": "Datos del edificio guardados."}}
    fila = db.get_conn().execute(
        "SELECT nombre, direccion, telefono_emergencias FROM consorcios WHERE consorcio_id = 'R4520'"
    ).fetchone()
    assert fila["nombre"] == "Consorcio Rivadavia 4520 Renovado"
    assert fila["direccion"] == "Av. Rivadavia 4520, CABA"

    # Nombre vacío → 422 con el mensaje exacto del servicio y sin cambiar la base
    r_err = post_csrf(
        cliente_admin,
        "/edificios/R4520/datos",
        {"nombre": "   ", "direccion": "Otra dir", "telefono_emergencias": "911"},
        headers={"HX-Request": "true"},
    )
    assert r_err.status_code == 422
    assert "Falta el nombre." in r_err.text
    assert 'value="Otra dir"' in r_err.text
    fila_despues = db.get_conn().execute(
        "SELECT nombre, direccion FROM consorcios WHERE consorcio_id = 'R4520'"
    ).fetchone()
    assert fila_despues["nombre"] == "Consorcio Rivadavia 4520 Renovado"
    assert fila_despues["direccion"] == "Av. Rivadavia 4520, CABA"


def test_vc079_y_vc118_guardar_unidades_error_y_exito(cliente_admin, edificios_extra, post_csrf):
    cid = edificios_extra["ACOYTE"]
    unidades_antes = db.get_conn().execute(
        "SELECT unidad_id, piso, depto, coeficiente FROM unidades WHERE consorcio_id = ? ORDER BY piso, depto",
        (cid,),
    ).fetchall()

    # Coeficientes suman 0.97 → 422 con error del servicio, tabla y valores escritos; base intacta
    datos_mal = {
        "unidad_id": [u["unidad_id"] for u in unidades_antes],
        "piso": [str(u["piso"]) for u in unidades_antes],
        "depto": [u["depto"] for u in unidades_antes],
        "coeficiente": ["0,3100", "0,3300", "0,3300"],
    }
    r_err = post_csrf(cliente_admin, f"/edificios/{cid}/unidades", datos_mal, headers={"HX-Request": "true"})
    assert r_err.status_code == 422
    assert "Los coeficientes suman 0.97 y tienen que sumar 1." in r_err.text
    assert 'value="0,3100"' in r_err.text
    assert 'class="c-data-table c-data-table--editable"' in r_err.text
    # Base sin cambios
    coefs_bd = [
        f["coeficiente"]
        for f in db.get_conn().execute(
            "SELECT coeficiente FROM unidades WHERE consorcio_id = ? ORDER BY piso, depto", (cid,)
        ).fetchall()
    ]
    assert coefs_bd == [f["coeficiente"] for f in unidades_antes]

    # Suma 1 (agregando una unidad 2°B) → 200 y guarda
    datos_ok = {
        "unidad_id": [u["unidad_id"] for u in unidades_antes] + [""],
        "piso": [str(u["piso"]) for u in unidades_antes] + ["2"],
        "depto": [u["depto"] for u in unidades_antes] + ["B"],
        "coeficiente": ["0,2500", "0,2500", "0,2500", "0,2500"],
    }
    r_ok = post_csrf(cliente_admin, f"/edificios/{cid}/unidades", datos_ok, headers={"HX-Request": "true"})
    assert r_ok.status_code == 200
    assert json.loads(r_ok.headers["HX-Trigger"]) == {"toast": {"mensaje": "Unidades guardadas."}}
    assert 'hx-swap-oob="outerHTML"' in r_ok.text
    total_unidades = db.get_conn().execute(
        "SELECT COUNT(*) FROM unidades WHERE consorcio_id = ?", (cid,)
    ).fetchone()[0]
    assert total_unidades == 4


def test_vc080_servidor_entrega_total_y_atributos_para_js(cliente_admin, edificios_extra):
    r = cliente_admin.get(f"/edificios/{edificios_extra['ACOYTE']}")
    assert r.status_code == 200
    assert "data-unidades-scope" in r.text
    assert "data-coef-input" in r.text
    assert "data-coef-total" in r.text
    assert ">1,0000<" in r.text
    assert "data-tabla-plantilla" in r.text
    assert 'data-tabla-agregar="tabla-unidades"' in r.text

    js = (DIR_STATIC / "js" / "app.js").read_text(encoding="utf-8")
    assert "data-coef-input" in js
    assert "data-coef-total" in js
    assert "c-coefficient-bar__total--error" in js


def test_vc081_quitar_solo_si_sin_vecinos_ni_casos(cliente_admin, edificios_extra):
    # En ACOYTE: 1°A tiene a Inés Acosta (1 vecino, 0 casos); 1°B y 2°A no tienen vecinos ni casos.
    r = cliente_admin.get(f"/edificios/{edificios_extra['ACOYTE']}")
    assert r.status_code == 200
    tbody = re.search(r"<tbody[^>]*>(.*?)</tbody>", r.text, re.S).group(1)
    filas = re.findall(r"<tr[^>]*>(.*?)</tr>", tbody, re.S)
    assert len(filas) == 3

    fila_1a = next(f for f in filas if "1°A" in f)
    fila_1b = next(f for f in filas if "1°B" in f)
    assert "data-tabla-quitar" not in fila_1a
    assert "data-tabla-quitar" in fila_1b

    # La plantilla de fila nueva sin guardar sí ofrece quitar
    plantilla = re.search(r"<template[^>]*>(.*?)</template>", r.text, re.S).group(1)
    assert "data-tabla-quitar" in plantilla


def test_vc082_baja_de_edificio_y_cambio_de_activo(cliente_admin, edificios_extra, post_csrf, picker, edificio_en_sesion):
    cid = edificios_extra["ACOYTE"]
    # Sin confirmar (sin POST), no cambia nada
    assert db.get_conn().execute("SELECT activo FROM consorcios WHERE consorcio_id = ?", (cid,)).fetchone()[0] == 1

    r = post_csrf(cliente_admin, f"/edificios/{cid}/baja", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/edificios"
    assert db.get_conn().execute("SELECT activo FROM consorcios WHERE consorcio_id = ?", (cid,)).fetchone()[0] == 0

    r_lista = cliente_admin.get("/edificios")  # → la ficha del nuevo edificio activo
    assert "Consorcio Acoyte 455 dado de baja." in r_lista.text
    _actual, opciones = picker
    assert "Consorcio Acoyte 455" not in opciones(r_lista.text)
    # El edificio activo pasó a ser el primero restante por nombre (Consorcio Corrientes 1200)
    assert edificio_en_sesion(cliente_admin) == edificios_extra["CORRIENTES"]


def test_vc083_alta_de_edificio_activa_y_redirige(cliente_admin, post_csrf, edificio_en_sesion):
    r_form = cliente_admin.get("/edificios/nuevo")
    assert r_form.status_code == 200
    assert 'class="p-edificio-nuevo"' in r_form.text
    assert 'value="1"' in r_form.text
    assert 'value="A"' in r_form.text
    assert 'value="1,0000"' in r_form.text

    r = post_csrf(
        cliente_admin,
        "/edificios",
        {
            "nombre": "Consorcio Corrientes 1200",
            "direccion": "Corrientes 1200, CABA",
            "telefono_emergencias": "911",
            "piso": "1",
            "depto": "A",
            "coeficiente": "1",
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    destino = r.headers["location"]
    assert destino.startswith("/edificios/")
    cid = destino.split("/")[-1]

    fila = db.get_conn().execute(
        "SELECT nombre, activo FROM consorcios WHERE consorcio_id = ?", (cid,)
    ).fetchone()
    assert fila is not None and fila["nombre"] == "Consorcio Corrientes 1200" and fila["activo"] == 1
    assert edificio_en_sesion(cliente_admin) == cid

    r_ficha = cliente_admin.get(destino)
    assert r_ficha.status_code == 200
    assert "Consorcio Corrientes 1200" in r_ficha.text
    assert "Consorcio Corrientes 1200 creado." in r_ficha.text


def test_vc083_alta_invalida_devuelve_422_y_conserva_datos(cliente_admin, post_csrf):
    r = post_csrf(
        cliente_admin,
        "/edificios",
        {
            "nombre": "",
            "direccion": "Santa Fe 2000",
            "telefono_emergencias": "911",
            "piso": "1",
            "depto": "A",
            "coeficiente": "1",
        },
    )
    assert r.status_code == 422
    assert "Falta el nombre." in r.text
    assert 'value="Santa Fe 2000"' in r.text


def test_vc084_barra_de_coeficientes_en_proporcion_60_40(cliente_admin, post_csrf):
    r = post_csrf(
        cliente_admin,
        "/edificios",
        {
            "nombre": "Consorcio Dos Unidades",
            "direccion": "Cabildo 100",
            "telefono_emergencias": "911",
            "piso": ["1", "2"],
            "depto": ["A", "A"],
            "coeficiente": ["0,6000", "0,4000"],
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    html = cliente_admin.get(r.headers["location"]).text
    pesos = re.findall(r'class="c-coefficient-bar__segmento" style="flex: ([^;]+);"', html)
    assert len(pesos) == 2
    assert sorted(float(p) for p in pesos) == [40.0, 60.0]


def test_edificios_aislamiento_y_csrf(cliente_admin, edificios_extra, post_csrf):
    ajeno = edificios_extra["AVENIDA"]
    assert post_csrf(cliente_admin, f"/edificios/{ajeno}/datos", {"nombre": "X", "direccion": "Y", "telefono_emergencias": "911"}).status_code == 404
    assert post_csrf(cliente_admin, f"/edificios/{ajeno}/unidades", {"piso": "1", "depto": "A", "coeficiente": "1"}).status_code == 404
    assert post_csrf(cliente_admin, f"/edificios/{ajeno}/baja").status_code == 404

    # Sin CSRF → 403
    assert cliente_admin.post("/edificios", data={"nombre": "Sin CSRF"}).status_code == 403
    assert cliente_admin.post("/edificios/R4520/datos", data={"nombre": "Sin CSRF"}).status_code == 403
    assert cliente_admin.post("/edificios/R4520/unidades", data={"piso": "1"}).status_code == 403
    assert cliente_admin.post("/edificios/R4520/baja").status_code == 403
