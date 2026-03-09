"""
Telegram бот для управления клиентской базой и напоминаниями.
Основной файл бота с обработчиками команд и callback-запросов.
"""
import logging
import asyncio
from datetime import datetime, timedelta
from typing import Optional

from aiogram import Bot, Dispatcher, types
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.filters.state import State, StatesGroup
from aiogram.utils import helper

from config import BOT_TOKEN, DATABASE_PATH
from database import (
    init_db, add_client, get_client_by_id, get_client_by_username,
    get_clients_for_today, get_all_active_clients, get_statistics,
    update_client_status, update_response_status, update_next_contact_date,
    update_client_stage, add_note, update_history, export_to_csv,
    import_clients_from_csv, delete_client, search_clients
)
from keyboards import (
    get_contact_keyboard, get_response_keyboard, get_reminder_keyboard,
    get_no_answer_keyboard, get_main_menu, get_cancel_keyboard,
    get_pagination_keyboard, get_client_actions_keyboard
)
from messages import MESSAGES, BUTTONS, BOT_MESSAGES, CHANNEL_NAMES, RESPONSE_SCRIPTS
from scheduler import init_scheduler, get_scheduler
from utils import (
    parse_datetime, format_datetime, format_client_info, format_client_short,
    calculate_next_contact_date, get_next_sphere, get_message_for_sphere,
    parse_add_command_args, normalize_username, chunk_text, logger, get_now
)

# Инициализация бота и хранилища
storage = MemoryStorage()
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(bot, storage=storage)

# Логирование
logging.basicConfig(level=logging.INFO)


# ==================== МАШИНА СОСТОЯНИЙ ====================

class AddClientState(StatesGroup):
    """Состояния для процесса добавления клиента."""
    username = State()
    channel = State()
    sphere = State()
    datetime = State()
    contact_info = State()


class EditNoteState(StatesGroup):
    """Состояния для добавления заметки."""
    note_text = State()


class EditTextState(StatesGroup):
    """Состояния для редактирования текста сферы."""
    new_text = State()


class ImportState(StatesGroup):
    """Состояния для импорта клиентов."""
    file = State()


# ==================== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ====================

async def send_reminder_to_user(client: dict):
    """
    Отправка напоминания пользователю о клиенте.
    Вызывается планировщиком.
    
    Args:
        client: данные клиента
    """
    message_text = get_message_for_sphere(client['message_number'])
    
    text = f"""
🔔 <b>НАПОМИНАНИЕ</b>

👤 <b>Клиент:</b> {client['username']}
📱 <b>Канал:</b> {CHANNEL_NAMES.get(client['channel'], client['channel'])}
📝 <b>Сфера:</b> {client['message_number']}

<b>Текст для отправки:</b>
<code>{message_text}</code>

Выберите действие после отправки сообщения:
"""
    
    keyboard = get_contact_keyboard(client['id'])
    
    # Отправляем напоминание (здесь нужен chat_id пользователя)
    # В реальной реализации нужно хранить chat_id пользователя в БД
    logger.info(f"Напоминание для клиента {client['username']} (ID: {client['id']})")
    
    # Для демонстрации - просто логируем
    # В продакшене нужно отправлять всем пользователям, у которых есть этот клиент
    # await bot.send_message(chat_id, text, reply_markup=keyboard, parse_mode='html')


async def send_welcome(message: types.Message):
    """
    Отправка приветственного сообщения.
    """
    await message.answer(
        BOT_MESSAGES['start'],
        reply_markup=get_main_menu(),
        parse_mode='html'
    )


def get_statistics_text() -> str:
    """
    Формирование текста статистики.
    
    Returns:
        str: отформатированный текст статистики
    """
    stats = get_statistics()
    
    text = f"""
📊 <b>СТАТИСТИКА КЛИЕНТОВ</b>

📈 <b>Общая статистика:</b>
• Всего клиентов: {stats['total']}
• Активных: {stats['active']}
• Завершённых: {stats['done']}

💬 <b>Статистика ответов:</b>
• Ответили: {stats['answered']} ✅
• Не ответили: {stats['no_answer']} ❌
• Ожидают: {stats['waiting']} ⏳

📱 <b>По каналам:</b>
"""
    
    for channel, count in stats['channels'].items():
        channel_name = CHANNEL_NAMES.get(channel, channel)
        text += f"• {channel_name}: {count}\n"
    
    text += "\n📝 <b>По сферам:</b>\n"
    for sphere, count in sorted(stats['spheres'].items()):
        text += f"• Сфера {sphere}: {count}\n"
    
    return text


