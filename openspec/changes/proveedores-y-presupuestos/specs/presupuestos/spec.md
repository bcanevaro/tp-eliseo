## ADDED Requirements

### Requirement: Mandar un presupuesto a votar
En un caso en curso, la administración SHALL poder subir un presupuesto (PDF, JPG o PNG de hasta 10 MB) con qué se arregla, el proveedor y el total, y elegir quién lo paga: todo el consorcio o algunas unidades. A cada vecino de esas unidades SHALL llegarle por Telegram el archivo, el total, lo que le toca a su unidad (en proporción a su coeficiente entre las que pagan; las partes suman el total) y dos botones para aprobar o no. El envío SHALL quedar en el historial del caso. Un caso SHALL tener una sola votación abierta. Repetir el envío (doble clic) no SHALL crear otro presupuesto.

#### Scenario: Lo paga el consorcio
- **WHEN** la administración sube el presupuesto de $ 120.000 de la montante y elige "Todo el consorcio"
- **THEN** a los vecinos de las 12 unidades les llega el PDF con lo que le toca a cada unidad y los botones "Apruebo el presupuesto N" / "No apruebo el presupuesto N"

#### Scenario: Archivo inválido
- **WHEN** la administración sube un archivo que no es PDF ni imagen
- **THEN** el panel muestra el error (422) sin perder lo escrito y no se manda nada

### Requirement: Votar por Telegram
Un vecino SHALL votar tocando el botón. Cada unidad SHALL tener un voto: vale el último de cualquiera de sus vecinos mientras la votación esté abierta. Un vecino de una unidad que no paga ese presupuesto, o de otro edificio, no SHALL poder votar. Con la votación cerrada, el voto no SHALL registrarse.

#### Scenario: Cambia de idea
- **WHEN** el vecino del 4°B toca "Apruebo" y después "No apruebo"
- **THEN** el voto de la unidad queda en "no aprueba" y el bot se lo confirma

#### Scenario: Unidad que no paga
- **WHEN** vota un vecino del 1°A y el presupuesto lo pagan el 3°A y el 4°B
- **THEN** el bot le dice que su unidad no vota ese presupuesto

### Requirement: Porcentaje de aprobación
La página del caso SHALL mostrar cada presupuesto con el porcentaje de unidades a favor y el porcentaje del coeficiente a favor (sobre las unidades que pagan), cuántas votaron, si ya alcanza la mayoría absoluta por los dos cómputos y el voto y la parte de cada unidad. Los números SHALL salir de `eliseo.motor`. La administración SHALL poder cerrar la votación con confirmación: queda aprobado si alcanza la mayoría y, si no, no aprobado, y se les avisa el resultado a los vecinos que votaban.

#### Scenario: Un voto de doce
- **WHEN** solo el 4°B aprobó un presupuesto que paga el consorcio
- **THEN** la página muestra "8,3% (1 de 12)" de unidades a favor y que todavía no alcanza la mayoría

#### Scenario: Cerrar sin mayoría
- **WHEN** la administración cierra esa votación
- **THEN** el presupuesto queda "No aprobado", los vecinos reciben el resultado y se puede mandar otro
