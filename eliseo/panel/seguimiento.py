"""Seguimiento de un caso hasta que se soluciona (change seguimiento-casos).

Decidir el dictamen no termina el caso: el aprobado (o el rechazado, que la administración resuelve
a mano) queda **en curso** hasta que la administración lo cierra cuando el problema se solucionó.

- **Plan:** el checklist con los pasos para solucionarlo. Lo arma el Planificador al analizar el caso
  (`eliseo/agentes/planificador`) y la administración lo edita mientras el caso esté abierto: tildar,
  agregar, editar, quitar y reordenar pasos. Cada tilde queda firmado con la cuenta y la fecha.
- **Mensajes a los involucrados:** el vecino que reclamó y los que reportaron lo mismo (su grupo)
  reciben el mensaje por la outbox, como mensaje de la administración y con el número de su propio
  reclamo. Cada envío queda en el historial del caso con sus destinatarios. Un `lote` opaco del
  formulario hace que un doble clic no mande ni registre dos veces.
- **Cierre manual:** pasa el caso (y los reportes agrupados con él) a CERRADO, resuelve su grupo y,
  si se escribió, les manda a los involucrados el aviso de cierre.

En un grupo, el seguimiento es del caso principal: los adherentes lo muestran desde ahí.

Como el resto de `eliseo/panel/`, independiente de la interfaz y con la `Sesion` como primer
argumento: un caso de otra administración es `NoEncontrado`.
"""
from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field

from eliseo.agentes import planificador
from eliseo.cuentas import Sesion
from eliseo.ejecucion import adherentes, con_numero_de_caso
from eliseo.panel import servicio
from eliseo.panel.comunicados import MAX_CARACTERES
from eliseo.panel.padron import DatoInvalido
from eliseo.panel.servicio import NoEncontrado, _caso_de, _conn, _vecino
from eliseo.plataforma import escritura, grupos as grupos_db, lectura, seguimiento as db
from eliseo.schemas import TRANSICIONES, Caso, EstadoCaso, MensajeSaliente

log = logging.getLogger(__name__)

# Decidido y todavía sin cerrar: se puede escribir a los involucrados y cerrarlo.
EN_CURSO = (EstadoCaso.APROBADO, EstadoCaso.RECHAZADO)
# El plan se edita desde que hay dictamen hasta que se cierra.
PLAN_EDITABLE = (EstadoCaso.PENDIENTE_APROBACION, *EN_CURSO)
MAX_PASOS = 30
_LOTE = re.compile(r"^[0-9a-f]{32}$")


class NoEditable(ValueError):
    """El caso no admite esa acción en su estado (p. ej. ya está cerrado). El mensaje es para el panel."""


@dataclass
class Paso:
    id: int
    texto: str
    hecho: bool
    hecho_por: str | None
    hecho_en: str | None
    origen: str  # "ia" o el email de quien lo agregó


@dataclass
class Involucrado:
    telefono: str
    nombre: str
    unidad: str
    caso_id: int  # su propio reclamo (el principal o el suyo, si se sumó al grupo)
    vinculado: bool


@dataclass
class Seguimiento:
    caso: Caso
    principal_id: int  # el caso que lleva el seguimiento (él mismo, o el principal de su grupo)
    pasos: list[Paso] = field(default_factory=list)
    involucrados: list[Involucrado] = field(default_factory=list)
    entradas: list[dict] = field(default_factory=list)

    @property
    def es_principal(self) -> bool:
        return self.principal_id == self.caso.caso_id

    @property
    def en_curso(self) -> bool:
        return self.es_principal and self.caso.estado in EN_CURSO

    @property
    def plan_editable(self) -> bool:
        return self.es_principal and self.caso.estado in PLAN_EDITABLE

    @property
    def hechos(self) -> int:
        return sum(1 for p in self.pasos if p.hecho)


def nuevo_lote() -> str:
    return uuid.uuid4().hex


