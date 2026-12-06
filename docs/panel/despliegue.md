# Despliegue en la nube (Render free + Supabase)

En la nube, Eliseo corre como **un solo servicio web gratis en Render**. El panel (FastAPI + HTMX) y el bot de Telegram corren en el mismo proceso: con `ELISEO_BOT_EN_PANEL=1`, el panel arranca el bot. La imagen es el mismo `Dockerfile` de siempre y el blueprint es [`render.yaml`](../../render.yaml).

El servicio no guarda nada en disco. Todo vive en Supabase:
- **Postgres:** la base y los checkpoints de los grafos de LangGraph.
- **Storage (bucket `documentos`):** los originales de los documentos y las fotos que mandan los vecinos. Las fotos van bajo `fotos/`.

> **¿Por qué no Vercel?** Vercel corre funciones que se apagan después de cada request. El análisis de cada reclamo corre en segundo plano después de responder, y la cola de mensajes salientes se revisa cada pocos segundos: en Vercel las dos cosas se cortan.

## Webhook: el servicio se despierta solo

Render apaga el servicio gratis después de **15 minutos sin requests**. Por eso el bot de producción usa **webhook** (`TELEGRAM_MODO=webhook`) en vez de ir a buscar los mensajes a Telegram (long polling):
- Cuando un vecino escribe, Telegram manda el mensaje a `https://<tu-servicio>.onrender.com/telegram/webhook`. Ese request despierta al servicio si estaba dormido. No hace falta ping.
- El primer mensaje después de un rato sin uso tarda entre 30 segundos y 1 minuto, lo que tarda Render en levantar el servicio. Los siguientes salen enseguida.
- Cuando aprobás algo en el panel, el servicio está despierto porque lo estás usando, y el mensaje al vecino sale enseguida.
- Mientras el servicio duerme no corre nada. Los recordatorios de seguimiento de reclamos se revisan al despertar.
- Al arrancar, el panel le registra a Telegram la URL del webhook. La URL la da Render en `RENDER_EXTERNAL_URL`; en otro proveedor, poné la URL pública en `ELISEO_URL_PUBLICA`. Telegram autentica cada request con un secreto que se deriva de `ELISEO_SESSION_SECRET` y del token, así que no hay otra variable que cargar.

En local nada cambia: el bot corre aparte con `python -m eliseo.canal.bot` (long polling) y con el token del bot de desarrollo.

## 1. Bot de producción

Creá un bot nuevo en @BotFather (`/newbot`) y guardá el token. Así el bot local de desarrollo (polling) y el de la nube (webhook) tienen tokens distintos y pueden correr al mismo tiempo. Si compartieran el token, el bot local borraría el webhook al arrancar y el de la nube dejaría de recibir mensajes.

## 2. Supabase

La base ya está creada y con la demo cargada. Revisá dos cosas:
- **`ELISEO_DB_URL`** tiene que ser la del *Session pooler* (`…pooler.supabase.com:5432`), como en tu `.env`. Render no tiene IPv6, y la conexión directa (`db.<proyecto>.supabase.co`) es solo IPv6.
- **`SUPABASE_URL`** y **`SUPABASE_SERVICE_ROLE_KEY`** tienen que estar cargadas, porque sin ellas las fotos no van a Storage. El bucket se crea solo la primera vez.

## 3. Render

