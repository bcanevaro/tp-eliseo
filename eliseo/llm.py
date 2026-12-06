"""Clientes del proxy LiteLLM del ITBA, uno por rol (design D6).

- get_fast_model: intake y redacción de respuestas (LLM_MODEL_FAST, si falta usa LLM_MODEL).
- get_model: agentes Documental y Gastos (LLM_MODEL).
- get_reasoning_model: Mediador (LLM_MODEL_REASONING, con LLM_REASONING_EFFORT). No recibe
  temperature porque los modelos de razonamiento la rechazan; si cae a LLM_MODEL (gpt-4.1) tampoco
  recibe reasoning_effort, que ese modelo rechaza (design D2 de flujo-reclamo-mediador).

Cada modelo lleva el callback que registra su consumo (spec consumo-llm): `componente` dice quién
llama (intake, documental, redaccion, gastos, mediador, agrupador) y aparece en el panel.
"""
from langchain_openai import ChatOpenAI

from eliseo import consumo
from eliseo.config import env


def _proxy() -> dict:
    # Se aceptan los nombres del enunciado (LITELLM_*) y los del proxy de la materia (LLM_*).
    return dict(
        base_url=env("LITELLM_BASE_URL", "LLM_SERVICE_URL"),
        api_key=env("LITELLM_API_KEY", "LLM_API_KEY"),
    )


def get_fast_model(temperature: float = 0, timeout: float | None = None, componente: str | None = None) -> ChatOpenAI:
    """Con `timeout`, sin reintentos: lo usa el Agrupador, que no puede demorar la respuesta al vecino."""
    modelo = env("LLM_MODEL_FAST", "LLM_MODEL")
    extra = {"timeout": timeout, "max_retries": 0} if timeout is not None else {}
    return ChatOpenAI(model=modelo, temperature=temperature, callbacks=consumo.callbacks(componente, modelo),
                      **extra, **_proxy())


def get_model(temperature: float = 0, componente: str | None = None) -> ChatOpenAI:
    modelo = env("LLM_MODEL")
    return ChatOpenAI(model=modelo, temperature=temperature, callbacks=consumo.callbacks(componente, modelo),
                      **_proxy())


def es_razonamiento(modelo: str) -> bool:
    """Los gpt-3.x / gpt-4.x (gpt-4.1, gpt-4o…) no aceptan reasoning_effort. El proxy también
    nombra los modelos con el proveedor adelante (`openai/gpt-4.1`): se compara sin el prefijo."""
    return not modelo.lower().rsplit("/", 1)[-1].startswith(("gpt-3", "gpt-4"))


def get_reasoning_model(componente: str = "mediador") -> ChatOpenAI:
    """Solo lo usa el Mediador: por eso su componente por defecto es "mediador"."""
    modelo = env("LLM_MODEL_REASONING", default="")
    if modelo and es_razonamiento(modelo):
        esfuerzo = env("LLM_REASONING_EFFORT", default="medium")
        return ChatOpenAI(model=modelo, reasoning_effort=esfuerzo, callbacks=consumo.callbacks(componente, modelo),
                          **_proxy())
    modelo = modelo or env("LLM_MODEL")
    return ChatOpenAI(model=modelo, callbacks=consumo.callbacks(componente, modelo), **_proxy())
