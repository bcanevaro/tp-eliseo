"""Ejecución de lo que aprueba el administrador y avisos a la administración (spec ejecucion).

Es código, sin LLM: son las únicas acciones irreversibles del sistema, así que ninguna depende
de lo que escriba un modelo. Todo lo que sale hacia una persona pasa por la outbox con una
clave de idempotencia; el proceso del bot la vacía con `enviar_pendientes`.

    ejecucion        caso aprobado → mensaje al vecino + pedido + precedente + APROBADO
    rechazo          caso rechazado → mensaje manual (si lo hay) + RECHAZADO
    avisar_urgencia  bandeja + aviso inmediato al chat de la administración
    derivar_sin_fuente, hablar_con_admin   bandeja del panel
"""
import logging
import re
from typing import Callable

from eliseo import agrupador, config, textos
from eliseo.agentes.mediador import precedentes
from eliseo.plataforma import escritura, grupos, lectura
from eliseo.plataforma.db import get_conn
from eliseo.schemas import Caso, DecisionAdmin, Dictamen, EstadoCaso, MensajeSaliente

log = logging.getLogger(__name__)


def con_fuentes(texto: str, refs: list[str]) -> str:
    return f"{texto}\n\nFuente: {', '.join(refs)}" if refs else texto


def con_numero_de_caso(texto: str, caso_id: int) -> str:
    """El vecino siempre recibe el número de su reclamo, aunque el administrador lo haya borrado al editar."""
    return texto if re.search(rf"#\s*{caso_id}\b", texto) else f"Reclamo #{caso_id}: {texto}"


def mensaje_aprobado(caso: Caso, dictamen: Dictamen, mensaje_final: str | None) -> str:
    """Exactamente lo que recibe el vecino al aprobar (lo usa también la confirmación del panel)."""
    texto = con_numero_de_caso(mensaje_final or dictamen.mensaje_vecino, caso.caso_id)
    return con_fuentes(texto, sorted(dictamen.todas_las_citas()))


def tipo_pedido(dictamen: Dictamen) -> str:
    return "inspeccion" if dictamen.recomendacion.tipo == "inspeccion" else "trabajo"


def _precedente(conn, caso: Caso, dictamen: Dictamen, dictamen_id: int, admin_id: str, modificado: bool) -> str:
    rec = dictamen.recomendacion
    if rec.tipo == "asignar":
        h = next(h for h in dictamen.hipotesis if h.id == rec.hipotesis)
        responsable, resolucion = h.responsable, f"{h.descripcion}. {rec.accion}"
    else:
        responsable, resolucion = "a determinar", f"Se ordenó inspección: {rec.accion}"
    citas = sorted(dictamen.todas_las_citas())
    if citas:
        resolucion += f" ({', '.join(citas)})"
    columna = caso.unidad_id[-1]
    prec_id, _ = escritura.crear_precedente(
        conn, consorcio_id=caso.consorcio_id, unidad_id=caso.unidad_id, tipo=precedentes.tipo_reclamo(caso),
        ubicacion=f"columna {columna}, {caso.reclamo.ambiente}" if caso.reclamo.ambiente else f"columna {columna}",
        descripcion=f"{caso.reclamo.descripcion} ({caso.reclamo.ambiente or 'ambiente sin indicar'})",
        resolucion=resolucion, responsable=responsable, caso_id=caso.caso_id, dictamen_id=dictamen_id,
        procedencia=f"caso {caso.caso_id}, dictamen {dictamen_id}, "
                    f"{'modificado y aprobado' if modificado else 'aprobado'} por {admin_id}",
    )
    # SQLite es la verdad; la copia en Pinecone es best effort y no bloquea la aprobación (design D9).
    precedentes.indexar(conn, caso.consorcio_id, prec_id)
    return prec_id


def ejecucion(state: dict) -> dict:
    """Corre solo después de APROBAR o MODIFICAR. Reintentarla no duplica nada: cada acción
    lleva el id del dictamen como clave."""
    conn, caso, decision = get_conn(), state["caso"], state["decision"]
    dictamen, dictamen_id = state["dictamen"], state["dictamen_id"]

    escritura.encolar_mensaje(conn, f"vecino:{state['telefono']}",
                              MensajeSaliente(texto=mensaje_aprobado(caso, dictamen, decision.mensaje_final)),
                              clave=f"dictamen:{dictamen_id}:vecino")
    escritura.crear_pedido(conn, caso.caso_id, dictamen_id, tipo_pedido(dictamen), dictamen.recomendacion.accion)
    _precedente(conn, caso, dictamen, dictamen_id, decision.admin_id, decision.mensaje_final is not None)

    actual = escritura.obtener_caso(conn, caso.caso_id)
    if actual.estado is EstadoCaso.PENDIENTE_APROBACION:
        actual = escritura.cambiar_estado(conn, caso.caso_id, EstadoCaso.APROBADO)
    for adherente in adherentes(conn, actual):
        aprobar_adherente(conn, adherente, dictamen, dictamen_id, decision)
    return {"caso": actual}


