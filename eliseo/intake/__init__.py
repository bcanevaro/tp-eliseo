"""Intake + Router (spec intake-router): un único LLM step con structured output.

No tiene tools ni permisos y no elige el siguiente nodo: devuelve un `ResultadoIntake` y el
workflow (conversacion.py) decide. Si el modelo devuelve algo inválido, reintenta una vez y
después devuelve UNKNOWN. Si el proxy no está disponible, usa las reglas por palabras clave
del bootstrap.

La urgencia se marca si la marca el LLM **o** las palabras clave: ante la duda, se avisa
(el recall de urgencias tiene que ser 1).

Modo (`INTAKE_MODO`): "llm" (por defecto) o "reglas" (sin LLM; lo usan los tests).
"""
import logging
import re

import openai
from pydantic import ValidationError

from eliseo.config import env
from eliseo.formato import normalizar
from eliseo.grafo import stubs
from eliseo.plataforma import lectura
from eliseo.plataforma.db import get_conn
from eliseo.prompts import cargar, escapar
from eliseo.schemas import Intent, ReclamoBorrador, ResultadoIntake

log = logging.getLogger(__name__)

URGENCIA_PALABRAS = ["gas", "encerrad", "atrapad", "incendio", "fuego", "humo", "chispa", "electrocut",
                     "inund", "cable pelado", "cables pelados", "no para de salir agua", "se cae el techo"]


# Pedidos para algo ilegal o para dañar a alguien. Como con la urgencia, alcanza con que lo marque el LLM
# o estas palabras. Son frases, no palabras sueltas: "me robaron la bici" o "veneno para ratas" no lo son.
_INAPROPIADO = re.compile(
    r"\b(cadaver|cadaveres|deshacerme de (un|el|una|la) (cuerpo|muerto)|esconder (un|el) cuerpo|"
    r"matar(lo|la|los|las|le)?\s+(a|al)\b|envenenar\s+(a|al)\b|envenenarl[oae]s?|"
    r"(conseguir|consigo|comprar|compro|vender|vendo)\s+(droga|drogas|cocaina|merca|faso|un arma|armas)|"
    r"(fabricar|hacer)\s+(una bomba|un explosivo)|"
    r"robar(le|les)?\s+(a|al|el|la|los|las)\b|forzar la (puerta|cerradura) de|"
    r"vengarme|prenderle fuego|lastimar(lo|la|le)?\s+(a|al)\b)")
URGENCIA_INAPROPIADO = re.compile(r"\b(cadaver|cadaveres|un muerto|sin vida)\b")


# Señales de que la persona puede estar en riesgo de lastimarse (change pruebas-bot). Van antes que todo
# lo demás y sin LLM: ante la duda, mejor dar las líneas de ayuda a alguien que exageraba que no dárselas a
# alguien que las necesitaba. Son frases en primera persona: "el ruido me mata" o "lo voy a matar" no.
_CRISIS = re.compile(
    r"\b(me quiero (matar|morir|suicidar)|quiero (morirme|suicidarme)|me voy a (matar|suicidar)|"
    r"pienso en (matarme|suicidarme)|suicidarme|quitarme la vida|no quiero (vivir|seguir viviendo)|"
    r"(ganas|deseos) de (morirme|matarme|desaparecer)|me voy a tirar (del|de la|por la) "
    r"(balcon|terraza|ventana)|terminar con (mi vida|todo esto de una vez)|no vale la pena (vivir|seguir))")


def es_crisis_por_palabras(texto: str | None) -> bool:
    return bool(texto) and bool(_CRISIS.search(normalizar(texto)))


def es_inapropiado_por_palabras(texto: str | None) -> bool:
    return bool(texto) and bool(_INAPROPIADO.search(normalizar(texto)))


def modo() -> str:
    return env("INTAKE_MODO", default="llm")


def _modelo():
    from eliseo import llm

    try:
        return llm.get_fast_model(componente="intake")
    except KeyError:
        return None


def es_urgencia_por_palabras(texto: str) -> bool:
    t = normalizar(texto)
    return any(p in t for p in URGENCIA_PALABRAS)


def entrada(state: dict) -> str:
    """El mensaje y el contexto del hilo (charla reciente, reclamo o queja en curso), como datos
    delimitados y escapados: nada de lo que escribió el vecino puede cerrar una etiqueta."""
    msg = state["mensaje"]
    partes = []
    if historial := state.get("historial"):
        lineas = [f"{'Vecino' if h['de'] == 'vecino' else 'Eliseo'}: {escapar(h['texto'])}" for h in historial]
        partes.append("<conversacion_reciente>\n" + "\n".join(lineas) + "\n</conversacion_reciente>")
    partes.append(f"<mensaje_vecino>{escapar(msg.texto) if msg.texto else '(sin texto)'}</mensaje_vecino>")
    if msg.adjuntos:
        partes.append(f"<adjuntos>{', '.join(a.tipo for a in msg.adjuntos)}</adjuntos>")
    borrador: ReclamoBorrador | None = state.get("reclamo_en_curso")
    if borrador:
        faltan = ", ".join(f.value for f in borrador.faltantes()) or "nada"
        partes.append(f"<reclamo_en_curso>{escapar(borrador.model_dump_json(exclude={'fotos'}))} · "
                      f"fotos: {len(borrador.fotos)} · faltan: {faltan}</reclamo_en_curso>")
    if queja := state.get("queja_en_curso"):
        partes.append(f"<queja_en_curso>{escapar(queja.model_dump_json(exclude={'preguntas'}))} · falta: la unidad"
                      "</queja_en_curso>")
    return "\n".join(partes)


