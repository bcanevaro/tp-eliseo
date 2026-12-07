## ADDED Requirements

### Requirement: Reglamento o acta en PDF
El panel SHALL aceptar el reglamento o un acta en PDF con texto seleccionable y convertirlo al formato del corpus sin LLM, mostrando la misma vista previa que un Markdown antes de guardar.

#### Scenario: Reglamento en PDF
- **WHEN** la administración sube un PDF de reglamento con encabezados como «ARTÍCULO 1°: OBJETO.» o «Art. 3 -»
- **THEN** la vista previa muestra un `REG-<n>` por artículo, con un título corto y el texto completo del artículo (líneas unidas y cortes de palabra reparados), y la fecha detectada en el documento

#### Scenario: Acta en PDF
- **WHEN** sube un acta con puntos «PRIMERO:», «Punto 2» o «1)»
- **THEN** cada punto queda como `ACTA-<fecha>#<n>`; una lista numerada dentro de un punto no se toma por un punto nuevo

#### Scenario: PDF sin fecha
- **WHEN** el PDF no dice su fecha y el formulario no la trae
- **THEN** la revisión falla con "Falta la fecha del documento"; con la fecha del formulario, pasa

#### Scenario: PDF inservible
- **WHEN** el PDF está dañado, tiene contraseña, es una imagen escaneada o no tiene artículos ni puntos reconocibles
- **THEN** no se guarda y la administración ve por qué y qué hacer (OCR, otra copia o subirlo en Markdown)

#### Scenario: Original
- **WHEN** se confirma un PDF
- **THEN** los agentes usan el texto convertido y el original descargable es el PDF
