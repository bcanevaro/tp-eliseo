"""Stubs determinísticos de los nodos reemplazables (spec grafo-orquestacion, "Nodos reemplazables").

Ninguno usa un LLM: sirven para que el grafo corra de punta a punta desde el día uno y como
ejemplo del contrato de cada nodo. Cada integrante reemplaza los suyos en `nodos.py`:

    canal-telegram-intake   → intake, completar_datos
    agente-documental       → documental, verificar_consulta, responder_reglamento, documental_caso
    agente-gastos           → gastos, responder_gastos
    flujo-reclamo-mediador  → precedentes, mediador, verificar_dictamen
    panel-admin-ejecucion   → avisar_urgencia, derivar_sin_fuente, hablar_con_admin, ejecucion, rechazo

Contrato de todos los nodos: reciben el estado (EstadoConversacion o EstadoGrafoCaso) y devuelven
un dict con las claves que actualizan. Los mensajes al vecino del turno van en "salidas".
"""
import re

from eliseo import convivencia, proveedores, textos, verificador
from eliseo.corpus import cargar_corpus
from eliseo.formato import nombre_periodo, normalizar, pesos
from eliseo.plataforma import escritura, lectura
from eliseo.plataforma.db import get_conn
from eliseo.schemas import (
    CampoReclamo,
    Caso,
    Cita,
    EstadoCaso,
    Intent,
    LineaGasto,
    MensajeSaliente,
    PedidoProveedor,
    QuejaConvivencia,
    ReclamoBorrador,
    RespuestaDocumental,
    RespuestaGastos,
    RespuestaVecino,
    ResultadoIntake,
)

# ---------------------------------------------------------------- intake (canal-telegram-intake)

_URGENCIA = ["gas", "encerrad", "atrapad", "incendio", "fuego", "humo", "chispa", "electrocut", "inund"]
_RECLAMO = ["humedad", "filtra", "gotea", "goteo", "llueve", "perdida", "mancha", "rot", "romp", "no anda",
            "no funciona", "no prende", "no hay luz", "no hay agua", "se cayo", "grieta", "fisura", "tapad", "atasc",
            "quemad", "descompuest", "se corto", "corte de", "sin luz", "sin agua"]
_GASTOS = ["expensa", "pague", "pagar", "pago", "debo", "debe", "deuda", "gasto", "factura", "cuenta", "saldo",
           "cuanto se", "liquidacion", "subio"]
_REGLAMENTO = ["puedo", "se puede", "reglamento", "permit", "prohib", "toldo", "perro", "gato", "mascota",
               "obra", "horario", "pileta", "bicicleta", "ruido"]
# Reescritura de lenguaje vecinal a lenguaje de reglamento (el intake real la hace con el LLM).
_SINONIMOS = {"perro": "animales domesticos", "gato": "animales domesticos", "mascota": "animales domesticos",
              "toldo": "toldos fachada", "obra": "obras horario", "ruido": "ruidos molestos convivencia",
              "bicicleta": "bicicletas partes comunes"}
_AMBIENTES = ["baño", "cocina", "living", "comedor", "dormitorio", "habitacion", "balcon", "lavadero",
              "pasillo", "palier", "hall", "ascensor", "escalera", "terraza", "cochera", "entrada", "porton", "patio",
              "techo", "pared"]
# Charla sin pedido: el mensaje entero es un saludo, un agradecimiento, una despedida o un "ok".
_CHARLA = {
    "saludo": r"(hola|holis|buen dia|buenos dias|buenas|buenas tardes|buenas noches|que tal|como estas)",
    "gracias": r"((muchas|mil)?\s*gracias|genial,? gracias|gracias!*)",
    "despedida": r"(chau|adios|hasta luego|nos vemos|saludos)",
    "ok": r"(ok|okey|dale|perfecto|listo|bueno|joya|genial|de acuerdo|entendido|barbaro)",
}
# "¿A quién llamo?" por algo de su unidad (PROVEEDOR). Si habla de una parte común o de otra unidad,
# no es un proveedor que contrata él: es un reclamo (o hay dudas de quién paga), y se carga como tal.
_PIDE_PROVEEDOR = re.compile(
    r"\ba quien (puedo |podria |le |lo |tengo que )?(llamo|llamar|llamaria|contacto|contactar|aviso)\b|"
    r"\b(tenes|tienen|hay|me pasas|me pasan|me das|me dan|me recomenda\w*|necesito)\b.{0,30}"
    r"\b(telefono|numero|contacto)\b.{0,30}\b(plomero|gasista|electricista|cerrajero|tecnico|service|alguien)\b|"
    r"\b(telefono|numero|contacto) de(l)? (un |algun )?(plomero|gasista|electricista|cerrajero|tecnico|service)\b|"
    r"\b(algun|un) (plomero|gasista|electricista|cerrajero|tecnico) (que|para) (me )?(recomiend|pued|veng)")
