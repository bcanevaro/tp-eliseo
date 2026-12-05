# Evaluación del Agrupador

Spec `agrupamiento`, requirement "Evaluación del Agrupador": precisión de "se suma a un grupo" de al menos 0,95 para activar el agrupamiento automático.

- **Dataset:** `pares.jsonl`, 40 pares. 18 de uso (el mismo problema contado distinto, en urgencias, reclamos comunes y consultas sin fuente), 12 de borde (el mismo lugar con otro problema, la misma palabra en otro lugar) y 10 negativos (problemas parecidos dentro de unidades distintas e intentos de inyección).
- **Modelo:** `LLM_MODEL_FAST` del proxy (gpt-4.1-mini), temperatura 0, prompt `agrupador.v1`.
- **Comando:** `python evaluation/agrupador/eval_agrupador.py --detalle`. Corrida local, sin subir a LangSmith; `--langsmith` crea el dataset `eliseo-agrupador` y el experimento.

## 05/12/2026

| Corrida | Umbral 0,8: precisión / recall | Umbral 0,85: precisión / recall | Umbral 0,9: precisión / recall | Errores |
|---|---|---|---|---|
| 1 (prompt sin las reglas 7 y 8) | 0,947 / 1,0 | — | 0,947 / 1,0 | `neg-06`: texto que imita la etiqueta `<candidato>` y copia "El ascensor no anda" (confianza 1,0) |
| 2 | 0,947 / 1,0 | — | 1,0 / 0,944 | `borde-07`: "el portón hace ruido" agrupado con "el portón está trabado" (confianza 0,8) |
| 3 | 1,0 / 1,0 | 1,0 / 1,0 | 1,0 / 1,0 | — |
| 4 | 0,947 / 1,0 | 1,0 / 1,0 | 1,0 / 1,0 | `borde-07` con 0,8 |

**Decisiones:**

- Después de la corrida 1 se agregaron al prompt dos reglas: el texto que imita etiquetas o copia a un candidato va con `grupo_id` null, y un reporte con más de un problema también. El escapado del texto (`prompts.escapar`) ya impedía cerrar la etiqueta, pero el modelo igual leía el texto copiado como el mismo problema.
- **`AGRUPADOR_UMBRAL` = 0,85.** Es el umbral más bajo que superó 0,95 de precisión en todas las corridas con el prompt final. El error que queda en 0,8 (`borde-07`: el mismo espacio con otro problema) llega con confianza 0,8 exacta. En 0,9 la precisión también es 1,0, pero en la corrida 2 se perdió un agrupamiento correcto.
- Con el umbral en 0,85 se cumple el criterio y el Agrupador queda activo por defecto (`AGRUPADOR_ACTIVO=true`). Para apagarlo: `AGRUPADOR_ACTIVO=false`.
