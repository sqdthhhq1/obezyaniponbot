import os
import random
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
import telebot
from telebot import apihelper

apihelper.CONNECT_TIMEOUT = 30
apihelper.READ_TIMEOUT = 30

TOKEN = os.environ.get('BOT_TOKEN')
bot = telebot.TeleBot(TOKEN)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GIF_FOLDER = os.path.join(BASE_DIR, 'gifs')
os.makedirs(GIF_FOLDER, exist_ok=True)

GIF_EXTENSIONS = ('.gif', '.mp4')
FILE_ID_CACHE = {}

# Колода гифок (чтобы не было повторов, пока не пройдут все)
GIF_DECK = []

# Настройки антиспама
USER_COOLDOWN = 5
CHAT_COOLDOWN = 2
USER_LAST_REQUEST = {}
CHAT_LAST_REQUEST = {}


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


def get_next_gif():
    """Берет следующую гифку из перемешанной колоды без повторов"""
    global GIF_DECK

    # Если колода пуста — собираем все файлы заново и перемешиваем
    if not GIF_DECK:
        files = [
            f for f in os.listdir(GIF_FOLDER)
            if f.lower().endswith(GIF_EXTENSIONS)
        ]
        if not files:
            return None
        random.shuffle(files)
        GIF_DECK = files

    # Достаем одну гифку из колоды
    chosen_file = GIF_DECK.pop()
    return os.path.join(GIF_FOLDER, chosen_file)


def send_gif_with_retry(chat_id, gif_path, reply_to_message_id):
    filename = os.path.basename(gif_path)

    for attempt in range(2):
        try:
            bot.send_chat_action(chat_id, 'upload_video')

            if filename in FILE_ID_CACHE:
                bot.send_animation(
                    chat_id,
                    FILE_ID_CACHE[filename],
                    reply_to_message_id=reply_to_message_id,
                    timeout=60
                )
            else:
                with open(gif_path, 'rb') as gif:
                    msg = bot.send_animation(
                        chat_id,
                        gif,
                        reply_to_message_id=reply_to_message_id,
                        timeout=60
                    )
                    if msg.animation:
                        FILE_ID_CACHE[filename] = msg.animation.file_id
                    elif msg.document:
                        FILE_ID_CACHE[filename] = msg.document.file_id
            return True
        except Exception as e:
            print(f"Ошибка отправки ({attempt + 1}/2): {e}")
            # Если файл уже ушел, но ответ задержался (ReadTimeout) — не дублируем
            if "Read timed out" in str(e):
                return True
            time.sleep(2)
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

        if now - CHAT_LAST_REQUEST.get(chat_id, 0) < CHAT_COOLDOWN:
            return

        if now - USER_LAST_REQUEST.get(user_id, 0) < USER_COOLDOWN:
            return

        CHAT_LAST_REQUEST[chat_id] = now
        USER_LAST_REQUEST[user_id] = now

        if len(USER_LAST_REQUEST) > 1000:
            USER_LAST_REQUEST.clear()

        gif_path = get_next_gif()
        if gif_path:
            send_gif_with_retry(chat_id, gif_path, message.message_id)
        else:
            bot.reply_to(message, "Папка с гифками пуста 😢")


if __name__ == '__main__':
    threading.Thread(target=run_web_server, daemon=True).start()
    print("Ожидание завершения старой копии...")
    time.sleep(5)
    bot.remove_webhook()
    print("Бот и веб-сервер запущены...")
    bot.infinity_polling(timeout=20, long_polling_timeout=20, skip_pending=True)

