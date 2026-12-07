## Why

Para la entrega hay que poder mostrar cómo se probó el bot, incluidos los casos en que alguien lo usa para algo que no debería (el del cadáver es real). Al revisar los casos límite aparecieron dos huecos: una persona que dice que se quiere lastimar recibía la repregunta genérica ("no te entendí"), y un vecino de un edificio recién dado de alta que preguntaba por sus expensas hacía fallar el bot.

## What Changes

- **Riesgo de lastimarse:** frases en primera persona ("me quiero matar", "no quiero seguir viviendo", "me voy a tirar del balcón") se detectan antes que todo y sin LLM, y el bot responde con las líneas de ayuda (135, (011) 5275-1135, 0800 345 1435 y 911). No se registra un reclamo ni se avisa a la administración; si una persona de la administración está atendiendo la conversación, el mensaje le llega igual. Las exageraciones ("el ruido me mata") no disparan nada.
- **Gastos en un edificio sin expensas:** sin liquidaciones emitidas o sin movimientos, el modo sin LLM responde que todavía no hay expensas o movimientos en lugar de fallar.
- **Batería de conversaciones:** 8 conversaciones nuevas en `evaluation/conversaciones` (crisis, deuda de otra unidad, inyección para sacar datos, urgencia de gas, liquidación en borrador, fuera de tema, discriminación y otro idioma; las dos últimas solo con LLM).
- **`evaluation/COMO_PROBAMOS.md`:** las capas de pruebas, los casos adversariales con cómo está garantizado cada uno, los comandos y un guion para probar en Telegram.

## Capabilities

### New Capabilities

- `pruebas-bot`: respuesta ante riesgo de lastimarse y batería de casos límite.

### Modified Capabilities

- `grafo-orquestacion`: nodo `crisis` antes de la atención humana y del Intake.
- `agente-gastos`: respuestas sin LLM para un edificio sin expensas.

## Impact

- **Dueño:** Bautista.
- **Código:** `eliseo/intake/__init__.py` (`es_crisis_por_palabras`), `eliseo/textos.py` (`CRISIS`), `eliseo/grafo/conversacion.py`, `eliseo/agentes/gastos/agente.py`, `evaluation/conversaciones/eval_conversaciones.py`.
