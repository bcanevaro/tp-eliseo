## 1. Registro

- [x] 1.1 Tabla `consumo_llm` (con índice por administración y día) en el esquema de los dos motores y en `TABLAS`
- [x] 1.2 `escritura.registrar_consumo`: edificio desde el caso, administración desde el edificio, día de Buenos Aires
- [x] 1.3 `eliseo/consumo.py`: precios por defecto y `ELISEO_PRECIOS_LLM`, costo, uso de la respuesta, contexto desde la metadata y `RegistroConsumo`
- [x] 1.4 `llm.py` adjunta el callback a cada modelo; cada llamada del proyecto nombra su componente
- [x] 1.5 `runtime.procesar_mensaje` agrega `eliseo_turno` a la metadata del grafo
- [x] 1.6 `ELISEO_REGISTRAR_CONSUMO=0` apaga el registro; una falla al escribir no frena la respuesta

## 2. Panel

- [x] 2.1 `eliseo/panel/consumo.py`: períodos y resumen por administración (totales, por día, por componente, por edificio, por modelo)
- [x] 2.2 Ruta `GET /consumo` y página `pages/consumo.html` con su CSS de página
- [x] 2.3 Componentes `metric_tile`, `bar_chart` y `share_list`, con su CSS
- [x] 2.4 "Consumo" en la barra de navegación; filtros `usd`, `entero` y `porcentaje`; catálogo `es_AR` actualizado
- [x] 2.5 Sección 4.14 en `docs/specs/panel-web.md` y la pantalla en `docs/panel/README.md`

## 3. Tests

- [x] 3.1 `tests/test_consumo.py`: costo, precios, registro desde una conversación y desde un caso, callback dentro de un grafo, aislamiento y períodos
- [x] 3.2 `tests/web/test_consumo.py`: página vacía y con datos, modelo sin precio, períodos, aislamiento entre administraciones y fragmento HTMX
- [x] 3.3 `tests/web/test_reglas.py` pasa con los componentes nuevos; suite completa en SQLite y en Postgres
- [ ] 3.4 Con el bot real: medir una semana de uso, anotar en `evaluation/consumo/RESULTADOS.md` el costo por mensaje, por reclamo y por unidad funcional, y compararlo con el supuesto de US$ 0,02 del pitch
