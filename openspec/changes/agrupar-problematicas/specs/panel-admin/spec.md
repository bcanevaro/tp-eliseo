## ADDED Requirements

### Requirement: Bandeja por grupo
La bandeja SHALL mostrar una sola fila por grupo, en la sección del tipo del grupo (urgencias, pendientes de aprobación o consultas sin fuente), con el texto del principal, la cantidad de vecinos que lo reportaron, sus unidades y la fecha del último reporte. Un grupo SHALL subir al tope de su sección cuando se le suma un reporte. Los elementos sin grupo SHALL verse como hoy.

#### Scenario: Corte de agua con cinco vecinos
- **WHEN** cinco vecinos reportaron el corte de agua y fueron agrupados
- **THEN** la sección de urgencias muestra una fila "5 vecinos" con sus unidades, no cinco filas

### Requirement: Detalle del grupo
El detalle de un caso o una derivación agrupada SHALL listar a todos los reportes del grupo con su vecino, unidad, fecha, texto y fotos, y por cada adherente quién lo agrupó, con la confianza y el motivo si fue el Agrupador. Lo decidido por el Agrupador SHALL marcarse como escrito por la IA. Desde el detalle el administrador SHALL poder separar cada adherente y agrupar el elemento con otro abierto del mismo tipo.

#### Scenario: Revisar un agrupamiento
- **WHEN** el administrador abre el caso del ascensor con tres vecinos
- **THEN** ve los tres reportes, y en cada adherente "agrupado por IA" con su confianza y su motivo, y un botón para separarlo

#### Scenario: Separar con confirmación
- **WHEN** el administrador toca "Separar" en un adherente
- **THEN** el panel pide confirmación y, al confirmar, el reporte sale del grupo y aparece como elemento propio en la bandeja

### Requirement: Respuesta manual a un grupo
Al responder manualmente una urgencia o una consulta sin fuente agrupada, la respuesta SHALL enviarse a todos los vecinos del grupo y SHALL resolver todos sus elementos. Antes de enviar, el panel SHALL mostrar a cuántos vecinos y a qué unidades llega.

#### Scenario: Respuesta a la consulta de la pileta
- **WHEN** el administrador responde la consulta agrupada de la pileta
- **THEN** los dos vecinos la reciben en Telegram identificada como de la administración y la fila desaparece de la bandeja