def format_clients_list(clients: list, title: str = "📋 СПИСОК КЛИЕНТОВ") -> str:
    """
    Форматирование списка клиентов для вывода.
    
    Args:
        clients: список клиентов
        title: заголовок списка
        
    Returns:
        str: отформатированный список
    """
    if not clients:
        return "Список клиентов пуст."
    
    text = f"<b>{title}</b>\n\n"
    
    for i, client in enumerate(clients[:20], 1):  # Ограничиваем 20 клиентами
        next_contact = parse_datetime(client['next_contact_date'])
        now = get_now()
        
        if next_contact:
            if next_contact < now:
                status = "🔴"
            else:
                status = "🟢"
        else:
            status = "⚪"
        
        text += f"{i}. {status} <b>{client['username']}</b> | "
        text += f"{client['channel']} | Сфера {client['message_number']}\n"
    
    if len(clients) > 20:
        text += f"\n... и ещё {len(clients) - 20} клиентов"
    
    return text


# ==================== ОБРАБОТЧИКИ КОМАНД ====================

@dp.message_handler(commands=['start'])
async def cmd_start(message: types.Message):
    """Обработчик команды /start."""
    await send_welcome(message)
    logger.info(f"Команда /start от пользователя {message.from_user.id}")


@dp.message_handler(commands=['help'])
async def cmd_help(message: types.Message):
    """Обработчик команды /help."""
    await message.answer(BOT_MESSAGES['help'], parse_mode='html')


@dp.message_handler(commands=['add'])
async def cmd_add(message: types.Message):
    """
    Обработчик команды /add для добавления клиента.
    Формат: /add @username CHANNEL SPHERE YYYY-MM-DD HH:MM
    """
    args = message.get_args().strip()
    
    if not args:
        await message.answer(
            "❌ Укажите данные клиента.\n\n"
            "Пример: <code>/add @ivan_consultant WA 3 2024-01-20 15:00</code>",
            parse_mode='html'
        )
        return
    
    # Парсим аргументы
    data = parse_add_command_args(args)
    
    if not data:
        await message.answer(BOT_MESSAGES['invalid_command'], parse_mode='html')
        return
    
    # Проверяем дату
    next_contact = parse_datetime(data['next_contact_date'])
    if not next_contact:
        await message.answer(BOT_MESSAGES['invalid_date'], parse_mode='html')
        return
    
    # Добавляем клиента в базу
    client_id = add_client({
        'username': data['username'],
        'contact_info': data.get('contact_info', ''),
        'channel': data['channel'],
        'message_number': data['message_number'],
        'next_contact_date': data['next_contact_date']
    })
    
    # Обновляем историю
    update_history(client_id, 'added', f'Клиент добавлен через команду /add')
    
    # Формируем ответ
    response = BOT_MESSAGES['client_added'].format(
        username=data['username'],
        channel=CHANNEL_NAMES.get(data['channel'], data['channel']),
        sphere=data['message_number'],
        reminder_date=format_datetime(next_contact)
    )
    
    await message.answer(response, parse_mode='html')
    logger.info(f"Добавлен клиент {data['username']} (ID: {client_id})")


@dp.message_handler(commands=['list'])
async def cmd_list(message: types.Message):
    """
    Обработчик команды /list для просмотра списка клиентов.
    /list today - только клиенты на сегодня
    """
    args = message.get_args().strip().lower()
    
    if args == 'today':
        clients = get_clients_for_today()
        text = format_clients_list(clients, "📋 КЛИЕНТЫ НА СЕГОДНЯ")
        
        if not clients:
            text = BOT_MESSAGES['no_clients_today']
    else:
        clients = get_all_active_clients()
        text = format_clients_list(clients, "📋 ВСЕ АКТИВНЫЕ КЛИЕНТЫ")
    
    await message.answer(text, parse_mode='html')


@dp.message_handler(commands=['stats'])
async def cmd_stats(message: types.Message):
    """Обработчик команды /stats для просмотра статистики."""
    text = get_statistics_text()
    await message.answer(text, parse_mode='html')