# ---------------------------------------------------------------- lectura

def _principal_id(conn, caso: Caso) -> int:
    """El caso principal de su grupo (el primer reporte que es un caso), o él mismo."""
    if caso.grupo_id is None:
        return caso.caso_id
    for m in grupos_db.miembros(conn, caso.grupo_id):
        if m["ref_tipo"] == "caso":
            return m["ref_id"]
    return caso.caso_id


def _telefono(conn, caso: Caso) -> str | None:
    return grupos_db.telefono_de(conn, "caso", caso.caso_id) or _vecino(conn, caso.unidad_id).get("telefono")


def _involucrados(conn, caso: Caso) -> list[Involucrado]:
    """El vecino que reclamó y los de su grupo, sin repetir teléfono, en el orden en que reportaron."""
    salida: dict[str, Involucrado] = {}
    for c, tel in [(caso, _telefono(conn, caso)), *adherentes(conn, caso)]:
        tel = tel or _vecino(conn, c.unidad_id).get("telefono")
        if not tel or tel in salida:
            continue
        v = _vecino(conn, c.unidad_id, tel)
        salida[tel] = Involucrado(telefono=tel, nombre=v["nombre"], unidad=v["unidad"], caso_id=c.caso_id,
                                  vinculado=bool(lectura.chat_de_telefono(conn, tel)))
    return list(salida.values())


def _entradas(conn, caso_id: int) -> list[dict]:
    """El historial, con cada destinatario marcado como enviado o pendiente (sin Telegram vinculado)."""
    entradas = db.entradas(conn, caso_id)
    enviados = {f["clave"]: f["enviado"] for f in conn.execute(
        "SELECT clave, enviado FROM outbox WHERE clave LIKE ?", (f"caso:{caso_id}:%",)).fetchall()}
    for e in entradas:
        for d in e["destinatarios"]:
            d["enviado"] = bool(enviados.get(d.get("clave")))
    return entradas


def vista(sesion: Sesion, caso_id: int, conn=None) -> Seguimiento:
    conn = _conn(conn)
    caso = _caso_de(conn, sesion, caso_id)
    principal_id = _principal_id(conn, caso)
    if principal_id != caso_id:
        return Seguimiento(caso=caso, principal_id=principal_id)
    pasos = [Paso(id=p["id"], texto=p["texto"], hecho=bool(p["hecho"]), hecho_por=p["hecho_por"],
                  hecho_en=p["hecho_en"], origen=p["origen"]) for p in db.pasos(conn, caso_id)]
    return Seguimiento(caso=caso, principal_id=principal_id, pasos=pasos,
                       involucrados=_involucrados(conn, caso), entradas=_entradas(conn, caso_id))


# ---------------------------------------------------------------- plan

def _caso_con_plan_editable(conn, sesion: Sesion, caso_id: int) -> Caso:
    caso = _caso_de(conn, sesion, caso_id)
    if _principal_id(conn, caso) != caso_id:
        raise NoEditable("El plan de este reporte se sigue en el caso principal de su grupo.")
    if caso.estado is EstadoCaso.CERRADO:
        raise NoEditable("El caso está cerrado: su plan ya no se edita.")
    if caso.estado not in PLAN_EDITABLE:
        raise NoEditable("El caso todavía no tiene dictamen: el plan se arma cuando se analiza.")
    return caso


def _texto_paso(texto: str) -> str:
    texto = " ".join((texto or "").split())
    if not texto:
        raise DatoInvalido("Escribí el paso.")
    return texto


def _paso_de(conn, caso_id: int, paso_id: int) -> dict:
    p = db.paso(conn, caso_id, paso_id)
    if p is None:
        raise NoEncontrado(f"No existe el paso {paso_id} del caso {caso_id}")
    return p


