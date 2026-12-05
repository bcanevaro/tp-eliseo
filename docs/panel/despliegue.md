# Despliegue en la nube (Render + Supabase)

Eliseo son dos procesos con el mismo código y la misma imagen (`Dockerfile`):

| Servicio | Qué es | En Render |
|---|---|---|
| `eliseo-panel` | Panel web (FastAPI + HTMX) | Web Service |
| `eliseo-bot` | Bot de Telegram (`python -m eliseo.canal.bot`, long polling) | Background Worker |

No comparten disco. Todo lo que comparten está en Supabase:
- **Postgres:** la base y los checkpoints de los grafos de LangGraph.
- **Storage (bucket `documentos`):** los originales de los documentos y las fotos que mandan los vecinos.

El bot sube cada foto a `documentos/fotos/` y el panel la lee de ahí. Si Supabase no está configurado, las fotos quedan en `data/fotos/` como antes, y eso solo sirve si los dos procesos corren en la misma máquina.

> **¿Por qué no Vercel?** Vercel corre funciones que se apagan después de cada request. El bot necesita un proceso que quede escuchando a Telegram todo el tiempo, y el panel guarda conexiones a la base y corre los grafos en segundo plano. Render (o Railway) corre los dos como contenedores siempre prendidos.

## 1. Supabase (una vez)

La base de Supabase ya está creada y con la demo cargada. Revisá dos cosas:
- **`ELISEO_DB_URL`** tiene que ser la del *Session pooler* (`…pooler.supabase.com:5432`). Render no tiene IPv6, y la conexión directa (`db.<proyecto>.supabase.co`) es solo IPv6.
- **`SUPABASE_URL`** y **`SUPABASE_SERVICE_ROLE_KEY`** tienen que estar cargadas, porque sin ellas no se usa Storage. El bucket `documentos` se crea solo la primera vez que se sube algo.

## 2. Render

1. Hacer push de la rama a GitHub.
2. Crear la cuenta en [render.com](https://render.com) y conectar GitHub.
3. Ir a **New → Blueprint** y elegir el repositorio. Render lee `render.yaml` y propone los dos servicios y el grupo de variables `eliseo`.
4. Completar las variables marcadas como secretas. Se copian del `.env` local:

   | Variable | De dónde |
   |---|---|
   | `ELISEO_DB_URL` | Supabase → Connect → Session pooler |
   | `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` | Supabase → Project Settings → API |
   | `LLM_API_KEY` | Proxy LiteLLM del ITBA |
   | `PINECONE_API_KEY` | Pinecone |
   | `LANGSMITH_API_KEY` | LangSmith (opcional; sin ella, poner `LANGSMITH_TRACING=false`) |
   | `TELEGRAM_BOT_TOKEN` | @BotFather, solo en `eliseo-bot` |

   Render genera `ELISEO_SESSION_SECRET` solo, así que no hace falta cargarla.
5. Confirmar con **Apply**. Antes de cada deploy, el panel corre `python scripts/seed_db.py`, que crea las tablas que falten y no borra nada.
6. **Antes de que arranque `eliseo-bot`, apagar el bot local.** Dos procesos con el mismo token se pisan: Telegram responde `409 Conflict` y los mensajes llegan a uno u otro al azar.

El panel queda en `https://eliseo-panel.onrender.com` (o el nombre que asigne Render). Se entra con las mismas cuentas que en local.

### Plan

`render.yaml` usa el plan **starter** para los dos servicios, y conviene dejarlo así. En el plan **free**:
- no hay Background Workers, así que el bot tendría que correr en otro lado;
- el panel se apaga tras 15 minutos sin visitas y tarda unos 30 segundos en volver.

Para la demo o la entrega, starter evita las dos cosas.

## 3. Después del primer deploy

- **Avisos de la administración:** en el panel, generar el código de chat de avisos y mandar `/admin <código>` al bot desde el chat que va a recibir las urgencias.
- **Vecinos:** cargar el teléfono de cada vecino en el padrón. Con `ELISEO_DEMO=1`, `/demo 4°B` en el bot vincula tu Telegram con un vecino de demo. Para uso real, poner `ELISEO_DEMO=0`, que también apaga el simulador.
- **Documentos:** si la base se reinició, volver a subir o reindexar los documentos para que Pinecone y la base coincidan.

## Actualizar

Con `autoDeploy: true`, cada push a la rama conectada redeploya los dos servicios. Render espera a que el panel nuevo pase el health check (`/ingreso`) antes de cortar el viejo. El bot se reinicia con algunos segundos sin respuesta. Los mensajes de ese rato quedan en Telegram y los procesa al volver.

## Problemas comunes

| Síntoma | Causa |
|---|---|
| `409 Conflict` en los logs del bot | Hay otro bot corriendo con el mismo token (el local) |
| Fotos rotas en el detalle del caso | Fotos guardadas antes de este cambio en el disco de otra máquina, o `SUPABASE_SERVICE_ROLE_KEY` sin cargar |
| `could not translate host name` / timeout a la base | `ELISEO_DB_URL` usa la conexión directa en vez del pooler |
| El panel no arranca (`ELISEO_SESSION_SECRET`) | Falta el secreto o tiene menos de 32 caracteres (Render lo genera con el blueprint) |