@dp.message_handler(commands=['texts'])
async def cmd_texts(message: types.Message):
    """Обработчик команды /texts для просмотра всех текстов сфер."""
    text = "📄 <b>ТЕКСТЫ СФЕР</b>\n\n"

    for sphere_num, sphere_text in MESSAGES.items():
        text += f"🔹 <b>СФЕРА {sphere_num}:</b>\n"
        text += f"<code>{sphere_text[:500]}...</code>\n\n"

    # Разбиваем на части если текст слишком длинный
    chunks = chunk_text(text)
    for chunk in chunks:
        await message.answer(chunk, parse_mode='html')


@dp.message_handler(commands=['scripts'])
async def cmd_scripts(message: types.Message):
    """Обработчик команды /scripts для просмотра скриптов ответов."""
    text = "💬 <b>СКРИПТЫ ОТВЕТОВ</b>\n\n"
    
    scripts_info = {
        'agree_to_see': '✅ Клиент согласился посмотреть референсы',
        'after_design_sent': '📨 После отправки дизайна',
        'price_question': '💰 Вопрос о цене',
        'is_it_free': '❓ Это бесплатно?',
        'expensive': '💸 Дорого',
        'ill_think': '🤔 Я подумаю',
        'cooperation_agreed': '✅ Сотрудничество согласовано',
        'after_completion': '🎉 После завершения работы',
        'followup_2_3_days': '⏰ Напоминание через 2-3 дня',
        'followup_3_4_days': '⏰ Напоминание через 3-4 дня',
        'final_followup': '📞 Последнее касание'
    }
    
    for key, description in scripts_info.items():
        text += f"🔸 <b>{description}</b>\n"
        text += f"<code>/script {key}</code>\n\n"
    
    text += "\n<i>Используйте команду /script KEY для просмотра полного текста скрипта</i>"
    
    await message.answer(text, parse_mode='html')


@dp.message_handler(commands=['script'])
async def cmd_script(message: types.Message):
    """Обработчик команды /script для просмотра конкретного скрипта."""
    script_key = message.get_args().strip().lower()
    
    if not script_key:
        await message.answer(
            "❌ Укажите ключ скрипта.\n\n"
            "Пример: <code>/script price_question</code>\n\n"
            "Доступные скрипты: /scripts",
            parse_mode='html'
        )
        return
    
    if script_key not in RESPONSE_SCRIPTS:
        await message.answer(
            f"❌ Скрипт '{script_key}' не найден.\n\n"
            f"Доступные скрипты: {', '.join(RESPONSE_SCRIPTS.keys())}"
        )
        return
    
    text = f"💬 <b>СКРИПТ: {script_key}</b>\n\n"
    text += f"<code>{RESPONSE_SCRIPTS[script_key]}</code>"
    
    await message.answer(text, parse_mode='html')


@dp.message_handler(commands=['edit'])
async def cmd_edit(message: types.Message):
    """
    Обработчик команды /edit для редактирования текста сферы.
    Формат: /edit SPHERE_NUMBER новый текст
    """
    args = message.get_args().strip()
    
    if not args:
        await message.answer(
            "❌ Укажите номер сферы и новый текст.\n\n"
            "Пример: <code>/edit 1 Новый текст сообщения</code>",
            parse_mode='html'
        )
        return
    
    # Парсим аргументы
    parts = args.split(maxsplit=1)
    
    if len(parts) < 2:
        await message.answer(
            "❌ Неверный формат.\n\n"
            "Пример: <code>/edit 1 Новый текст сообщения</code>",
            parse_mode='html'
        )
        return
    
    try:
        sphere_num = int(parts[0])
        if sphere_num < 1 or sphere_num > 7:
            raise ValueError()
    except ValueError:
        await message.answer("❌ Номер сферы должен быть от 1 до 7")
        return
    
    new_text = parts[1]
    
    # Обновляем текст в messages.py (в памяти)
    MESSAGES[sphere_num] = new_text
    
    await message.answer(
        f"✅ Текст сферы {sphere_num} обновлён!\n\n"
        f"<code>{new_text}</code>",
        parse_mode='html'
    )
    
    logger.info(f"Обновлён текст сферы {sphere_num}")