def agregar_paso(sesion: Sesion, caso_id: int, texto: str, conn=None) -> int:
    conn = _conn(conn)
    _caso_con_plan_editable(conn, sesion, caso_id)
    texto = _texto_paso(texto)
    if len(db.pasos(conn, caso_id)) >= MAX_PASOS:
        raise DatoInvalido(f"El plan ya tiene {MAX_PASOS} pasos.")
    return db.agregar_paso(conn, caso_id, texto, sesion.email)


def editar_paso(sesion: Sesion, caso_id: int, paso_id: int, texto: str, conn=None) -> None:
    conn = _conn(conn)
    _caso_con_plan_editable(conn, sesion, caso_id)
    _paso_de(conn, caso_id, paso_id)
    db.editar_paso(conn, caso_id, paso_id, _texto_paso(texto))


def marcar_paso(sesion: Sesion, caso_id: int, paso_id: int, hecho: bool, conn=None) -> None:
    conn = _conn(conn)
    _caso_con_plan_editable(conn, sesion, caso_id)
    _paso_de(conn, caso_id, paso_id)
    db.marcar_paso(conn, caso_id, paso_id, hecho, sesion.email)


def quitar_paso(sesion: Sesion, caso_id: int, paso_id: int, conn=None) -> None:
    conn = _conn(conn)
    _caso_con_plan_editable(conn, sesion, caso_id)
    _paso_de(conn, caso_id, paso_id)
    db.quitar_paso(conn, caso_id, paso_id)


def mover_paso(sesion: Sesion, caso_id: int, paso_id: int, direccion: str, conn=None) -> None:
    """`direccion`: "arriba" o "abajo"."""
    if direccion not in ("arriba", "abajo"):
        raise DatoInvalido("Dirección inválida.")
    conn = _conn(conn)
    _caso_con_plan_editable(conn, sesion, caso_id)
    _paso_de(conn, caso_id, paso_id)
    db.mover_paso(conn, caso_id, paso_id, -1 if direccion == "arriba" else 1)


def generar_plan(sesion: Sesion, caso_id: int, modelo=None, conn=None) -> bool:
    """Para un caso sin plan (p. ej. analizado antes de este change): el Planificador lo arma ahora.
    Devuelve False si el caso ya tenía plan (no se pisa)."""
    conn = _conn(conn)
    caso = _caso_con_plan_editable(conn, sesion, caso_id)
    if db.pasos(conn, caso_id):
        return False
    dictamen = servicio.detalle_caso(sesion, caso_id, conn).dictamen
    # El thread_id del caso hace que el consumo aparezca en el panel (eliseo.consumo).
    pasos = planificador.armar_plan(caso, dictamen, modelo=modelo,
                                    config={"metadata": {"thread_id": f"caso:{caso_id}"}})
    return db.guardar_plan(conn, caso_id, pasos)


# ---------------------------------------------------------------- mensajes y cierre

def _texto_mensaje(texto: str, obligatorio: bool = True) -> str:
    texto = (texto or "").strip()
    if not texto and obligatorio:
        raise DatoInvalido("Escribí el mensaje.")
    if len(texto) > MAX_CARACTERES:
        raise DatoInvalido(f"El mensaje tiene {len(texto)} caracteres y el máximo es {MAX_CARACTERES}.")
    return texto


def _elegidos(todos: list[Involucrado], telefonos: list[str] | None) -> list[Involucrado]:
    """Todos si `telefonos` es None; si no, esos. Un teléfono que no es de un involucrado no existe."""
    if not todos:
        raise DatoInvalido("El caso no tiene vecinos con teléfono a quienes escribirles.")
    if telefonos is None:
        return todos
    pedidos = {t.strip() for t in telefonos if t and t.strip()}
    if not pedidos:
        raise DatoInvalido("Elegí al menos un vecino.")
    if pedidos - {i.telefono for i in todos}:
        raise NoEncontrado("No es un vecino de este caso")
    return [i for i in todos if i.telefono in pedidos]