_PARTE_COMUN = ["palier", "pasillo", "hall", "terraza", "ascensor", "montante", "columna", "sotano", "cochera",
                "escalera", "edificio", "consorcio", "de arriba", "de abajo", "del vecino", "otro departamento",
                "otra unidad", "viene de", "medianera", "fachada", "tanque", "bomba", "porton", "portero"]


def pide_proveedor(texto: str | None) -> bool:
    t = normalizar(texto or "")
    return bool(_PIDE_PROVEEDOR.search(t)) and not _tiene(t, _PARTE_COMUN)


_SEGUIMIENTO = ["cuando me", "me van a responder", "me van a contestar", "me responden", "me contestan",
                "novedades", "que paso con mi", "estado de mi", "como va mi", "como sigue mi", "alguna respuesta",
                "sigo esperando", "pregunta al admin", "preguntale al admin", "preguntale a la admin",
                "pregunta a la admin", "nadie me respond", "nadie me contest", "respuesta del reclamo"]
_SIN_FOTO = ["no tengo foto", "no tengo", "no puedo", "sin foto", "no tengo camara", normalizar(textos.BOTON_SIN_FOTO)]


def _tiene(texto: str, claves: list[str]) -> bool:
    return any(c in texto for c in claves)


def tipo_charla(texto: str) -> str | None:
    """'saludo', 'gracias', 'despedida' u 'ok' si el mensaje es solo eso; si no, None."""
    t = re.sub(r"[^\w\s,]", "", normalizar(texto)).strip(" ,")
    if not t or len(t.split()) > 5:
        return None
    for tipo, patron in _CHARLA.items():
        if re.fullmatch(rf"{patron}(\s*,?\s*(eliseo|che|todo bien|como va|como andas))?", t):
            return tipo
    return None


def _extraer_reclamo(texto_original: str, en_curso: ReclamoBorrador | None = None) -> ReclamoBorrador:
    """Lo que dice el mensaje del reclamo. Con un reclamo en curso, una respuesta corta se lee como
    respuesta a lo último que se preguntó ("mancha", "1 mes", "living", "no tengo")."""
    t = normalizar(texto_original)
    if t == normalizar(textos.BOTON_RECLAMO):
        return ReclamoBorrador()
    palabras = t.split()
    if en_curso is not None and not (en_curso.descripcion or en_curso.fotos):
        en_curso = None  # todavía no contó el problema: esto es la descripción, no una respuesta
    pendiente = en_curso.faltantes()[0] if en_curso and en_curso.faltantes() else None
    ambiente = next((a for a in _AMBIENTES if re.search(rf"\b{normalizar(a)}\b", t)), None)
    gotea = (True if re.search(r"\b(gotea|goteo|llueve|cae agua|chorrea)\b", t)
             else False if re.search(r"\b(mancha|no gotea|solo mancha)\b", t) else None)
    desde = re.search(r"\b(desde|hace|ayer|anoche|anteayer|semana|semanas|mes|meses|dias|ano|hoy|esta manana|"
                      r"lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b.*", t)
    desde_cuando = desde.group(0) if desde else None
    sin_foto = _tiene(t, _SIN_FOTO)
    corta = 0 < len(palabras) <= 5
    if pendiente is CampoReclamo.GOTEA and gotea is None and corta:
        gotea = True if re.match(r"(si|sip|gotea)\b", t) else False if re.match(r"(no|nop)\b", t) else None
    if pendiente is CampoReclamo.FOTO and corta and re.fullmatch(r"(no|nop|no,? no tengo|no puedo)", t):
        sin_foto = True
    if pendiente is CampoReclamo.DESDE_CUANDO and corta and (desde_cuando or re.search(r"\d|un |una ", t)):
        desde_cuando = texto_original.strip()
    if pendiente is CampoReclamo.AMBIENTE and not ambiente and corta:
        ambiente = texto_original.strip()
    # Una respuesta corta no es parte de la descripción del problema.
    descripcion = "" if en_curso and corta else texto_original.strip()
    return ReclamoBorrador(ambiente=ambiente, descripcion=descripcion, desde_cuando=desde_cuando, gotea=gotea,
                           sin_foto=sin_foto)


