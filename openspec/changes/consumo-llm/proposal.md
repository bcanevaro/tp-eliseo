## Why

La administración paga Eliseo por unidad funcional y el modelo de negocio supone que la IA y los servidores cuestan US$ 0,02 por unidad y por mes (pitch, "Por qué es rentable"). Hoy nadie puede verificarlo: el consumo de los modelos de lenguaje solo se ve en LangSmith, que es una herramienta del equipo y no muestra qué administración ni qué edificio generó cada llamada. La administradora no tiene forma de saber cuánto usó Eliseo sus edificios, y el equipo no tiene el dato real para validar el supuesto. El programa de la materia pide además "monitoreo de costos y desempeño".

## What Changes

- **Registro de cada llamada al LLM:** las cinco llamadas del proyecto (Intake, Documental y su redacción, Gastos, Mediador, Agrupador) pasan por `eliseo/llm.py`, que les adjunta un callback. Cuando el modelo responde, se guarda en la tabla nueva `consumo_llm` la administración, el edificio, el caso o el mensaje del vecino, el componente, el modelo, los tokens de entrada y de salida y el costo estimado.
- **Contexto sin tocar los agentes:** el edificio y el caso salen del `thread_id` del grafo (`<telefono>:<consorcio_id>` o `caso:<id>`), y un id por mensaje del vecino (`eliseo_turno`) que el runtime pone en la metadata del grafo. Los agentes solo dicen qué componente son al pedir su modelo.
- **Costo estimado:** precio de lista por millón de tokens de cada modelo, configurable con `ELISEO_PRECIOS_LLM`. Un modelo sin precio se registra igual, con costo vacío, y el panel lo avisa.
- **Página "Consumo" en el panel** (`/consumo`), para toda la administración:
  - el costo estimado, los tokens, el costo por mensaje de vecino y por reclamo analizado;
  - el costo por unidad funcional comparado con el supuesto del plan de negocio;
  - el costo por día, el reparto por componente y las tablas por edificio y por modelo con sus precios.
  - Se puede ver en tres períodos: últimos 30 días, este mes y mes anterior.
- El registro nunca frena una respuesta: si falla la escritura, queda en el log. `ELISEO_REGISTRAR_CONSUMO=0` lo apaga.

## Capabilities

### New Capabilities

- `consumo-llm`: registro del consumo de cada llamada al LLM, estimación del costo y resumen por administración en el panel.

### Modified Capabilities

(ninguna en `openspec/specs/`). El panel web (`docs/specs/panel-web.md`) suma la sección 4.14 con la página Consumo, su ruta y sus tres componentes nuevos.

## Impact

- **Dueño:** Bautista.
- **Depende de:** `cuentas-administracion` (administraciones, aislamiento y la base Postgres o SQLite) y del panel web (`docs/specs/panel-web.md`), cuyas reglas de componentes, estilos y textos sigue la página nueva.
- **Origen:** pitch del Discovery, diapositiva "Por qué es rentable" (supuesto de US$ 0,02 por UF por mes); DISCOVERY, factibilidad, eje **C** (costo por llamada); programa de la materia, "monitoreo de costos y desempeño".
- **Código afectado:**
  - `eliseo/llm.py`, que adjunta el callback;
  - las cinco llamadas al LLM, que nombran su componente;
  - `eliseo/grafo/runtime.py`, que agrega el id del mensaje a la metadata;
  - `eliseo/plataforma/db.py` y `escritura.py`, con la tabla y la escritura nuevas;
  - módulos nuevos `eliseo/consumo.py` y `eliseo/panel/consumo.py`;
  - `eliseo/web/`: ruta, página, tres componentes, filtros de formato y el catálogo `es_AR`.
- **Dependencias nuevas:** ninguna (los callbacks son de `langchain-core`, que ya está).
