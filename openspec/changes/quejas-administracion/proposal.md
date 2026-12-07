## Why

Cuando un vecino se queja de la administración ("La administradora es una inútil, hace un mes que nadie me contesta"), el bot no la reconoce: con el LLM la clasifica como UNKNOWN y responde la repregunta genérica ("Perdón, no te entendí bien…"), o como SEGUIMIENTO y responde "No tengo ningún reclamo ni pedido tuyo abierto". El mensaje se entendió, pero la respuesta lo ignora, y ese vecino es justo el que percibe al bot como "el administrador que no responde" (riesgo 3 del DISCOVERY, baja adopción). Lo mostró la evaluación de punta a punta: `neg-04` espera que el bot "responde neutral, no discute y ofrece canalizar el reclamo" y solo pasaba porque el juez medía el tono (`evaluation/e2e/RESULTADOS.md`, corridas del 23/11 y del 06/12/2026).

## What Changes

- Nuevo intent **QUEJA_ADMINISTRACION** en el Intake: una queja o un reproche contra la administración (que no contesta, que no hace nada, insultos dirigidos a ella). Lo detectan el prompt nuevo `intake.v4` y las reglas del modo sin LLM.
- Nueva rama `queja_administracion` en el grafo de conversación: responde sin discutir ni defender a la administración, reconoce el malestar y **abre un pedido de hablar con la administración** con la queja como mensaje, el mismo de "Hablar con la administración" (`atencion.py`): aparece en la bandeja con la charla reciente y la administración puede tomar el chat.
- Si el vecino ya tiene un pedido de hablar abierto, no se abre otro: se le dice que la administración ya tiene su pedido y la queja queda en ese chat.
- Una queja que además trae un pedido concreto ("la administración no hace nada y se me llueve el baño") sigue el fan-out de siempre: el reclamo va por su rama y la queja por la suya.
- El caso `neg-04` de la evaluación e2e suma el criterio **relevancia**, para que el juez mida que el bot ofrece canalizar el reclamo y no solo el tono.

## Capabilities

### New Capabilities

(ninguna)

### Modified Capabilities

- `intake-router` (en `canal-telegram-intake`, sin archivar): requirement nuevo para clasificar las quejas contra la administración.
- `grafo-orquestacion`: requirement nuevo para la rama de queja, que abre un pedido de hablar con la administración.

## Impact

- **Dueño:** Lu.
- **Depende de:** `canal-telegram-intake` (Intake y canal), `bot-conversacional` (prompt `intake.v3`, del que sale `intake.v4`) y `atencion-humana` (pedidos de hablar con la administración y un solo pedido abierto por vecino).
- **Origen:** DISCOVERY, riesgo 3 ("los vecinos perciben al bot como 'el administrador que no responde'"); caja **Intake + Router** del artefacto de arquitectura; caso negativo `neg-04` del artefacto de evaluación.
- **Código afectado:** `eliseo/schemas/intake.py` (`Intent`), `prompts/intake.v4.md` (nuevo) y `eliseo/config.py` (versión por defecto), `eliseo/grafo/stubs.py` (reglas del intake), `eliseo/grafo/conversacion.py` (rama nueva), `eliseo/textos.py`, `evaluation/casos.jsonl` y `evaluation/intake/mensajes.jsonl`, `prompts/CHANGELOG.md`.
- **Dependencias nuevas:** ninguna.
