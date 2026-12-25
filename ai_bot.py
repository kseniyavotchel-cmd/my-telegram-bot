import telebot
import requests
import threading
import time
import schedule
import os  # <--- ВАЖНО: ЭТОЙ СТРОЧКИ У ВАС НЕТ!
from datetime import datetime

# Теперь всё остальное:
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")
print(f"DEBUG: Ключ API имеет длину: {len(OPENROUTER_API_KEY) if OPENROUTER_API_KEY else '0'}")
CHAT_ID = "414755618" # Ваш ID для отправки напоминаний
bot = telebot.TeleBot(TELEGRAM_TOKEN)
# Флаг для отслеживания состояния "ждем ответа про капли"
waiting_for_drops = False
def get_ai_response(user_text):
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    data = {
        "model": "deepseek/deepseek-v4.1-flash-1214",
        "messages": [{"role": "user", "content": user_text}]
    }
    
    # Уберем лишние параметры, оставим самое простое
    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions", 
        headers=headers, 
        json=data
    )
    
    if response.status_code == 200:
        return response.json()['choices'][0]['message']['content']
    else:
        # Давайте распечатаем код ошибки и текст, чтобы увидеть, что именно не нравится API
        print(f"DEBUG: Статус ответа: {response.status_code}")
        print(f"DEBUG: Текст ошибки: {response.text}")
        return f"Ошибка ИИ (код {response.status_code})"
# Функция отправки напоминания
def send_reminder():
    global waiting_for_drops
    waiting_for_drops = True
    bot.send_message(CHAT_ID, "Лерушка, пора закапывать капли")
# Планировщик в отдельном потоке
def schedule_checker():
    schedule.every().day.at("15:00").do(send_reminder)
    while True:
        schedule.run_pending()
        time.sleep(60)
# ... (остальной код остается без изменений)

@bot.message_handler(func=lambda message: True)
def handle_message(message):
    global waiting_for_drops
    
    # Если мы ждали ответа про капли и получили "Да"
    if waiting_for_drops and message.text.strip().lower() == "да":
        waiting_for_drops = False
        
        # Запрос к ИИ для генерации уникальной похвалы
        praise_prompt = "Напиши очень ласковый, поддерживающий и разный комплимент Лерушке за то, что она закапала капли. Ответь коротко и с душой."
        praise = get_ai_response(praise_prompt)
        bot.reply_to(message, praise)
        return

    # Иначе - обычное общение с ИИ
    bot.send_chat_action(message.chat.id, 'typing')
    answer = get_ai_response(message.text)
    bot.reply_to(message, answer)

# ...
# Запуск планировщика в фоне
threading.Thread(target=schedule_checker, daemon=True).start()
print("Умный бот с напоминаниями запущен...")
bot.polling()
