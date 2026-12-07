import pytest

from eliseo.plataforma.db import conectar


@pytest.fixture(autouse=True)
def sin_red(request, monkeypatch):
    """Por defecto los tests no usan red ni LLM: Documental en modo retriever y solo BM25, Gastos, Intake, Mediador y Planificador sin LLM.
    Los tests marcados `pinecone` usan la configuración real."""
    # Los tests no mandan trazas a LangSmith aunque el .env tenga LANGSMITH_TRACING=true.
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")
    # Los tests nunca escriben en la base de Supabase del .env: usan un SQLite temporal (o, en el
    # job de Postgres del CI, la base que indique ELISEO_TEST_DB_URL).
    from eliseo import config

    config._cargar()
    monkeypatch.delenv("ELISEO_DB_URL", raising=False)
    # Login local siempre (aunque el .env tenga Supabase) y bcrypt rápido.
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.setenv("ELISEO_BCRYPT_ROUNDS", "4")
    if request.node.get_closest_marker("pinecone"):
        yield
        return
    from eliseo import config
    from eliseo.agentes.documental import retriever

    # Sin Pinecone aunque el .env tenga la key: se carga el .env antes de borrarla, así
    # load_dotenv (que corre una sola vez) no la vuelve a poner durante el test.
    config._cargar()
    monkeypatch.delenv("PINECONE_API_KEY", raising=False)
    monkeypatch.setenv("DOCUMENTAL_MODO", "retriever")
    monkeypatch.setenv("GASTOS_MODO", "codigo")
    monkeypatch.setenv("INTAKE_MODO", "reglas")
    monkeypatch.setenv("MEDIADOR_MODO", "codigo")
    monkeypatch.setenv("PLANIFICADOR_MODO", "codigo")
    # Sin Agrupador (LLM) salvo en los tests que lo prueban con un modelo falso.
    monkeypatch.setenv("AGRUPADOR_ACTIVO", "false")
    monkeypatch.setattr(retriever, "_config", {"dense": None, "reranker": None})
    yield


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    """Base y checkpoints en un directorio temporal, recién sembrados."""
    import os

    path = tmp_path / "eliseo.db"
    monkeypatch.setenv("ELISEO_DB_PATH", str(path))
    monkeypatch.setenv("ELISEO_ARCHIVOS_DIR", str(tmp_path / "archivos"))
    monkeypatch.setenv("ELISEO_CHECKPOINT_DB", str(tmp_path / "grafos.db"))
    from scripts.seed_db import seed

    if url := os.environ.get("ELISEO_TEST_DB_URL"):
        # Job de Postgres del CI: la misma suite contra una base Postgres descartable.
        monkeypatch.setenv("ELISEO_DB_URL", url)
        seed(url, reset=True)
        return url
    seed(path, reset=True)
    return path


@pytest.fixture
def conn(db_path):
    c = conectar(db_path)
    yield c
    c.close()
