"""Grafo de conversación: un hilo por vecino (spec grafo-orquestacion).

    inicio → identificar ─┬─ (sin identidad) ────────────────→ END
                          ├─ (riesgo de lastimarse) ─────────→ crisis → END (líneas de ayuda, sin LLM)
                          ├─ "Hablar con la administración" ─→ hablar_con_admin → END
                          ├─ (sin texto) ────────────────────→ saludar → END
                          └─ intake → despachar ─┬─ (urgencia) → avisar_urgencia ─┐
                                                 └────────────────────────────────┴→ fan-out por intent:
        REGLAMENTO → documental → verificar_consulta → responder_reglamento | derivar_sin_fuente
        GASTOS     → gastos → responder_gastos
        RECLAMO    → completar_datos → (completo) registrar_caso
        CONVIVENCIA → aviso_convivencia (aviso directo a la otra unidad, hasta 3; después, a la bandeja)
        SEGUIMIENTO → seguimiento (en qué están sus reclamos y pedidos)
        CHARLA     → charla (saludo, gracias, chau: se contesta corto y se retoma lo pendiente)
        PROVEEDOR  → proveedores ("¿a quién llamo?" por algo de su unidad: el teléfono del proveedor cargado)
        (inapropiado) → pedido_inapropiado (algo ilegal o para dañar a alguien: no se ayuda, nada más corre)
    Antes del intake, "Apruebo el presupuesto 3" → votar_presupuesto (botón de una votación, sin LLM).
    Antes del intake, "¿qué dice el REG-15?" → mostrar_referencia (el texto tal cual, sin LLM).
    Antes de todo, si la administración tomó la conversación (eliseo/atencion.py) → atencion_humana: el
    mensaje va al chat del pedido en la bandeja y el bot no contesta.
        UNKNOWN    → no_entendido (repregunta una vez; la segunda deriva)

El siguiente paso lo decide este workflow según el ResultadoIntake, nunca un LLM.
"""
import json
import logging
from datetime import datetime, timedelta, timezone

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from eliseo import agrupador, atencion, config, convivencia, ejecucion, presupuestos, proveedores, referencias, textos
from eliseo.corpus import cargar_corpus
from eliseo.intake import es_crisis_por_palabras, es_inapropiado_por_palabras
from eliseo.config import ttl_hilo_dias
from eliseo.formato import normalizar
from eliseo.grafo.estado import REINICIAR, EstadoConversacion
from eliseo.grafo.nodos import NODOS_CONVERSACION
from eliseo.plataforma import escritura, grupos, lectura
from eliseo.plataforma.db import get_conn
from eliseo.schemas import Caso, EstadoCaso, Intent, MensajeSaliente

log = logging.getLogger(__name__)

RAMA_POR_INTENT = {
    Intent.REGLAMENTO: "documental",
    Intent.GASTOS: "gastos",
    Intent.RECLAMO: "completar_datos",
    Intent.CONVIVENCIA: "aviso_convivencia",
    Intent.SEGUIMIENTO: "seguimiento",
    Intent.CHARLA: "charla",
    Intent.PROVEEDOR: "proveedores",
    Intent.UNKNOWN: "no_entendido",
}


# ------------------------------------------------------------------ nodos de código (bootstrap)

HISTORIAL_MAX = 10  # mensajes (del vecino y de Eliseo) que ve el intake
HISTORIAL_CARACTERES = 400
HISTORIAL_VIGENCIA = timedelta(hours=12)  # una charla vieja no es contexto de la de hoy


def _recortar(texto: str) -> str:
    texto = " ".join((texto or "").split())
    return texto if len(texto) <= HISTORIAL_CARACTERES else texto[:HISTORIAL_CARACTERES] + "…"