def _familia(texto: str) -> set[str]:
    """De qué se trata un problema, a grandes rasgos: los de agua (humedad, goteo, mancha…) son uno solo."""
    t = normalizar(texto)
    if ReclamoBorrador(descripcion=t).es_de_agua():
        return {"agua"}
    return {k for k in _RECLAMO if k in t}


def es_reclamo_distinto(texto: str, en_curso: ReclamoBorrador | None) -> bool:
    """El mensaje describe otro problema distinto del reclamo que se está cargando (p. ej. venía
    contando que no anda el portero y ahora cuenta una humedad en el palier)."""
    if not en_curso or not en_curso.descripcion or len(normalizar(texto).split()) < 4:
        return False
    nueva, vieja = _familia(texto), _familia(en_curso.descripcion)
    if not nueva or not vieja:
        return False
    if nueva != vieja:
        return True
    # Mismo tipo de problema pero en otro lugar ("y también hay humedad en el palier").
    ambiente = _extraer_reclamo(texto).ambiente
    return bool(ambiente and en_curso.ambiente and normalizar(ambiente) != normalizar(en_curso.ambiente)
                and len(normalizar(texto).split()) >= 5)


def intake(state: dict) -> dict:
    texto = state["mensaje"].texto
    t = normalizar(texto)
    en_curso: ReclamoBorrador | None = state.get("reclamo_en_curso")
    intents: list[Intent] = []
    tipo_convivencia = convivencia.detectar_tipo(texto) if t != normalizar(textos.BOTON_RECLAMO) else None
    charla = tipo_charla(texto)
    if _tiene(t, _SEGUIMIENTO):
        intents.append(Intent.SEGUIMIENTO)
    elif tipo_convivencia:
        intents.append(Intent.CONVIVENCIA)
    elif not en_curso and pide_proveedor(texto):
        intents.append(Intent.PROVEEDOR)
    elif t == normalizar(textos.BOTON_RECLAMO) or _tiene(t, _RECLAMO) or (en_curso and t and not charla):
        intents.append(Intent.RECLAMO)
    if t == normalizar(textos.BOTON_EXPENSAS) or _tiene(t, _GASTOS):
        intents.append(Intent.GASTOS)
    if (_tiene(t, _REGLAMENTO)
            and not {Intent.RECLAMO, Intent.CONVIVENCIA, Intent.SEGUIMIENTO, Intent.PROVEEDOR} & set(intents)):
        intents.append(Intent.REGLAMENTO)
    if not intents and state["mensaje"].adjuntos and en_curso:
        intents.append(Intent.RECLAMO)
    if not intents and charla:
        intents.append(Intent.CHARLA)
    if not intents:
        intents.append(Intent.UNKNOWN)

    distinto = Intent.RECLAMO in intents and es_reclamo_distinto(texto, en_curso)
    reescrita = " ".join(_SINONIMOS.get(p, p) for p in t.replace("?", " ").replace("¿", " ").split())
    resultado = ResultadoIntake(
        intent=intents[0],
        multi=intents[1:],
        urgencia=_tiene(t, _URGENCIA),
        pregunta_reescrita=reescrita,
        reclamo=_extraer_reclamo(texto, None if distinto else en_curso) if Intent.RECLAMO in intents else None,
        reclamo_distinto=distinto,
        convivencia=QuejaConvivencia(tipo=tipo_convivencia, descripcion=texto) if tipo_convivencia else None,
        proveedor=(PedidoProveedor(rubro=proveedores.rubro_en_texto(texto), descripcion=texto)
                   if Intent.PROVEEDOR in intents else None),
    )
    if resultado.reclamo:
        resultado.campos_faltantes = resultado.reclamo.faltantes()
    return {"intake": resultado}


