## ADDED Requirements

### Requirement: Registro de cada llamada al LLM
Toda llamada a un modelo de lenguaje del proyecto SHALL pasar por `eliseo/llm.py` y SHALL quedar registrada en `consumo_llm` cuando el modelo responde, con: administración, edificio, caso o mensaje del vecino (si los hay), componente que llamó (`intake`, `documental`, `redaccion`, `gastos`, `mediador` o `agrupador`), modelo sin el prefijo del proveedor ni la fecha, tokens de entrada, tokens de salida, costo estimado en dólares y la fecha de Buenos Aires de la llamada. El edificio SHALL salir del hilo del grafo y la administración, del edificio; nunca de un dato que mande el LLM.

#### Scenario: Consulta de un vecino
- **WHEN** la vecina del 4°B de Rivadavia 4520 pregunta "¿Puedo tener un perro?" y el Intake y Documental llaman al modelo
- **THEN** quedan dos filas de la Administración Méndez y de R4520, con el mismo id de mensaje y los componentes `intake` y `documental`

#### Scenario: Análisis de un reclamo
- **WHEN** el Mediador redacta el dictamen del caso 12 de Corrientes 1200
- **THEN** la fila queda con `caso_id` 12, el edificio Corrientes 1200 y su administración

#### Scenario: Llamada fuera del grafo
- **WHEN** un script de evaluación llama al Intake directamente, sin hilo
- **THEN** la fila queda sin administración y no aparece en el panel de ninguna

#### Scenario: Falla al escribir
- **WHEN** la base no responde al registrar el consumo
- **THEN** el error queda en el log y el vecino recibe su respuesta normal

### Requirement: Costo estimado con precios configurables
El costo de una llamada SHALL ser `(tokens de entrada × precio de entrada + tokens de salida × precio de salida) / 1.000.000`, con el precio de lista por millón de tokens de ese modelo. Los precios por defecto SHALL poder ampliarse o pisarse con `ELISEO_PRECIOS_LLM` (JSON `{"modelo": [entrada, salida]}`); un JSON inválido SHALL ignorarse con un aviso en el log. Un modelo sin precio SHALL registrarse con costo vacío. El costo se guarda al momento de la llamada: cambiar un precio no reescribe el pasado.

#### Scenario: gpt-4.1
- **WHEN** una llamada a `openai/gpt-4.1` usa 1.000 tokens de entrada y 500 de salida
- **THEN** su costo es US$ 0,006 (US$ 2 y US$ 8 por millón)

#### Scenario: Modelo nuevo sin precio
- **WHEN** el proxy empieza a usar `gpt-5.4-mini` y no hay precio configurado
- **THEN** la llamada se registra con sus tokens y costo vacío, y el panel avisa cuántas llamadas no suman al costo

### Requirement: Página Consumo del panel
El panel SHALL tener la página `GET /consumo` con el consumo de **la administración de la sesión** en un período (`30d`: últimos 30 días con hoy, que es el valor por defecto; `mes`: del 1 a hoy; `anterior`: el mes calendario anterior). La página SHALL mostrar:
- costo estimado y cantidad de llamadas;
- tokens de entrada y de salida;
- costo por mensaje de vecino;
- costo por reclamo analizado;
- costo por unidad funcional llevado a 30 días, comparado con el supuesto del plan de negocio (`ELISEO_SUPUESTO_COSTO_UF`, US$ 0,02 por defecto);
- costo por día con todos los días del período;
- reparto por componente;
- tabla por edificio (todos los activos, más los dados de baja que consumieron);
- tabla por modelo con sus precios;
- cómo se calcula.

Los cálculos SHALL hacerse en `eliseo/panel/consumo.py`, nunca en la ruta. La página SHALL seguir las reglas del panel web: componentes, estilos y textos del catálogo.

#### Scenario: Otra administración
- **WHEN** la cuenta de la Administración Pereyra abre `/consumo` y solo la Administración Méndez tiene consumo registrado
- **THEN** ve "Todavía no hay consumo en este período" y ningún dato de Méndez

#### Scenario: Supuesto superado
- **WHEN** en los últimos 30 días el costo dividido por las unidades activas supera US$ 0,02
- **THEN** la métrica "Costo por unidad funcional, por mes" muestra "Por encima del supuesto"

#### Scenario: Sin consumo
- **WHEN** no hay llamadas en el período elegido
- **THEN** la página muestra el estado vacío, sin métricas ni gráficos
