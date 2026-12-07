"""Historial de la bandeja: lo que ya salió de ella en un edificio, para consulta.

- **Derivaciones resueltas:** urgencias, consultas sin fuente y pedidos de hablar que se respondieron,
  se marcaron como resueltas sin responder o cuya conversación se terminó. El estado se guarda como
  "<qué pasó> por <email>" (`servicio.responder_derivacion`, `servicio.descartar_derivacion`,
  `atencion.terminar`); de ahí salen el resultado y quién lo resolvió.
- **Casos decididos:** aprobados, rechazados o cerrados (su detalle es la página del caso).

La tabla de derivaciones no guarda cuándo se resolvió cada una: la fecha es la de la respuesta (en la
outbox), la del último mensaje del chat o, si se resolvió sin responder, la de cuando llegó.

Como el resto de `eliseo/panel/`, independiente de la interfaz y con la `Sesion` como primer argumento.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from eliseo import atencion, textos
from eliseo.formato import normalizar
from eliseo.cuentas import Sesion
from eliseo.panel import servicio
from eliseo.panel.servicio import NoEncontrado, _conn, _consorcio_de, _iso
from eliseo.schemas import EstadoCaso

LIMITE = 100
CASOS_DECIDIDOS = (EstadoCaso.APROBADO.value, EstadoCaso.RECHAZADO.value, EstadoCaso.CERRADO.value)
# Qué pasó con una derivación, según el principio de su estado.
RESULTADOS = (("respondida", "respondida"), ("descartada", "descartada"),
              ("conversación terminada", "terminada"))


@dataclass
class Resuelto:
    tipo: str          # "derivacion" o "caso"
    id: int
    grupo: str         # el grupo de la bandeja de donde salió: urgencias, sin_fuente, hablar o casos
    unidad_id: str | None
    texto: str
    resultado: str     # respondida, descartada, terminada, otro (derivación) o el EstadoCaso (caso)
    por: str | None    # quién lo resolvió (email), si se sabe
    fecha: str


def resultado_de(estado: str) -> tuple[str, str | None]:
    """("respondida", "laura@x") a partir de "respondida por laura@x"."""
    accion, _, por = estado.partition(" por ")
    for prefijo, resultado in RESULTADOS:
        if accion.strip() == prefijo:
            return resultado, por.strip() or None
    return "otro", por.strip() or None


def _grupo(tipo: str) -> str:
    # El mismo reparto que la bandeja (servicio.bandeja): lo que no es urgencia ni consulta va a "hablar".
    return {"urgencia": "urgencias", "sin_fuente": "sin_fuente"}.get(tipo, "hablar")


def _fecha_derivacion(conn, d, resultado: str) -> str:
    if resultado == "respondida":
        fila = conn.execute("SELECT creado FROM outbox WHERE clave = ?",
                            (f"derivacion:{d['id']}:respuesta",)).fetchone()
        if fila:
            return fila["creado"]
    if resultado == "terminada":
        fila = conn.execute("SELECT MAX(creado) AS ultimo FROM mensajes_derivacion WHERE derivacion_id = ?",
                            (d["id"],)).fetchone()
        if fila and fila["ultimo"]:
            return fila["ultimo"]
    return d["creado"]


def _de_que_se_trata(conn, d) -> str:
    """El texto de la fila. Un pedido de hablar guarda el botón ("Hablar con la administración"): se
    muestra lo primero que el vecino escribió en el chat o, si no escribió, lo último que le dijo al bot."""
    if d["tipo"] != "hablar_con_admin" or normalizar(d["texto"]) != normalizar(textos.BOTON_HABLAR):
        return d["texto"]
    for m in conn.execute("SELECT texto FROM mensajes_derivacion WHERE derivacion_id = ? AND de = 'vecino'"
                          " ORDER BY id", (d["id"],)).fetchall():
        if normalizar(m["texto"]) != normalizar(textos.BOTON_HABLAR):
            return m["texto"]
    previa = (json.loads(d["detalle_json"]) if d["detalle_json"] else {}).get("conversacion") or []
    return next((m["texto"] for m in reversed(previa) if m.get("de") == "vecino"
                 and normalizar(m["texto"]) != normalizar(textos.BOTON_HABLAR)), d["texto"])


def resueltos(sesion: Sesion, consorcio_id: str, conn=None, limite: int = LIMITE) -> list[Resuelto]:
    """Lo último que salió de la bandeja del edificio, lo más reciente primero."""
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    items: list[Resuelto] = []
    for d in conn.execute("SELECT * FROM derivaciones WHERE consorcio_id = ? AND estado <> 'pendiente'"
                          " ORDER BY id DESC LIMIT ?", (consorcio_id, limite)).fetchall():
        resultado, por = resultado_de(d["estado"])
        items.append(Resuelto("derivacion", d["id"], _grupo(d["tipo"]), d["unidad_id"], _de_que_se_trata(conn, d),
                              resultado, por,
                              _fecha_derivacion(conn, d, resultado)))
    marcas = ", ".join("?" for _ in CASOS_DECIDIDOS)
    for c in conn.execute(f"SELECT caso_id, unidad_id, estado, reclamo_json, actualizado FROM casos"
                          f" WHERE consorcio_id = ? AND estado IN ({marcas}) ORDER BY actualizado DESC LIMIT ?",
                          (consorcio_id, *CASOS_DECIDIDOS, limite)).fetchall():
        descripcion = (json.loads(c["reclamo_json"]) or {}).get("descripcion") or ""
        items.append(Resuelto("caso", c["caso_id"], "casos", c["unidad_id"], descripcion, c["estado"], None,
                              c["actualizado"]))
    items.sort(key=lambda i: _iso(i.fecha), reverse=True)
    return items[:limite]


def derivacion_resuelta(sesion: Sesion, derivacion_id: int, conn=None) -> dict:
    """El detalle de una derivación resuelta: lo de `servicio.derivacion` más `resultado`, `por`,
    `fecha`, la `respuesta` que se le mandó (si se respondió) y, si fue un pedido de hablar, los
    `mensajes` del chat. Lanza NoEncontrado si sigue pendiente (está en la bandeja, no en el historial)."""
    conn = _conn(conn)
    d = servicio.derivacion(sesion, derivacion_id, conn)
    if d["estado"] == "pendiente":
        raise NoEncontrado(f"La derivación {derivacion_id} sigue en la bandeja")
    d["resultado"], d["por"] = resultado_de(d["estado"])
    d["fecha"] = _fecha_derivacion(conn, d, d["resultado"])
    fila = conn.execute("SELECT mensaje_json FROM outbox WHERE clave = ?",
                        (f"derivacion:{derivacion_id}:respuesta",)).fetchone()
    d["respuesta"] = json.loads(fila["mensaje_json"]).get("texto") if fila else None
    if not d["mensajes"]:   # servicio.derivacion solo los trae de los pedidos de hablar con chat
        d["mensajes"] = atencion.mensajes(conn, derivacion_id)
    return d