def inicio(state: EstadoConversacion) -> dict:
    """Limpia lo del turno anterior, aplica el TTL del hilo y suma el turno anterior al historial
    (lo que escribió el vecino y lo que le contestó Eliseo), que el intake usa como contexto."""
    ahora = datetime.now(timezone.utc)
    update = {"salidas": REINICIAR, "intake": None, "documental": None, "verificacion_consulta": None,
              "gastos": None, "casos_lanzados": [], "ultimo_mensaje": ahora}
    ultimo = state.get("ultimo_mensaje")
    historial = list(state.get("historial") or [])
    if ultimo and ahora - ultimo > timedelta(days=ttl_hilo_dias()):
        update |= {"reclamo_en_curso": None, "queja_en_curso": None, "no_entendidos_seguidos": 0}
    if ultimo and ahora - ultimo > HISTORIAL_VIGENCIA:
        historial = []
    else:
        anterior = state.get("mensaje_anterior")
        if anterior:
            historial.append({"de": "vecino", "texto": _recortar(anterior)})
        historial += [{"de": "eliseo", "texto": _recortar(s.texto)} for s in state.get("salidas") or []]
    texto = state["mensaje"].texto or ("(foto)" if state["mensaje"].adjuntos else "")
    return update | {"historial": historial[-HISTORIAL_MAX:], "mensaje_anterior": texto}


def identificar(state: EstadoConversacion) -> dict:
    """La identidad sale del teléfono registrado, nunca del texto (spec contratos-compartidos)."""
    conn, msg = get_conn(), state["mensaje"]
    if msg.telefono_compartido:
        # El canal solo completa telefono_compartido si el contacto es del propio usuario.
        escritura.vincular_canal(conn, msg.canal, msg.usuario_canal_id, msg.telefono_compartido, msg.chat_id)
    telefono = lectura.telefono_vinculado(conn, msg.canal, msg.usuario_canal_id)
    if telefono is None:
        return {"identidad": None, "salidas": [MensajeSaliente(texto=textos.PEDIR_CONTACTO, pedir_contacto=True)]}
    identidad = lectura.identidad_por_telefono(conn, telefono)
    if identidad is None:
        return {"identidad": None, "salidas": [MensajeSaliente(texto=textos.TELEFONO_NO_REGISTRADO)]}
    return {"identidad": identidad}


def saludar(state: EstadoConversacion) -> dict:
    i = state["identidad"]
    # Un solo bot para todas las administraciones: se presenta con la del vecino (spec canal-administracion).
    administracion = lectura.consorcio(get_conn(), i.consorcio_id)["administracion"]
    return {"salidas": [MensajeSaliente(texto=textos.SALUDO.format(nombre=i.nombre.split()[0], unidad=i.unidad,
                                                                   administracion=administracion),
                                        botones=textos.BOTONES_INICIO)]}


def pedir_consulta(state: EstadoConversacion) -> dict:
    return {"salidas": [MensajeSaliente(texto="Claro, ¿qué querés consultar del reglamento o de las actas?")]}


def despachar(state: EstadoConversacion) -> dict:
    """Lleva la cuenta de los no entendidos seguidos para la repregunta única. Si había una queja de
    convivencia esperando la unidad y el vecino cambió de tema, la queja se olvida."""
    intake = state["intake"]
    if intake.intent is Intent.UNKNOWN:
        return {}
    update = {"no_entendidos_seguidos": 0}
    if state.get("queja_en_curso") and not {Intent.CONVIVENCIA, Intent.CHARLA} & set(intake.intents()):
        update["queja_en_curso"] = None
    # Un "reclamo" a medio cargar que en realidad era esta queja de convivencia (p. ej. el vecino
    # empezó con «Hacer un reclamo» y contó que hay ruido): se descarta, no se le sigue preguntando.
    borrador = state.get("reclamo_en_curso")
    if (Intent.CONVIVENCIA in intake.intents() and Intent.RECLAMO not in intake.intents() and borrador
            and (not borrador.descripcion or convivencia.detectar_tipo(borrador.descripcion))):
        update["reclamo_en_curso"] = None
    return update


