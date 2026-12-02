# Empezar con el panel web

Esta guía cubre las tareas habituales para levantar el panel en local o con Docker, entrar con la cuenta de demo y correr los tests y verificaciones.

Todos los comandos se ejecutan desde la raíz del repositorio, con Python 3.12 y el entorno virtual `.venv` creado según el [README principal](../../README.md#levantar-el-entorno).

## Variables de entorno del panel

| Variable | Obligatoria | Para qué sirve |
|---|---|---|
| `ELISEO_SESSION_SECRET` | Sí | Clave de al menos 32 caracteres para firmar la cookie de sesión. Sin ella (o si es más corta), el panel no arranca. |
| `ELISEO_DEMO` | No | En `1` habilita `/simulador` en el panel (y `/demo` en el bot). En despliegues reales dejala en `0` o vacía. |
| `ELISEO_DB_URL` | No | URI de Postgres (Supabase). Si está vacía, usa SQLite local en `ELISEO_DB_PATH` (`data/eliseo.db`). |
| `ELISEO_DB_PATH` | No | Ruta del archivo SQLite local cuando `ELISEO_DB_URL` está vacía (por defecto `data/eliseo.db`). |
| `ELISEO_DEMO_ADMIN_EMAIL` | No | Email de la cuenta de demo creada por `scripts/seed_db.py` (por defecto `admin@demo.eliseo.test`). |
| `ELISEO_DEMO_ADMIN_PASSWORD` | No | Contraseña de la cuenta de demo (por defecto `eliseo-demo`). |

Generá un secreto nuevo para `.env` o para tu terminal con:

```bash
.venv/bin/python -c "import secrets; print(secrets.token_hex(32))"
```

## Levantar el panel en local

1. Si todavía no sembraste la base con los datos de demo (es seguro correrlo más de una vez: no borra datos existentes):

```bash
.venv/bin/python scripts/seed_db.py
```

2. Levantá el servidor con un solo worker en el puerto `8000` (el simulador y las sesiones abiertas viven en memoria del proceso):

```bash
ELISEO_SESSION_SECRET=$(.venv/bin/python -c "import secrets; print(secrets.token_hex(32))") \
  .venv/bin/uvicorn eliseo.web.app:crear_app --factory --workers 1 --port 8000
```

Si ya tenés `ELISEO_SESSION_SECRET` cargada en `.env`, alcanza con:

```bash
.venv/bin/uvicorn eliseo.web.app:crear_app --factory --workers 1 --port 8000
```

3. Abrí `http://localhost:8000` en el navegador e iniciá sesión con la cuenta de demo:
   - **Email:** `admin@demo.eliseo.test`
   - **Contraseña:** `eliseo-demo`

Para probar el simulador de vecino en `/simulador`, arrancá con `ELISEO_DEMO=1` en el entorno o en `.env`.

## Levantar el panel con Docker

Asegurate de tener `ELISEO_SESSION_SECRET` (32 caracteres o más) en `.env` y corré:

```bash
docker compose up --build
```

Esto ejecuta primero la siembra no destructiva (`scripts/seed_db.py`) y después levanta el panel en `http://localhost:8000`. Para levantar también el bot de Telegram en paralelo:

```bash
docker compose --profile bot up --build
```

## Correr los tests

Los tests usan una base SQLite temporal y no tocan `data/` ni tu `.env`, ni hacen llamadas de red o LLM:

```bash
# Solo la capa web (rutas, sesión, CSRF, reglas de componentes, CSS e idioma)
.venv/bin/pytest tests/web -q

# Suite completa del proyecto
.venv/bin/pytest -q
```

## Correr la verificación de punta a punta con navegador

`scripts/verificar_panel.py` levanta el panel en un puerto libre contra una base SQLite temporal sembrada con la demo y verifica rendimiento (`Server-Timing`), peso de CSS y JS, ausencia de dominios externos, contraste de colores, tamaños de toque, navegación por teclado y trampa de foco en diálogos, diseño a 375 px y 1440 px, texto al 200 %, `prefers-reduced-motion`, atributos de la cookie de sesión, recálculo de coeficientes en el navegador, `pytest` completo y retiro de dependencias antiguas.

1. Si es la primera vez que corrés Playwright en tu máquina, instalá Chromium una sola vez:

```bash
.venv/bin/playwright install chromium
```

2. Ejecutá la verificación:

```bash
.venv/bin/python scripts/verificar_panel.py
```

Si todas las comprobaciones pasan, imprime el resumen y termina con código `0`.

## Actualizar el catálogo de textos

Cuando agregues o cambies textos de interfaz en `eliseo/web/`, regenerá el catálogo `es_AR` con:

```bash
.venv/bin/python -m eliseo.web.i18n
```

El archivo compilado `.mo` se regenera automáticamente cada vez que arranca la app.
