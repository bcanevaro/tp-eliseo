## 1. Contratos y datos

- [x] 1.1 `eliseo/schemas/caso.py`: `PlanCaso` (pasos limpios, 1 a 12, hasta 200 caracteres cada uno)
- [x] 1.2 `eliseo/plataforma/db.py`: tablas `pasos_caso` y `seguimiento_caso` (en `TABLAS`)
- [x] 1.3 `eliseo/plataforma/seguimiento.py`: plan (guardar si falta, agregar, editar, tildar, quitar, mover) e historial (registrar con clave, entradas)

## 2. Planificador

- [x] 2.1 `eliseo/agentes/planificador/`: contexto escapado, salida estructurada `PlanCaso`, fallback `plan_codigo` según la recomendación, `PLANIFICADOR_MODO`
- [x] 2.2 Prompt `prompts/plan.v1.md` y fila en `prompts/CHANGELOG.md`
- [x] 2.3 Nodo `planificar` en el grafo de caso (después de verificar o del fallback) y plan guardado en `a_aprobacion`
- [x] 2.4 Componente de consumo `planificador` ("Planes de seguimiento de casos")

## 3. Panel

- [x] 3.1 `eliseo/panel/seguimiento.py`: vista, checklist, armar plan con IA, mensajes a los involucrados con `lote`, cierre manual (adherentes y grupo), aislamiento por administración
- [x] 3.2 `eliseo/web/rutas/seguimiento.py`: rutas del plan, mensajes y cierre (HTMX o 303/página, 422 con error)
- [x] 3.3 Componente `task_list`, parciales `caso_plan`, `caso_mensajes`, `caso_cierre`, `caso_seguimiento` y `caso_cerrado`; `confirm_dialog` con `campos_en_form`
- [x] 3.4 "Aprobado · en curso" y pestaña "En curso"; seguimiento fuera de banda al decidir; "Mejorar con IA" en el mensaje de seguimiento
- [x] 3.5 Textos en `messages.po` (`python -m eliseo.web.i18n`)

## 4. Tests (pytest)

- [x] 4.1 `tests/test_seguimiento.py`: plan en el grafo, aprobar no cierra, Planificador con modelo falso (ok, falla, inyección), plan por reglas, plan no se pisa, checklist, mensajes (lote, grupo, inválidos), cierre (grupo, sin aviso, rechazo, sin decisión), aislamiento
- [x] 4.2 `tests/web/test_seguimiento.py`: página en curso y pendiente, tildar con y sin HTMX, editar/mover/quitar, 422, armar plan, mensajes, cierre por HTMX y sin HTMX, CSRF y otra administración, seguimiento fuera de banda al aprobar

## 5. Evaluación en LangSmith

- [ ] 5.1 Dataset con los casos del artefacto (humedad con inspección, montante del consorcio, filtración de una unidad, ascensor agrupado) y un juez que verifique que el plan sigue la recomendación, termina confirmando con el vecino y no inventa datos

## 6. Documentación

- [x] 6.1 `docs/panel/operacion.md`: seguimiento, plan, mensajes y cierre; tablas nuevas en bases existentes
- [x] 6.2 `.env.example`: `PROMPT_PLAN_VERSION` y `PLANIFICADOR_MODO`
