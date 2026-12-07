## ADDED Requirements

### Requirement: Agenda de proveedores del edificio
La sección Documentos del edificio SHALL mostrar los proveedores del edificio (rubro, nombre, teléfono y notas) y SHALL permitir agregarlos, editarlos y quitarlos. El rubro SHALL ser uno de una lista fija. Un proveedor sin nombre o con un teléfono de menos de 6 dígitos no SHALL guardarse. Cada administración SHALL ver y editar solo los proveedores de sus edificios.

#### Scenario: Cargar al técnico del aire
- **WHEN** la administración agrega "Frío Sur", rubro Aire acondicionado, teléfono "11 4555-1234"
- **THEN** el proveedor queda en la tabla del edificio y el bot ya lo puede pasar

#### Scenario: Teléfono incompleto
- **WHEN** la administración guarda un proveedor con teléfono "123"
- **THEN** el panel muestra el error y no guarda nada (422)

### Requirement: A quién llamar por algo de la unidad
Cuando un vecino pregunta a quién llamar por algo de su propia unidad que arregla y paga él, el bot SHALL contestar con el nombre y el teléfono del proveedor del rubro, tal como están cargados, y SHALL aclarar que lo coordina y lo paga él. No SHALL abrir un caso. El teléfono no SHALL salir de un LLM. Si hay varios del rubro, SHALL listarlos; si no hay ninguno, SHALL decirlo y ofrecer hablar con la administración. Si el problema está en una parte común o hay dudas de quién es la responsabilidad, el mensaje SHALL tratarse como reclamo.

#### Scenario: Se rompió el aire
- **WHEN** el vecino del 4°B escribe "Se me rompió el aire acondicionado, ¿a quién puedo llamar?" y el edificio tiene a Frío Sur
- **THEN** el bot le pasa "Frío Sur (aire acondicionado): 11 4555-1234" y no se registra un caso

#### Scenario: Pérdida en el palier
- **WHEN** el vecino escribe "Hay una pérdida de agua en el palier, ¿a quién llamo?"
- **THEN** el bot carga el reclamo y no pasa el teléfono del plomero

#### Scenario: Sin proveedor del rubro
- **WHEN** el vecino pide un técnico de aire y el edificio no tiene ninguno
- **THEN** el bot dice que la administración no tiene uno cargado y ofrece "Hablar con la administración"

### Requirement: Proveedores en el plan
El Planificador SHALL recibir los proveedores del edificio y, cuando un paso necesita a alguien de un rubro cargado, SHALL nombrarlo con su teléfono. Un teléfono que no es de un proveedor cargado no SHALL quedar en el plan.

#### Scenario: Plomero cargado
- **WHEN** se analiza una pérdida de la montante y el edificio tiene a Plomería Rossi
- **THEN** el plan dice "… Plomería Rossi (11 4555-1234)" en el paso de inspección o de presupuesto
