"""Deploy con un solo servicio (Render free): con ELISEO_BOT_EN_PANEL=1 el panel arranca el bot y,
con TELEGRAM_MODO=webhook, recibe los mensajes de Telegram en /telegram/webhook."""
import pytest
from fastapi.testclient import TestClient

from eliseo.canal import bot as bot_telegram
from eliseo.web.app import crear_app


@pytest.fixture(autouse=True)
def _entorno(db_path, monkeypatch):
    """Base temporal y secreto de sesión propios: en CI no hay .env."""
    monkeypatch.setenv("ELISEO_SESSION_SECRET", "secreto-de-prueba-del-bot-en-el-panel-0123456789")
    monkeypatch.setenv("ELISEO_DEMO", "0")


class BotFalso:
    detenido = False


def _arranques(monkeypatch):
    arrancados, detenidos = [], []

    async def iniciar(token, webhook_url=None, secreto=None):
        arrancados.append(token)
        BotFalso.webhook = (webhook_url, secreto)
        return BotFalso()

    async def detener(app):
        detenidos.append(app)

    monkeypatch.setattr(bot_telegram, "iniciar_en_proceso", iniciar)
    monkeypatch.setattr(bot_telegram, "detener", detener)
    return arrancados, detenidos


def test_con_la_variable_el_panel_arranca_y_detiene_el_bot(monkeypatch):
    arrancados, detenidos = _arranques(monkeypatch)
    monkeypatch.setenv("ELISEO_BOT_EN_PANEL", "1")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:prod")
    with TestClient(crear_app()) as cliente:
        assert cliente.get("/ingreso").status_code == 200
        assert arrancados == ["123:prod"]
    assert len(detenidos) == 1


def test_sin_la_variable_o_sin_token_no_hay_bot(monkeypatch):
    arrancados, _ = _arranques(monkeypatch)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:prod")
    monkeypatch.delenv("ELISEO_BOT_EN_PANEL", raising=False)
    with TestClient(crear_app()) as cliente:
        assert cliente.get("/ingreso").status_code == 200
    monkeypatch.setenv("ELISEO_BOT_EN_PANEL", "1")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
    with TestClient(crear_app()) as cliente:
        assert cliente.get("/ingreso").status_code == 200
    assert arrancados == []


def test_si_el_bot_falla_el_panel_sigue(monkeypatch):
    async def roto(token, **_):
        raise RuntimeError("token inválido")

    monkeypatch.setattr(bot_telegram, "iniciar_en_proceso", roto)
    monkeypatch.setenv("ELISEO_BOT_EN_PANEL", "1")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "malo")
    with TestClient(crear_app()) as cliente:
        assert cliente.get("/ingreso").status_code == 200


def test_webhook_registra_la_url_publica_y_recibe_solo_con_el_secreto(monkeypatch):
    from eliseo.web.app import secreto_webhook

    _arranques(monkeypatch)
    recibidos = []

    async def recibir(app, datos):
        recibidos.append(datos)

    monkeypatch.setattr(bot_telegram, "recibir_update", recibir)
    monkeypatch.setenv("ELISEO_BOT_EN_PANEL", "1")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:prod")
    monkeypatch.setenv("TELEGRAM_MODO", "webhook")
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://eliseo.onrender.com/")
    update = {"update_id": 1, "message": {"message_id": 1, "date": 0, "chat": {"id": 5, "type": "private"}, "text": "hola"}}
    with TestClient(crear_app()) as cliente:
        url, secreto = BotFalso.webhook
        assert url == "https://eliseo.onrender.com/telegram/webhook"
        assert secreto == secreto_webhook("123:prod") and len(secreto) == 64

        # Sin sesión ni CSRF: lo autentica el secreto de Telegram.
        r = cliente.post("/telegram/webhook", json=update, headers={"X-Telegram-Bot-Api-Secret-Token": secreto})
        assert r.status_code == 200
        assert cliente.post("/telegram/webhook", json=update).status_code == 403
        assert cliente.post("/telegram/webhook", json=update,
                            headers={"X-Telegram-Bot-Api-Secret-Token": "otro"}).status_code == 403
    assert recibidos == [update]


def test_sin_webhook_la_ruta_no_existe(monkeypatch):
    _arranques(monkeypatch)
    monkeypatch.setenv("ELISEO_BOT_EN_PANEL", "1")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:prod")
    monkeypatch.setenv("TELEGRAM_MODO", "polling")
    with TestClient(crear_app()) as cliente:
        assert BotFalso.webhook == (None, None)
        assert cliente.post("/telegram/webhook", json={"update_id": 1}).status_code == 404


def test_webhook_sin_url_publica_cae_a_polling(monkeypatch):
    _arranques(monkeypatch)
    monkeypatch.setenv("ELISEO_BOT_EN_PANEL", "1")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:prod")
    monkeypatch.setenv("TELEGRAM_MODO", "webhook")
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    monkeypatch.setenv("ELISEO_URL_PUBLICA", "")
    with TestClient(crear_app()):
        assert BotFalso.webhook == (None, None)
