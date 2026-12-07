"""Expensas desde el panel (change expensas-panel): borrador, gastos, emisión, cuentas corrientes y que
el bot solo vea lo emitido."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from eliseo import expensas as exp
from eliseo.agentes.gastos.tools import Registro, liquidacion_texto
from eliseo.plataforma import lectura
from eliseo.plataforma.db import columnas, conectar, crear_esquema, migrar

R = "R4520"  # Rivadavia 4520: liquidaciones emitidas de 2026-09 y 2026-10 (siembra de demo)
HOY = date(2026, 12, 7)


def _identidad(conn):
    fila = conn.execute("SELECT telefono FROM vecinos v JOIN unidades u USING (unidad_id) WHERE u.consorcio_id = ?"
                        " ORDER BY telefono", (R,)).fetchone()
    return lectura.identidad_por_telefono(conn, fila["telefono"])


def test_las_de_la_demo_quedan_emitidas_y_toca_noviembre(conn):
    assert exp.periodos(conn, R) == [{"periodo": "2026-10", "estado": "emitida"},
                                     {"periodo": "2026-09", "estado": "emitida"}]
    assert exp.proximo_periodo(conn, R, HOY) == "2026-11"
    # Un edificio sin liquidaciones liquida el mes anterior a hoy (a mes vencido).
    assert exp.proximo_periodo(conn, "otro", HOY) == "2026-11"
    assert exp.proximo_periodo(conn, "otro", date(2027, 1, 3)) == "2026-12"


def test_el_borrador_arranca_con_los_gastos_fijos_sin_factura(conn):
    b = exp.crear_borrador(conn, R, "2026-11")
    assert b["estado"] == "borrador" and b["liq_id"] == "LIQ-R4520-2026-11"
    conceptos = [l["concepto"] for l in b["lineas"]]
    assert conceptos == ["Sueldo y cargas sociales del encargado", "Aporte al fondo de reserva (5 % de las ordinarias)"]
    assert all(l["comprobante"] is None for l in b["lineas"])
    assert b["total"] == Decimal("1450000.00") + Decimal("100275.00")
    with pytest.raises(exp.ErrorExpensas, match="Ya hay una liquidación en preparación"):
        exp.crear_borrador(conn, R, "2026-12")


def test_no_se_abre_un_periodo_ya_liquidado(conn):
    with pytest.raises(exp.ErrorExpensas, match="ya está liquidado"):
        exp.crear_borrador(conn, R, "2026-10")


def test_el_bot_no_ve_el_borrador(conn):
    exp.crear_borrador(conn, R, "2026-11")
    assert lectura.periodos_liquidados(conn, R) == ["2026-09", "2026-10"]
    assert lectura.liquidacion(conn, R, "2026-11") is None
    texto = liquidacion_texto(_identidad(conn), "2026-11", Registro(), conn)
    assert texto.startswith("No hay liquidación de 2026-11")


def test_gasto_con_factura_registra_el_comprobante(conn):
    exp.crear_borrador(conn, R, "2026-11")
    exp.agregar_gasto(conn, R, rubro="Mantenimiento", concepto="  Abono del ascensor  11/2026", monto=Decimal("190000"),
                      proveedor="Ascensores Del Plata SRL", fecha_factura="2026-11-05")
    exp.agregar_gasto(conn, R, rubro="Servicios", concepto="Luz de espacios comunes", monto=Decimal("101200.50"))
    b = exp.borrador(conn, R)
    abono, luz = b["lineas"][-2:]
    assert abono["concepto"] == "Abono del ascensor 11/2026" and abono["proveedor"] == "Ascensores Del Plata SRL"
    assert abono["comprobante"] == "FAC-0110"  # la demo llega hasta FAC-0109
    factura = lectura.factura(conn, R, "FAC-0110")
    assert factura["monto"] == Decimal("190000.00") and factura["fecha"] == "2026-11-05" and factura["periodo"] == "2026-11"
    assert luz["comprobante"] is None and luz["monto"] == Decimal("101200.50")
    assert b["total"] == Decimal("1550275.00") + Decimal("190000.00") + Decimal("101200.50")


@pytest.mark.parametrize("datos, error", [
    ({"rubro": "Cualquiera", "concepto": "x", "monto": Decimal("1")}, "rubro"),
    ({"rubro": "Otros", "concepto": "  ", "monto": Decimal("1")}, "concepto"),
    ({"rubro": "Otros", "concepto": "x" * 121, "monto": Decimal("1")}, "120 caracteres"),
    ({"rubro": "Otros", "concepto": "x", "monto": Decimal("0")}, "monto"),
    ({"rubro": "Otros", "concepto": "x", "monto": Decimal("1.234")}, "monto"),
    ({"rubro": "Otros", "concepto": "x", "monto": Decimal("1"), "proveedor": "P", "fecha_factura": "ayer"}, "fecha"),
])
def test_gastos_invalidos(conn, datos, error):
    exp.crear_borrador(conn, R, "2026-11")
    with pytest.raises(exp.ErrorExpensas, match=error):
        exp.agregar_gasto(conn, R, **datos)


def test_sin_borrador_no_se_agregan_gastos(conn):
    with pytest.raises(exp.ErrorExpensas, match="No hay una liquidación en preparación"):
        exp.agregar_gasto(conn, R, rubro="Otros", concepto="x", monto=Decimal("1"))


def test_quitar_un_gasto_borra_su_factura(conn):
    exp.crear_borrador(conn, R, "2026-11")
    exp.agregar_gasto(conn, R, rubro="Reparaciones", concepto="Cambio de bomba", monto=Decimal("80000"),
                      proveedor="Bombas SA")
    linea = exp.borrador(conn, R)["lineas"][-1]
    exp.quitar_gasto(conn, R, linea["id"])
    assert lectura.factura(conn, R, linea["comprobante"]) is None
    assert exp.borrador(conn, R)["total"] == Decimal("1550275.00")
    with pytest.raises(exp.ErrorExpensas, match="ya no está"):
        exp.quitar_gasto(conn, R, linea["id"])


def test_no_se_toca_una_linea_emitida(conn):
    emitida = exp.liquidacion(conn, R, "2026-10")["lineas"][0]
    exp.crear_borrador(conn, R, "2026-11")
    with pytest.raises(exp.ErrorExpensas, match="ya no está"):
        exp.quitar_gasto(conn, R, emitida["id"])


def test_emitir_carga_a_cada_unidad_su_parte_y_el_bot_la_ve(conn):
    exp.crear_borrador(conn, R, "2026-11")
    exp.agregar_gasto(conn, R, rubro="Mantenimiento", concepto="Abono del ascensor", monto=Decimal("190000"),
                      proveedor="Ascensores Del Plata SRL")
    total = exp.borrador(conn, R)["total"]
    liq = exp.emitir(conn, R, "2026-12-01", "2026-12-10")
    assert liq["estado"] == "emitida" and liq["fecha_emision"] == "2026-12-01" and liq["vencimiento"] == "2026-12-10"
    movs = conn.execute("SELECT unidad_id, debe, concepto, fecha FROM movimientos_cc WHERE comprobante = ?",
                        (liq["liq_id"],)).fetchall()
    assert len(movs) == 12 and {m["concepto"] for m in movs} == {"Expensa 11/2026"}
    assert sum(Decimal(m["debe"]) for m in movs) == total
    assert {m["unidad_id"]: Decimal(m["debe"]) for m in movs} == exp.reparto(conn, R, total)
    # Ahora sí la ve el bot, con la factura como comprobante.
    assert lectura.periodos_liquidados(conn, R)[-1] == "2026-11"
    texto = liquidacion_texto(_identidad(conn), "2026-11", Registro(), conn)
    assert "Abono del ascensor" in texto and "FAC-0110" in texto
    with pytest.raises(exp.ErrorExpensas, match="No hay una liquidación en preparación"):
        exp.emitir(conn, R, "2026-12-01", "2026-12-10")


@pytest.mark.parametrize("emision, vence, error", [
    ("", "2026-12-10", "emisión"), ("2026-12-01", "x", "vencimiento"), ("2026-12-10", "2026-12-01", "anterior"),
])
def test_fechas_de_emision_invalidas(conn, emision, vence, error):
    exp.crear_borrador(conn, R, "2026-11")
    with pytest.raises(exp.ErrorExpensas, match=error):
        exp.emitir(conn, R, emision, vence)
    assert exp.borrador(conn, R) is not None


def test_no_se_emite_vacia_ni_con_coeficientes_que_no_suman_uno(conn):
    b = exp.crear_borrador(conn, R, "2026-11")
    for l in b["lineas"]:
        exp.quitar_gasto(conn, R, l["id"])
    with pytest.raises(exp.ErrorExpensas, match="no tiene gastos"):
        exp.emitir(conn, R, "2026-12-01", "2026-12-10")
    exp.agregar_gasto(conn, R, rubro="Otros", concepto="x", monto=Decimal("100"))
    conn.execute("UPDATE unidades SET coeficiente = '0.5' WHERE unidad_id = 'R4520-1A'")
    with pytest.raises(exp.ErrorExpensas, match="no suman 100 %"):
        exp.emitir(conn, R, "2026-12-01", "2026-12-10")
    assert exp.borrador(conn, R) is not None
    assert conn.execute("SELECT 1 FROM movimientos_cc WHERE comprobante = 'LIQ-R4520-2026-11'").fetchone() is None


def test_descartar_borra_el_borrador_y_sus_facturas(conn):
    exp.crear_borrador(conn, R, "2026-11")
    exp.agregar_gasto(conn, R, rubro="Otros", concepto="x", monto=Decimal("100"), proveedor="P")
    assert exp.descartar_borrador(conn, R) == "2026-11"
    assert exp.borrador(conn, R) is None and lectura.factura(conn, R, "FAC-0110") is None
    assert [p["periodo"] for p in exp.periodos(conn, R)] == ["2026-10", "2026-09"]


def test_cuentas_y_pagos(conn):
    cuentas = {c["unidad_id"]: c for c in exp.cuentas(conn, R, "LIQ-2026-10")}
    # En la demo el 3°A no pagó ni septiembre ni octubre; el resto está al día.
    assert {u for u, c in cuentas.items() if c["saldo"] > 0} == {"R4520-3A"}
    parte = cuentas["R4520-3A"]["del_periodo"]
    assert parte is not None and parte > 0
    antes = cuentas["R4520-3A"]["saldo"]
    exp.registrar_pago(conn, R, "R4520-3A", monto=antes, fecha="2026-12-05")
    movs = exp.movimientos(conn, "R4520-3A")
    assert movs[-1].concepto == "Pago de expensas" and movs[-1].haber == antes and movs[-1].saldo == 0
    ident = lectura.identidad_por_telefono(conn, conn.execute(
        "SELECT telefono FROM vecinos WHERE unidad_id = 'R4520-3A'").fetchone()["telefono"])
    assert lectura.cuenta_corriente(conn, ident)["saldo_deudor"] == 0
    with pytest.raises(exp.ErrorExpensas, match="no es de este edificio"):
        exp.registrar_pago(conn, "otro", "R4520-3A", monto=Decimal("1"), fecha="2026-12-05")
    with pytest.raises(exp.ErrorExpensas, match="fecha del pago"):
        exp.registrar_pago(conn, R, "R4520-3A", monto=Decimal("1"), fecha="")


def test_una_base_vieja_suma_la_columna_estado(tmp_path):
    viejo = conectar(tmp_path / "vieja.db")
    viejo.execute("CREATE TABLE liquidaciones (liq_id TEXT PRIMARY KEY, consorcio_id TEXT NOT NULL, periodo TEXT NOT NULL,"
                  " fecha_emision TEXT NOT NULL, vencimiento TEXT NOT NULL, total TEXT NOT NULL)")
    viejo.execute("INSERT INTO liquidaciones VALUES ('L1', 'C', '2026-01', '2026-02-01', '2026-02-10', '1.00')")
    crear_esquema(viejo)
    migrar(viejo)
    assert "estado" in columnas(viejo, "liquidaciones")
    assert viejo.execute("SELECT estado FROM liquidaciones").fetchone()["estado"] == "emitida"
    viejo.close()


def _edificio_nuevo(conn) -> str:
    """Un edificio recién dado de alta: dos unidades, un vecino, sin liquidaciones ni movimientos."""
    conn.execute("INSERT INTO consorcios (consorcio_id, nombre, direccion, administracion, administradora,"
                 " telefono_emergencias, administracion_id) SELECT 'NUEVO', 'Consorcio Nuevo', 'Calle 1', administracion,"
                 " administradora, '911', administracion_id FROM consorcios WHERE consorcio_id = ?", (R,))
    for u, coef in (("NUEVO-1A", "0.5"), ("NUEVO-1B", "0.5")):
        conn.execute("INSERT INTO unidades VALUES (?, 'NUEVO', ?, 1, ?, ?)", (u, f"1°{u[-1]}", u[-1], coef))
    conn.execute("INSERT INTO vecinos VALUES ('+5491160009999', 'NUEVO-1A', 'Vecina Nueva')")
    return "NUEVO"


@pytest.mark.parametrize("pregunta, esperado", [
    ("¿Cuánto debo de expensas?", "todavía no tiene movimientos"),
    ("¿Por qué subieron las expensas?", "Todavía no hay expensas liquidadas"),
])
def test_el_bot_de_un_edificio_sin_expensas_no_se_rompe(conn, pregunta, esperado):
    from eliseo.agentes.gastos.agente import respuesta_codigo

    _edificio_nuevo(conn)
    ident = lectura.identidad_por_telefono(conn, "+5491160009999")
    assert esperado in respuesta_codigo(ident, pregunta).respuesta


def test_un_edificio_nuevo_emite_su_primera_liquidacion(conn):
    from eliseo.agentes.gastos.agente import respuesta_codigo

    cid = _edificio_nuevo(conn)
    b = exp.crear_borrador(conn, cid, exp.proximo_periodo(conn, cid, HOY))
    assert b["periodo"] == "2026-11" and b["lineas"] == []
    exp.agregar_gasto(conn, cid, rubro="Servicios", concepto="Luz", monto=Decimal("1000.01"))
    exp.emitir(conn, cid, "2026-12-01", "2026-12-10")
    assert [c["del_periodo"] for c in exp.cuentas(conn, cid, b["liq_id"])] == [Decimal("500.01"), Decimal("500.00")]
    ident = lectura.identidad_por_telefono(conn, "+5491160009999")
    assert "noviembre 2026" in respuesta_codigo(ident, "¿Cuánto son las expensas?").respuesta
    assert "saldo deudor de $ 500,01" in respuesta_codigo(ident, "¿Cuánto debo?").respuesta
