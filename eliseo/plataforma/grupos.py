"""Grupos de la misma problemática (spec agrupamiento, design D2 de agrupar-problematicas).

Un grupo junta casos (reclamos de espacios comunes) o derivaciones (urgencias, consultas sin
fuente) de distintos vecinos del mismo consorcio. Cada reporte entra por una fila de `adhesiones`
y lleva el `grupo_id` en su propia fila; el principal es el miembro más antiguo sin separar.

Son lecturas y escrituras de código: el Agrupador (LLM) nunca llama acá, solo devuelve a qué
grupo sumar un reporte y el nodo del grafo hace la escritura.
"""
from datetime import datetime, timedelta, timezone

from eliseo.plataforma.db import Conexion

_TABLA = {"caso": ("casos", "caso_id"), "derivacion": ("derivaciones", "id")}
# Estados en que un caso o una derivación todavía puede recibir reportes iguales.
_CASOS_ABIERTOS = ("REGISTRADO", "EN_ANALISIS", "PENDIENTE_APROBACION", "AGRUPADO", "APROBADO")


def _ahora(delta: timedelta = timedelta(0)) -> str:
    """El mismo formato que el `{ahora}` del esquema, para comparar como texto."""
    return (datetime.now(timezone.utc) - delta).strftime("%Y-%m-%d %H:%M:%S")


def crear(conn: Conexion, consorcio_id: str, tipo: str, resumen: str, alcance: str | None = None) -> int:
    ahora = _ahora()
    cur = conn.execute(
        "INSERT INTO grupos (consorcio_id, tipo, resumen, alcance, creado, actualizado) VALUES (?, ?, ?, ?, ?, ?)"
        " RETURNING grupo_id", (consorcio_id, tipo, resumen[:500], alcance, ahora, ahora))
    conn.commit()
    return cur.fetchone()["grupo_id"]


def obtener(conn: Conexion, grupo_id: int) -> dict | None:
    f = conn.execute("SELECT * FROM grupos WHERE grupo_id = ?", (grupo_id,)).fetchone()
    return dict(f) if f else None


def sumar(conn: Conexion, grupo_id: int, ref_tipo: str, ref_id: int, *, telefono: str | None, por: str,
          confianza: float | None = None, motivo: str | None = None) -> None:
    """Suma un reporte al grupo y marca el grupo como actualizado (sube en la bandeja)."""
    tabla, clave = _TABLA[ref_tipo]
    conn.execute(
        "INSERT INTO adhesiones (grupo_id, ref_tipo, ref_id, telefono, por, confianza, motivo, creado)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (grupo_id, ref_tipo, ref_id, telefono, por, confianza, motivo, _ahora()))
    conn.execute(f"UPDATE {tabla} SET grupo_id = ? WHERE {clave} = ?", (grupo_id, ref_id))
    conn.execute("UPDATE grupos SET actualizado = ? WHERE grupo_id = ?", (_ahora(), grupo_id))
    conn.commit()


def separar(conn: Conexion, ref_tipo: str, ref_id: int, por: str) -> int | None:
    """Saca un reporte de su grupo. Devuelve el grupo del que salió (o None si no tenía)."""
    tabla, clave = _TABLA[ref_tipo]
    fila = conn.execute(f"SELECT grupo_id FROM {tabla} WHERE {clave} = ?", (ref_id,)).fetchone()
    if not fila or fila["grupo_id"] is None:
        return None
    grupo_id = fila["grupo_id"]
    conn.execute("UPDATE adhesiones SET separado_por = ? WHERE grupo_id = ? AND ref_tipo = ? AND ref_id = ?"
                 " AND separado_por IS NULL", (por, grupo_id, ref_tipo, ref_id))
    conn.execute(f"UPDATE {tabla} SET grupo_id = NULL WHERE {clave} = ?", (ref_id,))
    conn.commit()
    return grupo_id


def miembros(conn: Conexion, grupo_id: int) -> list[dict]:
    """Los reportes vigentes del grupo, del más antiguo (el principal) al más nuevo."""
    return [dict(f) for f in conn.execute(
        "SELECT * FROM adhesiones WHERE grupo_id = ? AND separado_por IS NULL ORDER BY creado, id", (grupo_id,))]


def telefono_de(conn: Conexion, ref_tipo: str, ref_id: int) -> str | None:
    f = conn.execute("SELECT telefono FROM adhesiones WHERE ref_tipo = ? AND ref_id = ? AND separado_por IS NULL"
                     " ORDER BY id DESC LIMIT 1", (ref_tipo, ref_id)).fetchone()
    return f["telefono"] if f else None


def resolver(conn: Conexion, grupo_id: int, estado: str = "resuelto") -> None:
    conn.execute("UPDATE grupos SET estado = ?, actualizado = ? WHERE grupo_id = ?", (estado, _ahora(), grupo_id))
    conn.commit()


def candidatos(conn: Conexion, consorcio_id: str, tipo: str, ventana: timedelta) -> list[dict]:
    """Grupos abiertos del mismo consorcio y tipo con un reporte dentro de la ventana (spec
    agrupamiento, "Candidatos armados por código"). Los reclamos de una unidad no son candidatos,
    ni los grupos cuyo principal ya no admite reportes (rechazado, cerrado, derivación resuelta)."""
    filas = conn.execute(
        """SELECT grupo_id, resumen, alcance, actualizado FROM grupos
           WHERE consorcio_id = ? AND tipo = ? AND estado = 'abierto' AND actualizado >= ?
           ORDER BY actualizado DESC LIMIT 20""", (consorcio_id, tipo, _ahora(ventana))).fetchall()
    salida = []
    for f in filas:
        if tipo == "reclamo" and f["alcance"] == "unidad":
            continue
        ms = miembros(conn, f["grupo_id"])
        if not ms or not _abierto(conn, ms[0]):
            continue
        salida.append(dict(f))
    return salida


def _abierto(conn: Conexion, miembro: dict) -> bool:
    if miembro["ref_tipo"] == "caso":
        f = conn.execute("SELECT estado FROM casos WHERE caso_id = ?", (miembro["ref_id"],)).fetchone()
        return bool(f) and f["estado"] in _CASOS_ABIERTOS
    f = conn.execute("SELECT estado FROM derivaciones WHERE id = ?", (miembro["ref_id"],)).fetchone()
    return bool(f) and f["estado"] == "pendiente"
