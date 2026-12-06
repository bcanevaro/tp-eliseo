"""Traducción entre Telegram y los contratos del grafo (spec canal-telegram). Sin red.

El bot (`bot.py`) solo mueve mensajes; acá está lo que se testea: cómo se arma el
`MensajeEntrante`, cuándo se acepta un contacto, qué teclado ve el vecino y qué estado se
muestra mientras corre el grafo (solo "escribiendo…", como una persona: nada de mensajes de estado).
"""
import re

from eliseo import textos
from eliseo.schemas import MensajeSaliente

CONTACTO_AJENO = ("Ese contacto no es el tuyo. Para identificar tu unidad necesito tu propio número: "
                  "tocá el botón para compartirlo.")
AUDIO_NO_SOPORTADO = "Por ahora no puedo escuchar audios. ¿Me lo escribís?"
BOTON_CONTACTO = "📱 Compartir mi número"


def normalizar_telefono(numero: str) -> str:
    """Telegram manda el número con o sin '+', a veces con espacios, y los celulares argentinos
    muchas veces sin el 9: '54 11 5555 1234'. El padrón los guarda como '+549' + 10 dígitos
    (`panel.padron.normalizar_telefono_ar`), así que acá se lleva al mismo formato; si no,
    el vecino cargado no se encuentra. Los números de otros países quedan como vienen."""
    d = re.sub(r"\D", "", numero)
    if d.startswith("54") and not d.startswith("549") and len(d) == 12:
        d = "549" + d[2:]
    return "+" + d


def contacto_propio(contact_user_id: int | None, from_user_id: int) -> bool:
    """Solo vale el contacto que comparte el propio usuario con el botón (no uno reenviado)."""
    return contact_user_id is not None and contact_user_id == from_user_id


def botones(m: MensajeSaliente) -> list[list[str]]:
    """Filas del teclado: los botones del mensaje y "Hablar con la administración", salvo que el vecino
    ya tenga un pedido de hablar abierto (`boton_hablar=False`). Sin filas, el bot saca el teclado."""
    if m.pedir_contacto:
        return [[BOTON_CONTACTO]]
    filas = [[b] for b in m.botones if b != textos.BOTON_HABLAR]
    return [*filas, [textos.BOTON_HABLAR]] if m.boton_hablar else filas


def texto_saliente(m: MensajeSaliente) -> str:
    return f"👤 Administración:\n{m.texto}" if m.de_la_administracion else m.texto
