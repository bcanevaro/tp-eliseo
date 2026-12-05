"""Escrituras a la plataforma simulada: casos, dictámenes, decisiones, derivaciones y pedidos.

Ningún agente llama a estas funciones directamente: las usan los nodos de código del grafo
(registrar caso, panel, ejecución). La única excepción prevista es la escritura aditiva del
borrador de dictamen.
"""
import json
from datetime import datetime, timezone

from eliseo.plataforma.db import Conexion
from eliseo.schemas import Caso, DecisionAdmin, Dictamen, EstadoCaso, MensajeSaliente, ReclamoBorrador


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def vincular_canal(conn: Conexion, canal: str, usuario_canal_id: str, telefono: str,
                   chat_id: str | None = None) -> None:
    conn.execute(
        """INSERT INTO vinculos_canal (canal, usuario_canal_id, telefono, chat_id) VALUES (?, ?, ?, ?)
           ON CONFLICT (canal, usuario_canal_id) DO UPDATE SET telefono = excluded.telefono, chat_id = excluded.chat_id""",
        (canal, usuario_canal_id, telefono, chat_id),
    )
    conn.commit()


def registrar_caso(conn: Conexion, caso: Caso) -> Caso:
    ahora = _ahora()
    cur = conn.execute(
        "INSERT INTO casos (consorcio_id, unidad_id, reclamo_json, estado, creado, actualizado, grupo_id)"
        " VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING caso_id",
        (caso.consorcio_id, caso.unidad_id, caso.reclamo.model_dump_json(), caso.estado.value, ahora, ahora,
         caso.grupo_id),
    )
    conn.commit()
    return caso.model_copy(update={"caso_id": cur.fetchone()["caso_id"]})


def obtener_caso(conn: Conexion, caso_id: int) -> Caso | None:
    f = conn.execute("SELECT * FROM casos WHERE caso_id = ?", (caso_id,)).fetchone()
    if not f:
        return None
    return Caso(caso_id=f["caso_id"], consorcio_id=f["consorcio_id"], unidad_id=f["unidad_id"],
                reclamo=ReclamoBorrador.model_validate_json(f["reclamo_json"]), estado=EstadoCaso(f["estado"]),
                creado=f["creado"], actualizado=f["actualizado"], grupo_id=f["grupo_id"])


def cambiar_estado(conn: Conexion, caso_id: int, nuevo: EstadoCaso) -> Caso:
    """Valida la transición con la máquina de estados del contrato antes de escribir."""
    caso = obtener_caso(conn, caso_id)
    if caso is None:
        raise KeyError(f"No existe el caso {caso_id}")
    caso = caso.transicionar(nuevo)
    conn.execute("UPDATE casos SET estado = ?, actualizado = ? WHERE caso_id = ?",
                 (caso.estado.value, _ahora(), caso_id))
    conn.commit()
    return caso


def guardar_dictamen(conn: Conexion, caso_id: int, dictamen: Dictamen,
                     verificacion: dict | None = None) -> int:
    """Escritura aditiva: cada vuelta del Mediador es una versión nueva, nunca se pisa."""
    (version,) = conn.execute(
        "SELECT COALESCE(MAX(version), 0) + 1 FROM dictamenes WHERE caso_id = ?", (caso_id,)
    ).fetchone()
    cur = conn.execute(
        "INSERT INTO dictamenes (caso_id, version, dictamen_json, verificacion_json) VALUES (?, ?, ?, ?)"
        " RETURNING dictamen_id",
        (caso_id, version, dictamen.model_dump_json(), json.dumps(verificacion) if verificacion else None),
    )
    conn.commit()
    return cur.fetchone()["dictamen_id"]


def guardar_decision(conn: Conexion, dictamen_id: int, caso_id: int, decision: DecisionAdmin) -> None:
    conn.execute(
        "INSERT INTO decisiones (dictamen_id, caso_id, accion, admin_id, mensaje_final, motivo) VALUES (?, ?, ?, ?, ?, ?)",
        (dictamen_id, caso_id, decision.accion.value, decision.admin_id, decision.mensaje_final, decision.motivo),
    )
    conn.commit()


def crear_derivacion(conn: Conexion, tipo: str, texto: str, *, consorcio_id: str | None = None,
                     unidad_id: str | None = None, telefono: str | None = None, detalle: dict | None = None) -> int:
    cur = conn.execute(
        "INSERT INTO derivaciones (consorcio_id, unidad_id, telefono, tipo, texto, detalle_json) VALUES (?, ?, ?, ?, ?, ?)"
        " RETURNING id",
        (consorcio_id, unidad_id, telefono, tipo, texto, json.dumps(detalle, default=str) if detalle else None),
    )
    conn.commit()
    return cur.fetchone()["id"]


