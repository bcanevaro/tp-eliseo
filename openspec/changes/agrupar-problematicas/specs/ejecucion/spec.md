## ADDED Requirements

### Requirement: Ejecución sobre todo el grupo
Al aprobar, modificar o rechazar el caso principal de un grupo, la ejecución SHALL enviar el mensaje final a cada vecino del grupo con su propio número de caso, SHALL pasar cada adherente al mismo estado que el principal y SHALL crear un solo pedido (de inspección o de trabajo) y un solo precedente por grupo. La clave de idempotencia del mensaje de cada adherente SHALL incluir su caso (`dictamen:<id>:vecino:<caso_id>`), de modo que reintentar no duplique envíos y un adherente que se suma más tarde reciba el suyo.

#### Scenario: Aprobación del ascensor
- **WHEN** el administrador aprueba la inspección del caso principal del ascensor, que tiene dos adherentes
- **THEN** los tres vecinos reciben el mensaje con su número de caso y las fuentes, se crea un único pedido de inspección y los tres casos pasan a APROBADO

#### Scenario: Reintento
- **WHEN** la ejecución del grupo se corta después de enviar a dos de los tres vecinos y se reintenta
- **THEN** solo se encola el mensaje que faltaba

### Requirement: Vista previa con todos los destinatarios
La confirmación previa a una decisión o a una respuesta manual sobre un grupo SHALL listar a todos los destinatarios (nombre y unidad) e indicar cuáles no tienen el chat vinculado.

#### Scenario: Un vecino sin chat
- **WHEN** el administrador va a aprobar un grupo y uno de los vecinos no tiene Telegram vinculado
- **THEN** la vista previa lo marca como "sin chat vinculado" antes de confirmar
