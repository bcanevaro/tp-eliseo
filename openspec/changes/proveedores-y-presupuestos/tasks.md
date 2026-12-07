## 1. Datos y contratos

- [x] 1.1 `eliseo/plataforma/db.py`: tablas `proveedores`, `presupuestos` y `votos_presupuesto` (en `TABLAS`)
- [x] 1.2 `eliseo/schemas/intake.py`: `Intent.PROVEEDOR` y `PedidoProveedor`; `eliseo/schemas/canal.py`: `MensajeSaliente.documento`
- [x] 1.3 `eliseo/proveedores.py`: rubros, rubros en un texto, agenda y respuesta del bot
- [x] 1.4 `eliseo/presupuestos.py`: crear, votantes con su parte, voto por botón, resultado con `eliseo.motor`, cerrar

## 2. Bot

- [x] 2.1 Intake v4 (`prompts/intake.v4.md`) y reglas (`pide_proveedor`, partes comunes → reclamo)
- [x] 2.2 Nodos `proveedores` y `votar_presupuesto` en el grafo de conversación
- [x] 2.3 `eliseo/canal/bot.py`: manda el archivo antes del texto

## 3. Planificador

- [x] 3.1 `<proveedores>` en el contexto, `plan.v2`, plan por reglas con proveedor y `sin_telefonos_ajenos`

## 4. Panel

- [x] 4.1 `eliseo/panel/proveedores.py` y rutas `/proveedores` (tabla y formulario en Documentos)
- [x] 4.2 `eliseo/panel/presupuestos.py` y rutas `/casos/{id}/presupuestos` (subir, cerrar, descargar)
- [x] 4.3 Componente `vote_meter` y parcial `caso_presupuestos`; historial fuera de banda
- [x] 4.4 Textos en `messages.po`; versiones por defecto `intake=v4`, `plan=v2`; `.env.example` y CHANGELOG de prompts

## 5. Tests

- [x] 5.1 `tests/test_proveedores_presupuestos.py`: rubros, agenda, intake por reglas, bot (con y sin proveedor, parte común), plan con proveedor y teléfonos ajenos, montos, partes, votos por Telegram, mayoría y cierre
- [x] 5.2 `tests/web/test_proveedores_presupuestos.py`: Documentos con proveedores, agregar/editar/quitar, 422, presupuesto por HTMX con porcentaje, archivo inválido, cerrar sin HTMX, descarga, CSRF y aislamiento

## 6. Evaluación

- [ ] 6.1 Casos del intake v4 en el dataset de LangSmith: "¿a quién llamo?" por algo propio (PROVEEDOR) contra parte común o dudas de responsabilidad (RECLAMO)
