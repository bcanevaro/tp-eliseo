"""Consumo de los modelos de lenguaje para el panel (spec consumo-llm).

La página `/consumo` solo dibuja lo que devuelve `resumen`. El alcance sale siempre de la sesión:
cada administración ve el consumo de sus edificios y nada más (spec cuentas-admin, aislamiento).
Los cálculos (totales, costo por consulta, costo por unidad funcional) son código, igual que los
montos de las expensas: nunca salen de un LLM.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from eliseo import consumo
from eliseo.cuentas import Sesion
from eliseo.plataforma.db import Conexion, get_conn

ZONA = ZoneInfo("America/Argentina/Buenos_Aires")
PERIODOS = ("30d", "mes", "anterior")
PERIODO_POR_DEFECTO = "30d"


@dataclass
class Periodo:
    clave: str
    desde: date
    hasta: date  # inclusive

    @property
    def dias(self) -> int:
        return (self.hasta - self.desde).days + 1


@dataclass
class Dia:
    dia: date
    costo_usd: float
    llamadas: int


@dataclass
class Fila:
    """Un corte del consumo (por componente, por edificio o por modelo)."""
    clave: str
    nombre: str
    llamadas: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    costo_usd: float = 0.0
    consultas: int = 0
    casos: int = 0
    unidades: int = 0
    precio_entrada: float | None = None
    precio_salida: float | None = None
    activo: bool = True  # un edificio dado de baja que consumió en el período: se muestra sin enlace

    @property
    def costo_por_uf(self) -> float | None:
        return self.costo_usd / self.unidades if self.unidades else None


@dataclass
class Resumen:
    periodo: Periodo
    costo_usd: float = 0.0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    llamadas: int = 0
    sin_precio: int = 0
    consultas: int = 0
    costo_consultas: float = 0.0
    casos: int = 0
    costo_casos: float = 0.0
    unidades: int = 0
    supuesto_uf_mes: float = consumo.SUPUESTO_COSTO_UF_MES
    por_dia: list[Dia] = field(default_factory=list)
    por_componente: list[Fila] = field(default_factory=list)
    por_edificio: list[Fila] = field(default_factory=list)
    por_modelo: list[Fila] = field(default_factory=list)

    @property
    def hay_datos(self) -> bool:
        return self.llamadas > 0

    @property
    def tokens(self) -> int:
        return self.tokens_entrada + self.tokens_salida

    @property
    def costo_por_consulta(self) -> float | None:
        return self.costo_consultas / self.consultas if self.consultas else None

    @property
    def costo_por_caso(self) -> float | None:
        return self.costo_casos / self.casos if self.casos else None

    @property
    def costo_uf_mes(self) -> float | None:
        """Costo por unidad funcional llevado a 30 días, para compararlo con el supuesto mensual."""
        if not self.unidades or not self.periodo.dias:
            return None
        return self.costo_usd / self.unidades * 30 / self.periodo.dias

    @property
    def dentro_del_supuesto(self) -> bool | None:
        valor = self.costo_uf_mes
        return None if valor is None else valor <= self.supuesto_uf_mes


def hoy() -> date:
    return datetime.now(ZONA).date()


def periodo(clave: str | None, dia: date | None = None) -> Periodo:
    """`30d`: los últimos 30 días con hoy; `mes`: del 1 a hoy; `anterior`: el mes calendario anterior.
    Una clave desconocida cae a `30d`."""
    dia = dia or hoy()
    if clave == "mes":
        return Periodo("mes", dia.replace(day=1), dia)
    if clave == "anterior":
        fin = dia.replace(day=1) - timedelta(days=1)
        return Periodo("anterior", fin.replace(day=1), fin)
    return Periodo("30d", dia - timedelta(days=29), dia)


def _conn(conn: Conexion | None) -> Conexion:
    return conn or get_conn()


def resumen(sesion: Sesion, clave_periodo: str | None = None, conn: Conexion | None = None,
            dia: date | None = None, consorcio_id: str | None = None) -> Resumen:
    """Con `consorcio_id`, solo el consumo de ese edificio (siempre dentro de la administración de la
    sesión: un edificio de otra administración da un resumen vacío)."""
    conn, per = _conn(conn), periodo(clave_periodo, dia)
    filtro = "administracion_id = ? AND dia >= ? AND dia <= ?"
    params: tuple = (sesion.administracion_id, per.desde.isoformat(), per.hasta.isoformat())
    if consorcio_id is not None:
        filtro += " AND consorcio_id = ?"
        params += (consorcio_id,)
    r = Resumen(periodo=per, supuesto_uf_mes=consumo.supuesto_costo_uf_mes())

    t = conn.execute(
        f"""SELECT COUNT(*) AS llamadas, COALESCE(SUM(tokens_entrada), 0) AS entrada,
                   COALESCE(SUM(tokens_salida), 0) AS salida, COALESCE(SUM(costo_usd), 0) AS costo,
                   COALESCE(SUM(CASE WHEN costo_usd IS NULL THEN 1 ELSE 0 END), 0) AS sin_precio,
                   COUNT(DISTINCT turno) AS consultas,
                   COALESCE(SUM(CASE WHEN turno IS NOT NULL THEN costo_usd END), 0) AS costo_consultas,
                   COUNT(DISTINCT caso_id) AS casos,
                   COALESCE(SUM(CASE WHEN caso_id IS NOT NULL THEN costo_usd END), 0) AS costo_casos
            FROM consumo_llm WHERE {filtro}""", params).fetchone()
    r.llamadas, r.tokens_entrada, r.tokens_salida = int(t["llamadas"]), int(t["entrada"]), int(t["salida"])
    r.costo_usd, r.sin_precio = float(t["costo"]), int(t["sin_precio"])
    r.consultas, r.costo_consultas = int(t["consultas"]), float(t["costo_consultas"])
    r.casos, r.costo_casos = int(t["casos"]), float(t["costo_casos"])

    # Por día: todos los días del período, también los que no tuvieron consumo.
    dias = {f["dia"]: f for f in conn.execute(
        f"""SELECT dia, COALESCE(SUM(costo_usd), 0) AS costo, COUNT(*) AS llamadas
            FROM consumo_llm WHERE {filtro} GROUP BY dia""", params).fetchall()}
    r.por_dia = []
    for n in range(per.dias):
        d = per.desde + timedelta(days=n)
        f = dias.get(d.isoformat())
        r.por_dia.append(Dia(d, float(f["costo"]) if f else 0.0, int(f["llamadas"]) if f else 0))

    r.por_componente = [
        Fila(clave=f["componente"], nombre=f["componente"], llamadas=int(f["llamadas"]),
             tokens_entrada=int(f["entrada"]), tokens_salida=int(f["salida"]), costo_usd=float(f["costo"]))
        for f in conn.execute(
            f"""SELECT componente, COUNT(*) AS llamadas, COALESCE(SUM(tokens_entrada), 0) AS entrada,
                       COALESCE(SUM(tokens_salida), 0) AS salida, COALESCE(SUM(costo_usd), 0) AS costo
                FROM consumo_llm WHERE {filtro} GROUP BY componente ORDER BY costo DESC, componente""",
            params).fetchall()]

    # Por edificio: los activos de la administración (aunque no hayan consumido) y los dados de baja
    # que sí consumieron en el período.
    edificios = {f["consorcio_id"]: Fila(clave=f["consorcio_id"], nombre=f["nombre"], unidades=int(f["unidades"]))
                 for f in conn.execute(
                     """SELECT c.consorcio_id, c.nombre, c.activo,
                               (SELECT COUNT(*) FROM unidades u WHERE u.consorcio_id = c.consorcio_id) AS unidades
                        FROM consorcios c WHERE c.administracion_id = ? ORDER BY c.nombre""",
                     (sesion.administracion_id,)).fetchall()
                 if f["activo"] and consorcio_id in (None, f["consorcio_id"])}
    r.unidades = sum(e.unidades for e in edificios.values())
    for f in conn.execute(
            f"""SELECT c.consorcio_id, c.nombre, COUNT(*) AS llamadas, COALESCE(SUM(k.costo_usd), 0) AS costo,
                       COALESCE(SUM(k.tokens_entrada), 0) AS entrada, COALESCE(SUM(k.tokens_salida), 0) AS salida,
                       COUNT(DISTINCT k.turno) AS consultas, COUNT(DISTINCT k.caso_id) AS casos
                FROM consumo_llm k JOIN consorcios c ON c.consorcio_id = k.consorcio_id
                WHERE k.administracion_id = ? AND k.dia >= ? AND k.dia <= ?
                      {"AND k.consorcio_id = ?" if consorcio_id is not None else ""} AND c.administracion_id = ?
                GROUP BY c.consorcio_id, c.nombre""",
            (*params, sesion.administracion_id)).fetchall():
        e = edificios.setdefault(f["consorcio_id"], Fila(clave=f["consorcio_id"], nombre=f["nombre"], activo=False))
        e.llamadas, e.costo_usd = int(f["llamadas"]), float(f["costo"])
        e.tokens_entrada, e.tokens_salida = int(f["entrada"]), int(f["salida"])
        e.consultas, e.casos = int(f["consultas"]), int(f["casos"])
    r.por_edificio = sorted(edificios.values(), key=lambda e: (-e.costo_usd, e.nombre))

    tabla = consumo.precios()
    r.por_modelo = []
    for f in conn.execute(
            f"""SELECT modelo, COUNT(*) AS llamadas, COALESCE(SUM(tokens_entrada), 0) AS entrada,
                       COALESCE(SUM(tokens_salida), 0) AS salida, COALESCE(SUM(costo_usd), 0) AS costo
                FROM consumo_llm WHERE {filtro} GROUP BY modelo ORDER BY costo DESC, modelo""", params).fetchall():
        precio = tabla.get(consumo.normalizar_modelo(f["modelo"]))
        r.por_modelo.append(Fila(
            clave=f["modelo"], nombre=f["modelo"], llamadas=int(f["llamadas"]), tokens_entrada=int(f["entrada"]),
            tokens_salida=int(f["salida"]), costo_usd=float(f["costo"]),
            precio_entrada=precio[0] if precio else None, precio_salida=precio[1] if precio else None))
    return r