@dp.message_handler(commands=['status'])
async def cmd_status(message: types.Message):
    """
    Обработчик команды /status для просмотра истории клиента.
    Формат: /status @username
    """
    username = message.get_args().strip()
    
    if not username:
        await message.answer("❌ Укажите username клиента.\nПример: <code>/status @ivan</code>", parse_mode='html')
        return
    
    username = normalize_username(username)
    client = get_client_by_username(username)
    
    if not client:
        await message.answer(BOT_MESSAGES['client_not_found'])
        return
    
    text = format_client_info(client)
    
    # Добавляем историю
    import json
    history = json.loads(client.get('history') or '[]')
    
    if history:
        text += "\n\n📜 <b>ИСТОРИЯ ВЗАИМОДЕЙСТВИЙ:</b>\n"
        for record in history[-10:]:  # Последние 10 записей
            timestamp = record.get('timestamp', '')
            action = record.get('action', '')
            msg = record.get('message', '')
            text += f"\n• {timestamp}: {action}"
            if msg:
                text += f" - {msg}"
    
    await message.answer(text, parse_mode='html')


@dp.message_handler(commands=['export'])
async def cmd_export(message: types.Message):
    """Обработчик команды /export для экспорта базы в CSV."""
    try:
        filename = export_to_csv('clients_export.csv')
        
        # Отправляем файл пользователю
        with open(filename, 'rb') as f:
            await bot.send_document(
                chat_id=message.from_user.id,
                document=types.InputFile(f, filename=filename),
                caption=f"📤 База данных экспортирована в {filename}"
            )
        
        logger.info(f"Экспорт базы выполнен: {filename}")
    except Exception as e:
        await message.answer(f"❌ Ошибка экспорта: {e}")
        logger.error(f"Ошибка экспорта: {e}")


@dp.message_handler(commands=['import'])
async def cmd_import(message: types.Message):
    """
    Обработчик команды /import для импорта клиентов из CSV.
    """
    await message.answer(
        "📥 <b>Импорт клиентов</b>\n\n"
        "Отправьте CSV файл со списком клиентов.\n\n"
        "Формат: username,channel,sphere,next_contact_date\n"
        "Пример: @ivan,W A,3,2024-01-20 15:00",
        parse_mode='html'
    )
    
    await ImportState.file.set()


@dp.message_handler(commands=['delete'])
async def cmd_delete(message: types.Message):
    """
    Обработчик команды /delete для удаления клиента.
    Формат: /delete @username
    """
    username = message.get_args().strip()
    
    if not username:
        await message.answer("❌ Укажите username клиента.\nПример: <code>/delete @ivan</code>", parse_mode='html')
        return
    
    username = normalize_username(username)
    client = get_client_by_username(username)
    
    if not client:
        await message.answer(BOT_MESSAGES['client_not_found'])
        return
    
    if delete_client(client['id']):
        await message.answer(f"✅ Клиент {username} удалён из базы.")
        logger.info(f"Удалён клиент {username} (ID: {client['id']})")
    else:
        await message.answer("❌ Ошибка при удалении клиента.")


# ==================== ОБРАБОТЧИКИ СОСТОЯНИЙ ====================

@dp.message_handler(state=ImportState.file, content_types=['document'])
async def process_import_file(message: types.Message, state: FSMContext):
    """Обработка файла для импорта."""
    try:
        # Скачиваем файл
        file = await bot.get_file(message.document.file_id)
        filename = f"import_{message.document.file_name}"
        await bot.download_file(file.file_path, filename)
        
        # Импортируем клиентов
        count = import_clients_from_csv(filename)
        
        await message.answer(BOT_MESSAGES['import_success'].format(count=count))
        logger.info(f"Импортировано клиентов: {count}")
        
    except Exception as e:
        await message.answer(BOT_MESSAGES['import_error'].format(error=str(e)))
        logger.error(f"Ошибка импорта: {e}")
    finally:
        await state.finish()


@dp.message_handler(state=ImportState.file, content_types=['text', 'photo', 'audio', 'voice', 'video', 'sticker'])
async def invalid_import_file(message: types.Message, state: FSMContext):
    """Обработка некорректного файла."""
    await message.answer("❌ Пожалуйста, отправьте CSV файл.")


@dp.message_handler(state=EditNoteState.note_text)
async def process_note(message: types.Message, state: FSMContext):
    """Обработка текста заметки."""
    async with state.get_data() as data:
        client_id = data.get('client_id')
    
    if client_id and message.text != BUTTONS['cancel']:
        add_note(client_id, message.text)
        update_history(client_id, 'note_added', message.text)
        await message.answer(BOT_MESSAGES['note_saved'])
        logger.info(f"Добавлена заметка для клиента {client_id}")
    else:
        await message.answer("❌ Заметка отменена.")
    
    await state.finish()


