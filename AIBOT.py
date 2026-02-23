import telebot
from telebot import types
from ollama import Client
import whisper
import uuid
from pydub import AudioSegment
import os

# ================= НАСТРОЙКИ =================
TOKEN = "YOUR TOKEN"
OLLAMA_API_KEY = "YOUR OLLAMA_API_KEY "
TEXT_MODEL = "qwen3-coder-next"   # текст/код

bot = telebot.TeleBot(TOKEN)

client = Client(
    host="https://api.ollama.com",
    headers={"Authorization": f"Bearer {OLLAMA_API_KEY}"}
)

# =============== Whisper =====================
print("Загрузка модели Whisper...")
whisper_model = whisper.load_model("large")
print("Whisper загружен.")

# =============== ПАМЯТЬ ======================
chat_memory = {}
active_chat = {}

def create_chat(user_id):
    chat_name = str(uuid.uuid4())[:8]
    if user_id not in chat_memory:
        chat_memory[user_id] = {}
    chat_memory[user_id][chat_name] = []
    active_chat[user_id] = chat_name
    return chat_name

def get_active_chat(user_id):
    if user_id not in active_chat:
        create_chat(user_id)
    return active_chat[user_id]

def ask_text_model(user_id, text):
    chat_name = get_active_chat(user_id)

    chat_memory[user_id][chat_name].append({
        "role": "user",
        "content": text
    })

    # ограничение истории
    chat_memory[user_id][chat_name] = chat_memory[user_id][chat_name][-10:]

    response = client.chat(
        TEXT_MODEL,
        messages=chat_memory[user_id][chat_name],
        stream=False
    )

    answer = getattr(response, "content", None) or getattr(response, "message", {}).get("content", "")
    if not answer:
        answer = "⚠️ Модель не вернула ответ."

    chat_memory[user_id][chat_name].append({
        "role": "assistant",
        "content": answer
    })

    return answer

# ================= КОМАНДЫ ===================
@bot.message_handler(commands=["start"])
def start(message):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("Новый чат", "Очистить чат")
    bot.send_message(message.chat.id, "Привет! Напиши или отправь голосовое 🎤", reply_markup=markup)

@bot.message_handler(func=lambda message: message.text == "Новый чат")
def new_chat(message):
    chat_name = create_chat(message.chat.id)
    bot.send_message(message.chat.id, f"✅ Создан новый чат: {chat_name}")

@bot.message_handler(func=lambda message: message.text == "Очистить чат")
def clear_chat(message):
    user_id = message.chat.id
    chat_name = get_active_chat(user_id)
    chat_memory[user_id][chat_name] = []
    bot.send_message(user_id, "✅ История очищена.")

# ================= ТЕКСТ =====================
@bot.message_handler(content_types=["text"])
def handle_text(message):
    user_id = message.chat.id
    bot.send_message(user_id, "🤔 Думаю...")

    try:
        answer = ask_text_model(user_id, message.text)
        bot.send_message(user_id, answer)
    except Exception as e:
        bot.send_message(user_id, f"⚠️ Ошибка: {e}")

# ================= ГОЛОС =====================
@bot.message_handler(content_types=["voice"])
def handle_voice(message):
    user_id = message.chat.id
    bot.send_message(user_id, "🎤 Распознаю голос...")

    try:
        file_info = bot.get_file(message.voice.file_id)
        downloaded_file = bot.download_file(file_info.file_path)

        os.makedirs("voices", exist_ok=True)
        oga_path = f"voices/voice_{user_id}.oga"
        with open(oga_path, "wb") as f:
            f.write(downloaded_file)

        wav_path = oga_path.replace(".oga", ".wav")
        audio = AudioSegment.from_file(oga_path)
        audio.export(wav_path, format="wav")

        result = whisper_model.transcribe(wav_path)
        recognized_text = result["text"]

        os.remove(oga_path)
        os.remove(wav_path)

        if not recognized_text.strip():
            bot.send_message(user_id, "⚠️ Не удалось распознать речь.")
            return

        bot.send_message(user_id, f"📝 Вы сказали:\n{recognized_text}")
        answer = ask_text_model(user_id, recognized_text)
        bot.send_message(user_id, answer)

    except Exception as e:
        bot.send_message(user_id, f"⚠️ Ошибка обработки голосового: {e}")

# ================= ЗАПУСК ====================
print("Бот запущен...")
bot.polling(none_stop=True)