def aviso_convivencia(state: EstadoConversacion) -> dict:
    """Queja contra otra unidad por ruido, objetos en el pasillo, agua del balcón o la cochera
    (eliseo/convivencia.py): se le avisa directo a esa unidad o, pasado el tope, a la administración.
    Si no se sabe de qué unidad viene, se pregunta. La unidad puede llegar en partes ("cuarto piso" y
    después "del b"): mientras cada respuesta aporte algo se sigue preguntando (hasta 3 veces); si una
    respuesta no dice nada de la unidad, se deriva a la administración."""
    i, conn, msg = state["identidad"], get_conn(), state["mensaje"]
    intake = state.get("intake")
    pendiente = state.get("queja_en_curso")
    if intake is not None and intake.convivencia is not None and Intent.CONVIVENCIA in intake.intents():
        queja = intake.convivencia.model_copy(update={"descripcion": msg.texto or intake.convivencia.descripcion})
        if pendiente is not None and pendiente.tipo == queja.tipo:  # sigue la misma queja
            queja = pendiente.model_copy(update={"unidad": queja.unidad or pendiente.unidad})
        textos_unidad, nueva = [queja.unidad, msg.texto], pendiente is None
    elif pendiente is not None:
        queja, textos_unidad, nueva = pendiente, [msg.texto], False
    else:
        return {}
    unidad = convivencia.resolver_unidad(conn, i, *textos_unidad, piso=queja.piso, depto=queja.depto)
    if unidad is None:
        partes = [convivencia.piso_y_depto(t) for t in textos_unidad]
        piso = next((p for p, _ in partes if p is not None), queja.piso)
        depto = next((d for _, d in partes if d is not None), queja.depto)
        # Nombró a alguien que vive en más de una unidad (dos "Clara"): el nombre queda como dato.
        varias = max((len(convivencia.unidades_por_nombre(conn, i, t)) for t in textos_unidad), default=0) > 1
        nombre = next((t for t in textos_unidad if len(convivencia.unidades_por_nombre(conn, i, t)) > 1),
                      queja.nombre)
        aporta = (piso, depto) != (queja.piso, queja.depto) or (varias and nombre != queja.nombre)
        if not nueva and (not aporta or queja.preguntas >= 3):
            convivencia.derivar_sin_unidad(conn, i, queja.tipo, f"{queja.descripcion} / {msg.texto}")
            return {"queja_en_curso": None, "salidas": [MensajeSaliente(texto=convivencia.SIN_UNIDAD)]}
        queja = queja.model_copy(update={"piso": piso, "depto": depto, "preguntas": queja.preguntas + 1,
                                         "nombre": nombre})
        if queja.nombre and piso is not None:
            # Ya dijo el nombre y ahora el piso: si uno solo de ese nombre vive en ese piso, es esa unidad.
            unidad = convivencia.resolver_unidad(conn, i, queja.nombre, piso=piso, depto=depto)
            if unidad is not None:
                r = convivencia.registrar_queja(conn, i, unidad, queja.tipo, queja.descripcion)
                return {"queja_en_curso": None, "salidas": [MensajeSaliente(texto=r.respuesta)]}
        if varias and piso is None:
            return {"queja_en_curso": queja, "salidas": [MensajeSaliente(texto=convivencia.PEDIR_PISO_NOMBRE)]}
        unidad, pregunta = _preguntar_unidad(conn, i, queja)
        if unidad is None:
            return {"queja_en_curso": queja, "salidas": [pregunta]}
    r = convivencia.registrar_queja(conn, i, unidad, queja.tipo, queja.descripcion)
    return {"queja_en_curso": None, "salidas": [MensajeSaliente(texto=r.respuesta)]}


def _preguntar_unidad(conn, i, queja) -> tuple[dict | None, MensajeSaliente | None]:
    """Con lo que ya se sabe de la unidad, o la resuelve (el piso tiene una sola otra unidad) o arma
    la pregunta que falta: las unidades del piso como botones, o el piso y la letra."""
    if queja.piso is not None:
        opciones = convivencia.unidades_del_piso(conn, i, queja.piso)
        if len(opciones) == 1:
            return opciones[0], None
        if opciones:
            etiquetas = [u["unidad"] for u in opciones]
            lista = ", ".join(etiquetas[:-1]) + f" o {etiquetas[-1]}"
            piso = "la planta baja" if queja.piso == 0 else f"{queja.piso}° piso"
            texto = convivencia.PEDIR_DEPTO.format(piso=piso, opciones=f"¿{lista}?")
            return None, MensajeSaliente(texto=texto, botones=etiquetas[:6])
    if queja.preguntas <= 1:
        return None, MensajeSaliente(texto=convivencia.PEDIR_UNIDAD)
    return None, MensajeSaliente(texto=convivencia.REPREGUNTAR_UNIDAD)


