"""
Конфигурация бота и переменные окружения.
"""
import os
from dotenv import load_dotenv

# Загрузка переменных окружения из .env файла
load_dotenv()

# Токен бота от @BotFather
BOT_TOKEN = os.getenv('BOT_TOKEN')

# Путь к базе данных SQLite
DATABASE_PATH = os.getenv('DATABASE_PATH', 'clients.db')

# Часовой пояс для работы с датами
TIMEZONE = os.getenv('TIMEZONE', 'Europe/Moscow')

# ID администратора (опционально, для уведомлений)
ADMIN_ID = os.getenv('ADMIN_ID')

# Логирование
LOG_FILE = os.getenv('LOG_FILE', 'bot.log')

# URL для вебхука (для деплоя на Netlify/Heroku)
WEBHOOK_URL = os.getenv('WEBHOOK_URL')

# Порт для вебхука
WEBHOOK_PORT = int(os.getenv('WEBHOOK_PORT', 8080))
