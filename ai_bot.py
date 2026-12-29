import os
import telebot
import requests
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")
CHAT_ID = os.environ.get("CHAT_ID")
LERUSHKA_USER_ID = os.environ.get("LERUSHKA_USER_ID")
NOVOSIBIRSK_TZ = ZoneInfo("Asia/Novosibirsk")
OPENROUTER_URL = "https://openrouter.ai" + "/api/v1/chat/completions"

bot = telebot.TeleBot(TELEGRAM_TOKEN)

# История сообщений для контекста
conversation_history = {}  # {chat_id: [{"role": "user", "content": "..."}]}

SYSTEM_INSTRUCTION = """Ты — заботливый, любящий помощник Лерушки в общем чате.
Ты следишь за тем, чтобы она закапала капли.
Если Лерушка говорит, что закапала — обязательно искренне похвали её одним предложением.
Не задавай уточняющих вопросов, если она просто говорит "Закапала".
Будь эмоциональным и поддерживающим."""

def parse_chat_id(raw_id):
    if not raw_id:
        return None
    raw_id = raw_id.strip()
    return int(raw_id) if raw_id.lstrip("-").isdigit() else raw_id

def get_ai_response(chat_id, user_text, system_instruction=None):
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }

    if chat_id not in conversation_history:
        conversation_history[chat_id] = []

    messages = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})

    # Добавляем историю (последние 5 сообщений)
    messages.extend(conversation_history[chat_id][-5:])
    messages.append({"role": "user", "content": user_text})

    data = {
        "model": "deepseek/deepseek-v4.1-flash-1214",
        "messages": messages,
    }

    try:
        response = requests.post(
            OPENROUTER_URL,
            headers=headers,
            json=data,
            timeout=30,
        )
        if response.status_code == 200:
            ai_text = response.json()["choices"][0]["message"]["content"]
            conversation_history[chat_id].append(
                {"role": "user", "content": user_text}
            )
            conversation_history[chat_id].append(
                {"role": "assistant", "content": ai_text}
            )
            return ai_text
        return f"Ошибка ИИ ({response.status_code}): {response.text[:200]}"
    except Exception as e:
        return f"Ошибка: {e}"

def send_drops_reminder():
    chat_id = parse_chat_id(CHAT_ID)
    if not chat_id:
        print("CHAT_ID не задан — напоминание пропущено", flush=True)
        return

    text = (
        "Лерушка, уже 15:00 — самое время закапать капли! "
        "Напиши мне, как закапаешь."
    )
    try:
        bot.send_message(chat_id, text)
        print(
            f"Напоминание отправлено ({datetime.now(NOVOSIBIRSK_TZ):%Y-%m-%d %H:%M} NSK)",
            flush=True,
        )
    except Exception as e:
        print(f"Ошибка отправки напоминания: {e}", flush=True)

def run_scheduler():
    last_sent_date = None
    while True:
        try:
            now = datetime.now(NOVOSIBIRSK_TZ)
            today = now.date()
            if now.hour == 15 and now.minute == 0 and last_sent_date != today:
                send_drops_reminder()
                last_sent_date = today
        except Exception as e:
            print(f"Scheduler error: {e}", flush=True)
        time.sleep(15)

@bot.message_handler(commands=["id"])
def handle_id(message):
    user_id = message.from_user.id if message.from_user else "неизвестен"
    bot.reply_to(
        message,
        f"ID этого чата: {message.chat.id}\nТвой user_id: {user_id}",
    )

@bot.message_handler(func=lambda message: True)
def handle_message(message):
    user_id = message.from_user.id if message.from_user else None
    print(
        f"Входящее: chat_id={message.chat.id}, user_id={user_id}, "
        f"text={message.text!r}, LERUSHKA_USER_ID={LERUSHKA_USER_ID!r}",
        flush=True,
    )

    if not message.text or user_id is None:
        return

    allowed_user_id = parse_chat_id(LERUSHKA_USER_ID)
    if allowed_user_id and user_id != allowed_user_id:
        print(f"Пропущено: {user_id} != {allowed_user_id}", flush=True)
        return

    chat_id = message.chat.id
    bot.send_chat_action(chat_id, "typing")
    answer = get_ai_response(
        chat_id, message.text, system_instruction=SYSTEM_INSTRUCTION
    )
    bot.reply_to(message, answer)

print(
    f"Умный бот с памятью запущен ({datetime.now(NOVOSIBIRSK_TZ):%Y-%m-%d %H:%M} NSK)...",
    flush=True,
)
threading.Thread(target=run_scheduler, daemon=True).start()

while True:
    try:
        bot.infinity_polling(timeout=20, long_polling_timeout=20)
    except Exception as e:
        print(f"Polling error: {e}", flush=True)
        time.sleep(5)
