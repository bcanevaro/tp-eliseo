## Context

El bot es un grafo de LangGraph con un intake LLM que clasifica y un workflow de código que decide. El panel es FastAPI + Jinja + HTMX. El change `seguimiento-casos` dejó el caso en curso con un plan, mensajes a los involucrados por la outbox y un historial. `eliseo.motor` ya tiene `prorratear` (mayor resto) y `evaluar_mayoria` (doble cómputo del art. 2060).

## Goals / Non-Goals

**Goals:** que el bot conteste "¿a quién llamo?" con un teléfono real; que el plan nombre al proveedor; que un presupuesto se vote por Telegram y el panel muestre el porcentaje.

**Non-Goals:** asambleas formales (quórum, actas, poderes), pagos o liquidación del gasto, presupuestos comparativos, que el vecino suba presupuestos.

## Decisions

### D1. Proveedores como tabla, no como documento Markdown
Los reglamentos y actas se suben en Markdown porque el bot los cita. Un teléfono no se cita: se copia tal cual. Una tabla (rubro de una lista fija, nombre, teléfono, notas) se edita en el panel sin plantilla y el código busca por rubro sin LLM. Se muestra en la sección Documentos del edificio porque la administración la piensa como parte de su documentación. *Alternativa descartada:* un documento `PROV-n` indexado; el retriever podría mezclar teléfonos y el verificador de citas no aplica.

### D2. El LLM elige el rubro, el código pone el teléfono
El intake v4 devuelve `proveedor.rubro` (uno de la lista) y nunca un nombre ni un teléfono. El nodo `proveedores` busca en la base; si el rubro no vino o no tiene proveedor, prueba con los rubros que se leen en el texto (`rubros_en_texto`: la cosa rota pesa más que el síntoma, "el aire gotea" es aire acondicionado). El intake por reglas (sin LLM) detecta la pregunta con un patrón y, si menciona una parte común o a otra unidad, la deja como reclamo.

### D3. PROVEEDOR solo para lo que paga el vecino
La frontera es la responsabilidad: un artefacto de la unidad que no afecta a nadie es del vecino (le pasamos el teléfono); una parte común o algo que puede venir de otra unidad o de la columna es un reclamo, porque hay que definir quién paga. Ante la duda, RECLAMO (rule del prompt y lista `_PARTE_COMUN` de las reglas). La respuesta le recuerda al vecino que, si resulta ser del edificio, lo cuente y se carga como reclamo.

### D4. El plan nombra proveedores con teléfonos verificados
`plan.v2` recibe `<proveedores>` y nombra al del rubro. `sin_telefonos_ajenos` saca de los pasos cualquier número de 8 dígitos o más que no sea de un proveedor cargado. El plan por reglas elige el proveedor con `rubros_en_texto` sobre el relato y el dictamen.

### D5. Una votación por caso, un voto por unidad, mayoría absoluta del motor
Los votantes se fijan al crear el presupuesto (`votos_presupuesto`, con el coeficiente de cada unidad en ese momento). Vale el último voto de cualquier vecino de la unidad, mientras esté abierta. El porcentaje y si alcanza salen de `motor.evaluar_mayoria(…, "absoluta")` sobre las unidades que pagan: hacen falta más de la mitad de las unidades **y** más de la mitad del coeficiente. Si pagan algunas unidades, cada una paga en proporción a su coeficiente entre ellas (mayor resto con fracciones exactas; la suma es el monto). Hay una votación abierta por caso: para mandar otra, se cierra la anterior. Al cerrar, aprobado o rechazado según la mayoría en ese momento y aviso del resultado.

### D6. El voto entra por un botón, sin LLM
El mensaje trae dos botones de respuesta rápida con el número del presupuesto. `_despues_de_identificar` reconoce el texto exacto ("Apruebo el presupuesto 3", con variantes de mayúsculas y "#") antes del intake y va al nodo `votar_presupuesto`. Así un voto no depende de la clasificación y un vecino de una unidad que no paga, o de otro edificio, no puede votar.

### D7. El archivo viaja con el mensaje
`MensajeSaliente.documento` (ruta de `eliseo.archivos`) y `documento_nombre`. El bot manda el archivo y después el texto con los botones. El archivo se guarda como los documentos (Storage o disco) con un sufijo al azar.

## Risks / Trade-offs

- [Un vecino vota por toda la unidad] → Es la regla del consorcio (un voto por unidad); el panel muestra quién votó y se puede cambiar el voto hasta el cierre.
- [La mayoría absoluta no es la que pide cada gasto] → El reglamento puede pedir otra; por ahora el panel muestra los dos porcentajes y la administración decide cuándo cerrar. `evaluar_mayoria` ya acepta otros tipos.
- [Rubro mal elegido] → La respuesta dice el rubro ("Para el aire acondicionado…") y ofrece hablar con la administración si no hay.
- [Reenvío del archivo si falla el texto] → La outbox reintenta el mensaje entero; en el peor caso el vecino recibe el archivo dos veces.
