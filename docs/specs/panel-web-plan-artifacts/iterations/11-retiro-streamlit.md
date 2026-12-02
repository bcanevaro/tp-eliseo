# Iteración 11 — Retiro de Streamlit

- **SHA:** (pending — user commits). Rama `feat/panel-web`.
- **Decisiones:** Ninguna.

## Criterios

| Criterio | Comando | Resultado |
|---|---|---|
| NFR-010 (suite completa) | `.venv/bin/pytest -q` | PASS: 497 passed, 1 skipped, 4 deselected |
| NFR-010 (sin referencias a streamlit en `.py`) | `grep -rni "streamlit" --include='*.py' eliseo tests scripts` | PASS: 0 resultados |
| VC-125 (c) activo + todas las reglas | `.venv/bin/pytest tests/web/test_reglas.py -q` | PASS: 40 passed, 0 skipped |
| Capa web completa | `.venv/bin/pytest tests/web -q` | PASS: 212 passed, 0 skipped |
| Docker build | `docker compose build` | NO VERIFICADO: el sandbox bloquea el socket de Docker (`unix:///Users/fede/.docker/run/docker.sock: permission denied`) |
| Artefactos | revisión | PASS: `CONTEXT.md`, este registro, SHA `c2e12b0` en `10-simulador-y-bot.md` |

## Archivos

- **Agregados:** este registro (`docs/specs/panel-web-plan-artifacts/iterations/11-retiro-streamlit.md`).
- **Cambiados:**
  - `tests/cuentas_demo.py` (se quitó `app_logueada`; se conservaron `sesion_demo` y `vincular_chat_demo`).
  - `tests/test_cuentas.py`, `tests/test_panel_ejecucion.py`, `tests/test_padron.py`, `tests/test_documentos.py`, `tests/test_canal_administracion.py` (borrados los 11 tests `AppTest` y los bloques `_app_de`/`app_logueada` redundantes).
  - `tests/test_canal_intake.py`, `tests/test_precedentes.py` (limpieza del import huérfano `app_logueada`).
  - `tests/web/test_decision.py` (aserción explícita `"Quién decide" not in html` en `test_vc056_y_vc057_panel_decision_con_aprobar_y_mensaje_propuesto`).
  - `tests/web/test_reglas.py` (se quitó `@pytest.mark.skip` de `test_vc125c_existen_todos_los_componentes_de_la_spec`).
  - `eliseo/panel/servicio.py`, `eliseo/panel/padron.py`, `eliseo/panel/documentos.py` (solo docstring de módulo: se quitó "sin Streamlit" para cumplir el grep case-insensitive sin tocar lógica).
  - `requirements.txt` (se retiraron 13 paquetes exclusivos de Streamlit: `altair`, `jsonschema`, `jsonschema-specifications`, `narwhals`, `pandas`, `pillow`, `protobuf`, `pyarrow`, `pydeck`, `referencing`, `rpds-py`, `streamlit`, `watchdog`; se conservaron `itsdangerous`, `jinja2`, `markupsafe`, `python-multipart`, `uvicorn`, `click`).
  - `Dockerfile` (`EXPOSE 8000`, `HEALTHCHECK` en `http://localhost:8000/ingreso`, `CMD ["uvicorn", "eliseo.web.app:crear_app", "--factory", "--workers", "1", "--host", "0.0.0.0", "--port", "8000"]`).
  - `docker-compose.yml` (puerto `8000:8000`, comentario de `ELISEO_SESSION_SECRET` desde `.env`).
  - `.env.example` (agregado `ELISEO_SESSION_SECRET=` con comando de generación).
  - `openspec/config.yaml` ("Streamlit para el panel" → "FastAPI + Jinja + HTMX para el panel").
  - `docs/specs/panel-web-plan-artifacts/CONTEXT.md`, `iterations/10-simulador-y-bot.md` (SHA `c2e12b0`).
- **Borrados:** `eliseo/panel/app.py`.

## Desvíos del plan

- Sin commit ni cambio de rama (instrucción del usuario).
- `docker compose build` no pudo correrse en este entorno porque el daemon de Docker no es accesible desde el sandbox (`permission denied` sobre `/Users/fede/.docker/run/docker.sock`); conviene correrlo fuera del sandbox al verificar la imagen.
- `.github/workflows/ci.yml` no requirió cambios: `tests/web/conftest.py` fija `ELISEO_SESSION_SECRET` en sus fixtures, `evaluation/e2e/correr.py` no levanta la app web y `docker build -t eliseo .` usa el nuevo `Dockerfile`.
- Se actualizaron los docstrings de `eliseo/panel/{servicio,padron,documentos}.py` (sin tocar código ni lógica) porque contenían "sin Streamlit" y disparaban `grep -rni "streamlit"`.

## Problemas encontrados

- El grafo de dependencias de `requirements.txt` mostraba `itsdangerous`, `jinja2`, `markupsafe`, `python-multipart`, `uvicorn` y `click` solo bajo `streamlit` (porque `fastapi` los tiene como opcionales o indirectos), pero los usa `eliseo/web/` directamente; se verificaron antes de editar y se conservaron todos.

## For the next iteration

- **Arranque local (puerto 8000):**
  ```bash
  ELISEO_SESSION_SECRET=$(.venv/bin/python -c "import secrets;print(secrets.token_hex(32))") \
    .venv/bin/uvicorn eliseo.web.app:crear_app --factory --workers 1 --port 8000
  ```
- **Arranque con Docker (puerto 8000, con `ELISEO_SESSION_SECRET` en `.env`):**
  ```bash
  docker compose up --build
  ```
- **VCs pendientes para Playwright (`scripts/verificar_panel.py`, iteración 12):**
  - **VC-038**: edificio con 10 deptos a 375 px de ancho → el corte se desplaza horizontalmente dentro de su tarjeta y el documento no tiene scroll horizontal (`document.documentElement.scrollWidth <= window.innerWidth`).
  - **VC-080 (navegador)**: cambiar un coeficiente en `/edificios/{id}` para que la suma dé 0,9900 → el total se actualiza a `0,9900` en rojo sin ningún pedido al servidor.
  - **VC-140 completo (NFR-001 a NFR-010)**: p95 `Server-Timing` ≤ 300 ms en 20 pedidos por `GET` autenticado (NFR-001), CSS ≤ 60 KB / JS ≤ 70 KB / sin dominios externos (NFR-002), contraste ≥ 4,5:1 de §7.3 (NFR-003), `min-height`/`min-width` con `var(--tap)` en controles interactivos (NFR-004), foco por teclado + trampa de foco en diálogo + sin scroll horizontal a 375 px y 1440 px (NFR-005, NFR-006), texto al 200 % sin cortes (NFR-007), `prefers-reduced-motion: reduce` sin animación en spinner (NFR-008), atributos de cookie y arranque sin `ELISEO_SESSION_SECRET` (NFR-009), `pytest` completo sin imports de `streamlit` (NFR-010).
- **Documentación (iteración 12):** `docs/panel/{README,empezar,arquitectura,operacion}.md` y actualización de `README.md` (que todavía nombra Streamlit y el puerto 8501).