def rechazo(state: dict) -> dict:
    """El rechazo no se convierte en precedente; el motivo ya quedó en la decisión."""
    conn, caso, decision = get_conn(), state["caso"], state["decision"]
    if decision.mensaje_final:
        escritura.encolar_mensaje(conn, f"vecino:{state['telefono']}",
                                  MensajeSaliente(texto=con_numero_de_caso(decision.mensaje_final, caso.caso_id),
                                                  de_la_administracion=True),
                                  clave=f"dictamen:{state['dictamen_id']}:rechazo")
    actual = escritura.obtener_caso(conn, caso.caso_id)
    if actual.estado is EstadoCaso.PENDIENTE_APROBACION:
        actual = escritura.cambiar_estado(conn, caso.caso_id, EstadoCaso.RECHAZADO)
    for adherente, telefono in adherentes(conn, actual):
        if decision.mensaje_final and telefono:
            escritura.encolar_mensaje(conn, f"vecino:{telefono}",
                                      MensajeSaliente(texto=con_numero_de_caso(decision.mensaje_final, adherente.caso_id),
                                                      de_la_administracion=True),
                                      clave=f"dictamen:{state['dictamen_id']}:rechazo:{adherente.caso_id}")
        if adherente.estado is EstadoCaso.AGRUPADO:
            escritura.cambiar_estado(conn, adherente.caso_id, EstadoCaso.RECHAZADO)
    if actual.grupo_id is not None:
        # Un reporte nuevo del mismo problema abre un caso nuevo, no se suma a uno rechazado.
        grupos.resolver(conn, actual.grupo_id)
    return {"caso": actual}


# ---------------------------------------------------------------- grupos (spec agrupamiento)

def adherentes(conn, principal: Caso) -> list[tuple[Caso, str | None]]:
    """Los casos agrupados con el principal (sin él), con el teléfono de quien reportó cada uno."""
    if principal.grupo_id is None:
        return []
    salida = []
    for m in grupos.miembros(conn, principal.grupo_id):
        if m["ref_tipo"] == "caso" and m["ref_id"] != principal.caso_id:
            salida.append((escritura.obtener_caso(conn, m["ref_id"]), m["telefono"]))
    return salida


def aprobar_adherente(conn, adherente: tuple[Caso, str | None], dictamen: Dictamen, dictamen_id: int,
                      decision: DecisionAdmin) -> None:
    """El mensaje aprobado del principal, con el número de caso del adherente. La clave incluye al
    caso: reintentar no duplica y un adherente que llega después recibe el suyo (design D7)."""
    caso, telefono = adherente
    if telefono:
        escritura.encolar_mensaje(conn, f"vecino:{telefono}",
                                  MensajeSaliente(texto=mensaje_aprobado(caso, dictamen, decision.mensaje_final)),
                                  clave=f"dictamen:{dictamen_id}:vecino:{caso.caso_id}")
    if caso.estado is EstadoCaso.AGRUPADO:
        escritura.cambiar_estado(conn, caso.caso_id, EstadoCaso.APROBADO)


def decision_aprobada(conn, caso_id: int) -> tuple[Dictamen, int, DecisionAdmin] | None:
    """El último dictamen aprobado (o modificado) de un caso, con su decisión, si lo hay."""
    f = conn.execute(
        """SELECT d.dictamen_id, d.dictamen_json, x.accion, x.admin_id, x.mensaje_final, x.motivo
           FROM decisiones x JOIN dictamenes d USING (dictamen_id)
           WHERE x.caso_id = ? AND x.accion IN ('APROBAR', 'MODIFICAR') ORDER BY x.id DESC LIMIT 1""",
        (caso_id,)).fetchone()
    if not f:
        return None
    decision = DecisionAdmin(accion=f["accion"], admin_id=f["admin_id"], mensaje_final=f["mensaje_final"],
                             motivo=f["motivo"])
    return Dictamen.model_validate_json(f["dictamen_json"]), f["dictamen_id"], decision


def _agrupar_derivacion(conn, tipo: str, der_id: int, ident, texto: str) -> bool:
    """Suma una urgencia o una consulta sin fuente a su grupo, o abre uno. True si se sumó a uno
    que ya existía. Con el Agrupador apagado no hace nada."""
    if not config.agrupador_activo():
        return False
    decision, candidatos = agrupador.decidir(conn, ident.consorcio_id, tipo, texto)
    _, sumado = agrupador.registrar(conn, consorcio_id=ident.consorcio_id, tipo=tipo, ref_tipo="derivacion",
                                    ref_id=der_id, texto=texto, telefono=ident.telefono, decision=decision,
                                    candidatos=candidatos)
    return sumado


# ---------------------------------------------------------------- derivaciones (rama de conversación)

