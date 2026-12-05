"""Webhook de Telegram: con el bot dentro del panel y TELEGRAM_MODO=webhook (deploy en Render free),
Telegram manda acá cada mensaje de los vecinos. Sin sesión ni CSRF: lo autentica el secreto que
Telegram repite en `X-Telegram-Bot-Api-Secret-Token`."""
from __future__ import annotations

import hmac

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

router = APIRouter()

ENCABEZADO_SECRETO = "X-Telegram-Bot-Api-Secret-Token"


@router.post("/telegram/webhook")
async def webhook(request: Request) -> Response:
    # Sin el bot en modo webhook (o sin lifespan, como en los tests sin `with`), la ruta no existe.
    bot = getattr(request.app.state, "bot", None)
    secreto = getattr(request.app.state, "secreto_webhook", None)
    if bot is None or not secreto:
        raise HTTPException(status_code=404)
    if not hmac.compare_digest(request.headers.get(ENCABEZADO_SECRETO, ""), secreto):
        raise HTTPException(status_code=403)
    from eliseo.canal import bot as bot_telegram

    # Se encola y se responde enseguida: el grafo corre después, sin hacer esperar a Telegram.
    await bot_telegram.recibir_update(bot, await request.json())
    return Response(status_code=200)