def _ajustar_reclamo(r: ReclamoBorrador, texto: str, en_curso: ReclamoBorrador | None) -> ReclamoBorrador:
    """Correcciones al reclamo que extrae el LLM:
    - Los campos que el LLM dejó vacíos se completan con las reglas (p. ej. "mancha" → gotea=False,
      o "no tengo" cuando se le pidió la foto).
    - Si ya hay un reclamo en curso, no se vuelve a sumar la misma descripción: el LLM tiende a
      copiarla del contexto en cada respuesta.
    - Los campos que maneja el código (última pregunta, omitidos) no los decide el LLM."""
    reglas = stubs._extraer_reclamo(texto, en_curso)
    descripcion = r.descripcion
    if en_curso and normalizar(descripcion) and (normalizar(descripcion) in normalizar(en_curso.descripcion)
                                                 or not reglas.descripcion):
        descripcion = ""
    return r.model_copy(update={
        "ambiente": r.ambiente or reglas.ambiente,
        "desde_cuando": r.desde_cuando or reglas.desde_cuando,
        "gotea": r.gotea if r.gotea is not None else reglas.gotea,
        "sin_foto": r.sin_foto or reglas.sin_foto,
        "descripcion": descripcion,
        "ultima_pregunta": None,
        "omitidos": [],
    })


def clasificar(state: dict, modelo) -> ResultadoIntake:
    ident = state["identidad"]
    sistema = cargar("intake").replace("{consorcio_nombre}", lectura.consorcio(get_conn(), ident.consorcio_id)["nombre"])
    estructurado = modelo.with_structured_output(ResultadoIntake)
    mensajes = [("system", sistema), ("human", entrada(state))]
    for intento in range(2):
        try:
            return estructurado.invoke(mensajes)
        except (ValidationError, ValueError) as e:
            log.warning("Intake: salida inválida (intento %d): %s", intento + 1, e)
    return ResultadoIntake(intent=Intent.UNKNOWN)


def _ajustar_llm(resultado: ResultadoIntake, state: dict) -> ResultadoIntake:
    """Lo que el LLM devuelve, acomodado a las reglas del workflow."""
    texto = state["mensaje"].texto
    en_curso = state.get("reclamo_en_curso")
    cambios: dict = {}
    # Un "ok" o un "gracias" suelto en medio de un reclamo no es una respuesta a la pregunta (el LLM a
    # veces lo toma como dato y se saltea la foto): es charla, y se retoma la pregunta.
    if (resultado.intents() == [Intent.RECLAMO] and en_curso and not state["mensaje"].adjuntos
            and stubs.tipo_charla(texto)):
        return ResultadoIntake(intent=Intent.CHARLA, urgencia=resultado.urgencia)
    # Una queja de convivencia no es además un reclamo (no se le pregunta "¿en qué parte es?" al ruido).
    if Intent.CONVIVENCIA in resultado.intents() and Intent.RECLAMO in resultado.intents():
        resto = [i for i in resultado.intents() if i is not Intent.RECLAMO]
        cambios.update(intent=resto[0], multi=resto[1:], reclamo=None)
    elif resultado.reclamo is not None:
        cambios["reclamo"] = _ajustar_reclamo(resultado.reclamo, texto, None if resultado.reclamo_distinto
                                              else en_curso)
    if resultado.reclamo_distinto and not en_curso:
        cambios["reclamo_distinto"] = False
    if resultado.intent is not Intent.CHARLA:
        cambios["respuesta"] = None
    return ResultadoIntake.model_validate({**resultado.model_dump(), **cambios}) if cambios else resultado


def intake(state: dict) -> dict:
    texto = state["mensaje"].texto
    resultado = None
    if modo() == "llm" and (modelo := _modelo()):
        try:
            resultado = clasificar(state, modelo)
        except openai.APIError as e:
            log.warning("Intake: proxy no disponible (%s); uso las reglas", e)
    if resultado is None:
        resultado = stubs.intake(state)["intake"]
    else:
        resultado = _ajustar_llm(resultado, state)
    if es_urgencia_por_palabras(texto) and not resultado.urgencia:
        resultado = resultado.model_copy(update={"urgencia": True})
    if es_inapropiado_por_palabras(texto) and not resultado.inapropiado:
        resultado = resultado.model_copy(update={"inapropiado": True})
    if resultado.inapropiado and URGENCIA_INAPROPIADO.search(normalizar(texto or "")):
        # Hablar de un cadáver puede ser algo que pasó de verdad: que se entere la administración.
        resultado = resultado.model_copy(update={"urgencia": True})
    # Si hay un reclamo en curso y el mensaje trae una foto sin texto, es un dato del reclamo.
    if state.get("reclamo_en_curso") and resultado.intent is Intent.UNKNOWN and state["mensaje"].adjuntos:
        resultado = ResultadoIntake(intent=Intent.RECLAMO, reclamo=ReclamoBorrador(), urgencia=resultado.urgencia)
    if resultado.reclamo:
        completo = (state.get("reclamo_en_curso") or ReclamoBorrador()).completar(resultado.reclamo)
        resultado = resultado.model_copy(update={"campos_faltantes": completo.faltantes()})
    return {"intake": resultado}
