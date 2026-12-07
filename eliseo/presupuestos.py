"""Presupuestos de un caso y su votación (change proveedores-y-presupuestos).

Cuando un arreglo lo paga el consorcio (o varias unidades), la administración sube el presupuesto en la
página del caso y elige quién lo paga: todo el consorcio o algunas unidades. A cada vecino de esas
unidades le llega por Telegram el presupuesto (el archivo), lo que le toca pagar a su unidad y dos
botones: "Apruebo el presupuesto N" / "No apruebo el presupuesto N". Cada unidad tiene un voto (vale el
último de cualquiera de sus vecinos) y pesa con su coeficiente.

El porcentaje de aprobación y si alcanza la mayoría salen de `eliseo.motor` (mayoría absoluta del art.
2060 CCyC, con doble cómputo: por unidades y por coeficientes, sobre las unidades que pagan). Ningún
número sale de un LLM.

    voto_en_texto(texto)          (n, aprueba) si el mensaje es uno de los botones; si no, None
    votar(conn, identidad, n, a)  registra el voto de la unidad y devuelve la respuesta para el vecino
    crear(...) / cerrar(...)      los usa el panel (eliseo/panel/presupuestos.py)
    resultado(conn, id)           los números de la votación
    cobrar(conn, id, hoy)         lo pasa a las expensas una vez aprobado

Cobrar un presupuesto aprobado (change expensas-correcciones): si lo paga el consorcio, entra como gasto
(rubro Reparaciones, con la factura del proveedor) en la liquidación en preparación, que se abre si no
hay ninguna; si lo pagan algunas unidades, a cada una se le carga su parte en la cuenta corriente
(comprobante PRES-<id>), la misma que le llegó en el mensaje de la votación.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from fractions import Fraction

from eliseo import expensas, motor, textos
from eliseo.formato import normalizar
from eliseo.plataforma.db import Conexion
from eliseo.schemas import Identidad

ESTADOS = ("abierta", "aprobado", "rechazado")
_VOTO = re.compile(r"^(no )?apruebo (el )?presupuesto (n(ro|umero)?\.? ?)?#?(\d+)\.?$")
CENTAVO = Decimal("0.01")


def _ahora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def voto_en_texto(texto: str | None) -> tuple[int, bool] | None:
    """"Apruebo el presupuesto 3" → (3, True); "No apruebo el presupuesto 3" → (3, False)."""
    m = _VOTO.match(normalizar(texto or "").strip())
    if not m:
        return None
    return int(m.group(5)), m.group(1) is None


# ---------------------------------------------------------------- lectura

def obtener(conn: Conexion, presupuesto_id: int) -> dict | None:
    f = conn.execute("SELECT * FROM presupuestos WHERE id = ?", (presupuesto_id,)).fetchone()
    return dict(f) if f else None


def del_caso(conn: Conexion, caso_id: int) -> list[dict]:
    """Los presupuestos del caso, el más nuevo primero."""
    return [dict(f) for f in conn.execute(
        "SELECT * FROM presupuestos WHERE caso_id = ? ORDER BY id DESC", (caso_id,)).fetchall()]


def votantes(conn: Conexion, presupuesto_id: int) -> list[dict]:
    """Las unidades que pagan el presupuesto, con su coeficiente, su voto y su parte del monto."""
    filas = [dict(f) for f in conn.execute(
        """SELECT v.unidad_id, v.coeficiente, v.voto, v.telefono, v.votado, u.unidad, u.piso, u.depto
           FROM votos_presupuesto v JOIN unidades u ON u.unidad_id = v.unidad_id
           WHERE v.presupuesto_id = ? ORDER BY u.piso, u.depto""", (presupuesto_id,)).fetchall()]
    p = obtener(conn, presupuesto_id)
    if p and filas:
        partes = partes_del_monto(Decimal(p["monto"]), {f["unidad_id"]: Decimal(f["coeficiente"]) for f in filas})
        for f in filas:
            f["parte"] = partes[f["unidad_id"]]
    return filas


def partes_del_monto(monto: Decimal, coeficientes: dict[str, Decimal]) -> dict[str, Decimal]:
    """Lo que le toca a cada unidad que paga, en proporción a su coeficiente entre las que pagan. Si
    pagan todas, es `motor.prorratear`; si pagan algunas, el mismo método del mayor resto con las
    proporciones exactas (Fraction), así la suma es exactamente el monto."""
    if sum(coeficientes.values(), Decimal(0)) == Decimal(1):
        return motor.prorratear(monto, coeficientes)
    total = sum((Fraction(c) for c in coeficientes.values()), Fraction(0))
    if total <= 0:
        raise motor.ErrorMotor("Las unidades que pagan no tienen coeficiente")
    centavos = Fraction(monto) * 100
    exactas = {u: centavos * Fraction(c) / total for u, c in coeficientes.items()}
    enteras = {u: e.numerator // e.denominator for u, e in exactas.items()}
    faltan = int(centavos) - sum(enteras.values())
    for u in sorted(exactas, key=lambda u: (-(exactas[u] - enteras[u]), u))[:faltan]:
        enteras[u] += 1
    return {u: (Decimal(n) / 100).quantize(CENTAVO) for u, n in enteras.items()}


@dataclass
class Resultado:
    """Los números de una votación, para el panel."""

    total: int
    votaron: int
    a_favor: int
    en_contra: int
    pct_unidades: Decimal          # % de unidades a favor, sobre todas las que pagan
    pct_coeficientes: Decimal      # % del coeficiente a favor, sobre el total de las que pagan
    alcanzada: bool                # mayoría absoluta por unidades y por coeficientes (motor)
    por_unidades: bool
    por_coeficientes: bool


def resultado(conn: Conexion, presupuesto_id: int) -> Resultado:
    filas = votantes(conn, presupuesto_id)
    coefs = {f["unidad_id"]: Decimal(f["coeficiente"]) for f in filas}
    votos = {f["unidad_id"]: None if f["voto"] is None else bool(f["voto"]) for f in filas}
    if not filas:
        return Resultado(0, 0, 0, 0, Decimal(0), Decimal(0), False, False, False)
    r = motor.evaluar_mayoria(votos, coefs, "absoluta")
    total_coef = sum(coefs.values(), Decimal(0))
    cien = Decimal(100)
    return Resultado(
        total=len(filas),
        votaron=sum(1 for v in votos.values() if v is not None),
        a_favor=r.unidades_a_favor,
        en_contra=sum(1 for v in votos.values() if v is False),
        pct_unidades=(cien * r.unidades_a_favor / len(filas)).quantize(Decimal("0.1")),
        pct_coeficientes=(cien * r.coeficiente_a_favor / total_coef).quantize(Decimal("0.1")),
        alcanzada=r.alcanzada, por_unidades=r.por_unidades, por_coeficientes=r.por_coeficientes,
    )


# ---------------------------------------------------------------- escritura

def crear(conn: Conexion, *, caso_id: int, consorcio_id: str, proveedor: str, descripcion: str, monto: Decimal,
          archivo_nombre: str, archivo_path: str, paga: str, unidades: dict[str, Decimal], autor: str,
          clave: str) -> tuple[int, bool]:
    """Guarda el presupuesto y sus votantes. Devuelve (id, nuevo): con la misma `clave` (doble clic)
    no crea otro."""
    previo = conn.execute("SELECT id FROM presupuestos WHERE clave = ?", (clave,)).fetchone()
    if previo:
        return previo["id"], False
    cur = conn.execute(
        """INSERT INTO presupuestos (caso_id, consorcio_id, proveedor, descripcion, monto, archivo_nombre,
                                     archivo_path, paga, creado_por, clave)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id""",
        (caso_id, consorcio_id, proveedor, descripcion, str(monto), archivo_nombre, archivo_path, paga, autor, clave))
    pid = cur.fetchone()["id"]
    for unidad_id, coef in unidades.items():
        conn.execute("INSERT INTO votos_presupuesto (presupuesto_id, unidad_id, coeficiente) VALUES (?, ?, ?)",
                     (pid, unidad_id, str(coef)))
    return pid, True


def cerrar(conn: Conexion, presupuesto_id: int, autor: str) -> str:
    """Cierra la votación: aprobado si alcanza la mayoría absoluta; si no, rechazado."""
    estado = "aprobado" if resultado(conn, presupuesto_id).alcanzada else "rechazado"
    conn.execute("UPDATE presupuestos SET estado = ?, cerrado_por = ?, cerrado = ? WHERE id = ? AND estado = 'abierta'",
                 (estado, autor, _ahora(), presupuesto_id))
    return obtener(conn, presupuesto_id)["estado"]


def votar(conn: Conexion, identidad: Identidad, presupuesto_id: int, aprueba: bool) -> str:
    """Registra el voto de la unidad del vecino y devuelve qué contestarle. Solo vota una unidad que
    paga ese presupuesto, del mismo consorcio, mientras la votación esté abierta."""
    p = obtener(conn, presupuesto_id)
    fila = conn.execute("SELECT 1 FROM votos_presupuesto WHERE presupuesto_id = ? AND unidad_id = ?",
                        (presupuesto_id, identidad.unidad_id)).fetchone()
    if p is None or p["consorcio_id"] != identidad.consorcio_id or fila is None:
        return textos.VOTO_AJENO.format(n=presupuesto_id)
    if p["estado"] != "abierta":
        return textos.VOTO_CERRADO.format(n=presupuesto_id)
    conn.execute("UPDATE votos_presupuesto SET voto = ?, telefono = ?, votado = ? WHERE presupuesto_id = ? AND unidad_id = ?",
                 (1 if aprueba else 0, identidad.telefono, _ahora(), presupuesto_id, identidad.unidad_id))
    texto = textos.VOTO_REGISTRADO_SI if aprueba else textos.VOTO_REGISTRADO_NO
    return texto.format(unidad=identidad.unidad, n=presupuesto_id)


@dataclass(frozen=True)
class Cobro:
    """Dónde quedó cobrado un presupuesto: `periodo` (gasto de esa liquidación) o `unidades` (cuántas
    cuentas corrientes recibieron su parte)."""
    periodo: str | None = None
    unidades: int = 0


def comprobante_cuentas(presupuesto_id: int) -> str:
    return f"PRES-{presupuesto_id}"


def _concepto(p: dict) -> str:
    texto = f"Presupuesto {p['id']}: {' '.join(p['descripcion'].split())}"
    maximo = expensas.MAX_CONCEPTO
    return texto if len(texto) <= maximo else texto[: maximo - 1].rstrip() + "…"


def cobrar(conn: Conexion, presupuesto_id: int, hoy: date) -> Cobro:
    """Pasa un presupuesto aprobado a las expensas, una sola vez (`comprobante` marca que ya se cobró).
    ErrorExpensas si no está aprobado, si ya se cobró o si no se puede cargar."""
    p = obtener(conn, presupuesto_id)
    if p is None or p["estado"] != "aprobado":
        raise expensas.ErrorExpensas("Solo se cobra un presupuesto aprobado.")
    marca = comprobante_cuentas(presupuesto_id)
    # El UPDATE condicionado es la reserva: si llegan dos pedidos juntos, el segundo no cobra de nuevo.
    hecho = conn.execute("UPDATE presupuestos SET comprobante = ? WHERE id = ? AND comprobante IS NULL",
                         (marca, presupuesto_id))
    if hecho.rowcount == 0:
        raise expensas.ErrorExpensas("Ese presupuesto ya está en las expensas.")
    if p["paga"] == "unidades":
        filas = votantes(conn, presupuesto_id)
        for f in filas:
            conn.execute("INSERT INTO movimientos_cc (unidad_id, fecha, concepto, debe, comprobante, tipo)"
                         " VALUES (?, ?, ?, ?, ?, ?)",
                         (f["unidad_id"], f"{hoy:%Y-%m-%d}", _concepto(p), f"{f['parte']:.2f}", marca,
                          expensas.PRESUPUESTO))
        return Cobro(unidades=len(filas))
    try:
        b = expensas.borrador(conn, p["consorcio_id"]) or expensas.crear_borrador(
            conn, p["consorcio_id"], expensas.proximo_periodo(conn, p["consorcio_id"], hoy))
        factura = expensas.agregar_gasto(conn, p["consorcio_id"], rubro="Reparaciones", concepto=_concepto(p),
                                         monto=Decimal(p["monto"]), proveedor=p["proveedor"],
                                         fecha_factura=f"{hoy:%Y-%m-%d}")
    except expensas.ErrorExpensas:
        conn.execute("UPDATE presupuestos SET comprobante = NULL WHERE id = ?", (presupuesto_id,))
        raise
    conn.execute("UPDATE presupuestos SET comprobante = ? WHERE id = ?", (factura, presupuesto_id))
    return Cobro(periodo=b["periodo"])
