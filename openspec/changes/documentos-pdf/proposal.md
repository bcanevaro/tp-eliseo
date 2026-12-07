## Why

Las administraciones tienen el reglamento de copropiedad y las actas en PDF. El panel solo aceptaba un Markdown con el formato del corpus (`## REG-<n> · <título>`), que ninguna administradora va a escribir a mano: para dar de alta un edificio nuevo hacía falta que alguien del equipo convirtiera el documento.

## What Changes

- **Subir el PDF** en Documentos: se extrae el texto (pypdf) y se parte por artículos («Artículo 1°», «Art. 2», «ARTÍCULO PRIMERO», «Artículo décimo quinto») o por puntos del orden del día («Punto 1», «PRIMERO:», «1)»). La fecha se toma del texto («15 de junio de 1998», «a los 18 días del mes de abril de 2023», «05/11/2024») o de un campo opcional del formulario.
- **Sin LLM:** los agentes citan ese texto palabra por palabra y el verificador lo compara con la respuesta; un modelo que lo resuma o lo reescriba rompería las citas. La conversión es determinística, así que la vista previa y lo que se guarda son iguales.
- El resultado pasa por la misma validación y vista previa que un Markdown. Se guarda el texto convertido (lo que usan los agentes) y el PDF como original (se descarga como `application/pdf`).
- Mensajes claros para un PDF escaneado (sin texto), con contraseña, dañado o sin artículos reconocibles.

## Capabilities

### New Capabilities

- `documentos-pdf`: conversión de reglamentos y actas en PDF al formato del corpus.

### Modified Capabilities

- `documentos-consorcio` (panel, FR-101): el archivo puede ser PDF.

## Impact

- **Dueño:** Bautista.
- **Código:** `eliseo/pdf_documentos.py` (nuevo), `eliseo/panel/documentos.py`, `eliseo/web/rutas/documentos.py`, `partials/documentos_subida.html`, `eliseo/archivos.py` (tipo del original en Storage).
- **Dependencia nueva:** `pypdf` (Python puro).
- **Fuera de alcance:** OCR de PDF escaneados y documentos con artículos sin numerar.
