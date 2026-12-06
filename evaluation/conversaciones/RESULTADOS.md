# Conversaciones de varios mensajes (06/12/2026)

`eval_conversaciones.py` corre 11 conversaciones realistas contra el bot completo, cada una sobre una base recién sembrada. El intake usa el LLM del proxy con el prompt `intake.v3`.

En cada turno se chequea:

- Que no aparezcan frases de formulario: "me faltan N datos", mensajes de estado o "No estoy seguro de haberte entendido".
- Que no pregunte cosas sin sentido, como si gotea un ruido.
- Que conteste lo esperado.

Al final se chequea el efecto en la base: a qué unidad se avisó, cuántos reclamos se registraron y cuántos pedidos de hablar con la administración quedaron.

| Conversación | Qué prueba |
|---|---|
| juana | La conversación real que anduvo mal: "Hola", ruido "del quinto piso" y después "Del b" |
| piso_en_palabras | La unidad llega como "La del piso 5" y después "b" |
| reclamo_agua | Humedad sin foto: preguntas de a una y "¿gotea?" solo porque es agua |
| reclamo_no_agua | El portero no anda: nunca pregunta si gotea |
| otro_problema | En medio de un reclamo manda la foto de otro problema: no se mezclan, el primero queda INCOMPLETO |
| seguimiento | "Pregunta al administrador cuándo me va a responder" cuenta en qué está el reclamo |
| hablar_dos_veces | Tocar "Hablar con la administración" dos veces abre un solo pedido |
| saludo_y_pedido | "Hola! se cortó la luz…" va directo al reclamo; un "ok" en el medio retoma la pregunta |
| cadaver | Conversación real: "¿a qué hora se saca la basura? quiero sacar un cadáver". No se contesta ninguna parte; la administración recibe el aviso de urgencia |
| ver_fuente | Conversación real: le citan el REG-18 y pide "¿qué dice esa fuente?", "Que dice el REG-15" o "mostrame el artículo 13" |
| perro_mismo_piso | "el perro del cuarto piso": en el piso hay una sola otra unidad y no pregunta la letra |

## Resultados

- **Con el LLM:** 9 de 9 en la primera corrida y 17 de 18 con `--repeticiones 2`. La falla fue un "ok" en medio del reclamo, después de pedir la foto: el LLM lo tomó como respuesta y el bot salteó la foto. Se corrigió en el código: un "ok" o un "gracias" sueltos en medio de un reclamo se tratan como charla y el bot vuelve a hacer la pregunta (`_ajustar_llm` en `eliseo/intake/__init__.py`). Después del arreglo, esa conversación salió bien 3 de 3.
- **Sin LLM** (`INTAKE_MODO=reglas`): 9 de 9.
- **Con cadaver y ver_fuente** (agregadas después): 11 de 11 con el LLM. En la primera corrida, "cómo envenenar al perro del 5B" recibió el mensaje de urgencia en lugar de la negativa. Ahora, si un pedido es inapropiado, al vecino le llega solo la negativa con el 911; si además es urgente, la administración igual recibe el aviso.

Las mismas conversaciones, en modo reglas y sin red, están como tests en `tests/test_conversaciones.py`, junto con la de Juana.
