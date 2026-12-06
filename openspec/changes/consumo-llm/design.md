## Context

Todas las llamadas al LLM del proyecto salen de tres fábricas de `eliseo/llm.py` (`get_fast_model`, `get_model`, `get_reasoning_model`) y corren dentro de los grafos de LangGraph (conversación y caso), que ya tienen un `thread_id` con el edificio (`<telefono>:<consorcio_id>`) o el caso (`caso:<id>`). LangSmith registra tokens y costos, pero por proyecto y sin la administración. El panel web tiene reglas estrictas, verificadas por `tests/web/test_reglas.py`: componentes con prefijo, estilos solo desde `tokens.css`, el violeta solo para acciones y textos por el catálogo.

## Goals / Non-Goals

**Goals:** registrar cada llamada con su administración, edificio y componente sin tocar la lógica de los agentes; estimar el costo; una página del panel que le muestre a la administradora cuánto usó Eliseo y compare el costo por unidad funcional con el supuesto del plan de negocio.

**Non-Goals:**
- El costo de Pinecone (embeddings y reranker) y del servidor: se aclara en la página.
- Topes de gasto o cortes automáticos.
- Facturación.
- Consumo de las evaluaciones: quedan sin administración y no se muestran.

## Decisions

### D1. Callback de LangChain adjunto en `llm.py`
`consumo.callbacks(componente, modelo)` devuelve un `RegistroConsumo` (un `BaseCallbackHandler`) que se pasa en `callbacks=` al crear cada `ChatOpenAI`. Guarda la metadata en `on_chat_model_start` y escribe en `on_llm_end` con el `usage_metadata` del mensaje.
*Alternativas descartadas:*
- **Callbacks en la config de `invoke` del runtime:** no cubriría los modelos que se usen fuera del grafo y obliga a tocar cada invocación.
- **Leer los costos de LangSmith por API:** depende de la red, de la cuenta del equipo y no tiene la administración.
- **El endpoint de gasto del proxy LiteLLM:** necesita una clave de administración del proxy del ITBA que no tenemos.

### D2. Contexto desde la metadata del grafo
LangGraph pasa a cada llamada de un nodo la metadata del `config`, con `thread_id`.
- El edificio y el caso salen de ahí.
- `runtime.procesar_mensaje` agrega `eliseo_turno` (un id por mensaje del vecino) para medir el costo por mensaje.
- El componente lo da cada agente al pedir su modelo (`componente="intake"`…). El Mediador es el único que usa `get_reasoning_model`, así que ese es su valor por defecto (los tests del Mediador reemplazan esa función).

*Alternativa descartada:* `contextvars` puestos por cada nodo, que obliga a tocar todos los nodos y no viaja solo a los hilos de LangGraph.

### D3. Tabla `consumo_llm` sin claves foráneas, con `dia` local
Una fila por llamada. No tiene claves foráneas porque es un registro de lo que pasó: no puede frenar la baja de un edificio ni el borrado de un caso.
- `dia` es la fecha de Buenos Aires. Así los cortes por día y por período no dependen de la zona horaria del motor, y funcionan igual en SQLite y en Postgres.
- `costo_usd` es `DOUBLE PRECISION`: son estimaciones de fracciones de centavo, no montos contables (los montos de expensas siguen en TEXT con dos decimales).

### D4. Costo al momento de la llamada, con precios de lista configurables
`PRECIOS_POR_DEFECTO` tiene los precios de lista de OpenAI de los modelos que usa el proxy; `ELISEO_PRECIOS_LLM` los amplía o pisa.
- El nombre se normaliza: sin `openai/` adelante ni fecha atrás.
- Guardar el costo calculado (y no solo los tokens) conserva el precio vigente en cada momento.
- Un modelo sin precio deja el costo vacío, y el panel avisa en lugar de inventar un valor.

### D5. Página `/consumo` con el alcance de la administración
- **Alcance:** el consumo se paga por administración, así que la página no depende del edificio activo y desglosa por edificio. El alcance sale de la sesión (`administracion_id`), como el resto del panel. `eliseo/panel/consumo.py` hace las consultas; la ruta solo formatea (BR-001).
- **Períodos:** se eligen con `nav_pills`, que son enlaces simples (BR-003), como las secciones de la ficha del edificio.
- **Supuesto del plan de negocio:** el costo por unidad funcional se lleva a 30 días para compararlo con el supuesto mensual. Así, "este mes" a mitad de mes no aparece artificialmente barato.

### D6. Tres componentes nuevos con las reglas del panel
- `metric_tile`: la etiqueta, el valor grande y una nota, con un `badge` de estado opcional.
- `bar_chart`: barras de una serie, todos los días del período.
  - El dato aparece al pasar el puntero o enfocar la barra.
  - Cada barra tiene su nombre accesible.
  - El máximo se muestra arriba.
- `share_list`: el reparto de un total, con barras de proporción y la línea de detalle.

Las tres usan los tokens de `tokens.css`. Las barras van en gris de texto (`--color-text-muted`), igual que la barra de coeficientes, porque el violeta está reservado a acciones y los colores de estado tienen su propio significado (BR-022). Los formatos nuevos (`usd`, `entero` y `porcentaje`) están en `i18n.py`, junto a los que ya existían.

*Alternativa descartada:* una librería de gráficos en JS; el panel no tiene build de frontend y el límite de JS por página es de 70 KB (NFR-002).

## Risks / Trade-offs

- **El precio de lista no es lo que cobra el proxy del ITBA** → se presenta como estimación y los precios se pueden corregir sin tocar código.
- **Una escritura más por llamada** → una inserción chica frente a segundos de LLM; si falla, no frena la respuesta.
- **Volumen de la tabla** → una fila por llamada (unas pocas por mensaje). El índice `(administracion_id, dia)` cubre las consultas del panel.