def encolar_mensaje(conn: Conexion, destino: str, mensaje: MensajeSaliente,
                    clave: str | None = None) -> bool:
    """Deja un mensaje para que lo envíe el bot. Con `clave`, encolar dos veces no duplica.
    Devuelve True si quedó encolado ahora."""
    cur = conn.execute(
        "INSERT INTO outbox (destino, mensaje_json, clave) VALUES (?, ?, ?) ON CONFLICT (clave) DO NOTHING",
        (destino, mensaje.model_dump_json(), clave),
    )
    conn.commit()
    return cur.rowcount == 1


def outbox_pendientes(conn: Conexion) -> list[tuple[int, str, MensajeSaliente]]:
    filas = conn.execute("SELECT id, destino, mensaje_json FROM outbox WHERE enviado IS NULL ORDER BY id").fetchall()
    return [(f["id"], f["destino"], MensajeSaliente.model_validate_json(f["mensaje_json"])) for f in filas]


def marcar_enviado(conn: Conexion, outbox_id: int) -> None:
    conn.execute("UPDATE outbox SET enviado = ? WHERE id = ?", (_ahora(), outbox_id))
    conn.commit()


def resolver_derivacion(conn: Conexion, derivacion_id: int, estado: str = "respondida") -> None:
    conn.execute("UPDATE derivaciones SET estado = ? WHERE id = ?", (estado, derivacion_id))
    conn.commit()


def crear_precedente(conn: Conexion, *, consorcio_id: str, unidad_id: str, tipo: str,
                     ubicacion: str | None, descripcion: str, resolucion: str, responsable: str,
                     caso_id: int, dictamen_id: int, procedencia: str) -> tuple[str, bool]:
    """Memoria episódica (spec precedentes): solo se llama desde la ejecución de un dictamen
    aprobado. Idempotente por dictamen. Devuelve (prec_id, creado_ahora)."""
    previo = conn.execute("SELECT prec_id FROM precedentes WHERE dictamen_id = ?", (dictamen_id,)).fetchone()
    if previo:
        return previo["prec_id"], False
    (ultimo,) = conn.execute(
        "SELECT COALESCE(MAX(CAST(SUBSTR(prec_id, 6) AS INTEGER)), 0) FROM precedentes").fetchone()
    prec_id = f"PREC-{ultimo + 1}"
    conn.execute(
        """INSERT INTO precedentes (prec_id, consorcio_id, unidad_id, tipo, ubicacion, descripcion, resolucion,
                                    responsable, fecha, caso_id, dictamen_id, procedencia)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_DATE, ?, ?, ?)""",
        (prec_id, consorcio_id, unidad_id, tipo, ubicacion, descripcion, resolucion, responsable,
         caso_id, dictamen_id, procedencia),
    )
    conn.commit()
    return prec_id, True


def crear_pedido(conn: Conexion, caso_id: int, dictamen_id: int, tipo: str, descripcion: str) -> tuple[int, bool]:
    """Idempotente por (dictamen_id, tipo). Devuelve (id, creado_ahora)."""
    cur = conn.execute(
        "INSERT INTO pedidos (caso_id, dictamen_id, tipo, descripcion) VALUES (?, ?, ?, ?)"
        " ON CONFLICT (dictamen_id, tipo) DO NOTHING",
        (caso_id, dictamen_id, tipo, descripcion),
    )
    conn.commit()
    (pid,) = conn.execute("SELECT id FROM pedidos WHERE dictamen_id = ? AND tipo = ?", (dictamen_id, tipo)).fetchone()
    return pid, cur.rowcount == 1


def registrar_consumo(conn: Conexion, *, componente: str, modelo: str, tokens_entrada: int, tokens_salida: int,
                      costo_usd: float | None, consorcio_id: str | None = None, caso_id: int | None = None,
                      turno: str | None = None, ahora: datetime | None = None) -> None:
    """Una llamada al LLM (spec consumo-llm). El edificio sale del hilo de la conversación o del
    caso; la administración, del edificio. `dia` es la fecha de Buenos Aires de la llamada."""
    from zoneinfo import ZoneInfo

    if consorcio_id is None and caso_id is not None:
        fila = conn.execute("SELECT consorcio_id FROM casos WHERE caso_id = ?", (caso_id,)).fetchone()
        consorcio_id = fila["consorcio_id"] if fila else None
    administracion_id = None
    if consorcio_id is not None:
        fila = conn.execute("SELECT administracion_id FROM consorcios WHERE consorcio_id = ?", (consorcio_id,)).fetchone()
        administracion_id = fila["administracion_id"] if fila else None
    ahora = ahora or datetime.now(timezone.utc)
    dia = ahora.astimezone(ZoneInfo("America/Argentina/Buenos_Aires")).date().isoformat()
    conn.execute(
        "INSERT INTO consumo_llm (administracion_id, consorcio_id, caso_id, turno, componente, modelo,"
        " tokens_entrada, tokens_salida, costo_usd, dia, creado) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (administracion_id, consorcio_id, caso_id, turno, componente, modelo, tokens_entrada, tokens_salida,
         costo_usd, dia, ahora.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")),
    )
    conn.commit()