def completar_datos(state: dict) -> dict:
    """Junta lo extraído con lo que ya había y pide, de a uno y con naturalidad, lo que falta.

    Si una pregunta ya se hizo y la respuesta no la completó, no se repite igual: lo que no es
    indispensable se saltea (foto, desde cuándo, si gotea) y el ambiente se toma tal como lo dijo."""
    intake = state["intake"]
    previo = state.get("reclamo_en_curso")
    if previo is not None and intake.reclamo_distinto:
        _guardar_incompleto(state, previo)
        previo = None
    nuevo = previo is None
    extraido = intake.reclamo or ReclamoBorrador()
    if normalizar(extraido.descripcion) == normalizar(textos.BOTON_RECLAMO):
        extraido = extraido.model_copy(update={"descripcion": ""})
    borrador = (previo or ReclamoBorrador()).completar(extraido)
    fotos = [a for a in state["mensaje"].adjuntos if a.tipo == "foto"]
    if fotos:
        borrador = borrador.completar(ReclamoBorrador(fotos=fotos))
    if not (borrador.descripcion or borrador.fotos):  # tocó «Hacer un reclamo»: primero, qué pasa
        return {"reclamo_en_curso": borrador, "salidas": [MensajeSaliente(texto=textos.PEDIR_PROBLEMA)]}
    faltan = borrador.faltantes()
    # Si contestó la pregunta con otra cosa que no aporta ningún dato, no se le repite igual.
    if faltan and previo is not None and previo.ultima_pregunta is faltan[0] and faltan == previo.faltantes():
        borrador = _saltear(borrador, faltan[0], state["mensaje"].texto)
        faltan = borrador.faltantes()
    if not faltan:
        return {"reclamo_en_curso": borrador}
    campo = faltan[0]
    borrador = borrador.model_copy(update={"ultima_pregunta": campo})
    pregunta = textos.PREGUNTAS_RECLAMO[campo.value]
    texto = f"{textos.ACUSE_RECLAMO} {pregunta}" if nuevo or not (previo.descripcion or previo.fotos) else pregunta
    botones = [textos.BOTON_SIN_FOTO] if campo is CampoReclamo.FOTO else []
    return {"reclamo_en_curso": borrador, "salidas": [MensajeSaliente(texto=texto, botones=botones)]}


def _guardar_incompleto(state: dict, borrador: ReclamoBorrador) -> None:
    """El vecino pasó a contar otro problema: lo que ya había contado del anterior no se pierde,
    queda registrado como INCOMPLETO para que lo vea la administración."""
    if not (borrador.descripcion or borrador.ambiente or borrador.fotos):
        return
    ident = state["identidad"]
    escritura.registrar_caso(get_conn(), Caso(consorcio_id=ident.consorcio_id, unidad_id=ident.unidad_id,
                                              reclamo=borrador, estado=EstadoCaso.INCOMPLETO))


def _saltear(borrador: ReclamoBorrador, campo: CampoReclamo, respuesta: str) -> ReclamoBorrador:
    if campo is CampoReclamo.AMBIENTE and respuesta.strip():
        return borrador.model_copy(update={"ambiente": respuesta.strip()[:80]})
    if campo is CampoReclamo.FOTO:
        return borrador.model_copy(update={"sin_foto": True})
    if campo is CampoReclamo.DESDE_CUANDO:
        return borrador.model_copy(update={"desde_cuando": respuesta.strip()[:80] or "sin dato"})
    if campo is CampoReclamo.GOTEA:
        return borrador.model_copy(update={"omitidos": [*borrador.omitidos, CampoReclamo.GOTEA]})
    return borrador


# ---------------------------------------------------------------- documental (agente-documental)

_STOP = set("de la el los las un una y o a en que por para con del al se mi me es lo le su sus como "
            "puedo puede tener poner hay quiero saber".split())


def _buscar(consorcio_id: str, consulta: str, k: int = 3) -> list:
    """Búsqueda léxica mínima sobre el corpus vigente (el real es híbrido con Pinecone)."""
    palabras = {p[:6] for p in normalizar(consulta).split() if len(p) > 3 and p not in _STOP}
    puntaje = []
    for doc in cargar_corpus(consorcio_id):
        texto = {p[:6] for p in normalizar(doc.titulo + " " + doc.texto).split()}
        score = len(palabras & texto)
        if score >= 2:
            puntaje.append((score, doc))
    return [d for _, d in sorted(puntaje, key=lambda x: -x[0])[:k]]


def _primera_oracion(texto: str) -> str:
    return texto.split(". ")[0].rstrip(".") + "."


def _citas_de(docs: list, consorcio_id: str) -> list[Cita]:
    corpus = cargar_corpus(consorcio_id)
    citas, vistos = [], set()
    for doc in docs:
        # Si un acta modifica el artículo, se cita también (o en su lugar, si lo reemplaza).
        refs = [] if doc.reemplazado_por else [doc.ref]
        refs += doc.modificado_por
        for ref in refs:
            if ref in vistos:
                continue
            vistos.add(ref)
            d = corpus.get(ref)
            citas.append(Cita(documento=d.tipo, referencia=ref, fragmento=_primera_oracion(d.texto)))
    return citas


