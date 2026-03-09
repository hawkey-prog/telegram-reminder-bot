"""
Клавиатуры для Telegram бота.
Создание inline-кнопок и меню.
"""
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from messages import BUTTONS, CHANNEL_NAMES


def get_contact_keyboard(client_id: int) -> InlineKeyboardMarkup:
    """
    Клавиатура для первого напоминания (контакт с клиентом).
    Кнопки: "Я написал" / "Отложить"
    """
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton(BUTTONS['wrote'], callback_data=f'wrote_{client_id}'),
        InlineKeyboardButton(BUTTONS['postpone'], callback_data=f'postpone_{client_id}')
    )
    return keyboard


def get_response_keyboard(client_id: int) -> InlineKeyboardMarkup:
    """
    Клавиатура после того, как пользователь написал клиенту.
    Спрашиваем: ответил клиент или нет.
    """
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton(BUTTONS['answered'], callback_data=f'answered_{client_id}'),
        InlineKeyboardButton(BUTTONS['no_answer'], callback_data=f'no_answer_{client_id}')
    )
    keyboard.add(
        InlineKeyboardButton(BUTTONS['add_note'], callback_data=f'add_note_{client_id}')
    )
    return keyboard


def get_reminder_keyboard(client_id: int) -> InlineKeyboardMarkup:
    """
    Клавиатура для отложенного напоминания.
    """
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton(BUTTONS['remind_week'], callback_data=f'remind_week_{client_id}'),
        InlineKeyboardButton(BUTTONS['remind_later'], callback_data=f'remind_later_{client_id}')
    )
    keyboard.add(
        InlineKeyboardButton(BUTTONS['done'], callback_data=f'done_{client_id}'),
        InlineKeyboardButton(BUTTONS['add_note'], callback_data=f'add_note_{client_id}')
    )
    return keyboard


def get_no_answer_keyboard(client_id: int) -> InlineKeyboardMarkup:
    """
    Клавиатура если клиент не ответил.
    Предлагаем повторить контакт позже.
    """
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton(BUTTONS['remind_later'], callback_data=f'remind_later_{client_id}'),
        InlineKeyboardButton(BUTTONS['remind_week'], callback_data=f'remind_week_{client_id}')
    )
    keyboard.add(
        InlineKeyboardButton(BUTTONS['done'], callback_data=f'done_{client_id}')
    )
    return keyboard


def get_main_menu() -> ReplyKeyboardMarkup:
    """
    Главное меню бота.
    """
    keyboard = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    keyboard.add(
        KeyboardButton('📋 Список клиентов'),
        KeyboardButton('📊 Статистика')
    )
    keyboard.add(
        KeyboardButton('📄 Тексты сфер'),
        KeyboardButton('📤 Экспорт базы')
    )
    keyboard.add(
        KeyboardButton('❓ Помощь')
    )
    return keyboard


def get_cancel_keyboard() -> InlineKeyboardMarkup:
    """
    Клавиатура с кнопкой отмены.
    """
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton(BUTTONS['cancel'], callback_data='cancel'))
    return keyboard


def get_channels_keyboard() -> InlineKeyboardMarkup:
    """
    Клавиатура с выбором канала связи.
    """
    keyboard = InlineKeyboardMarkup(row_width=2)
    for code, name in CHANNEL_NAMES.items():
        keyboard.add(InlineKeyboardButton(name, callback_data=f'channel_{code}'))
    return keyboard


def get_sphere_keyboard() -> InlineKeyboardMarkup:
    """
    Клавиатура с выбором сферы (1-7).
    """
    keyboard = InlineKeyboardMarkup(row_width=3)
    for i in range(1, 8):
        keyboard.add(InlineKeyboardButton(f'Сфера {i}', callback_data=f'sphere_{i}'))
    return keyboard


def get_edit_text_keyboard(sphere_num: int) -> InlineKeyboardMarkup:
    """
    Клавиатура для редактирования текста сферы.
    """
    keyboard = InlineKeyboardMarkup()
    keyboard.add(
        InlineKeyboardButton(BUTTONS['back'], callback_data=f'back_to_texts_{sphere_num}')
    )
    return keyboard


def get_client_actions_keyboard(client_id: int) -> InlineKeyboardMarkup:
    """
    Клавиатура действий с клиентом из списка.
    """
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton('📝 История', callback_data=f'history_{client_id}'),
        InlineKeyboardButton('✏️ Заметка', callback_data=f'add_note_{client_id}')
    )
    keyboard.add(
        InlineKeyboardButton('✅ Завершить', callback_data=f'done_{client_id}')
    )
    return keyboard


def get_pagination_keyboard(current_page: int, total_pages: int, callback_prefix: str) -> InlineKeyboardMarkup:
    """
    Клавиатура для пагинации списков.
    """
    keyboard = InlineKeyboardMarkup(row_width=2)
    buttons = []
    
    if current_page > 0:
        buttons.append(
            InlineKeyboardButton('⬅️ Назад', callback_data=f'{callback_prefix}_page_{current_page - 1}')
        )
    
    if current_page < total_pages - 1:
        buttons.append(
            InlineKeyboardButton('Вперёд ➡️', callback_data=f'{callback_prefix}_page_{current_page + 1}')
        )
    
    if buttons:
        keyboard.add(*buttons)
    
    return keyboard
