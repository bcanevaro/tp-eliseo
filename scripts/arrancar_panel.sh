#!/bin/sh
# Arranque del panel en el contenedor (Dockerfile CMD). Con ELISEO_SEED_AL_ARRANCAR=1 (Render free,
# que no tiene preDeployCommand) corre antes el seed: crea las tablas que falten y carga la demo si
# no está, sin borrar nada. PORT lo fija el proveedor; en local, 8000.
set -e
if [ "${ELISEO_SEED_AL_ARRANCAR:-0}" = "1" ]; then
    python scripts/seed_db.py
fi
exec uvicorn eliseo.web.app:crear_app --factory --workers 1 --host 0.0.0.0 --port "${PORT:-8000}"     --proxy-headers --forwarded-allow-ips="*"
