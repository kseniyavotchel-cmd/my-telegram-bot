import os
import re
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

try:
    me = bot.get_me()
    BOT_ID = me.id
    BOT_USERNAME = (me.username or "").lower()
except Exception as e:
    print(f"Не удалось получить данные бота: {e}", flush=True)
    BOT_ID = None
    BOT_USERNAME = ""

# История сообщений для контекста
conversation_history = {}  # {chat_id: [{"role": "user", "content": "..."}]}

SYSTEM_INSTRUCTION = """Тебя зовут ЛеринДруг. Ты — заботливый, любящий помощник Лерушки в общем чате.
Ты следишь за тем, чтобы она закапала капли.
Сообщения приходят с пометкой автора: [Лерушка] или [Имя участника].
Если пишет [Лерушка] и говорит, что закапала — обязательно искренне похвали её одним предложением.
Не задавай уточняющих вопросов, если она просто говорит "Закапала".
Если к тебе обращается другой участник чата, отвечай ему дружелюбно, спокойно и по делу.
Будь эмоциональным и поддерживающим."""

DROPS_PATTERN = re.compile(r"\b(закапал[аи]?|капл[ияюей])\b", re.IGNORECASE)
BOT_CALL_PATTERN = re.compile(
    r"^\s*(?:лерин\s*друг|бот)\b[\s,.:!?-]*",
    re.IGNORECASE,
)


def parse_chat_id(raw_id):
    if not raw_id:
        return None
    raw_id = raw_id.strip()
    return int(raw_id) if raw_id.lstrip("-").isdigit() else raw_id


def is_addressed_to_bot(message, is_lerushka):
    text = message.text or ""

    # В личке отвечаем всегда
    if message.chat.type == "private":
        return True, text

    # Ответ (Reply) на сообщение самого бота
    replied = message.reply_to_message
    if replied and replied.from_user and BOT_ID and replied.from_user.id == BOT_ID:
        return True, text

    # Упоминание @username бота в тексте
    if BOT_USERNAME and f"@{BOT_USERNAME}" in text.lower():
        cleaned = re.sub(
            rf"@{re.escape(BOT_USERNAME)}\b[\s,.:!?-]*",
            "",
            text,
            flags=re.IGNORECASE,
        ).strip()
        return True, cleaned or text

    # Обращение "ЛеринДруг, ..." / "Лерин друг, ..." / "Бот, ..." в начале сообщения
    if BOT_CALL_PATTERN.match(text):
        cleaned = BOT_CALL_PATTERN.sub("", text, count=1).strip()
        return True, cleaned or text

    # Для Лерушки — автоматическая реакция на отчёт про капли без упоминания бота
    if is_lerushka and DROPS_PATTERN.search(text):
        return True, text

    return False, text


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
    if not message.text or not message.from_user:
        return

    user_id = message.from_user.id
    lerushka_id = parse_chat_id(LERUSHKA_USER_ID)
    is_lerushka = bool(lerushka_id and user_id == lerushka_id)

    addressed, clean_text = is_addressed_to_bot(message, is_lerushka)
    if not addressed:
        return

    sender_label = (
        "Лерушка"
        if is_lerushka
        else (message.from_user.first_name or "Участник")
    )
    formatted_text = f"[{sender_label}]: {clean_text}"

    chat_id = message.chat.id
    bot.send_chat_action(chat_id, "typing")
    answer = get_ai_response(
        chat_id, formatted_text, system_instruction=SYSTEM_INSTRUCTION
    )
    bot.reply_to(message, answer)


print(
    f"ЛеринДруг запущен ({datetime.now(NOVOSIBIRSK_TZ):%Y-%m-%d %H:%M} NSK)...",
    flush=True,
)
threading.Thread(target=run_scheduler, daemon=True).start()

while True:
    try:
        bot.infinity_polling(timeout=20, long_polling_timeout=20)
    except Exception as e:
        print(f"Polling error: {e}", flush=True)
        time.sleep(5)