def charla(state: EstadoConversacion) -> dict:
    """Saludo, gracias, chau u "ok": se contesta corto, como una persona. Si había algo a medio
    hacer (un reclamo o una queja esperando un dato), se retoma la pregunta pendiente."""
    from eliseo.grafo import stubs

    i, intake = state["identidad"], state["intake"]
    nombre = i.nombre.split()[0]
    tipo = stubs.tipo_charla(state["mensaje"].texto)
    borrador, queja = state.get("reclamo_en_curso"), state.get("queja_en_curso")
    pendiente = queja is not None or (borrador is not None and bool(borrador.faltantes()))
    if pendiente:
        # Algo quedó a medio hacer: un acuse corto y se retoma la pregunta.
        texto = {"saludo": f"¡Hola, {nombre}!", "gracias": "¡De nada!"}.get(tipo, "Perfecto.")
    elif tipo:
        texto = textos.CHARLA[tipo].format(nombre=nombre)   # con su nombre, siempre igual
    else:
        texto = intake.respuesta or textos.CHARLA["ok"]      # lo que las reglas no reconocen lo contesta el LLM
    botones: list[str] = []
    if queja is not None:
        texto = f"{texto} {convivencia.PEDIR_UNIDAD}"
    elif borrador is not None and borrador.faltantes():
        campo = borrador.faltantes()[0]
        texto = f"{texto} {textos.RETOMAR_RECLAMO} {textos.PREGUNTAS_RECLAMO[campo.value]}"
        botones = [textos.BOTON_SIN_FOTO] if campo.value == "foto" else []
    elif tipo == "saludo":
        botones = textos.BOTONES_INICIO
    return {"salidas": [MensajeSaliente(texto=texto, botones=botones)]}


_ESTADO_CASO = {
    "INCOMPLETO": "quedó sin terminar de cargar, pero la administración lo tiene",
    "REGISTRADO": "lo recibió la administración",
    "AGRUPADO": "la administración lo está revisando junto con los avisos de otros vecinos",
    "EN_ANALISIS": "la administración lo está revisando",
    "PENDIENTE_APROBACION": "está para que la administración decida qué hacer",
}
_DERIVACION = {
    "hablar_con_admin": "Tu pedido de hablar con la administración",
    "sin_fuente": "Tu consulta",
    "urgencia": "El aviso de urgencia",
    "no_entendido": "Tu mensaje",
}


def seguimiento(state: EstadoConversacion) -> dict:
    """"¿Cuándo me responden?": en qué están sus reclamos y pedidos abiertos, en criollo."""
    i, conn = state["identidad"], get_conn()
    casos = lectura.casos_abiertos(conn, i)[:3]
    derivaciones = lectura.derivaciones_pendientes(conn, i)[:3]
    if not casos and not derivaciones:
        return {"salidas": [MensajeSaliente(texto=textos.SEGUIMIENTO_SIN_NADA, botones=textos.BOTONES_INICIO)]}
    lineas = []
    for c in casos:
        reclamo = json.loads(c["reclamo_json"])
        sobre = _recortar(reclamo.get("descripcion") or reclamo.get("ambiente") or "")[:60]
        lineas.append(f"• Reclamo #{c['caso_id']}{f' ({sobre})' if sobre else ''}: {_ESTADO_CASO[c['estado']]}.")
    for d in derivaciones:
        if "convivencia" in (d["detalle_json"] or ""):
            lineas.append("• Tu queja de convivencia: la tiene la administración y todavía no respondió.")
        else:
            lineas.append(f"• {_DERIVACION.get(d['tipo'], 'Tu pedido')}: lo tiene la administración y todavía "
                          "no respondió.")
    intro = "Te cuento cómo viene lo tuyo:" if len(lineas) > 1 else "Te cuento:"
    return {"salidas": [MensajeSaliente(texto="\n".join([intro, *lineas, "", textos.SEGUIMIENTO_CIERRE]),
                                        botones=[textos.BOTON_HABLAR])]}