@dp.message_handler(state=EditTextState.new_text)
async def process_edit_text(message: types.Message, state: FSMContext):
    """Обработка нового текста сферы."""
    async with state.get_data() as data:
        sphere_num = data.get('sphere_num')
    
    if sphere_num and message.text != BUTTONS['cancel']:
        MESSAGES[sphere_num] = message.text
        await message.answer(f"✅ Текст сферы {sphere_num} обновлён!")
        logger.info(f"Обновлён текст сферы {sphere_num}")
    else:
        await message.answer("❌ Редактирование отменено.")
    
    await state.finish()


# ==================== CALLBACK ОБРАБОТЧИКИ ====================

@dp.callback_query_handler(lambda c: c.data.startswith('wrote_'))
async def callback_wrote(call: types.CallbackQuery):
    """Обработчик нажатия кнопки 'Я написал'."""
    client_id = int(call.data.split('_')[1])
    client = get_client_by_id(client_id)
    
    if not client:
        await call.answer("❌ Клиент не найден", show_alert=True)
        return
    
    # Обновляем историю
    update_history(client_id, 'wrote', f'Пользователь отметил что написал клиенту')
    
    # Показываем клавиатуру для уточнения ответа
    text = f"✅ Вы отметили что написали {client['username']}.\n\nКлиент ответил?"
    await call.message.edit_text(text, reply_markup=get_response_keyboard(client_id))
    await call.answer()


@dp.callback_query_handler(lambda c: c.data.startswith('postpone_'))
async def callback_postpone(call: types.CallbackQuery):
    """Обработчик нажатия кнопки 'Отложить'."""
    client_id = int(call.data.split('_')[1])
    client = get_client_by_id(client_id)
    
    if not client:
        await call.answer("❌ Клиент не найден", show_alert=True)
        return
    
    # Откладываем на 1 день
    next_date = get_now() + timedelta(days=1)
    update_next_contact_date(client_id, next_date.strftime('%Y-%m-%d %H:%M'))
    update_history(client_id, 'postponed', 'Отложено на 1 день')
    
    text = BOT_MESSAGES['client_postponed'].format(days=1)
    await call.message.edit_text(text)
    await call.answer()
    
    logger.info(f"Клиент {client['username']} отложен на 1 день")


@dp.callback_query_handler(lambda c: c.data.startswith('answered_'))
async def callback_answered(call: types.CallbackQuery):
    """Обработчик нажатия кнопки 'Клиент ответил'."""
    client_id = int(call.data.split('_')[1])
    client = get_client_by_id(client_id)
    
    if not client:
        await call.answer("❌ Клиент не найден", show_alert=True)
        return
    
    # Обновляем статус ответа
    update_response_status(client_id, 'answered')
    
    # Определяем следующую сферу
    next_sphere = get_next_sphere(client['current_stage'], answered=True)
    update_client_stage(client_id, next_sphere)
    
    # Рассчитываем дату следующего контакта (через 7 дней)
    next_date = calculate_next_contact_date(client['current_stage'], 'answered')
    update_next_contact_date(client_id, next_date.strftime('%Y-%m-%d %H:%M'))
    
    # Обновляем статус
    update_client_status(client_id, 'active')
    
    # Обновляем историю
    update_history(client_id, 'answered', f'Клиент ответил. Переход на сферу {next_sphere}')
    
    text = f"""
✅ Клиент {client['username']} ответил!

📝 Переходим к сфере {next_sphere}
📅 Следующий контакт: {format_datetime(next_date)}
"""
    
    await call.message.edit_text(text, reply_markup=get_reminder_keyboard(client_id))
    await call.answer()
    
    logger.info(f"Клиент {client['username']} ответил. Сфера {next_sphere}")


