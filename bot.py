import os
import random
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
import telebot
from telebot import apihelper

apihelper.CONNECT_TIMEOUT = 30
apihelper.READ_TIMEOUT = 30

# Токен берется из настроек хостинга (Environment Variables)
# Если запускаешь локально или на PythonAnywhere — замени на 'твой_токен'
TOKEN = os.environ.get('9010754591:AAGYSnyRNRVmZ56WtTRIZNqF0gGBRt9PoHE')
bot = telebot.TeleBot(TOKEN)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GIF_FOLDER = os.path.join(BASE_DIR, 'gifs')
os.makedirs(GIF_FOLDER, exist_ok=True)

GIF_EXTENSIONS = ('.gif', '.mp4')
FILE_ID_CACHE = {}

# --- Настройки двойного антиспама ---
USER_COOLDOWN = 5  # Задержка в секундах для одного пользователя
CHAT_COOLDOWN = 2  # Общая задержка в секундах для всего чата

USER_LAST_REQUEST = {}  # {user_id: время_последнего_ответа}
CHAT_LAST_REQUEST = {}  # {chat_id: время_последнего_ответа}
# ------------------------------------


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is running!")

    def log_message(self, format, *args):
        return


def run_web_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    server.serve_forever()


def get_random_gif():
    files = [
        f for f in os.listdir(GIF_FOLDER)
        if f.lower().endswith(GIF_EXTENSIONS)
    ]
    if not files:
        return None
    return os.path.join(GIF_FOLDER, random.choice(files))


def send_gif_with_retry(chat_id, gif_path, reply_to_message_id):
    filename = os.path.basename(gif_path)

    for attempt in range(3):
        try:
            bot.send_chat_action(chat_id, 'upload_video')

            if filename in FILE_ID_CACHE:
                bot.send_animation(
                    chat_id,
                    FILE_ID_CACHE[filename],
                    reply_to_message_id=reply_to_message_id
                )
            else:
                with open(gif_path, 'rb') as gif:
                    msg = bot.send_animation(
                        chat_id,
                        gif,
                        reply_to_message_id=reply_to_message_id
                    )
                    if msg.animation:
                        FILE_ID_CACHE[filename] = msg.animation.file_id
                    elif msg.document:
                        FILE_ID_CACHE[filename] = msg.document.file_id
            return True
        except Exception as e:
            print(f"Ошибка отправки ({attempt + 1}/3): {e}")
            time.sleep(1.5)
    return False


@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    bot.reply_to(message, "Привет! Напиши «пон» — и я отправлю случайную гифку 🎬")


@bot.message_handler(func=lambda message: True, content_types=['text'])
def handle_message(message):
    if not message.text or not message.from_user:
        return

    words = [w.strip('.,!?-()') for w in message.text.lower().split()]
    if 'пон' in words:
        user_id = message.from_user.id
        chat_id = message.chat.id
        now = time.time()

        # 1. Проверяем общий кулдаун на весь чат (2 секунды)
        if now - CHAT_LAST_REQUEST.get(chat_id, 0) < CHAT_COOLDOWN:
            return

        # 2. Проверяем персональный кулдаун пользователя (5 секунд)
        if now - USER_LAST_REQUEST.get(user_id, 0) < USER_COOLDOWN:
            return

        # Фиксируем время для чата и пользователя
        CHAT_LAST_REQUEST[chat_id] = now
        USER_LAST_REQUEST[user_id] = now

        # Периодически чистим старые записи из памяти, если пользователей накопилось много
        if len(USER_LAST_REQUEST) > 1000:
            USER_LAST_REQUEST.clear()

        gif_path = get_random_gif()
        if gif_path:
            send_gif_with_retry(chat_id, gif_path, message.message_id)
        else:
            bot.reply_to(message, "Папка с гифками пуста 😢")


if __name__ == '__main__':
    threading.Thread(target=run_web_server, daemon=True).start()
    print("Бот и веб-сервер запущены...")
    bot.infinity_polling(timeout=20, long_polling_timeout=20, skip_pending=True)