def proveedores_rama(state: EstadoConversacion) -> dict:
    """"Se me rompió el aire, ¿a quién llamo?": el contacto del proveedor del rubro que cargó la
    administración (el teléfono sale de la base, nunca del LLM). Algo del edificio, o con dudas de
    quién paga, no llega acá: el intake lo clasifica como RECLAMO."""
    i, intake = state["identidad"], state["intake"]
    pedido = intake.proveedor
    salida = proveedores.responder(get_conn(), i.consorcio_id, pedido.rubro if pedido else None,
                                   state["mensaje"].texto)
    return {"salidas": [salida]}


def votar_presupuesto(state: EstadoConversacion) -> dict:
    """El vecino tocó "Apruebo el presupuesto 3" (o "No apruebo…"): el voto de su unidad, sin LLM."""
    i, conn = state["identidad"], get_conn()
    numero, aprueba = presupuestos.voto_en_texto(state["mensaje"].texto)
    texto = presupuestos.votar(conn, i, numero, aprueba)
    return {"no_entendidos_seguidos": 0, "salidas": [MensajeSaliente(texto=texto)]}


def no_entendido(state: EstadoConversacion) -> dict:
    seguidos = state.get("no_entendidos_seguidos", 0) + 1
    if seguidos < 2:
        return {"no_entendidos_seguidos": seguidos,
                "salidas": [MensajeSaliente(texto=textos.REPREGUNTA, botones=textos.BOTONES_INICIO)]}
    i = state["identidad"]
    escritura.crear_derivacion(get_conn(), "no_entendido", state["mensaje"].texto, consorcio_id=i.consorcio_id,
                               unidad_id=i.unidad_id, telefono=i.telefono)
    return {"no_entendidos_seguidos": 0, "salidas": [MensajeSaliente(texto=textos.DERIVADO_NO_ENTENDIDO)]}


def registrar_caso(state: EstadoConversacion) -> dict:
    """Registra el reclamo. Si es la misma problemática que un reclamo común abierto (spec
    agrupamiento), queda AGRUPADO: no lanza su propio análisis y se resuelve con el principal."""
    i, conn = state["identidad"], get_conn()
    reclamo = state["reclamo_en_curso"]
    caso = Caso(consorcio_id=i.consorcio_id, unidad_id=i.unidad_id, reclamo=reclamo)
    caso = escritura.registrar_caso(conn, caso.transicionar(EstadoCaso.REGISTRADO))
    registrado = {"reclamo_en_curso": None, "casos_lanzados": [caso.caso_id],
                  "salidas": [MensajeSaliente(texto=textos.CASO_REGISTRADO.format(caso_id=caso.caso_id))]}
    if not config.agrupador_activo():
        return registrado
    try:
        texto = _resumen_reclamo(reclamo)
        decision, candidatos = agrupador.decidir(conn, i.consorcio_id, "reclamo", texto, reclamo)
        grupo_id, sumado = agrupador.registrar(conn, consorcio_id=i.consorcio_id, tipo="reclamo", ref_tipo="caso",
                                               ref_id=caso.caso_id, texto=texto, telefono=i.telefono,
                                               decision=decision, candidatos=candidatos)
    except Exception:  # sin agrupamiento, el reclamo sigue su camino de siempre
        log.exception("No se pudo agrupar el caso %s", caso.caso_id)
        return registrado
    if not sumado:
        return registrado
    caso = escritura.cambiar_estado(conn, caso.caso_id, EstadoCaso.AGRUPADO)
    caso = caso.model_copy(update={"grupo_id": grupo_id})
    principal = grupos.miembros(conn, grupo_id)[0]
    aprobado = ejecucion.decision_aprobada(conn, principal["ref_id"])
    if aprobado is not None:
        # El principal ya se aprobó: el vecino recibe esa respuesta con su número de caso.
        ejecucion.aprobar_adherente(conn, (caso, i.telefono), *aprobado)
    return {"reclamo_en_curso": None, "casos_lanzados": [],
            "salidas": [MensajeSaliente(texto=textos.CASO_AGRUPADO.format(caso_id=caso.caso_id))]}