1. Hacer push de la rama a GitHub.
2. Crear la cuenta en [render.com](https://render.com) (no pide tarjeta) y conectar GitHub.
3. Ir a **New → Blueprint** y elegir el repositorio. Render lee `render.yaml` y propone el servicio `eliseo` y el grupo de variables `eliseo`.
4. Completar las variables secretas:

   | Variable | De dónde |
   |---|---|
   | `ELISEO_DB_URL` | Tu `.env` (o Supabase → Connect → Session pooler) |
   | `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` | Tu `.env` (o Supabase → Project Settings → API) |
   | `LLM_API_KEY` | Tu `.env` |
   | `PINECONE_API_KEY` | Tu `.env` |
   | `LANGSMITH_API_KEY` | Tu `.env`. Si no la tenés, cambiá `LANGSMITH_TRACING` a `false` |
   | `TELEGRAM_BOT_TOKEN` | El token del **bot de producción** del paso 1, no el local |

   `ELISEO_SESSION_SECRET` la genera Render. `ELISEO_BOT_EN_PANEL=1` y `TELEGRAM_MODO=webhook` ya vienen en el blueprint.
5. Confirmar con **Apply**. Antes de levantar el panel, el arranque corre `python scripts/seed_db.py`, que crea las tablas que falten y no borra nada.
6. En **Logs** tienen que aparecer `Webhook de Telegram: https://…/telegram/webhook` y `Bot @<tu_bot_de_prod> listo`. El panel queda en `https://eliseo-<algo>.onrender.com` y se entra con las mismas cuentas que en local, porque usa la misma base.

## 4. Después del primer deploy

- **Avisos de la administración:** el chat de avisos queda vinculado a un bot. Generá un código nuevo en el panel (Configuración → Chat de avisos) y mandale `/admin <código>` al **bot de producción**.
- **Vecinos:** con `ELISEO_DEMO=1`, mandarle `/demo 4°B` al bot de producción vincula tu Telegram con un vecino de demo. Para uso real, poné `ELISEO_DEMO=0`; eso también apaga el simulador.
- **Prueba del LLM:** mandá un mensaje y revisá en los logs que el proxy LiteLLM del ITBA responda desde Render. Si no responde desde afuera de la red, el bot no va a poder contestar.

## Actualizar

Render deploya cuando el CI de GitHub (`.github/workflows/ci.yml`) termina en verde en `main`. El job `deploy` llama al **Deploy Hook** del servicio, así que no hace falta que Render tenga acceso de administrador al repo. Para configurarlo, una sola vez:

1. En Render, abrí el servicio **eliseo → Settings → Deploy Hook** y copiá la URL.
2. En GitHub, en el repo, andá a **Settings → Secrets and variables → Actions → New repository secret**, con nombre `RENDER_DEPLOY_HOOK` y la URL como valor. Hace falta permiso de administrador del repo. Sin el secreto, el job no hace nada.
3. En Render, poné **Settings → Auto-Deploy** en **Off**, para que no haya dos deploys por push si algún día Render también recibe los avisos de GitHub.

El servicio nuevo vuelve a registrar el webhook de Telegram al arrancar, y Telegram reintenta los mensajes que llegan durante el deploy. Para deployar sin push: **Manual Deploy → Deploy latest commit**.

## Problemas comunes

| Síntoma | Causa |
|---|---|
| El bot de producción no responde y en los logs no hay `Webhook de Telegram` | Falta `TELEGRAM_BOT_TOKEN`, `ELISEO_BOT_EN_PANEL` no está en `1`, o `TELEGRAM_MODO` no está en `webhook` |
| Andaba y dejó de recibir mensajes | Alguien corrió el bot suelto (polling) con el token de producción y borró el webhook. Redeployá o reiniciá el servicio para que lo registre de nuevo |
| El primer mensaje tarda un minuto | El servicio estaba dormido; es lo esperado en el plan gratis |
| Fotos rotas en el detalle del caso | Fotos guardadas en el disco de otra máquina antes de este cambio, o falta `SUPABASE_SERVICE_ROLE_KEY` |
| `could not translate host name` o timeout a la base | `ELISEO_DB_URL` usa la conexión directa en vez del pooler |
| El servicio no arranca por `ELISEO_SESSION_SECRET` | Falta el secreto o tiene menos de 32 caracteres |
| Se reinicia por memoria (`Out of memory`) | El plan gratis tiene 512 MB; si no alcanza, el plan starter tiene el doble |
