## 1. Contrato del intake

- [x] 1.1 `eliseo/schemas/intake.py`: `Intent.QUEJA_ADMINISTRACION` y, en `_coherencia`, el reordenamiento con un pedido concreto y el descarte de SEGUIMIENTO junto a una queja (design D3). Verificar con tests unitarios del schema en `tests/test_canal_intake.py`.

## 2. Intake

- [x] 2.1 `eliseo/grafo/stubs.py`: detección por reglas (`_QUEJA_ADMIN`, `_MENCION_ADMIN`) antes que SEGUIMIENTO (design D4). Verificar con tests de los escenarios de la spec intake-router en modo reglas.
- [x] 2.2 `prompts/intake.v4.md` (design D5) y `VERSIONES_POR_DEFECTO["intake"] = "v4"` en `eliseo/config.py`; registrar v4 en `prompts/CHANGELOG.md` con el motivo y el experimento que la compara con v3.
- [x] 2.3 `evaluation/intake/mensajes.jsonl`: relabelar `x05` como QUEJA_ADMINISTRACION y sumar quejas con y sin reclamo y seguimientos impacientes sin reproche. Verificar que `eval_intake.py` sin LLM corre.

## 3. Grafo de conversación

- [x] 3.1 Extraer de `ejecucion.hablar_con_admin` una función que abre el pedido (o detecta uno abierto) con `detalle` y devuelve si lo creó; el botón sigue igual. Verificar con los tests existentes de atención humana.
- [x] 3.2 Nodo `queja_administracion` en `eliseo/grafo/conversacion.py`, registrado en `RAMA_POR_INTENT` y en el armado; textos `QUEJA_DERIVADA` y `QUEJA_YA_DERIVADA` en `eliseo/textos.py`; docstring del grafo actualizado. Verificar con tests de grafo de los tres escenarios de la spec grafo-orquestacion (`tests/test_grafo.py` o `tests/test_atencion.py`).
- [x] 3.3 `pytest` completo en verde (SQLite).

## 4. Evaluación

- [x] 4.1 `evaluation/casos.jsonl`: `neg-04` con criterios `tono` y `relevancia`.
- [x] 4.2 e2e sin LLM (`DOCUMENTAL_MODO=retriever GASTOS_MODO=codigo INTAKE_MODO=reglas`): 12/12 y el self-check en SÍ.
- [x] 4.3 LangSmith: `eval_intake.py --langsmith` con v4 contra v3, y e2e con LLM y juez (`--juez --langsmith --repeticiones 3`); resultados y lectura en `evaluation/intake/RESULTADOS.md` y `evaluation/e2e/RESULTADOS.md`.

## 5. Documentación

- [x] 5.1 `docs/panel/operacion.md` (sección de pedidos de hablar con la administración) y fila del change en la tabla del README. `openspec validate quejas-administracion --strict` en verde.

## Workflow follow-up

- Mergear la branch `quejas-administracion` a `main` sin PR (CLAUDE.md) y archivar con `/opsx:archive`.