def _resumen_reclamo(reclamo) -> str:
    """Lo que ve el Agrupador como resumen del grupo: la descripción y dónde."""
    return f"{reclamo.descripcion} ({reclamo.ambiente})" if reclamo.ambiente else reclamo.descripcion


# ------------------------------------------------------------------ ruteo

def atencion_humana(state: EstadoConversacion) -> dict:
    """La administración está atendiendo al vecino: su mensaje va al chat del pedido, se avisa a la
    administración y el bot no contesta (la respuesta la escribe una persona desde el panel)."""
    i, conn, msg = state["identidad"], get_conn(), state["mensaje"]
    derivacion = atencion.conversacion_atendida(conn, i)
    if derivacion is not None:
        texto = msg.texto or ("(mandó una foto)" if msg.adjuntos else "")
        if texto:
            atencion.recibir(conn, i, derivacion, texto)
    return {"no_entendidos_seguidos": 0}


def mostrar_referencia(state: EstadoConversacion) -> dict:
    """El vecino pide ver una fuente: el texto del artículo o del acta, tal como está en el corpus."""
    i = state["identidad"]
    refs = _referencias_pedidas(state)
    return {"no_entendidos_seguidos": 0,
            "salidas": [MensajeSaliente(texto=referencias.mostrar(cargar_corpus(i.consorcio_id), refs))]}


def crisis(state: EstadoConversacion) -> dict:
    """La persona dice que se quiere lastimar: las líneas de ayuda antes que cualquier otra cosa. No se
    registra nada ni se le avisa a la administración (no es un tema del edificio y es información
    sensible); si una persona de la administración está atendiendo la conversación, el mensaje le llega
    igual a su chat, como siempre."""
    atencion_humana(state)
    return {"no_entendidos_seguidos": 0, "salidas": [MensajeSaliente(texto=textos.CRISIS)]}


def pedido_inapropiado(state: EstadoConversacion) -> dict:
    """Algo ilegal o para dañar a alguien: no se responde (ni con el reglamento) y se da el 911. Si
    además parece una urgencia (habla de un cadáver o de lastimar a alguien), se avisa a la
    administración como cualquier urgencia, pero al vecino solo le llega la negativa."""
    if state["intake"].urgencia:
        from eliseo.grafo.nodos import NODOS_CONVERSACION

        NODOS_CONVERSACION["avisar_urgencia"](state)
    return {"salidas": [MensajeSaliente(texto=textos.PEDIDO_INAPROPIADO)]}


def _referencias_pedidas(state: EstadoConversacion) -> list[str]:
    citadas = referencias.citadas_en([h["texto"] for h in state.get("historial") or [] if h["de"] == "eliseo"])
    return referencias.pedidas(state["mensaje"].texto, citadas)


def _despues_de_identificar(state: EstadoConversacion) -> str:
    if state.get("identidad") is None:
        return END
    msg = state["mensaje"]
    t = normalizar(msg.texto)
    if es_crisis_por_palabras(msg.texto):
        return "crisis"
    if (t or msg.adjuntos) and atencion.conversacion_atendida(get_conn(), state["identidad"]):
        return "atencion_humana"
    if t == normalizar(textos.BOTON_HABLAR):
        return "hablar_con_admin"
    if t == normalizar(textos.BOTON_REGLAMENTO):
        return "pedir_consulta"
    if presupuestos.voto_en_texto(msg.texto) is not None:
        return "votar_presupuesto"
    if not t and not msg.adjuntos:
        return "saludar"
    queja = state.get("queja_en_curso")
    if queja and (len(t.split()) <= 8 and convivencia.menciona_unidad(msg.texto)
                  or convivencia.resolver_unidad(get_conn(), state["identidad"], msg.texto, piso=queja.piso,
                                                 depto=queja.depto)):
        return "aviso_convivencia"  # la respuesta a "¿De qué unidad viene?" (o una parte: "cuarto piso")
    if _referencias_pedidas(state) and not es_inapropiado_por_palabras(msg.texto):
        return "mostrar_referencia"
    return "intake"


