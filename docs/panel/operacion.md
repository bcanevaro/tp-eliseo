# Operación y solución de problemas

## Limitaciones conocidas

- **Un solo worker (`--workers 1`):** obligatorio al levantar `uvicorn`. Las sesiones abiertas (`SesionesAbiertas`), las revisiones pendientes de documentos entre `/revisar` y `/confirmar` (`RevisionesPendientes`) y las conversaciones del simulador de vecino (`ConversacionesSimulador`) viven en memoria del proceso. Con más de un worker los pedidos caerían en procesos distintos y perderían ese estado.
- **Reinicio del servidor:** reiniciar el proceso cierra todas las sesiones activas (los usuarios tienen que volver a ingresar), vence cualquier documento que estuviera en vista previa sin confirmar (pide volver a subir el archivo) y borra las conversaciones en curso del simulador.
- **Escritura al arrancar:** `crear_app()` genera `eliseo/web/static/css/components.css` y compila `eliseo/web/locales/es_AR/LC_MESSAGES/messages.mo`. El directorio `eliseo/web/` tiene que ser escribible por el usuario que ejecuta el proceso (tenerlo en cuenta si montás el código como solo lectura en un contenedor).
- **Mensajes de la capa de servicio sin traducir:** los errores de validación de negocio (`DatoInvalido`, errores de formato de documentos, validaciones de Pydantic) se muestran en español tal como los devuelven los módulos de servicio, sin pasar por el catálogo Babel.
- **Sin límite de tamaño para subida de documentos:** `/documentos/revisar` acepta archivos `.md` sin tope de tamaño en la aplicación; si se despliega detrás de un proxy inverso (nginx, Caddy), conviene limitar el tamaño del cuerpo ahí.
- **Historial acotado a 20 casos:** `/casos` muestra como máximo los últimos 20 casos del edificio activo, sin búsqueda ni paginación.
- **Selector de edificio y JavaScript:** desplegar el menú del selector en la barra superior depende de `static/js/app.js` (sin JS la lista queda oculta). Además, cada opción muestra solo el nombre del edificio porque la consulta de consorcios no incluye la dirección.
- **Recarga tras generar código de avisos sin HTMX:** como el código de vinculación no se guarda en sesión ni en la URL, recargar la página después de un envío sin HTMX reenvía el formulario y genera un código nuevo.
- **Sin modo oscuro ni favicon propio:** `tokens.css` concentra las variables para facilitar un tema oscuro a futuro, pero solo está implementado el tema claro.

## Solución de problemas frecuentes

### La app no arranca y pide `ELISEO_SESSION_SECRET`

`crear_app()` falla intencionalmente si `ELISEO_SESSION_SECRET` falta o tiene menos de 32 caracteres. Generá uno con:

```bash
.venv/bin/python -c "import secrets; print(secrets.token_hex(32))"
```

y exportalo en tu terminal o agregalo en `.env`.

### Al ingresar en local la sesión no queda guardada

La cookie `eliseo_sesion` agrega el atributo `Secure` automáticamente cuando el encabezado `Host` no es `localhost`, `127.0.0.1` ni `::1`. Si accedés en local por una IP de red o un hostname distinto por HTTP sin TLS, el navegador no reenvía la cookie. En desarrollo usá siempre `http://localhost:8000` o `http://127.0.0.1:8000`; en producción servilo detrás de HTTPS.

### Falla el test de catálogo de textos (`pybabel extract`) o un texto no se traduce

- Pasá siempre cadenas literales dentro de `_("...")` o `ngettext("...", "...", n)`. Expresiones como `_(MI_CONSTANTE)` no son detectadas por `pybabel extract`.
- Después de agregar o editar textos en `eliseo/web/`, corré `.venv/bin/python -m eliseo.web.i18n` para actualizar `messages.po`.
- No uses `_` como nombre de variable descartada en plantillas Jinja (`{% set _ = ... %}`) ni en funciones Python de rutas (`for _, destino in ...`), porque pisa la función de traducción `_()`. Usá `_sin_uso` o `_id`.
- En atributos HTMX dentro de plantillas, expresiones de dos palabras como `hx-include="closest form"` disparan el detector de textos sin traducir. Usá un selector de clase específico (por ejemplo, `closest .c-confirm-dialog__form`).

### Falla el test de uso del color de marca en CSS

El chequeo busca la cadena `--color-brand` en el texto completo de los archivos CSS fuera de `base.css` y de los componentes de marca autorizados. No menciones `--color-brand` ni siquiera en comentarios dentro de otros componentes CSS (como `chat_bubble.css` o `citation.css`).

### Error `UndefinedError` en un macro Jinja

El entorno Jinja usa `StrictUndefined` para detectar errores de plantilla rápido. Si un macro recibe diccionarios con claves opcionales (por ejemplo, `accion` o celdas de `data_table`), accedé con `.get("clave")` en lugar de `objeto.clave`.

### Un bloque con el atributo `hidden` sigue visible

Cuando una clase CSS declara `display: flex` o `display: grid`, esa regla tiene mayor especificidad que el estilo por defecto del navegador para `[hidden]`. Agregá explícitamente `.mi-clase[hidden] { display: none; }` en la hoja de estilos correspondiente.

### Aparece scroll horizontal en 375 px en una página con tabla

Las tablas de `data_table` se desplazan horizontalmente dentro de su tarjeta, pero dos cosas pueden romper ese aislamiento y ensanchar el documento completo:

1. **Encabezados `.u-sr-only` dentro de `<th>`:** `.u-sr-only` usa `position: absolute`. Si `.c-data-table` no tiene `position: relative`, el texto oculto del último encabezado queda posicionado respecto del documento y no queda contenido por `overflow-x: auto`.
2. **Contenedores flex intermedios sin `min-width: 0`:** en contenedores flex en columna o con `flex-wrap`, asegurá `min-width: 0` en los wrappers intermedios para que el ancho intrínseco de la tabla no expanda la columna.

### `scripts/verificar_panel.py` falla porque no encuentra Chromium

Playwright necesita el binario de Chromium descargado en la máquina. Corré una sola vez:

```bash
.venv/bin/playwright install chromium
```

### Error de importación al correr `pytest` completo con tests de documentos

Existen dos módulos llamados `test_documentos.py` (`tests/test_documentos.py` y `tests/web/test_documentos.py`). El archivo vacío `tests/web/__init__.py` es necesario para que pytest los distinga como paquetes separados y no colisionen al recolectar la suite completa.
