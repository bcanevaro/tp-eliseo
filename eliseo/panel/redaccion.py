"""Mejorar con IA los mensajes que la administración le escribe a un vecino desde el panel.

Es lo mismo que el botón de Comunicados (`comunicados.mejorar_redaccion`), pero para un mensaje a una
persona: la respuesta a una derivación, el chat de un pedido de hablar y el mensaje al modificar o
rechazar el dictamen de un caso. El modelo rápido reescribe el borrador en un tono claro y
profesional, con lo que el vecino planteó como contexto. Es solo una sugerencia: vuelve al campo y la
administración la revisa antes de enviarla.

El contexto sale siempre del panel con la `Sesion` (`servicio.derivacion`, `servicio.detalle_caso`),
así que nadie puede pedir el contexto de una derivación o un caso de otra administración.
"""
from __future__ import annotations

import logging

from eliseo.cuentas import Sesion
from eliseo.panel import servicio
from eliseo.panel.comunicados import MAX_CARACTERES, ErrorIA, _limpiar_salida
from eliseo.panel.padron import DatoInvalido

log = logging.getLogger(__name__)

MAX_CONTEXTO = 1500   # caracteres de contexto (lo que planteó el vecino y la charla) que van al modelo
MENSAJES_DE_CONTEXTO = 8
_QUIEN = {"vecino": "Vecino", "eliseo": "Eliseo (bot)", "administracion": "Administración"}

__all__ = ["ErrorIA", "contexto", "mejorar"]


def _recortar(texto: str) -> str:
    texto = texto.strip()
    return texto if len(texto) <= MAX_CONTEXTO else "…" + texto[-MAX_CONTEXTO:]


def contexto(sesion: Sesion, origen: str, conn=None) -> tuple[str, str, str]:
    """(nombre del vecino, contexto, thread_id para el consumo) de `origen`: "derivacion:<id>" o "caso:<id>".

    Lanza servicio.NoEncontrado si no es de la administración de la sesión, y DatoInvalido si el
    origen no tiene ese formato."""
    tipo, _, ident = origen.partition(":")
    if tipo not in ("derivacion", "caso") or not ident.isdigit():
        raise DatoInvalido("Origen inválido")
    if tipo == "caso":
        det = servicio.detalle_caso(sesion, int(ident), conn)
        lineas = [f"Reclamo del vecino: {det.caso.reclamo.descripcion}"]
        if det.dictamen:
            lineas.append(f"Mensaje que había propuesto la IA: {det.dictamen.mensaje_vecino}")
        return det.vecino.get("nombre") or "", _recortar("\n".join(lineas)), f"caso:{ident}"
    d = servicio.derivacion(sesion, int(ident), conn)
    if d["chat"]:
        charla = list((d["detalle"] or {}).get("conversacion") or []) + d["mensajes"]
        lineas = [f"{_QUIEN.get(m['de'], m['de'])}: {m['texto']}" for m in charla[-MENSAJES_DE_CONTEXTO:]]
    else:
        lineas = [f"Mensaje del vecino: {d['texto']}"]
    return (d["vecino"].get("nombre") or "", _recortar("\n".join(lineas)),
            f"panel-mensaje:{d['consorcio_id']}")


def mejorar(sesion: Sesion, origen: str, texto: str, modelo=None, conn=None) -> str:
    """El borrador reescrito en un tono claro y profesional, sin agregar datos que no dice.

    `modelo`: un chat model de LangChain (los tests pasan uno falso); por defecto, el rápido."""
    from langchain_core.messages import HumanMessage, SystemMessage

    from eliseo import prompts

    texto = (texto or "").strip()
    if not texto:
        raise DatoInvalido("Escribí un borrador para que la IA lo mejore.")
    nombre, charla, hilo = contexto(sesion, origen, conn)
    sistema = (prompts.cargar("mensaje_vecino")
               .replace("{administracion}", prompts.escapar(sesion.administracion)))
    if modelo is None:
        from eliseo.llm import get_fast_model

        modelo = get_fast_model(temperature=0.3, timeout=30, componente="mensajes")
    usuario = (f"<vecino>{prompts.escapar(nombre)}</vecino>\n"
               f"<contexto>\n{prompts.escapar(charla)}\n</contexto>\n"
               f"<borrador>\n{prompts.escapar(texto[:MAX_CARACTERES])}\n</borrador>")
    try:
        # El thread_id (el caso o el edificio) hace que el consumo aparezca en el panel (eliseo.consumo).
        respuesta = modelo.invoke([SystemMessage(content=sistema), HumanMessage(content=usuario)],
                                  config={"metadata": {"thread_id": hilo}})
    except Exception as exc:  # noqa: BLE001 — cualquier falla del proxy se muestra igual
        log.exception("No se pudo mejorar el mensaje con IA")
        raise ErrorIA("No se pudo mejorar el texto con IA. Probá de nuevo en un rato.") from exc
    contenido = respuesta.content if isinstance(respuesta.content, str) else str(respuesta.content)
    salida = _limpiar_salida(contenido.replace("&lt;", "<").replace("&gt;", ">"))
    for etiqueta in ("<borrador>", "</borrador>"):
        salida = salida.replace(etiqueta, "").strip()
    if not salida:
        raise ErrorIA("La IA no devolvió ningún texto. Probá de nuevo.")
    return salida[:MAX_CARACTERES]