def documental(state: dict) -> dict:
    ident = state["identidad"]
    consulta = state["intake"].pregunta_reescrita or state["mensaje"].texto
    docs = _buscar(ident.consorcio_id, consulta, k=1)
    citas = _citas_de(docs, ident.consorcio_id)
    respuesta = " ".join(f"{c.referencia}: {c.fragmento}" for c in citas)
    return {"documental": RespuestaDocumental(respuesta=respuesta[:600], citas=citas, suficiente=bool(citas))}


def verificar_consulta(state: dict) -> dict:
    doc = state["documental"]
    if not doc.suficiente or not doc.citas:
        return {"verificacion_consulta": {"ok": False, "fallas": [], "motivo": "sin evidencia"}}
    return {"verificacion_consulta": verificador.verificar_citas(state["identidad"].consorcio_id, doc.citas)}


def _con_fuentes(texto: str, refs: list[str]) -> str:
    return f"{texto}\n\nFuente: {', '.join(refs)}" if refs else texto


def responder_reglamento(state: dict) -> dict:
    doc = state["documental"]
    r = RespuestaVecino(respuesta=doc.respuesta, citas=doc.citas)
    return {"salidas": [MensajeSaliente(texto=_con_fuentes(r.respuesta, [c.referencia for c in r.citas]))]}


def documental_caso(state: dict) -> dict:
    caso = state["caso"]
    consulta = f"cañerías montantes uso exclusivo agua {caso.reclamo.descripcion}"
    docs = _buscar(caso.consorcio_id, consulta, k=3)
    # Actas posteriores que mencionan la misma instalación (p. ej. la montante de la columna).
    columna = caso.unidad_id[-1]
    docs += [a for a in cargar_corpus(caso.consorcio_id).actas() if f"columna {columna.lower()}" in normalizar(a.texto)]
    citas = _citas_de(docs, caso.consorcio_id)
    return {"documental": RespuestaDocumental(respuesta="", citas=citas, suficiente=bool(citas))}


# ---------------------------------------------------------------- gastos (agente-gastos)

def gastos(state: dict) -> dict:
    ident, conn = state["identidad"], get_conn()
    t = normalizar(state["mensaje"].texto)
    if _tiene(t, ["debo", "deuda", "saldo", "cuenta"]):
        cc = lectura.cuenta_corriente(conn, ident)
        ultimo = cc["movimientos"][-1]
        texto = f"El saldo de tu cuenta ({ident.unidad}) es {pesos(cc['saldo_deudor'])}."
        return {"gastos": RespuestaGastos(respuesta=texto, lineas=[
            LineaGasto(concepto=ultimo["concepto"], monto=ultimo["debe"] or ultimo["haber"], comprobante=ultimo["comprobante"])])}

    periodos = lectura.periodos_liquidados(conn, ident.consorcio_id)
    actual = lectura.liquidacion(conn, ident.consorcio_id, periodos[-1])
    if len(periodos) < 2:
        return {"gastos": RespuestaGastos(respuesta=f"Total de {nombre_periodo(periodos[-1])}: {pesos(actual['total'])}.",
                                          lineas=actual["lineas"])}
    previa = lectura.liquidacion(conn, ident.consorcio_id, periodos[-2])
    ya = {(l.concepto, l.monto) for l in previa["lineas"]}
    nuevas = [l for l in actual["lineas"] if (l.concepto, l.monto) not in ya]
    diferencia = actual["total"] - previa["total"]  # lo calcula código, no el LLM
    texto = (f"La expensa de {nombre_periodo(periodos[-1])} fue {pesos(actual['total'])}, "
             f"{pesos(diferencia)} más que {nombre_periodo(periodos[-2])}, por estos gastos:")
    return {"gastos": RespuestaGastos(respuesta=texto, lineas=nuevas)}


def responder_gastos(state: dict) -> dict:
    g = state["gastos"]
    lineas = [f"• {l.concepto}: {pesos(l.monto)}" + (f" ({l.comprobante})" if l.comprobante else " (sin comprobante cargado)")
              for l in g.lineas]
    return {"salidas": [MensajeSaliente(texto="\n".join([g.respuesta, *lineas]))]}


# ---------------------------------------------------------------- reclamo (flujo-reclamo-mediador)

def precedentes(state: dict) -> dict:
    caso = state["caso"]
    columna = f"columna {caso.unidad_id[-1]}"
    encontrados = [p for p in lectura.precedentes(get_conn(), caso.consorcio_id, tipo="filtracion")
                   if columna.lower() in (p["ubicacion"] or "").lower()]
    return {"precedentes": encontrados}


