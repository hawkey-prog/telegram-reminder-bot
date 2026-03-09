"""
Вспомогательные функции для бота.
Парсинг дат, форматирование данных, утилиты.
"""
import re
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List

import pytz

from config import TIMEZONE
from messages import MESSAGES, CHANNEL_NAMES


# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def get_timezone() -> pytz.timezone:
    """
    Получение объекта часового пояса.
    
    Returns:
        pytz.timezone: объект часового пояса
    """
    return pytz.timezone(TIMEZONE)


def get_now() -> datetime:
    """
    Получение текущего времени с учётом часового пояса.
    
    Returns:
        datetime: текущее время
    """
    return datetime.now(get_timezone())


def parse_datetime(datetime_str: str) -> Optional[datetime]:
    """
    Парсинг даты и времени из строки.
    Поддерживаемые форматы:
    - YYYY-MM-DD HH:MM
    - YYYY-MM-DD HH:MM:SS
    - DD.MM.YYYY HH:MM
    - DD.MM.YYYY HH:MM:SS
    
    Args:
        datetime_str: строка с датой и временем
        
    Returns:
        datetime или None: распарсенная дата или None если формат неверный
    """
    datetime_str = datetime_str.strip()
    
    # Список форматов для парсинга
    formats = [
        '%Y-%m-%d %H:%M',
        '%Y-%m-%d %H:%M:%S',
        '%d.%m.%Y %H:%M',
        '%d.%m.%Y %H:%M:%S',
        '%Y-%m-%dT%H:%M',
        '%Y-%m-%dT%H:%M:%S'
    ]
    
    for fmt in formats:
        try:
            dt = datetime.strptime(datetime_str, fmt)
            # Добавляем часовой пояс
            return get_timezone().localize(dt)
        except ValueError:
            continue
    
    return None


def format_datetime(dt: datetime, include_time: bool = True) -> str:
    """
    Форматирование даты и времени в читаемый вид.
    
    Args:
        dt: дата для форматирования
        include_time: включать ли время
        
    Returns:
        str: отформатированная дата
    """
    if include_time:
        return dt.strftime('%d.%m.%Y %H:%M')
    return dt.strftime('%d.%m.%Y')


def format_client_info(client: Dict[str, Any]) -> str:
    """
    Форматирование информации о клиенте для вывода.
    
    Args:
        client: словарь с данными клиента
        
    Returns:
        str: отформатированная информация
    """
    channel_name = CHANNEL_NAMES.get(client['channel'], client['channel'])
    status_emoji = {
        'active': '🟢',
        'done': '✅',
        'waiting': '🟡',
        'reminded': '🔵'
    }.get(client['status'], '⚪')
    
    response_emoji = {
        'answered': '✅',
        'no_answer': '❌',
        'waiting': '⏳'
    }.get(client['response_status'], '❓')
    
    next_contact = parse_datetime(client['next_contact_date'])
    if next_contact:
        next_contact_str = format_datetime(next_contact)
    else:
        next_contact_str = client['next_contact_date']
    
    info = f"""
{status_emoji} <b>{client['username']}</b>

📱 <b>Канал:</b> {channel_name}
📝 <b>Сфера:</b> {client['message_number']}
📊 <b>Статус:</b> {client['status']}
💬 <b>Ответ:</b> {response_emoji} {client['response_status']}
📅 <b>След. контакт:</b> {next_contact_str}
🕐 <b>Создан:</b> {client['created_at']}
"""
    
    if client.get('notes'):
        info += f"\n📌 <b>Заметки:</b>\n<code>{client['notes'][:200]}</code>"
    
    return info


def format_client_short(client: Dict[str, Any]) -> str:
    """
    Краткое форматирование клиента для списков.
    
    Args:
        client: словарь с данными клиента
        
    Returns:
        str: краткая информация
    """
    channel_name = CHANNEL_NAMES.get(client['channel'], client['channel'])
    next_contact = parse_datetime(client['next_contact_date'])
    
    if next_contact:
        # Проверяем, просрочено ли напоминание
        now = get_now()
        if next_contact < now:
            overdue = "🔴 ПРОСРОЧЕНО"
        else:
            overdue = format_datetime(next_contact)
    else:
        overdue = client['next_contact_date']
    
    return f"👤 <b>{client['username']}</b> | {channel_name} | Сфера {client['message_number']} | 📅 {overdue}"


def calculate_next_contact_date(
    current_stage: int,
    response_status: str,
    custom_days: Optional[int] = None
) -> datetime:
    """
    Расчёт даты следующего контакта на основе статуса ответа.
    
    Логика:
    - Если клиент ответил: следующая сфера через 7 дней
    - Если не ответил: повтор через 2 дня (та же сфера)
    - Если отложено: через указанное количество дней
    
    Args:
        current_stage: текущая сфера (1-7)
        response_status: статус ответа (answered/no_answer)
        custom_days: кастомное количество дней для откладывания
        
    Returns:
        datetime: дата следующего контакта
    """
    now = get_now()
    
    if custom_days is not None:
        # Пользователь указал своё количество дней
        days = custom_days
    elif response_status == 'answered':
        # Клиент ответил - переходим к следующей сфере через 7 дней
        days = 7
    elif response_status == 'no_answer':
        # Не ответил - повторяем через 2 дня
        days = 2
    else:
        # По умолчанию 3 дня
        days = 3
    
    return now + timedelta(days=days)


