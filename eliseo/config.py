"""Configuración del proyecto: el único lugar que lee variables de entorno."""
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
DATA_DIR = RAIZ / "data"
CONSORCIOS_DIR = DATA_DIR / "consorcios"
ADMINISTRACIONES_DIR = DATA_DIR / "administraciones"
PROMPTS_DIR = RAIZ / "prompts"


@lru_cache(maxsize=1)
def _cargar() -> None:
    load_dotenv(RAIZ / ".env")


def env(*nombres: str, default: str | None = None) -> str:
    """Devuelve la primera variable definida de `nombres`; si no hay ninguna, `default` o error."""
    _cargar()
    for nombre in nombres:
        valor = os.environ.get(nombre)
        if valor:
            return valor
    if default is not None:
        return default
    raise KeyError(f"Falta la variable de entorno {' o '.join(nombres)}")


def db_path() -> Path:
    """Base SQLite que simula la plataforma (y guarda los checkpoints de los grafos)."""
    return Path(env("ELISEO_DB_PATH", default=str(DATA_DIR / "eliseo.db")))


def db_url() -> str:
    """URL de SQLAlchemy de la base (design D3 de cuentas-administracion): Postgres de Supabase si
    está ELISEO_DB_URL; si no, el SQLite local de `db_path()`."""
    return env("ELISEO_DB_URL", default="") or f"sqlite:///{db_path().as_posix()}"


def es_postgres(url: str | None = None) -> bool:
    return (url or db_url()).startswith("postgresql")


def supabase_url() -> str:
    """La URL del proyecto de Supabase sin ruta: si se copió la de la API (`…supabase.co/rest/v1/`),
    los clientes de Auth y Storage arman mal sus rutas. "" si no está configurada."""
    from urllib.parse import urlparse

    u = urlparse(env("SUPABASE_URL", default=""))
    return f"{u.scheme}://{u.netloc}" if u.scheme and u.netloc else ""


def checkpoint_db_path() -> Path:
    """Checkpoints de LangGraph, compartidos por el bot y el panel (design D3)."""
    return Path(env("ELISEO_CHECKPOINT_DB", default=str(DATA_DIR / "grafos.db")))


def ttl_hilo_dias() -> int:
    return int(env("ELISEO_TTL_HILO_DIAS", default="7"))


# Versión que se usa si no está PROMPT_<NOMBRE>_VERSION (p. ej. en el deploy, que no la define).
VERSIONES_POR_DEFECTO = {"intake": "v4", "plan": "v2", "documental": "v2"}


def version_prompt(nombre: str) -> str:
    """Versión configurada de un master prompt, p. ej. PROMPT_VECINO_VERSION=v1."""
    return env(f"PROMPT_{nombre.upper()}_VERSION", default=VERSIONES_POR_DEFECTO.get(nombre, "v1"))


# ------------------------------------------------------------------ Agrupador (spec agrupamiento)

def agrupador_activo() -> bool:
    """AGRUPADOR_ACTIVO=false lo apaga: cada reporte queda independiente, como antes del change."""
    return env("AGRUPADOR_ACTIVO", default="true").strip().lower() not in ("0", "false", "no")


def agrupador_umbral() -> float:
    """Confianza mínima para sumar un reporte a un grupo (calibrada en evaluation/agrupador)."""
    return float(env("AGRUPADOR_UMBRAL", default="0.85"))


def agrupador_timeout_s() -> float:
    return float(env("AGRUPADOR_TIMEOUT_S", default="5"))


def ventana_agrupamiento_horas(tipo: str) -> float:
    """Hasta cuánto después del último reporte un grupo admite reportes nuevos, por tipo."""
    defecto = {"urgencia": "12", "sin_fuente": "168", "reclamo": "720"}[tipo]
    return float(env(f"AGRUPADOR_VENTANA_{tipo.upper()}_H", default=defecto))