@dp.callback_query_handler(lambda c: c.data.startswith('no_answer_'))
async def callback_no_answer(call: types.CallbackQuery):
    """Обработчик нажатия кнопки 'Клиент не ответил'."""
    client_id = int(call.data.split('_')[1])
    client = get_client_by_id(client_id)
    
    if not client:
        await call.answer("❌ Клиент не найден", show_alert=True)
        return
    
    # Обновляем статус ответа
    update_response_status(client_id, 'no_answer')
    
    # Рассчитываем дату следующего контакта (через 2 дня)
    next_date = calculate_next_contact_date(client['current_stage'], 'no_answer')
    update_next_contact_date(client_id, next_date.strftime('%Y-%m-%d %H:%M'))
    
    # Обновляем историю
    update_history(client_id, 'no_answer', f'Клиент не ответил. Повтор через 2 дня')
    
    text = f"""
❌ Клиент {client['username']} не ответил.

📅 Повторный контакт: {format_datetime(next_date)}

Выберите действие:
"""
    
    await call.message.edit_text(text, reply_markup=get_no_answer_keyboard(client_id))
    await call.answer()
    
    logger.info(f"Клиент {client['username']} не ответил")


@dp.callback_query_handler(lambda c: c.data.startswith('remind_week_'))
async def callback_remind_week(call: types.CallbackQuery):
    """Обработчик нажатия кнопки 'Напомнить через неделю'."""
    client_id = int(call.data.split('_')[1])
    client = get_client_by_id(client_id)
    
    if not client:
        await call.answer("❌ Клиент не найден", show_alert=True)
        return
    
    # Откладываем на 7 дней
    next_date = get_now() + timedelta(days=7)
    update_next_contact_date(client_id, next_date.strftime('%Y-%m-%d %H:%M'))
    update_history(client_id, 'remind_week', 'Напоминание через неделю')
    
    text = BOT_MESSAGES['client_postponed'].format(days=7)
    await call.message.edit_text(text)
    await call.answer()
    
    logger.info(f"Клиент {client['username']} - напоминание через неделю")


@dp.callback_query_handler(lambda c: c.data.startswith('remind_later_'))
async def callback_remind_later(call: types.CallbackQuery):
    """Обработчик нажатия кнопки 'Напомнить позже'."""
    client_id = int(call.data.split('_')[1])
    client = get_client_by_id(client_id)
    
    if not client:
        await call.answer("❌ Клиент не найден", show_alert=True)
        return
    
    # Откладываем на 3 дня
    next_date = get_now() + timedelta(days=3)
    update_next_contact_date(client_id, next_date.strftime('%Y-%m-%d %H:%M'))
    update_history(client_id, 'remind_later', 'Напоминание через 3 дня')
    
    text = BOT_MESSAGES['client_postponed'].format(days=3)
    await call.message.edit_text(text)
    await call.answer()
    
    logger.info(f"Клиент {client['username']} - напоминание через 3 дня")


@dp.callback_query_handler(lambda c: c.data.startswith('add_note_'))
async def callback_add_note(call: types.CallbackQuery):
    """Обработчик нажатия кнопки 'Добавить заметку'."""
    client_id = int(call.data.split('_')[1])
    
    await EditTextState.note_text.set()
    await state.update_data(client_id=client_id)
    
    await call.message.answer(
        "📝 Введите текст заметки:\n\n"
        f"или нажмите {BUTTONS['cancel']} для отмены",
        reply_markup=get_cancel_keyboard()
    )
    await call.answer()


@dp.callback_query_handler(lambda c: c.data.startswith('done_'))
async def callback_done(call: types.CallbackQuery):
    """Обработчик нажатия кнопки 'Завершить'."""
    client_id = int(call.data.split('_')[1])
    client = get_client_by_id(client_id)
    
    if not client:
        await call.answer("❌ Клиент не найден", show_alert=True)
        return
    
    # Обновляем статус на завершённый
    update_client_status(client_id, 'done')
    update_history(client_id, 'completed', 'Работа с клиентом завершена')
    
    await call.message.edit_text(BOT_MESSAGES['client_completed'])
    await call.answer()
    
    logger.info(f"Клиент {client['username']} завершён")


@dp.callback_query_handler(lambda c: c.data.startswith('history_'))
async def callback_history(call: types.CallbackQuery):
    """Обработчик нажатия кнопки 'История'."""
    client_id = int(call.data.split('_')[1])
    client = get_client_by_id(client_id)
    
    if not client:
        await call.answer("❌ Клиент не найден", show_alert=True)
        return
    
    text = format_client_info(client)
    
    # Добавляем историю
    import json
    history = json.loads(client.get('history') or '[]')
    
    if history:
        text += "\n\n📜 <b>ИСТОРИЯ:</b>\n"
        for record in history[-10:]:
            timestamp = record.get('timestamp', '')
            action = record.get('action', '')
            msg = record.get('message', '')
            text += f"\n• {timestamp}: {action}"
            if msg:
                text += f" - {msg}"
    
    await call.message.edit_text(text, parse_mode='html')
    await call.answer()


