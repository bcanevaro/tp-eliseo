## MODIFIED Requirements

### Requirement: Urgencias sin espera
Si `ResultadoIntake.urgencia` es verdadero (por ejemplo, olor a gas o una persona atrapada en el ascensor), el grafo SHALL responder al vecino con el teléfono de emergencias, antes y con independencia de cualquier otro paso. Si la urgencia es la misma problemática que una urgencia abierta del consorcio, SHALL sumarse a ese grupo sin un nuevo aviso inmediato al administrador; si no, SHALL avisar de inmediato al administrador. El agrupamiento nunca SHALL demorar ni suprimir la respuesta al vecino.

#### Scenario: Olor a gas
- **WHEN** el vecino escribe "hay mucho olor a gas en el palier"
- **THEN** el administrador recibe un aviso urgente y el vecino recibe el número de emergencias en la misma respuesta, sin esperar un dictamen

#### Scenario: Segundo aviso del mismo corte
- **WHEN** a las 23:10 un vecino avisa que no hay agua y a las 23:25 otro vecino del mismo consorcio avisa lo mismo
- **THEN** el chat de la administración recibe un solo aviso urgente, los dos vecinos reciben el teléfono de emergencias y la bandeja muestra una urgencia con dos vecinos

## ADDED Requirements

### Requirement: Registro de reclamos con agrupamiento
Cuando un reclamo queda completo, el nodo `registrar_caso` SHALL registrarlo y consultar al Agrupador. Si se suma a un grupo, el caso SHALL pasar a AGRUPADO, no SHALL lanzarse un grafo de caso para él y el vecino SHALL recibir su número de caso y que el problema ya estaba registrado. Si no, SHALL seguir como hoy: REGISTRADO y grafo de caso propio. Si el principal ya fue aprobado, el adherente SHALL recibir además el mensaje aprobado de ese dictamen.

#### Scenario: Tercer reclamo del ascensor
- **WHEN** un vecino completa un reclamo del ascensor y ya hay un caso principal del ascensor en PENDIENTE_APROBACION
- **THEN** su caso queda AGRUPADO con número propio, no se corre un nuevo Mediador y el vecino recibe "ya teníamos registrado este problema"

#### Scenario: Principal ya aprobado
- **WHEN** un vecino reclama por el ascensor y el caso principal ya fue aprobado con inspección
- **THEN** su caso se suma al grupo, pasa a APROBADO y el vecino recibe el mensaje aprobado con su número de caso y las fuentes

### Requirement: Consultas sin fuente agrupadas
Cuando una consulta se deriva por falta de fuente, el sistema SHALL consultar al Agrupador y sumarla a la derivación sin fuente abierta que sea la misma pregunta, o abrir una nueva. El vecino SHALL recibir la misma respuesta de derivación en los dos casos.

#### Scenario: Misma pregunta sobre la pileta
- **WHEN** dos vecinos preguntan en el mismo día hasta qué hora se puede usar la pileta y el reglamento no lo dice
- **THEN** la bandeja muestra una sola consulta sin fuente con dos vecinos