def mediador(state: dict) -> dict:
    # El modo sin LLM del Mediador real (eliseo/agentes/mediador/codigo.py) es este mismo stub.
    from eliseo.agentes.mediador.codigo import dictamen_codigo

    return {"dictamen": dictamen_codigo(state["caso"], state["documental"], state.get("precedentes", []))}


def verificar_dictamen(state: dict) -> dict:
    v = verificador.verificar_dictamen(state["caso"].consorcio_id, state["dictamen"])
    return {"verificacion": v, "vueltas": state.get("vueltas", 0) + (0 if v["ok"] else 1)}


# ---------------------------------------------------------------- panel y ejecución (panel-admin-ejecucion)

def avisar_urgencia(state: dict) -> dict:
    ident, conn = state["identidad"], get_conn()
    texto = state["mensaje"].texto
    escritura.crear_derivacion(conn, "urgencia", texto, consorcio_id=ident.consorcio_id,
                               unidad_id=ident.unidad_id, telefono=ident.telefono)
    escritura.encolar_mensaje(conn, f"admin:{ident.consorcio_id}",
                              MensajeSaliente(texto=f"URGENCIA {ident.unidad} ({ident.nombre}): {texto}"))
    tel = lectura.consorcio(conn, ident.consorcio_id)["telefono_emergencias"]
    return {"salidas": [MensajeSaliente(texto=textos.URGENCIA.format(telefono_emergencias=tel))]}


def derivar_sin_fuente(state: dict) -> dict:
    ident = state["identidad"]
    escritura.crear_derivacion(get_conn(), "sin_fuente", state["mensaje"].texto, consorcio_id=ident.consorcio_id,
                               unidad_id=ident.unidad_id, telefono=ident.telefono,
                               detalle={"verificacion": state.get("verificacion_consulta")})
    return {"salidas": [MensajeSaliente(texto=textos.DERIVADO_SIN_FUENTE)]}


def hablar_con_admin(state: dict) -> dict:
    ident, conn = state["identidad"], get_conn()
    # Tocar el botón otra vez no abre otro pedido mientras el anterior sigue sin respuesta.
    if any(d["tipo"] == "hablar_con_admin" and "convivencia" not in (d["detalle_json"] or "")
           for d in lectura.derivaciones_pendientes(conn, ident)):
        return {"salidas": [MensajeSaliente(texto=textos.YA_DERIVADO_HABLAR)]}
    # La charla reciente va con el pedido: la administración ve de qué venía hablando antes de escribirle.
    # El pedido mismo y lo que sigue se anotan en el chat del pedido (eliseo/atencion.py).
    conversacion = list(state.get("historial") or [])
    escritura.crear_derivacion(conn, "hablar_con_admin", state["mensaje"].texto, consorcio_id=ident.consorcio_id,
                               unidad_id=ident.unidad_id, telefono=ident.telefono,
                               detalle={"conversacion": conversacion})
    return {"salidas": [MensajeSaliente(texto=textos.DERIVADO_HABLAR)]}


def ejecucion(state: dict) -> dict:
    conn, caso, decision = get_conn(), state["caso"], state["decision"]
    dictamen_id = state["dictamen_id"]
    texto = decision.mensaje_final or state["dictamen"].mensaje_vecino
    refs = sorted(state["dictamen"].todas_las_citas())
    escritura.encolar_mensaje(conn, f"vecino:{state['telefono']}", MensajeSaliente(texto=_con_fuentes(texto, refs)),
                              clave=f"dictamen:{dictamen_id}:vecino")
    rec = state["dictamen"].recomendacion
    escritura.crear_pedido(conn, caso.caso_id, dictamen_id, "inspeccion" if rec.tipo == "inspeccion" else "trabajo", rec.accion)
    return {"caso": escritura.cambiar_estado(conn, caso.caso_id, EstadoCaso.APROBADO)}


def rechazo(state: dict) -> dict:
    conn, caso, decision = get_conn(), state["caso"], state["decision"]
    if decision.mensaje_final:
        escritura.encolar_mensaje(conn, f"vecino:{state['telefono']}",
                                  MensajeSaliente(texto=decision.mensaje_final, de_la_administracion=True),
                                  clave=f"dictamen:{state['dictamen_id']}:rechazo")
    return {"caso": escritura.cambiar_estado(conn, caso.caso_id, EstadoCaso.RECHAZADO)}