def avisar_urgencia(state: dict) -> dict:
    """La respuesta al vecino con el teléfono de emergencias sale siempre; si la urgencia es la
    misma que una abierta (spec agrupamiento), se suma a ella sin un aviso nuevo al administrador."""
    ident, conn = state["identidad"], get_conn()
    texto = state["mensaje"].texto
    tel = lectura.consorcio(conn, ident.consorcio_id)["telefono_emergencias"]
    salidas = [MensajeSaliente(texto=textos.URGENCIA.format(telefono_emergencias=tel))]
    der_id = escritura.crear_derivacion(conn, "urgencia", texto, consorcio_id=ident.consorcio_id,
                                        unidad_id=ident.unidad_id, telefono=ident.telefono)
    try:
        sumada = _agrupar_derivacion(conn, "urgencia", der_id, ident, texto)
    except Exception:  # ante cualquier falla, se avisa: es preferible un aviso de más (design D5)
        log.exception("No se pudo agrupar la urgencia %s", der_id)
        sumada = False
    if not sumada:
        escritura.encolar_mensaje(conn, f"admin:{ident.consorcio_id}",
                                  MensajeSaliente(texto=f"🚨 URGENCIA en {ident.unidad} ({ident.nombre}, {ident.telefono}): {texto}"),
                                  clave=f"urgencia:{der_id}")
    return {"salidas": salidas}


def derivar_sin_fuente(state: dict) -> dict:
    ident, conn = state["identidad"], get_conn()
    texto = state["mensaje"].texto
    der_id = escritura.crear_derivacion(conn, "sin_fuente", texto, consorcio_id=ident.consorcio_id,
                                        unidad_id=ident.unidad_id, telefono=ident.telefono,
                                        detalle={"verificacion": state.get("verificacion_consulta")})
    try:
        _agrupar_derivacion(conn, "sin_fuente", der_id, ident, texto)
    except Exception:
        log.exception("No se pudo agrupar la consulta %s", der_id)
    return {"salidas": [MensajeSaliente(texto=textos.DERIVADO_SIN_FUENTE)]}


def abrir_pedido_hablar(state: dict, **detalle) -> bool:
    """Abre un pedido de hablar con la administración con el mensaje del vecino, o no hace nada si ya
    tiene uno abierto (un solo pedido por vecino). Devuelve True si lo abrió.

    La charla reciente va con el pedido: la administración ve de qué venía hablando antes de escribirle.
    El pedido mismo y lo que sigue se anotan en el chat del pedido (eliseo/atencion.py)."""
    ident, conn = state["identidad"], get_conn()
    if any(d["tipo"] == "hablar_con_admin" and "convivencia" not in (d["detalle_json"] or "")
           for d in lectura.derivaciones_pendientes(conn, ident)):
        return False
    escritura.crear_derivacion(conn, "hablar_con_admin", state["mensaje"].texto, consorcio_id=ident.consorcio_id,
                               unidad_id=ident.unidad_id, telefono=ident.telefono,
                               detalle={"conversacion": list(state.get("historial") or []), **detalle})
    return True


def hablar_con_admin(state: dict) -> dict:
    # Tocar el botón otra vez no abre otro pedido mientras el anterior sigue sin respuesta.
    texto = textos.DERIVADO_HABLAR if abrir_pedido_hablar(state) else textos.YA_DERIVADO_HABLAR
    return {"salidas": [MensajeSaliente(texto=texto)]}


# ---------------------------------------------------------------- envío de la outbox (lo llama el bot)

def chat_de_destino(conn, destino: str) -> str | None:
    """'vecino:<telefono>' → chat de Telegram vinculado; 'admin:<consorcio>' → el chat de avisos de la
    administración de ese consorcio (spec canal-administracion), o None si no lo vinculó."""
    tipo, _, valor = destino.partition(":")
    if tipo == "vecino":
        return lectura.chat_de_telefono(conn, valor)
    if tipo == "admin":
        fila = conn.execute(
            """SELECT a.chat_avisos_id FROM consorcios c JOIN administraciones a USING (administracion_id)
               WHERE c.consorcio_id = ?""", (valor,)).fetchone()
        return fila["chat_avisos_id"] if fila else None
    return None


def enviar_pendientes(enviar: Callable[[str, MensajeSaliente], None], conn=None) -> int:
    """Manda los mensajes pendientes con `enviar(chat_id, mensaje)` y los marca enviados.
    Los que no tienen chat (vecino sin vincular, admin sin configurar) quedan pendientes."""
    conn = conn or get_conn()
    enviados = 0
    for outbox_id, destino, mensaje in escritura.outbox_pendientes(conn):
        chat = chat_de_destino(conn, destino)
        if not chat:
            continue
        try:
            enviar(chat, mensaje)
        except Exception:  # se reintenta en la próxima pasada
            log.exception("No se pudo enviar el mensaje %s a %s", outbox_id, destino)
            continue
        escritura.marcar_enviado(conn, outbox_id)
        enviados += 1
    return enviados
