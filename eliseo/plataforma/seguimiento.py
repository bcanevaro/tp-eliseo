"""Plan y seguimiento de un caso en la base (change seguimiento-casos).

- `pasos_caso`: el plan para solucionar el reclamo, un checklist ordenado. Lo arma el Planificador al
  analizar el caso (`guardar_plan`, solo si el caso todavía no tiene plan: un plan que la
  administración ya editó no se pisa) y la administración lo edita desde el panel.
- `seguimiento_caso`: el historial de lo que pasó después de la decisión: los mensajes de la
  administración a los involucrados y el cierre manual.

Son escrituras de código sin permisos propios: el aislamiento por administración lo hace
`eliseo/panel/seguimiento.py` antes de llamarlas.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from eliseo.plataforma.db import Conexion
from eliseo.schemas.caso import MAX_PASOS_PLAN, MAX_TEXTO_PASO


def _ahora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _texto(texto: str) -> str:
    return " ".join((texto or "").split())[:MAX_TEXTO_PASO]


# ---------------------------------------------------------------- plan

def pasos(conn: Conexion, caso_id: int) -> list[dict]:
    return [dict(f) for f in conn.execute(
        "SELECT id, caso_id, orden, texto, hecho, hecho_por, hecho_en, origen, creado FROM pasos_caso"
        " WHERE caso_id = ? ORDER BY orden, id", (caso_id,)).fetchall()]


def paso(conn: Conexion, caso_id: int, paso_id: int) -> dict | None:
    f = conn.execute("SELECT * FROM pasos_caso WHERE id = ? AND caso_id = ?", (paso_id, caso_id)).fetchone()
    return dict(f) if f else None


def guardar_plan(conn: Conexion, caso_id: int, textos: list[str], origen: str = "ia") -> bool:
    """Guarda el plan si el caso no tiene ninguno. Devuelve True si lo guardó ahora."""
    if conn.execute("SELECT 1 FROM pasos_caso WHERE caso_id = ? LIMIT 1", (caso_id,)).fetchone():
        return False
    limpios = [t for t in (_texto(t) for t in textos) if t][:MAX_PASOS_PLAN]
    for n, texto in enumerate(limpios, start=1):
        conn.execute("INSERT INTO pasos_caso (caso_id, orden, texto, origen) VALUES (?, ?, ?, ?)",
                     (caso_id, n, texto, origen))
    return bool(limpios)


def agregar_paso(conn: Conexion, caso_id: int, texto: str, origen: str) -> int:
    (ultimo,) = conn.execute("SELECT COALESCE(MAX(orden), 0) FROM pasos_caso WHERE caso_id = ?",
                             (caso_id,)).fetchone()
    cur = conn.execute("INSERT INTO pasos_caso (caso_id, orden, texto, origen) VALUES (?, ?, ?, ?) RETURNING id",
                       (caso_id, ultimo + 1, _texto(texto), origen))
    return cur.fetchone()["id"]


def editar_paso(conn: Conexion, caso_id: int, paso_id: int, texto: str) -> None:
    conn.execute("UPDATE pasos_caso SET texto = ? WHERE id = ? AND caso_id = ?", (_texto(texto), paso_id, caso_id))


def marcar_paso(conn: Conexion, caso_id: int, paso_id: int, hecho: bool, por: str) -> None:
    if hecho:
        conn.execute("UPDATE pasos_caso SET hecho = 1, hecho_por = ?, hecho_en = ? WHERE id = ? AND caso_id = ?",
                     (por, _ahora(), paso_id, caso_id))
    else:
        conn.execute("UPDATE pasos_caso SET hecho = 0, hecho_por = NULL, hecho_en = NULL WHERE id = ? AND caso_id = ?",
                     (paso_id, caso_id))


def quitar_paso(conn: Conexion, caso_id: int, paso_id: int) -> None:
    conn.execute("DELETE FROM pasos_caso WHERE id = ? AND caso_id = ?", (paso_id, caso_id))
    _renumerar(conn, caso_id, [p["id"] for p in pasos(conn, caso_id)])


def mover_paso(conn: Conexion, caso_id: int, paso_id: int, delta: int) -> None:
    """Sube (delta=-1) o baja (delta=+1) un paso un lugar; en el borde no hace nada."""
    ids = [p["id"] for p in pasos(conn, caso_id)]
    if paso_id not in ids:
        return
    i = ids.index(paso_id)
    j = i + delta
    if 0 <= j < len(ids):
        ids[i], ids[j] = ids[j], ids[i]
        _renumerar(conn, caso_id, ids)


def _renumerar(conn: Conexion, caso_id: int, ids: list[int]) -> None:
    for n, pid in enumerate(ids, start=1):
        conn.execute("UPDATE pasos_caso SET orden = ? WHERE id = ? AND caso_id = ?", (n, pid, caso_id))


# ---------------------------------------------------------------- historial del seguimiento

def registrar(conn: Conexion, caso_id: int, tipo: str, autor: str, texto: str | None = None,
              destinatarios: list[dict] | None = None, clave: str | None = None) -> bool:
    """Una entrada del historial. Con `clave`, registrar dos veces no duplica: devuelve True si quedó ahora."""
    cur = conn.execute(
        "INSERT INTO seguimiento_caso (caso_id, tipo, texto, autor, destinatarios_json, clave, creado)"
        " VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (clave) DO NOTHING",
        (caso_id, tipo, texto, autor, json.dumps(destinatarios, ensure_ascii=False) if destinatarios else None,
         clave, _ahora()))
    return cur.rowcount == 1


def entradas(conn: Conexion, caso_id: int) -> list[dict]:
    salida = []
    for f in conn.execute("SELECT * FROM seguimiento_caso WHERE caso_id = ? ORDER BY id", (caso_id,)).fetchall():
        e = dict(f)
        e["destinatarios"] = json.loads(e.pop("destinatarios_json") or "[]")
        salida.append(e)
    return salida
