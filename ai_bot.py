import os
import telebot
import requests
import threading
import time
import schedule
from datetime import datetime

# Ваши данные из переменных окружения Railway
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")
CHAT_ID = os.environ.get("CHAT_ID")

bot = telebot.TeleBot(TELEGRAM_TOKEN)

# Флаг для отслеживания состояния "ждем ответа про капли"
waiting_for_drops = False

def get_ai_response(user_text, system_instruction=None):
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    
    messages = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
    messages.append({"role": "user", "content": user_text})
    
    data = {
        "model": "deepseek/deepseek-v4.1-flash-1214",
        "messages": messages
    }
    
    try:
        response = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=data)
        if response.status_code == 200:
            return response.json()['choices'][0]['message']['content']
        else:
            return f"Ошибка ИИ (код {response.status_code})"
    except Exception as e:
        return f"Ошибка подключения: {e}"

# Функция отправки напоминания
def send_reminder():
    global waiting_for_drops
    waiting_for_drops = True
    bot.send_message(CHAT_ID, "Лерушка, пора закапывать капли. Закапала? Напиши Да/Нет и не забудь отправить родителям "кружочек"")

# Планировщик в отдельном потоке
def schedule_checker():
    # Напоминание в 13:00 по Новосибирску (UTC+7, значит 06:00 UTC)
    schedule.every().day.at("06:00").do(send_reminder)
    while True:
        schedule.run_pending()
        time.sleep(60)

@bot.message_handler(func=lambda message: True)
def handle_message(message):
    global waiting_for_drops
    
    # Если мы ждали ответа про капли
    if waiting_for_drops:
        text = message.text.strip().lower()
        if text == "да":
            waiting_for_drops = False
            instruction = "Ты — заботливый помощник. Напиши Лерушке очень ласковый и короткий комплимент за то, что она молодец и закапала капли. Ответь одним предложением."
            praise = get_ai_response("Похвали меня", system_instruction=instruction)
            bot.reply_to(message, praise)
            return
        elif text == "нет":
            waiting_for_drops = False
            instruction = "Ты — заботливый помощник. Лерушка не закапала капли. Ответь с юмором и заботой, что ты очень расстроен и пожалуешься маме и папе, если она не сделает это прямо сейчас."
            response = get_ai_response("Напиши реакцию на то, что капли не закапаны", system_instruction=instruction)
            bot.reply_to(message, response)
            return

    # Иначе - обычное общение с ИИ
    bot.send_chat_action(message.chat.id, 'typing')
    answer = get_ai_response(message.text)
    bot.reply_to(message, answer)

# Запуск планировщика в фоне
threading.Thread(target=schedule_checker, daemon=True).start()

print("Умный бот с напоминаниями запущен...")
bot.polling()
