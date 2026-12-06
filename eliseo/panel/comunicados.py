"""Comunicados de la administración a los vecinos de un edificio (a todos o a los que elija).

Como el resto de `eliseo/panel/`, independiente de la interfaz y con la `Sesion` como primer
argumento: solo se le escribe a vecinos de un consorcio activo de la administración de la sesión.

- **Envío:** cada vecino recibe su copia por la outbox (`vecino:<telefono>`), marcada como mensaje
  de la administración; el bot la manda en su próxima pasada. Quien todavía no vinculó Telegram la
  recibe cuando escriba al bot (como cualquier otro mensaje de la outbox).
- **Personalizado:** `{nombre}` y `{unidad}` en el texto se reemplazan por los datos de cada vecino.
- **Idempotencia:** el formulario trae un `lote` opaco; la clave de cada mensaje es
  `comunicado:<lote>:<telefono>`, así un doble clic o un reintento no manda dos veces.
- **Mejorar con IA:** el modelo rápido reescribe el borrador en un tono profesional. Es solo una
  sugerencia: el texto vuelve al formulario y la administración lo revisa antes de enviarlo.
"""
from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field

from eliseo.cuentas import Sesion
from eliseo.panel.padron import DatoInvalido
from eliseo.panel.servicio import NoEncontrado, _consorcio_de, _conn
from eliseo.plataforma import escritura
from eliseo.schemas import MensajeSaliente

log = logging.getLogger(__name__)

# Telegram corta en 4096 caracteres; queda lugar para el encabezado "Administración" y los datos de
# cada vecino que reemplazan a {nombre} y {unidad}.
MAX_CARACTERES = 3500
MARCADORES = ("{nombre}", "{unidad}")
_LOTE = re.compile(r"^[0-9a-f]{32}$")


class ErrorIA(RuntimeError):
    """El modelo no respondió o respondió vacío; el mensaje es para mostrarle al administrador."""


@dataclass
class Destinatario:
    telefono: str
    nombre: str
    unidad: str
    vinculado: bool


@dataclass
class VistaPrevia:
    texto: str
    destinatarios: list[Destinatario]
    ejemplo: str  # el texto como lo recibe el primer destinatario
    sin_telegram: list[Destinatario] = field(default_factory=list)


def nuevo_lote() -> str:
    return uuid.uuid4().hex


def destinatarios(sesion: Sesion, consorcio_id: str, conn=None) -> list[Destinatario]:
    """Los vecinos del padrón del edificio, con si ya vincularon Telegram."""
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    filas = conn.execute(
        """SELECT v.telefono, v.nombre, u.unidad,
                  (SELECT COUNT(*) FROM vinculos_canal c WHERE c.telefono = v.telefono AND c.chat_id IS NOT NULL)
                    AS chats
           FROM vecinos v JOIN unidades u USING (unidad_id)
           WHERE u.consorcio_id = ? ORDER BY u.piso, u.depto, v.nombre""", (consorcio_id,)).fetchall()
    return [Destinatario(f["telefono"], f["nombre"], f["unidad"], int(f["chats"] or 0) > 0) for f in filas]


def nombre_de_pila(nombre: str) -> str:
    """"Juana mendonca" → "Juana": en un comunicado se saluda por el nombre, no con el nombre completo."""
    primero = (nombre or "").split()[0] if (nombre or "").split() else ""
    return primero[:1].upper() + primero[1:]


def personalizar(texto: str, d: Destinatario) -> str:
    return texto.replace("{nombre}", nombre_de_pila(d.nombre)).replace("{unidad}", d.unidad)


def _texto(texto: str) -> str:
    texto = (texto or "").strip()
    if not texto:
        raise DatoInvalido("Falta el mensaje.")
    if len(texto) > MAX_CARACTERES:
        raise DatoInvalido(f"El mensaje tiene {len(texto)} caracteres y el máximo es {MAX_CARACTERES}.")
    return texto