def _caso_en_curso(conn, sesion: Sesion, caso_id: int) -> Caso:
    caso = _caso_de(conn, sesion, caso_id)
    if _principal_id(conn, caso) != caso_id:
        raise NoEditable("Este reporte se sigue en el caso principal de su grupo.")
    if caso.estado is EstadoCaso.CERRADO:
        raise NoEditable("El caso ya está cerrado.")
    if caso.estado not in EN_CURSO:
        raise NoEditable("El caso todavía no tiene una decisión: primero aprobalo, modificalo o rechazalo.")
    return caso


def _encolar(conn, caso_id: int, texto: str, elegidos: list[Involucrado], base: str) -> list[dict]:
    destinatarios = []
    for i in elegidos:
        clave = f"{base}:{i.telefono}"
        escritura.encolar_mensaje(conn, f"vecino:{i.telefono}",
                                  MensajeSaliente(texto=con_numero_de_caso(texto, i.caso_id), de_la_administracion=True),
                                  clave=clave)
        destinatarios.append({"nombre": i.nombre, "unidad": i.unidad, "telefono": i.telefono,
                              "caso_id": i.caso_id, "clave": clave})
    return destinatarios


def _lote(lote: str | None) -> str:
    return lote if lote and _LOTE.match(lote) else nuevo_lote()


def enviar_mensaje(sesion: Sesion, caso_id: int, texto: str, telefonos: list[str] | None = None,
                   lote: str | None = None, conn=None) -> list[Involucrado]:
    """Le escribe a los involucrados elegidos (todos con `telefonos=None`) y lo deja en el historial.
    Devuelve a quiénes. Repetir el mismo `lote` no manda ni registra de nuevo."""
    conn = _conn(conn)
    _caso_en_curso(conn, sesion, caso_id)
    texto = _texto_mensaje(texto)
    elegidos = _elegidos(_involucrados(conn, escritura.obtener_caso(conn, caso_id)), telefonos)
    base = f"caso:{caso_id}:mensaje:{_lote(lote)}"
    destinatarios = [{"nombre": i.nombre, "unidad": i.unidad, "telefono": i.telefono, "caso_id": i.caso_id,
                      "clave": f"{base}:{i.telefono}"} for i in elegidos]
    if db.registrar(conn, caso_id, "mensaje", sesion.email, texto, destinatarios, clave=base):
        _encolar(conn, caso_id, texto, elegidos, base)
        log.info("Caso %s: mensaje de %s a %d involucrados", caso_id, sesion.admin_id, len(elegidos))
    return elegidos


def cerrar(sesion: Sesion, caso_id: int, mensaje: str = "", telefonos: list[str] | None = None,
           lote: str | None = None, conn=None) -> Caso:
    """Cierra el caso porque el problema se solucionó: CERRADO para él y los reportes de su grupo, el
    grupo resuelto (un reporte nuevo abre otro caso) y, si hay `mensaje`, el aviso a los involucrados."""
    conn = _conn(conn)
    caso = _caso_en_curso(conn, sesion, caso_id)
    texto = _texto_mensaje(mensaje, obligatorio=False)
    elegidos = _elegidos(_involucrados(conn, caso), telefonos) if texto else []
    base = f"caso:{caso_id}:cierre:{_lote(lote)}"
    destinatarios = _encolar(conn, caso_id, texto, elegidos, base) if texto else []
    for adherente, _tel in adherentes(conn, caso):
        if EstadoCaso.CERRADO in TRANSICIONES[adherente.estado]:
            escritura.cambiar_estado(conn, adherente.caso_id, EstadoCaso.CERRADO)
    cerrado = escritura.cambiar_estado(conn, caso_id, EstadoCaso.CERRADO)
    if caso.grupo_id is not None:
        grupos_db.resolver(conn, caso.grupo_id)
    db.registrar(conn, caso_id, "cierre", sesion.email, texto or None, destinatarios, clave=base)
    log.info("Caso %s cerrado por %s", caso_id, sesion.admin_id)
    return cerrado