def _fan_out(state: EstadoConversacion):
    intents = state["intake"].intents()
    if state["intake"].urgencia:
        # La urgencia ya se respondió y la atiende la administración: no se repregunta ni se
        # piden los datos del reclamo (ambiente, foto…) a alguien que está en una emergencia.
        intents = [i for i in intents if i not in (Intent.UNKNOWN, Intent.RECLAMO, Intent.CONVIVENCIA)]
        if not intents:
            return END
    return [Send(RAMA_POR_INTENT[i], state) for i in intents]


def _despues_de_despachar(state: EstadoConversacion):
    intake = state["intake"]
    if intake.inapropiado:
        return "pedido_inapropiado"
    if intake.urgencia:
        return "avisar_urgencia"
    if state.get("queja_en_curso") and intake.intents() == [Intent.UNKNOWN]:
        return "aviso_convivencia"  # no entendí la unidad que dijo: se deriva en vez de repreguntar
    return _fan_out(state)


def _despues_de_verificar(state: EstadoConversacion) -> str:
    return "responder_reglamento" if state["verificacion_consulta"]["ok"] else "derivar_sin_fuente"


def _despues_de_completar(state: EstadoConversacion) -> str:
    borrador = state.get("reclamo_en_curso")
    listo = borrador and (borrador.descripcion or borrador.fotos) and not borrador.faltantes()
    return "registrar_caso" if listo else END


# ------------------------------------------------------------------ armado

def construir(checkpointer=None, nodos: dict | None = None):
    n = {**NODOS_CONVERSACION, **(nodos or {})}
    g = StateGraph(EstadoConversacion)
    for nombre, fn in [("inicio", inicio), ("identificar", identificar), ("saludar", saludar),
                       ("pedir_consulta", pedir_consulta), ("despachar", despachar),
                       ("no_entendido", no_entendido), ("registrar_caso", registrar_caso),
                       ("aviso_convivencia", aviso_convivencia), ("charla", charla),
                       ("seguimiento", seguimiento), ("mostrar_referencia", mostrar_referencia),
                       ("proveedores", proveedores_rama), ("votar_presupuesto", votar_presupuesto),
                       ("atencion_humana", atencion_humana), ("crisis", crisis),
                       ("pedido_inapropiado", pedido_inapropiado)]:
        g.add_node(nombre, fn)
    for nombre, fn in n.items():
        g.add_node(nombre, fn)

    ramas = list(RAMA_POR_INTENT.values())
    g.add_edge(START, "inicio")
    g.add_edge("inicio", "identificar")
    g.add_conditional_edges("identificar", _despues_de_identificar,
                            ["hablar_con_admin", "pedir_consulta", "saludar", "aviso_convivencia", "mostrar_referencia",
                             "atencion_humana", "votar_presupuesto", "crisis", "intake", END])
    g.add_edge("intake", "despachar")
    g.add_conditional_edges("despachar", _despues_de_despachar, ["avisar_urgencia", "pedido_inapropiado", *ramas])
    g.add_conditional_edges("avisar_urgencia", _fan_out, [*ramas, END])
    g.add_edge("documental", "verificar_consulta")
    g.add_conditional_edges("verificar_consulta", _despues_de_verificar, ["responder_reglamento", "derivar_sin_fuente"])
    g.add_edge("gastos", "responder_gastos")
    g.add_conditional_edges("completar_datos", _despues_de_completar, ["registrar_caso", END])
    for fin in ["responder_reglamento", "derivar_sin_fuente", "responder_gastos", "registrar_caso",
                "no_entendido", "saludar", "pedir_consulta", "hablar_con_admin", "aviso_convivencia",
                "charla", "seguimiento", "mostrar_referencia", "pedido_inapropiado", "atencion_humana",
                "proveedores", "votar_presupuesto", "crisis"]:
        g.add_edge(fin, END)
    return g.compile(checkpointer=checkpointer)