def _elegidos(todos: list[Destinatario], telefonos: list[str] | None) -> list[Destinatario]:
    """Todos si `telefonos` es None; si no, esos (en el orden del padrón). Un teléfono que no es
    del edificio se trata como inexistente."""
    if not todos:
        raise DatoInvalido("El edificio todavía no tiene vecinos en el padrón.")
    if telefonos is None:
        return todos
    pedidos = {t.strip() for t in telefonos if t and t.strip()}
    if not pedidos:
        raise DatoInvalido("Elegí al menos un vecino.")
    conocidos = {d.telefono for d in todos}
    if pedidos - conocidos:
        raise NoEncontrado("No existe ese vecino en el edificio")
    return [d for d in todos if d.telefono in pedidos]


def vista_previa(sesion: Sesion, consorcio_id: str, texto: str, telefonos: list[str] | None = None,
                 conn=None) -> VistaPrevia:
    """Valida el comunicado y dice a quiénes les llega, sin encolar nada."""
    texto = _texto(texto)
    elegidos = _elegidos(destinatarios(sesion, consorcio_id, conn), telefonos)
    return VistaPrevia(texto=texto, destinatarios=elegidos, ejemplo=personalizar(texto, elegidos[0]),
                       sin_telegram=[d for d in elegidos if not d.vinculado])


def enviar(sesion: Sesion, consorcio_id: str, texto: str, telefonos: list[str] | None = None,
           lote: str | None = None, conn=None) -> VistaPrevia:
    """Encola una copia personalizada para cada destinatario. Devuelve a quiénes se envió."""
    conn = _conn(conn)
    prev = vista_previa(sesion, consorcio_id, texto, telefonos, conn)
    lote = lote if lote and _LOTE.match(lote) else nuevo_lote()
    for d in prev.destinatarios:
        escritura.encolar_mensaje(
            conn, f"vecino:{d.telefono}",
            MensajeSaliente(texto=personalizar(prev.texto, d), de_la_administracion=True),
            clave=f"comunicado:{lote}:{d.telefono}")
    log.info("Comunicado %s de %s: %d destinatarios en %s", lote, sesion.admin_id, len(prev.destinatarios),
             consorcio_id)
    return prev


# ---------------------------------------------------------------- mejorar con IA

def _limpiar_salida(texto: str) -> str:
    """Saca lo que a veces agrega el modelo alrededor del texto: bloque de código, comillas, etiqueta."""
    t = texto.strip()
    t = re.sub(r"^```\w*\s*|\s*```$", "", t).strip()
    t = re.sub(r"^</?comunicado>|</?comunicado>$", "", t).strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'“”«»":
        t = t[1:-1].strip()
    return t


def mejorar_redaccion(sesion: Sesion, consorcio_id: str, texto: str, modelo=None, conn=None) -> str:
    """El borrador reescrito en un tono claro y profesional, conservando los datos y los marcadores.

    `modelo`: un chat model de LangChain (los tests pasan uno falso); por defecto, el rápido."""
    from langchain_core.messages import HumanMessage, SystemMessage

    from eliseo import prompts
    from eliseo.panel import padron

    texto = _texto(texto)
    edificio = padron.consorcio(sesion, consorcio_id, conn)
    sistema = (prompts.cargar("comunicado")
               .replace("{consorcio_nombre}", prompts.escapar(edificio["nombre"]))
               .replace("{administracion}", prompts.escapar(sesion.administracion)))
    if modelo is None:
        from eliseo.llm import get_fast_model

        modelo = get_fast_model(temperature=0.3, timeout=30, componente="comunicados")
    try:
        # El thread_id con el edificio hace que el consumo aparezca en el panel (eliseo.consumo).
        respuesta = modelo.invoke(
            [SystemMessage(content=sistema),
             HumanMessage(content=f"<comunicado>\n{prompts.escapar(texto)}\n</comunicado>")],
            config={"metadata": {"thread_id": f"panel-comunicado:{consorcio_id}"}})
    except Exception as exc:  # noqa: BLE001 — cualquier falla del proxy se muestra igual
        log.exception("No se pudo mejorar el comunicado con IA")
        raise ErrorIA("No se pudo mejorar el texto con IA. Probá de nuevo en un rato.") from exc
    contenido = respuesta.content if isinstance(respuesta.content, str) else str(respuesta.content)
    salida = _limpiar_salida(contenido.replace("&lt;", "<").replace("&gt;", ">"))
    if not salida:
        raise ErrorIA("La IA no devolvió ningún texto. Probá de nuevo.")
    return salida[:MAX_CARACTERES]
