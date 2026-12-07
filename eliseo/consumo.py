"""Registro del consumo de los modelos de lenguaje (spec consumo-llm).

Cada llamada al LLM que pasa por `eliseo/llm.py` lleva un `RegistroConsumo` como callback: cuando
el modelo responde, se guarda una fila en `consumo_llm` con la administración, el edificio, el
componente que llamó (intake, documental, gastos, mediador, agrupador, redaccion), el modelo, los
tokens de entrada y de salida y el costo estimado en dólares.

- **De dónde sale el contexto:** LangGraph pasa a cada llamada la metadata del grafo. El
  `thread_id` dice de qué edificio es la conversación (`<telefono>:<consorcio_id>`) o de qué caso
  (`caso:<id>`); `eliseo_turno` (lo pone `runtime.procesar_mensaje`) agrupa las llamadas de un
  mismo mensaje del vecino. Una llamada fuera del grafo (p. ej. una evaluación) se registra sin
  administración y no aparece en el panel.
- **Costo:** precio por millón de tokens de cada modelo (`PRECIOS_POR_DEFECTO`, que se pisan con
  `ELISEO_PRECIOS_LLM`). Se guarda el costo del momento de la llamada; un modelo sin precio queda
  con costo NULL y el panel lo avisa.
- **Nunca frena al vecino:** si falla la escritura, se registra en el log y la respuesta sigue.
  `ELISEO_REGISTRAR_CONSUMO=0` lo apaga.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

from eliseo.config import env

log = logging.getLogger(__name__)

# US$ por millón de tokens (entrada, salida). Precios de lista de OpenAI; el proxy del ITBA no
# informa el costo de cada llamada. Se pisan o amplían con ELISEO_PRECIOS_LLM.
PRECIOS_POR_DEFECTO: dict[str, tuple[float, float]] = {
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1-nano": (0.10, 0.40),
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "o3": (2.00, 8.00),
    "o4-mini": (1.10, 4.40),
}

# Supuesto del modelo de negocio (pitch, "Por qué es rentable"): IA y servidores, por unidad
# funcional y por mes. El panel compara el costo medido contra este valor.
SUPUESTO_COSTO_UF_MES = 0.02

COMPONENTES = ("intake", "documental", "redaccion", "gastos", "mediador", "agrupador", "comunicados", "mensajes", "planificador")

_FECHA_EN_MODELO = re.compile(r"-\d{4}-\d{2}-\d{2}$")


def activo() -> bool:
    return env("ELISEO_REGISTRAR_CONSUMO", default="1") != "0"


def supuesto_costo_uf_mes() -> float:
    try:
        return float(env("ELISEO_SUPUESTO_COSTO_UF", default="") or SUPUESTO_COSTO_UF_MES)
    except ValueError:
        log.warning("ELISEO_SUPUESTO_COSTO_UF no es un número: uso %s", SUPUESTO_COSTO_UF_MES)
        return SUPUESTO_COSTO_UF_MES


def normalizar_modelo(modelo: str) -> str:
    """`openai/gpt-4.1-2025-04-14` → `gpt-4.1`: sin proveedor adelante ni fecha atrás."""
    nombre = (modelo or "").strip().lower().rsplit("/", 1)[-1]
    return _FECHA_EN_MODELO.sub("", nombre)


def precios() -> dict[str, tuple[float, float]]:
    """Los precios por defecto más los de `ELISEO_PRECIOS_LLM` (JSON `{"modelo": [entrada, salida]}`).
    Un JSON mal formado se ignora con un aviso en el log: no puede tirar al bot."""
    tabla = dict(PRECIOS_POR_DEFECTO)
    crudo = env("ELISEO_PRECIOS_LLM", default="")
    if crudo:
        try:
            extra = json.loads(crudo)
            tabla.update({normalizar_modelo(k): (float(v[0]), float(v[1])) for k, v in extra.items()})
        except (ValueError, TypeError, IndexError, AttributeError):
            log.warning("ELISEO_PRECIOS_LLM no es un JSON {modelo: [entrada, salida]}: uso los precios por defecto")
    return tabla


def costo_usd(modelo: str, tokens_entrada: int, tokens_salida: int) -> float | None:
    """Costo estimado de una llamada, o None si el modelo no tiene precio configurado."""
    precio = precios().get(normalizar_modelo(modelo))
    if precio is None:
        return None
    return (tokens_entrada * precio[0] + tokens_salida * precio[1]) / 1_000_000


@dataclass
class Uso:
    tokens_entrada: int = 0
    tokens_salida: int = 0


def uso_de(respuesta: LLMResult) -> Uso | None:
    """Los tokens de una respuesta: `usage_metadata` del mensaje (ChatOpenAI) o, si no está, el
    `token_usage` del proveedor. None si el proveedor no informó nada."""
    for generaciones in respuesta.generations:
        for g in generaciones:
            metadata = getattr(getattr(g, "message", None), "usage_metadata", None)
            if metadata:
                return Uso(int(metadata.get("input_tokens") or 0), int(metadata.get("output_tokens") or 0))
    crudo = (respuesta.llm_output or {}).get("token_usage") or {}
    if crudo:
        return Uso(int(crudo.get("prompt_tokens") or 0), int(crudo.get("completion_tokens") or 0))
    return None


def contexto_de(metadata: dict | None) -> dict:
    """(consorcio_id, caso_id, turno) a partir de la metadata de LangGraph."""
    metadata = metadata or {}
    hilo = str(metadata.get("thread_id") or "")
    consorcio_id = caso_id = None
    if hilo.startswith("caso:"):
        try:
            caso_id = int(hilo.split(":", 1)[1])
        except ValueError:
            caso_id = None
    elif hilo and not hilo.startswith("sin-identificar:") and ":" in hilo:
        consorcio_id = hilo.rsplit(":", 1)[1] or None
    return {"consorcio_id": consorcio_id, "caso_id": caso_id, "turno": metadata.get("eliseo_turno")}


def registrar(componente: str, modelo: str, uso: Uso, metadata: dict | None = None, conn=None) -> None:
    """Escribe la fila de una llamada. Nunca lanza: el consumo no puede frenar una respuesta."""
    try:
        from eliseo.plataforma import escritura
        from eliseo.plataforma.db import get_conn

        conn = conn or get_conn()
        ctx = contexto_de(metadata)
        escritura.registrar_consumo(
            conn, componente=componente, modelo=normalizar_modelo(modelo),
            tokens_entrada=uso.tokens_entrada, tokens_salida=uso.tokens_salida,
            costo_usd=costo_usd(modelo, uso.tokens_entrada, uso.tokens_salida), **ctx)
    except Exception:  # noqa: BLE001
        log.exception("No se pudo registrar el consumo de %s (%s)", componente, modelo)


class RegistroConsumo(BaseCallbackHandler):
    """Callback que se adjunta a cada modelo de `eliseo/llm.py` (uno por componente)."""

    raise_error = False

    def __init__(self, componente: str, modelo: str):
        self.componente, self.modelo = componente, modelo
        self._metadata: dict[UUID, dict] = {}

    def on_chat_model_start(self, serialized: dict, messages: Any, *, run_id: UUID,
                            metadata: dict | None = None, **kwargs: Any) -> None:
        self._metadata[run_id] = dict(metadata or {})

    def on_llm_start(self, serialized: dict, prompts: Any, *, run_id: UUID,
                     metadata: dict | None = None, **kwargs: Any) -> None:
        self._metadata[run_id] = dict(metadata or {})

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        metadata = self._metadata.pop(run_id, {})
        uso = uso_de(response)
        if uso is None:
            return
        registrar(self.componente, self.modelo, uso, metadata)

    def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        self._metadata.pop(run_id, None)


def callbacks(componente: str | None, modelo: str) -> list[BaseCallbackHandler]:
    """La lista de callbacks para un modelo nuevo de `llm.py` (vacía si el registro está apagado)."""
    if not activo():
        return []
    return [RegistroConsumo(componente or "otro", modelo)]
