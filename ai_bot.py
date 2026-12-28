import os
import telebot
import requests
import threading
import time
import schedule
from datetime import datetime

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")
CHAT_ID = os.environ.get("CHAT_ID")

bot = telebot.TeleBot(TELEGRAM_TOKEN)

# История сообщений для контекста
conversation_history = {} # {chat_id: [{"role": "user", "content": "..."}]}

def get_ai_response(chat_id, user_text, system_instruction=None):
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    
    # Инициализация истории для этого пользователя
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
        "messages": messages
    }
    
    try:
        response = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=data)
        if response.status_code == 200:
            ai_text = response.json()['choices'][0]['message']['content']
            # Сохраняем в историю
            conversation_history[chat_id].append({"role": "user", "content": user_text})
            conversation_history[chat_id].append({"role": "assistant", "content": ai_text})
            return ai_text
        return "Ошибка ИИ"
    except Exception as e:
        return f"Ошибка: {e}"

@bot.message_handler(func=lambda message: True)
def handle_message(message):
    chat_id = message.chat.id
    
    instruction = """Ты — заботливый, любящий помощник Лерушки. 
    Ты следишь за тем, чтобы она закапала капли. 
    Если она говорит, что закапала — обязательно искренне похвали её одним предложением.
    Не задавай уточняющих вопросов, если она просто говорит "Закапала". 
    Будь эмоциональным и поддерживающим."""
    
    bot.send_chat_action(chat_id, 'typing')
    answer = get_ai_response(chat_id, message.text, system_instruction=instruction)
    bot.reply_to(message, answer)

print("Умный бот с памятью запущен...")
bot.polling()