@dp.callback_query_handler(lambda c: c.data == 'cancel')
async def callback_cancel(call: types.CallbackQuery):
    """Обработчик нажатия кнопки 'Отмена'."""
    await call.message.answer("❌ Отменено.")
    await call.answer()
    
    # Сбрасываем состояние
    current_state = await dp.get_state(chat_id=call.message.chat.id)
    await current_state.reset()


@dp.callback_query_handler(lambda c: c.data.startswith('back_to_texts_'))
async def callback_back_to_texts(call: types.CallbackQuery):
    """Возврат к списку текстов."""
    sphere_num = int(call.data.split('_')[3])
    
    text = "📄 <b>ТЕКСТЫ СФЕР</b>\n\n"
    for num, msg_text in MESSAGES.items():
        marker = "👉" if num == sphere_num else "•"
        text += f"{marker} <b>СФЕРА {num}:</b>\n<code>{msg_text[:100]}...</code>\n\n"
    
    await call.message.edit_text(text, parse_mode='html')
    await call.answer()


# ==================== ОБРАБОТЧИКИ ТЕКСТОВЫХ СООБЩЕНИЙ ====================

@dp.message_handler(lambda message: message.text == '📋 Список клиентов')
async def menu_clients(message: types.Message):
    """Обработчик кнопки меню 'Список клиентов'."""
    clients = get_all_active_clients()
    text = format_clients_list(clients, "📋 ВСЕ АКТИВНЫЕ КЛИЕНТЫ")
    await message.answer(text, parse_mode='html')


@dp.message_handler(lambda message: message.text == '📊 Статистика')
async def menu_stats(message: types.Message):
    """Обработчик кнопки меню 'Статистика'."""
    text = get_statistics_text()
    await message.answer(text, parse_mode='html')


@dp.message_handler(lambda message: message.text == '📄 Тексты сфер')
async def menu_texts(message: types.Message):
    """Обработчик кнопки меню 'Тексты сфер'."""
    text = "📄 <b>ТЕКСТЫ СФЕР</b>\n\n"
    for sphere_num, sphere_text in MESSAGES.items():
        text += f"🔹 <b>СФЕРА {sphere_num}:</b>\n"
        text += f"<code>{sphere_text[:150]}...</code>\n\n"
    
    chunks = chunk_text(text)
    for chunk in chunks:
        await message.answer(chunk, parse_mode='html')


@dp.message_handler(lambda message: message.text == '📤 Экспорт базы')
async def menu_export(message: types.Message):
    """Обработчик кнопки меню 'Экспорт базы'."""
    try:
        filename = export_to_csv('clients_export.csv')
        
        with open(filename, 'rb') as f:
            await bot.send_document(
                chat_id=message.from_user.id,
                document=types.InputFile(f, filename=filename),
                caption="📤 База данных экспортирована"
            )
    except Exception as e:
        await message.answer(f"❌ Ошибка экспорта: {e}")


@dp.message_handler(lambda message: message.text == '❓ Помощь')
async def menu_help(message: types.Message):
    """Обработчик кнопки меню 'Помощь'."""
    await message.answer(BOT_MESSAGES['help'], parse_mode='html')


# ==================== ЗАПУСК БОТА ====================

async def on_startup(dp):
    """
    Функция запуска бота.
    Инициализация базы данных и планировщика.
    """
    logger.info("Бот запускается...")
    
    # Инициализация базы данных
    init_db()
    logger.info("База данных инициализирована")
    
    # Инициализация планировщика
    scheduler = init_scheduler(send_reminder_to_user)
    scheduler.start()
    logger.info("Планировщик запущен")
    
    logger.info("Бот готов к работе!")


async def on_shutdown(dp):
    """
    Функция остановки бота.
    """
    logger.info("Бот останавливается...")
    
    # Остановка планировщика
    scheduler = get_scheduler()
    if scheduler:
        scheduler.stop()
    
    # Закрытие соединения с ботом
    await bot.close()
    logger.info("Бот остановлен")


if __name__ == '__main__':
    from aiogram import executor
    
    # Регистрация функций запуска и остановки
    executor.start_polling(
        dp,
        on_startup=on_startup,
        on_shutdown=on_shutdown,
        skip_updates=True
    )
