import json
import logging
import os
from pathlib import Path

from flask import Flask, abort, request
import requests

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
WEBHOOK_SECRET = os.environ["WEBHOOK_SECRET"]
PRODUCT_URL = os.environ.get("PRODUCT_URL", "").strip()
API = f"https://api.telegram.org/bot{TOKEN}"
VOICES = json.loads(Path(__file__).with_name("voices.json").read_text(encoding="utf-8"))

SIGNS = [
    ("aries", "♈ Овен"), ("taurus", "♉ Телец"),
    ("gemini", "♊ Близнецы"), ("cancer", "♋ Рак"),
    ("leo", "♌ Лев"), ("virgo", "♍ Дева"),
    ("libra", "♎ Весы"), ("scorpio", "♏ Скорпион"),
    ("sagittarius", "♐ Стрелец"), ("capricorn", "♑ Козерог"),
    ("aquarius", "♒ Водолей"), ("pisces", "♓ Рыбы"),
]
LABELS = dict(SIGNS)
app = Flask(__name__)
logging.basicConfig(level=logging.INFO)


def telegram(method, payload):
    response = requests.post(f"{API}/{method}", json=payload, timeout=15)
    response.raise_for_status()
    result = response.json()
    if not result.get("ok"):
        raise RuntimeError(result.get("description", "Telegram API error"))
    return result


def menu(chat_id):
    buttons = [
        [{"text": label, "callback_data": f"sign:{key}"} for key, label in SIGNS[i:i + 3]]
        for i in range(0, len(SIGNS), 3)
    ]
    telegram("sendMessage", {
        "chat_id": chat_id,
        "text": "🔥 Добро пожаловать!\n\nВыбери свой знак зодиака по дате рождения и получи бесплатный голосовой разбор «Твой денежный ресурс по Солнцу».\n\nЭто один показатель натальной карты, а не персональный прогноз.",
        "reply_markup": {"inline_keyboard": buttons},
    })


def handle_update(update):
    message = update.get("message")
    if message and message.get("chat", {}).get("type") == "private":
        admin_id = os.environ.get("ADMIN_ID", "").strip()
        sender_id = str(message.get("from", {}).get("id", ""))
        if admin_id and sender_id == admin_id:
            media = message.get("voice") or message.get("audio") or message.get("document")
            if media:
                telegram("sendMessage", {
                    "chat_id": message["chat"]["id"],
                    "text": media["file_id"],
                })
                return
        if message.get("text", "").startswith(("/start", "/menu")):
            menu(message["chat"]["id"])
        return

    callback = update.get("callback_query")
    if not callback:
        return
    callback_id = callback["id"]
    data = callback.get("data", "")
    telegram("answerCallbackQuery", {"callback_query_id": callback_id})
    if not data.startswith("sign:"):
        return
    key = data[5:]
    if key not in LABELS:
        return
    chat_id = callback.get("message", {}).get("chat", {}).get("id")
    if not chat_id:
        return
    voice_id = VOICES.get(key, "")
    if not voice_id:
        telegram("sendMessage", {"chat_id": chat_id, "text": f"{LABELS[key]}\n\nГолосовой разбор пока готовится. Скоро он появится здесь."})
        return
    telegram("sendVoice", {"chat_id": chat_id, "voice": voice_id})
    if PRODUCT_URL.startswith("https://"):
        telegram("sendMessage", {
            "chat_id": chat_id,
            "text": "🔥 Твоя точка перерождения начинается с понимания себя.\n\nТы только что узнала, какие денежные сценарии могут быть связаны с твоим знаком зодиака. Но это лишь небольшая часть картины.\n\nВ личной натальной карте и циклах года можно глубже исследовать свои сильные стороны, привычные сценарии, внутренние ограничения и точки роста в деньгах и реализации.\n\nВ основе проекта «Феникс» лежит понимание себя, своих возможностей и индивидуальных особенностей.\n\nВ своем Телеграм-канале я рассматриваю разные жизненные ситуации, делюсь знаниями, записываю подкасты и видеоуроки, которые помогают взглянуть на привычные вещи с другой стороны.\n\nБуду рада видеть тебя в нашем пространстве. 🤍",
            "reply_markup": {"inline_keyboard": [[{"text": "Перейти в канал «Феникс»", "url": PRODUCT_URL}]]},
        })


@app.get("/")
def health():
    return "Phoenix bot is running", 200


@app.post("/webhook")
def webhook():
    if request.headers.get("X-Telegram-Bot-Api-Secret-Token") != WEBHOOK_SECRET:
        abort(403)
    update = request.get_json(silent=True)
    if not isinstance(update, dict):
        abort(400)
    try:
        handle_update(update)
    except Exception:
        app.logger.exception("Failed to process Telegram update")
        return "error", 500
    return "ok", 200

def register_webhook():
    public_url = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not public_url:
        app.logger.warning("RENDER_EXTERNAL_URL is not set")
        return

    telegram("setWebhook", {
        "url": f"{public_url}/webhook",
        "secret_token": WEBHOOK_SECRET,
        "allowed_updates": ["message", "callback_query"],
    })
    app.logger.info("Telegram webhook registered")


register_webhook()
