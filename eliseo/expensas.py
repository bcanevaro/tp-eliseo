"""Expensas del consorcio (change expensas-panel): liquidaciones, facturas y cuentas corrientes.

La administración prepara cada mes una liquidación **borrador** con los gastos del período (con o sin
factura del proveedor) y la **emite**: desde ese momento la ven los vecinos por el bot (agente Gastos)
y a cada unidad se le carga su parte en la cuenta corriente. Los pagos de los vecinos se registran como
movimientos al haber.

Regla dura del proyecto: los montos salen de lo que carga la administración y los prorrateos del motor
(`eliseo.motor.prorratear`), nunca de un LLM. Este módulo no conoce la sesión: los permisos los controla
`eliseo.panel.expensas`.

Una liquidación emitida no se edita: el bot ya pudo haberla citado. Para corregirla se **reabre**: vuelve
a borrador y a cada unidad se le acredita lo que se le había cargado (un movimiento de anulación); al
emitirla de nuevo se carga lo corregido. Un borrador no lo ve nadie más que la administración
(`eliseo.plataforma.lectura` solo lee las emitidas).

La cuenta corriente solo crece: un pago mal cargado se **anula** con un movimiento al debe por el mismo
monto, y cualquier otra diferencia se corrige con un **ajuste** (un cargo o un crédito con su motivo).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from eliseo import motor
from eliseo.plataforma.db import Conexion

EMITIDA, BORRADOR = "emitida", "borrador"
# Tipos de movimiento de la cuenta corriente (columna `tipo`; NULL en las filas viejas).
EXPENSA, PAGO, AJUSTE, ANULACION, PRESUPUESTO = "expensa", "pago", "ajuste", "anulacion", "presupuesto"
CARGO, CREDITO = "cargo", "credito"
CERO = Decimal("0.00")
# Los rubros de una liquidación de expensas. Los de la demo están todos (spec datos-ficticios).
RUBROS = ("Personal", "Administración", "Mantenimiento", "Limpieza", "Servicios", "Seguros", "Reparaciones",
          "Fondo de reserva", "Otros")
MAX_CONCEPTO = 120
MAX_PROVEEDOR = 80
DIAS_PARA_VENCER = 10


class ErrorExpensas(ValueError):
    """Algo que la administración tiene que corregir; el mensaje es para mostrárselo tal cual."""


@dataclass(frozen=True)
class Movimiento:
    fecha: str
    concepto: str
    debe: Decimal
    haber: Decimal
    comprobante: str | None
    saldo: Decimal  # el saldo deudor acumulado después de este movimiento
    id: int = 0
    tipo: str = EXPENSA
    anulado: bool = False  # un pago que otro movimiento dejó sin efecto


def _tipo(fila) -> str:
    """El tipo del movimiento; en las filas de antes de la columna, se deduce: haber es un pago."""
    if fila["tipo"]:
        return fila["tipo"]
    return PAGO if Decimal(fila["haber"]) > 0 else EXPENSA


def _mes(periodo: str) -> str:
    return f"{periodo[5:]}/{periodo[:4]}"


# ------------------------------------------------------------------ períodos

def periodo_anterior(periodo: str) -> str:
    anio, mes = (int(p) for p in periodo.split("-"))
    return f"{anio - 1}-12" if mes == 1 else f"{anio}-{mes - 1:02d}"


def periodo_siguiente(periodo: str) -> str:
    anio, mes = (int(p) for p in periodo.split("-"))
    return f"{anio + 1}-01" if mes == 12 else f"{anio}-{mes + 1:02d}"


def periodos(conn: Conexion, consorcio_id: str) -> list[dict]:
    """Las liquidaciones del consorcio (período y estado), de la más nueva a la más vieja."""
    filas = conn.execute("SELECT periodo, estado FROM liquidaciones WHERE consorcio_id = ? ORDER BY periodo DESC",
                         (consorcio_id,)).fetchall()
    return [dict(f) for f in filas]


def proximo_periodo(conn: Conexion, consorcio_id: str, hoy: date) -> str:
    """El período que toca liquidar: el siguiente a la última liquidación o, si no hay ninguna, el mes
    anterior a `hoy` (las expensas se liquidan a mes vencido)."""
    lista = periodos(conn, consorcio_id)
    if lista:
        return periodo_siguiente(lista[0]["periodo"])
    return periodo_anterior(f"{hoy:%Y-%m}")


def liq_id(consorcio_id: str, periodo: str) -> str:
    # `liq_id` es la clave de toda la tabla: lleva el consorcio para no chocar con otro edificio.
    return f"LIQ-{consorcio_id}-{periodo}"


# ------------------------------------------------------------------ liquidación

def liquidacion(conn: Conexion, consorcio_id: str, periodo: str) -> dict | None:
    """La liquidación del período (emitida o borrador) con sus líneas, o None."""
    cab = conn.execute("SELECT * FROM liquidaciones WHERE consorcio_id = ? AND periodo = ?",
                       (consorcio_id, periodo)).fetchone()
    if cab is None:
        return None
    lineas = conn.execute(
        """SELECT l.id, l.orden, l.rubro, l.concepto, l.monto, l.comprobante, f.proveedor, f.fecha AS fecha_factura,
                  p.id AS presupuesto_id, p.caso_id AS presupuesto_caso
           FROM lineas_liquidacion l LEFT JOIN facturas f ON f.fac_id = l.comprobante
           LEFT JOIN presupuestos p ON p.comprobante = l.comprobante AND p.consorcio_id = ?
           WHERE l.liq_id = ? ORDER BY l.orden, l.id""", (consorcio_id, cab["liq_id"])).fetchall()
    return dict(cab, total=Decimal(cab["total"]), estado=cab["estado"] or EMITIDA,
                lineas=[dict(l, monto=Decimal(l["monto"])) for l in lineas])


def borrador(conn: Conexion, consorcio_id: str) -> dict | None:
    fila = conn.execute("SELECT periodo FROM liquidaciones WHERE consorcio_id = ? AND estado = ?",
                        (consorcio_id, BORRADOR)).fetchone()
    return liquidacion(conn, consorcio_id, fila["periodo"]) if fila else None


def crear_borrador(conn: Conexion, consorcio_id: str, periodo: str) -> dict:
    """Abre el borrador del período. Arranca con los gastos fijos de la última liquidación emitida que
    no tienen factura (sueldo del encargado, fondo de reserva…), para que la administración los ajuste."""
    if borrador(conn, consorcio_id) is not None:
        raise ErrorExpensas("Ya hay una liquidación en preparación: emitila o descartala antes de abrir otra.")
    if liquidacion(conn, consorcio_id, periodo) is not None:
        raise ErrorExpensas("Ese período ya está liquidado.")
    nuevo = liq_id(consorcio_id, periodo)
    conn.execute("INSERT INTO liquidaciones (liq_id, consorcio_id, periodo, fecha_emision, vencimiento, total, estado)"
                 " VALUES (?, ?, ?, '', '', '0.00', ?)", (nuevo, consorcio_id, periodo, BORRADOR))
    anterior = next((p for p in periodos(conn, consorcio_id) if p["estado"] == EMITIDA), None)
    if anterior:
        previa = liquidacion(conn, consorcio_id, anterior["periodo"])
        for linea in previa["lineas"]:
            if not linea["comprobante"]:
                _insertar_linea(conn, nuevo, linea["rubro"], linea["concepto"], linea["monto"], None)
        _actualizar_total(conn, nuevo)
    return liquidacion(conn, consorcio_id, periodo)


def _borrador_o_error(conn: Conexion, consorcio_id: str) -> dict:
    b = borrador(conn, consorcio_id)
    if b is None:
        raise ErrorExpensas("No hay una liquidación en preparación.")
    return b


def _insertar_linea(conn: Conexion, liq: str, rubro: str, concepto: str, monto: Decimal, comprobante: str | None):
    orden = conn.execute("SELECT COALESCE(MAX(orden), 0) + 1 AS n FROM lineas_liquidacion WHERE liq_id = ?",
                         (liq,)).fetchone()["n"]
    conn.execute("INSERT INTO lineas_liquidacion (liq_id, orden, rubro, concepto, monto, comprobante)"
                 " VALUES (?, ?, ?, ?, ?, ?)", (liq, orden, rubro, concepto, f"{monto:.2f}", comprobante))


def _actualizar_total(conn: Conexion, liq: str) -> Decimal:
    montos = conn.execute("SELECT monto FROM lineas_liquidacion WHERE liq_id = ?", (liq,)).fetchall()
    total = sum((Decimal(f["monto"]) for f in montos), CERO)
    conn.execute("UPDATE liquidaciones SET total = ? WHERE liq_id = ?", (f"{total:.2f}", liq))
    return total


def _nuevo_fac_id(conn: Conexion) -> str:
    """FAC-0001, FAC-0002…: el siguiente número libre de toda la tabla (como los de la demo)."""
    ids = [f["fac_id"] for f in conn.execute("SELECT fac_id FROM facturas WHERE fac_id LIKE 'FAC-%'").fetchall()]
    numeros = [int(i[4:]) for i in ids if i[4:].isdigit()]
    return f"FAC-{max(numeros, default=0) + 1:04d}"


def agregar_gasto(conn: Conexion, consorcio_id: str, *, rubro: str, concepto: str, monto: Decimal,
                  proveedor: str | None = None, fecha_factura: str | None = None) -> str | None:
    """Suma un gasto al borrador. Con `proveedor`, también registra la factura y la línea la cita como
    comprobante (lo que el bot muestra cuando un vecino pregunta por ese gasto). Devuelve la factura."""
    b = _borrador_o_error(conn, consorcio_id)
    if rubro not in RUBROS:
        raise ErrorExpensas("Elegí el rubro del gasto.")
    concepto = " ".join((concepto or "").split())
    if not concepto:
        raise ErrorExpensas("Escribí el concepto del gasto.")
    if len(concepto) > MAX_CONCEPTO:
        raise ErrorExpensas(f"El concepto puede tener hasta {MAX_CONCEPTO} caracteres.")
    if monto <= 0 or monto != monto.quantize(Decimal("0.01")):
        raise ErrorExpensas("Escribí el monto en pesos, por ejemplo 150.000 o 150.000,50.")
    proveedor = " ".join((proveedor or "").split())
    if len(proveedor) > MAX_PROVEEDOR:
        raise ErrorExpensas(f"El proveedor puede tener hasta {MAX_PROVEEDOR} caracteres.")
    comprobante = None
    if proveedor:
        fecha = _fecha(fecha_factura, "la fecha de la factura") if fecha_factura else date.today()
        comprobante = _nuevo_fac_id(conn)
        conn.execute("INSERT INTO facturas (fac_id, consorcio_id, proveedor, concepto, monto, fecha, periodo)"
                     " VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (comprobante, consorcio_id, proveedor, concepto, f"{monto:.2f}", f"{fecha:%Y-%m-%d}",
                      b["periodo"]))
    _insertar_linea(conn, b["liq_id"], rubro, concepto, monto, comprobante)
    _actualizar_total(conn, b["liq_id"])
    return comprobante


def quitar_gasto(conn: Conexion, consorcio_id: str, linea_id: int) -> dict:
    """Saca un gasto del borrador (y su factura, que solo existía para esta liquidación). Devuelve la línea."""
    b = _borrador_o_error(conn, consorcio_id)
    linea = next((l for l in b["lineas"] if l["id"] == linea_id), None)
    if linea is None:
        raise ErrorExpensas("Ese gasto ya no está en la liquidación.")
    conn.execute("DELETE FROM lineas_liquidacion WHERE id = ?", (linea_id,))
    if linea["comprobante"]:
        _borrar_factura_si_suelta(conn, linea["comprobante"])
    _actualizar_total(conn, b["liq_id"])
    return linea


def _borrar_factura_si_suelta(conn: Conexion, fac_id: str) -> None:
    if conn.execute("SELECT 1 FROM lineas_liquidacion WHERE comprobante = ?", (fac_id,)).fetchone() is None:
        conn.execute("DELETE FROM facturas WHERE fac_id = ?", (fac_id,))
        # Si el gasto venía de un presupuesto aprobado, vuelve a quedar sin cobrar (se puede sumar de nuevo).
        conn.execute("UPDATE presupuestos SET comprobante = NULL WHERE comprobante = ?", (fac_id,))


def descartar_borrador(conn: Conexion, consorcio_id: str) -> str:
    """Borra el borrador entero, con sus gastos y las facturas cargadas para él. Devuelve el período."""
    b = _borrador_o_error(conn, consorcio_id)
    conn.execute("DELETE FROM lineas_liquidacion WHERE liq_id = ?", (b["liq_id"],))
    for fac in {l["comprobante"] for l in b["lineas"] if l["comprobante"]}:
        _borrar_factura_si_suelta(conn, fac)
    conn.execute("DELETE FROM liquidaciones WHERE liq_id = ?", (b["liq_id"],))
    return b["periodo"]


def coeficientes(conn: Conexion, consorcio_id: str) -> dict[str, Decimal]:
    filas = conn.execute("SELECT unidad_id, coeficiente FROM unidades WHERE consorcio_id = ?",
                         (consorcio_id,)).fetchall()
    return {f["unidad_id"]: Decimal(f["coeficiente"]) for f in filas}


def reparto(conn: Conexion, consorcio_id: str, total: Decimal) -> dict[str, Decimal]:
    """Cuánto le toca a cada unidad (motor de reglas). ErrorExpensas si no se puede repartir."""
    coefs = coeficientes(conn, consorcio_id)
    if not coefs:
        raise ErrorExpensas("El edificio no tiene unidades: cargalas en Datos y unidades para poder repartir.")
    try:
        return motor.prorratear(total, coefs)
    except motor.ErrorMotor:
        raise ErrorExpensas("Los coeficientes de las unidades no suman 100 %: corregilos en Datos y unidades"
                            " antes de emitir.") from None


def vencimiento_sugerido(emision: date) -> date:
    return emision + timedelta(days=DIAS_PARA_VENCER)


def _fecha(texto: str | None, que: str) -> date:
    try:
        return date.fromisoformat((texto or "").strip())
    except ValueError:
        raise ErrorExpensas(f"Elegí {que}.") from None


def emitir(conn: Conexion, consorcio_id: str, fecha_emision: str, vencimiento: str) -> dict:
    """Emite el borrador: queda fija, la ve el bot y a cada unidad se le carga su parte en la cuenta
    corriente (concepto "Expensa MM/AAAA", comprobante = la liquidación). Devuelve la liquidación."""
    b = _borrador_o_error(conn, consorcio_id)
    emision, vence = _fecha(fecha_emision, "la fecha de emisión"), _fecha(vencimiento, "el vencimiento")
    if vence < emision:
        raise ErrorExpensas("El vencimiento no puede ser anterior a la emisión.")
    if not b["lineas"]:
        raise ErrorExpensas("La liquidación no tiene gastos: agregá al menos uno antes de emitirla.")
    total = _actualizar_total(conn, b["liq_id"])
    partes = reparto(conn, consorcio_id, total)
    # El UPDATE condicionado al estado es la marca de "ya emitida": si dos pedidos llegan juntos, el
    # segundo no encuentra el borrador y no carga las expensas dos veces.
    hecho = conn.execute("UPDATE liquidaciones SET estado = ?, fecha_emision = ?, vencimiento = ?, total = ?"
                         " WHERE liq_id = ? AND estado = ?",
                         (EMITIDA, f"{emision:%Y-%m-%d}", f"{vence:%Y-%m-%d}", f"{total:.2f}", b["liq_id"], BORRADOR))
    if hecho.rowcount == 0:
        raise ErrorExpensas("Esta liquidación ya se emitió.")
    mes = _mes(b["periodo"])
    for unidad_id, parte in sorted(partes.items()):
        conn.execute("INSERT INTO movimientos_cc (unidad_id, fecha, concepto, debe, comprobante, tipo)"
                     " VALUES (?, ?, ?, ?, ?, ?)",
                     (unidad_id, f"{emision:%Y-%m-%d}", f"Expensa {mes}", f"{parte:.2f}", b["liq_id"], EXPENSA))
    return liquidacion(conn, consorcio_id, b["periodo"])


def reabrir(conn: Conexion, consorcio_id: str, periodo: str, hoy: date) -> dict:
    """Vuelve una liquidación emitida a borrador para corregirla. A cada unidad se le acredita lo que se le
    cargó con ella (movimiento de anulación con la liquidación como comprobante), así al emitirla de nuevo
    no queda cobrada dos veces. Mientras está reabierta el bot no la ve. Devuelve la liquidación."""
    liq = liquidacion(conn, consorcio_id, periodo)
    if liq is None:
        raise ErrorExpensas("Esa liquidación ya no existe.")
    if liq["estado"] != EMITIDA:
        raise ErrorExpensas("Esa liquidación no está emitida: se puede editar tal como está.")
    if borrador(conn, consorcio_id) is not None:
        raise ErrorExpensas("Ya hay una liquidación en preparación: emitila o descartala antes de corregir otra.")
    hecho = conn.execute("UPDATE liquidaciones SET estado = ? WHERE liq_id = ? AND estado = ?",
                         (BORRADOR, liq["liq_id"], EMITIDA))
    if hecho.rowcount == 0:
        raise ErrorExpensas("Esa liquidación ya se reabrió.")
    filas = conn.execute(
        """SELECT m.unidad_id, m.debe, m.haber FROM movimientos_cc m JOIN unidades u ON u.unidad_id = m.unidad_id
           WHERE u.consorcio_id = ? AND m.comprobante = ?""", (consorcio_id, liq["liq_id"])).fetchall()
    cargado: dict[str, Decimal] = {}
    for f in filas:
        cargado[f["unidad_id"]] = cargado.get(f["unidad_id"], CERO) + Decimal(f["debe"]) - Decimal(f["haber"])
    concepto = f"Anulación expensa {_mes(periodo)} (se corrige y se vuelve a emitir)"
    for unidad_id, monto in sorted(cargado.items()):
        if monto > 0:
            conn.execute("INSERT INTO movimientos_cc (unidad_id, fecha, concepto, haber, comprobante, tipo)"
                         " VALUES (?, ?, ?, ?, ?, ?)",
                         (unidad_id, f"{hoy:%Y-%m-%d}", concepto, f"{monto:.2f}", liq["liq_id"], ANULACION))
    return liquidacion(conn, consorcio_id, periodo)


# ------------------------------------------------------------------ cuentas corrientes

def cuentas(conn: Conexion, consorcio_id: str, liq: str | None = None) -> list[dict]:
    """Cada unidad con sus vecinos, su saldo deudor y, con `liq`, lo que se le cargó en esa liquidación."""
    unidades = conn.execute("SELECT unidad_id, unidad, piso, depto, coeficiente FROM unidades WHERE consorcio_id = ?"
                            " ORDER BY piso, depto", (consorcio_id,)).fetchall()
    movs = conn.execute(
        """SELECT m.unidad_id, m.debe, m.haber, m.comprobante FROM movimientos_cc m
           JOIN unidades u ON u.unidad_id = m.unidad_id WHERE u.consorcio_id = ?""", (consorcio_id,)).fetchall()
    vecinos = conn.execute("SELECT v.unidad_id, v.nombre FROM vecinos v JOIN unidades u ON u.unidad_id = v.unidad_id"
                           " WHERE u.consorcio_id = ? ORDER BY v.nombre", (consorcio_id,)).fetchall()
    saldo: dict[str, Decimal] = {}
    del_periodo: dict[str, Decimal] = {}
    for m in movs:
        saldo[m["unidad_id"]] = saldo.get(m["unidad_id"], CERO) + Decimal(m["debe"]) - Decimal(m["haber"])
        if liq and m["comprobante"] == liq:
            # Neto: si la liquidación se reabrió y se volvió a emitir, cuenta solo lo último que se cargó.
            neto = Decimal(m["debe"]) - Decimal(m["haber"])
            del_periodo[m["unidad_id"]] = del_periodo.get(m["unidad_id"], CERO) + neto
    nombres: dict[str, list[str]] = {}
    for v in vecinos:
        nombres.setdefault(v["unidad_id"], []).append(v["nombre"])
    return [dict(u, coeficiente=Decimal(u["coeficiente"]), vecinos=nombres.get(u["unidad_id"], []),
                 saldo=saldo.get(u["unidad_id"], CERO), del_periodo=del_periodo.get(u["unidad_id"]))
            for u in unidades]


def unidad(conn: Conexion, consorcio_id: str, unidad_id: str) -> dict | None:
    fila = conn.execute("SELECT unidad_id, unidad, coeficiente FROM unidades WHERE consorcio_id = ? AND unidad_id = ?",
                        (consorcio_id, unidad_id)).fetchone()
    return dict(fila, coeficiente=Decimal(fila["coeficiente"])) if fila else None


def movimientos(conn: Conexion, unidad_id: str) -> list[Movimiento]:
    """La cuenta corriente de la unidad en orden, con el saldo acumulado después de cada movimiento."""
    filas = conn.execute("SELECT id, fecha, concepto, debe, haber, comprobante, tipo, anula FROM movimientos_cc"
                         " WHERE unidad_id = ? ORDER BY fecha, id", (unidad_id,)).fetchall()
    anulados = {f["anula"] for f in filas if f["anula"] is not None}
    saldo, salida = CERO, []
    for f in filas:
        debe, haber = Decimal(f["debe"]), Decimal(f["haber"])
        saldo += debe - haber
        salida.append(Movimiento(f["fecha"], f["concepto"], debe, haber, f["comprobante"], saldo, id=f["id"],
                                 tipo=_tipo(f), anulado=f["id"] in anulados))
    return salida


def _monto_valido(monto: Decimal) -> None:
    if monto <= 0 or monto != monto.quantize(Decimal("0.01")):
        raise ErrorExpensas("Escribí el monto en pesos, por ejemplo 150.000 o 150.000,50.")


def registrar_pago(conn: Conexion, consorcio_id: str, unidad_id: str, *, monto: Decimal, fecha: str) -> None:
    """Un pago del vecino: un movimiento al haber de la cuenta corriente de su unidad."""
    if unidad(conn, consorcio_id, unidad_id) is None:
        raise ErrorExpensas("Esa unidad no es de este edificio.")
    _monto_valido(monto)
    dia = _fecha(fecha, "la fecha del pago")
    conn.execute("INSERT INTO movimientos_cc (unidad_id, fecha, concepto, haber, tipo) VALUES (?, ?, ?, ?, ?)",
                 (unidad_id, f"{dia:%Y-%m-%d}", "Pago de expensas", f"{monto:.2f}", PAGO))


def anular_pago(conn: Conexion, consorcio_id: str, unidad_id: str, movimiento_id: int, hoy: date) -> Decimal:
    """Deja sin efecto un pago mal cargado: un movimiento al debe por el mismo monto que lo cita (`anula`).
    El pago queda en la cuenta, tachado; si el monto era otro, se registra el pago correcto. Devuelve el monto."""
    if unidad(conn, consorcio_id, unidad_id) is None:
        raise ErrorExpensas("Esa unidad no es de este edificio.")
    fila = conn.execute("SELECT id, fecha, debe, haber, tipo FROM movimientos_cc WHERE id = ? AND unidad_id = ?",
                        (movimiento_id, unidad_id)).fetchone()
    if fila is None or _tipo(fila) != PAGO:
        raise ErrorExpensas("Ese movimiento no es un pago de esta unidad.")
    if conn.execute("SELECT 1 FROM movimientos_cc WHERE anula = ?", (movimiento_id,)).fetchone() is not None:
        raise ErrorExpensas("Ese pago ya está anulado.")
    monto = Decimal(fila["haber"])
    dia = date.fromisoformat(fila["fecha"])
    conn.execute("INSERT INTO movimientos_cc (unidad_id, fecha, concepto, debe, tipo, anula) VALUES (?, ?, ?, ?, ?, ?)",
                 (unidad_id, f"{hoy:%Y-%m-%d}", f"Anulación del pago del {dia:%d/%m/%Y}", f"{monto:.2f}", ANULACION,
                  movimiento_id))
    return monto


def registrar_ajuste(conn: Conexion, consorcio_id: str, unidad_id: str, *, sentido: str, monto: Decimal,
                     fecha: str, motivo: str) -> None:
    """Un movimiento compensatorio con su motivo: un cargo (al debe, p. ej. un interés o una diferencia
    que faltó cobrar) o un crédito (al haber, p. ej. una bonificación o algo cobrado de más)."""
    if unidad(conn, consorcio_id, unidad_id) is None:
        raise ErrorExpensas("Esa unidad no es de este edificio.")
    if sentido not in (CARGO, CREDITO):
        raise ErrorExpensas("Elegí si el ajuste es un cargo o un crédito.")
    _monto_valido(monto)
    motivo = " ".join((motivo or "").split())
    if not motivo:
        raise ErrorExpensas("Escribí el motivo del ajuste: es lo que ve el vecino en su cuenta.")
    if len(motivo) > MAX_CONCEPTO:
        raise ErrorExpensas(f"El motivo puede tener hasta {MAX_CONCEPTO} caracteres.")
    dia = _fecha(fecha, "la fecha del ajuste")
    columna = "debe" if sentido == CARGO else "haber"
    conn.execute(f"INSERT INTO movimientos_cc (unidad_id, fecha, concepto, {columna}, tipo) VALUES (?, ?, ?, ?, ?)",
                 (unidad_id, f"{dia:%Y-%m-%d}", f"Ajuste: {motivo}", f"{monto:.2f}", AJUSTE))