def get_next_sphere(current_stage: int, answered: bool) -> int:
    """
    Определение следующей сферы на основе ответа клиента.
    
    Args:
        current_stage: текущая сфера (1-8)
        answered: ответил ли клиент
        
    Returns:
        int: номер следующей сферы
    """
    if answered:
        # Если ответил - переходим к следующей сфере
        return min(current_stage + 1, 8)  # Максимум 8 сфер
    else:
        # Если не ответил - остаёмся в той же сфере
        return current_stage


def update_history_data(
    current_history: str,
    action: str,
    message: str = ''
) -> str:
    """
    Обновление JSON истории взаимодействий.
    
    Args:
        current_history: текущая история в JSON
        action: тип действия
        message: сообщение
        
    Returns:
        str: обновлённая история в JSON
    """
    import json
    
    try:
        history = json.loads(current_history or '[]')
    except json.JSONDecodeError:
        history = []
    
    history.append({
        'action': action,
        'message': message,
        'timestamp': get_now().strftime('%Y-%m-%d %H:%M:%S')
    })
    
    return json.dumps(history, ensure_ascii=False)


def validate_username(username: str) -> bool:
    """
    Проверка корректности username.
    
    Args:
        username: никнейм для проверки
        
    Returns:
        bool: True если username корректный
    """
    # Username может начинаться с @ или без
    pattern = r'^@?[a-zA-Z0-9_]{3,32}$'
    return bool(re.match(pattern, username))


def normalize_username(username: str) -> str:
    """
    Нормализация username (добавление @ если нет).
    
    Args:
        username: никнейм для нормализации
        
    Returns:
        str: нормализованный username
    """
    username = username.strip()
    if not username.startswith('@'):
        username = '@' + username
    return username


def validate_channel(channel: str) -> bool:
    """
    Проверка корректности канала связи.
    
    Args:
        channel: код канала для проверки
        
    Returns:
        bool: True если канал корректный
    """
    return channel.upper() in CHANNEL_NAMES.keys()


def validate_sphere(sphere: str) -> bool:
    """
    Проверка корректности номера сферы.
    
    Args:
        sphere: номер сферы для проверки
        
    Returns:
        bool: True если сфера корректная
    """
    try:
        sphere_num = int(sphere)
        return 1 <= sphere_num <= 8  # 8 сфер
    except ValueError:
        return False


def get_message_for_sphere(sphere_num: int) -> str:
    """
    Получение текста сообщения для сферы.
    
    Args:
        sphere_num: номер сферы (1-7)
        
    Returns:
        str: текст сообщения
    """
    return MESSAGES.get(sphere_num, MESSAGES[1])


def chunk_text(text: str, max_length: int = 4096) -> List[str]:
    """
    Разбиение длинного текста на части для отправки в Telegram.
    
    Args:
        text: текст для разбиения
        max_length: максимальная длина одной части
        
    Returns:
        List[str]: список частей текста
    """
    chunks = []
    while len(text) > max_length:
        # Ищем последнее место разрыва строки перед лимитом
        split_pos = text.rfind('\n', 0, max_length)
        if split_pos == -1:
            split_pos = text.rfind(' ', 0, max_length)
        if split_pos == -1:
            split_pos = max_length
        
        chunks.append(text[:split_pos])
        text = text[split_pos:].lstrip()
    
    if text:
        chunks.append(text)
    
    return chunks


def parse_add_command_args(args: str) -> Optional[Dict[str, Any]]:
    """
    Парсинг аргументов команды /add.
    
    Ожидаемые форматы:
    - @username CHANNEL SPHERE YYYY-MM-DD HH:MM
    - @username CHANNEL SPHERE YYYY-MM-DD HH:MM contact_info
    
    Args:
        args: строка аргументов
        
    Returns:
        Dict или None: распарсенные данные или None если формат неверный
    """
    parts = args.strip().split()
    
    if len(parts) < 4:
        return None
    
    username = normalize_username(parts[0])
    channel = parts[1].upper()
    sphere = parts[2]
    
    # Объединяем дату и время (могут быть разделены пробелом)
    # Ищем дату в формате YYYY-MM-DD
    date_idx = 3
    date_pattern = r'\d{4}-\d{2}-\d{2}'
    
    for i, part in enumerate(parts[3:], 3):
        if re.match(date_pattern, part):
            date_idx = i
            break
    
    # Собираем дату и время
    datetime_parts = []
    contact_info_parts = []
    in_datetime = True
    
    for part in parts[date_idx:]:
        if in_datetime:
            datetime_parts.append(part)
            # Если часть содержит время (HH:MM), заканчиваем сбор даты
            if re.match(r'\d{2}:\d{2}', part):
                in_datetime = False
        else:
            contact_info_parts.append(part)
    
    datetime_str = ' '.join(datetime_parts)
    contact_info = ' '.join(contact_info_parts) if contact_info_parts else ''
    
    # Валидация
    if not validate_username(username):
        return None
    
    if not validate_channel(channel):
        return None
    
    if not validate_sphere(sphere):
        return None
    
    if not parse_datetime(datetime_str):
        return None
    
    return {
        'username': username,
        'channel': channel,
        'message_number': int(sphere),
        'next_contact_date': datetime_str,
        'contact_info': contact_info
    }
