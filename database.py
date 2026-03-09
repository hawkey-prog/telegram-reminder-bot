"""
Модуль для работы с базой данных SQLite.
Управление клиентами, напоминаниями и статистикой.
"""
import sqlite3
import json
from datetime import datetime
from typing import List, Dict, Optional, Any
from contextlib import contextmanager

from config import DATABASE_PATH


@contextmanager
def get_db_connection():
    """
    Контекстный менеджер для подключения к базе данных.
    Автоматически закрывает соединение после использования.
    """
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db():
    """
    Инициализация базы данных.
    Создание таблицы clients, если она не существует.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                contact_info TEXT,
                channel TEXT NOT NULL,
                message_number INTEGER NOT NULL,
                status TEXT DEFAULT 'active',
                current_stage INTEGER DEFAULT 1,
                last_message_date TEXT,
                next_contact_date TEXT NOT NULL,
                response_status TEXT DEFAULT 'waiting',
                notes TEXT,
                history TEXT DEFAULT '[]',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Создаём индексы для ускорения поиска
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_username ON clients(username)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_status ON clients(status)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_next_contact ON clients(next_contact_date)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_response_status ON clients(response_status)')
        
        conn.commit()


def add_client(data: Dict[str, Any]) -> int:
    """
    Добавление нового клиента в базу данных.
    
    Args:
        data: Словарь с данными клиента:
            - username: никнейм клиента
            - contact_info: контактная информация
            - channel: канал связи (TG/WA/IG)
            - message_number: номер сферы (1-7)
            - next_contact_date: дата следующего контакта
            - notes: заметки (опционально)
    
    Returns:
        int: ID добавленного клиента
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO clients (
                username, contact_info, channel, message_number,
                next_contact_date, notes, history
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            data['username'],
            data.get('contact_info', ''),
            data['channel'],
            data['message_number'],
            data['next_contact_date'],
            data.get('notes', ''),
            json.dumps([])
        ))
        conn.commit()
        return cursor.lastrowid


def get_client_by_id(client_id: int) -> Optional[Dict]:
    """
    Получение клиента по ID.
    
    Args:
        client_id: ID клиента
        
    Returns:
        Dict или None: Данные клиента или None если не найден
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM clients WHERE id = ?', (client_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_client_by_username(username: str) -> Optional[Dict]:
    """
    Получение клиента по username.
    
    Args:
        username: никнейм клиента
        
    Returns:
        Dict или None: Данные клиента или None если не найден
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM clients WHERE username = ?', (username,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_clients_for_today() -> List[Dict]:
    """
    Получение всех клиентов, у которых сегодня дата напоминания.
    
    Returns:
        List[Dict]: Список клиентов для напоминания
    """
    today = datetime.now().strftime('%Y-%m-%d')
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM clients 
            WHERE date(next_contact_date) <= ? 
            AND status = 'active'
            ORDER BY next_contact_date ASC
        ''', (today,))
        return [dict(row) for row in cursor.fetchall()]


def get_clients_for_reminder() -> List[Dict]:
    """
    Получение всех клиентов, время напоминания которых наступило.
    Используется планировщиком.
    
    Returns:
        List[Dict]: Список клиентов для напоминания
    """
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM clients 
            WHERE next_contact_date <= ? 
            AND status = 'active'
            ORDER BY next_contact_date ASC
        ''', (now,))
        return [dict(row) for row in cursor.fetchall()]


def update_client_status(client_id: int, status: str) -> bool:
    """
    Обновление статуса клиента.
    
    Args:
        client_id: ID клиента
        status: новый статус (active/done/waiting/reminded)
        
    Returns:
        bool: True если успешно, False если клиент не найден
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE clients 
            SET status = ?, last_message_date = ?
            WHERE id = ?
        ''', (status, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), client_id))
        conn.commit()
        return cursor.rowcount > 0


def update_response_status(client_id: int, response_status: str) -> bool:
    """
    Обновление статуса ответа клиента.
    
    Args:
        client_id: ID клиента
        response_status: статус ответа (answered/no_answer/waiting)
        
    Returns:
        bool: True если успешно, False если клиент не найден
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE clients 
            SET response_status = ?, last_message_date = ?
            WHERE id = ?
        ''', (response_status, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), client_id))
        conn.commit()
        return cursor.rowcount > 0


def update_next_contact_date(client_id: int, next_date: str) -> bool:
    """
    Обновление даты следующего контакта.
    
    Args:
        client_id: ID клиента
        next_date: новая дата в формате YYYY-MM-DD HH:MM
        
    Returns:
        bool: True если успешно, False если клиент не найден
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE clients 
            SET next_contact_date = ?
            WHERE id = ?
        ''', (next_date, client_id))
        conn.commit()
        return cursor.rowcount > 0


def update_client_stage(client_id: int, stage: int) -> bool:
    """
    Обновление текущего этапа (сферы) клиента.
    
    Args:
        client_id: ID клиента
        stage: номер сферы (1-7)
        
    Returns:
        bool: True если успешно, False если клиент не найден
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE clients 
            SET current_stage = ?, message_number = ?
            WHERE id = ?
        ''', (stage, stage, client_id))
        conn.commit()
        return cursor.rowcount > 0


def add_note(client_id: int, note: str) -> bool:
    """
    Добавление заметки к клиенту.
    
    Args:
        client_id: ID клиента
        note: текст заметки
        
    Returns:
        bool: True если успешно, False если клиент не найден
    """
    client = get_client_by_id(client_id)
    if not client:
        return False
    
    notes = client.get('notes') or ''
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
    new_note = f"[{timestamp}] {note}\n" + notes
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE clients SET notes = ? WHERE id = ?
        ''', (new_note, client_id))
        conn.commit()
        return True


def update_history(client_id: int, action: str, message: str = '') -> bool:
    """
    Обновление истории взаимодействий с клиентом.
    
    Args:
        client_id: ID клиента
        action: тип действия (wrote/answered/no_answer/postponed/completed)
        message: дополнительное сообщение
        
    Returns:
        bool: True если успешно, False если клиент не найден
    """
    client = get_client_by_id(client_id)
    if not client:
        return False
    
    history = json.loads(client.get('history') or '[]')
    history.append({
        'action': action,
        'message': message,
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    })
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE clients SET history = ? WHERE id = ?
        ''', (json.dumps(history), client_id))
        conn.commit()
        return True


def get_all_active_clients() -> List[Dict]:
    """
    Получение всех активных клиентов.
    
    Returns:
        List[Dict]: Список активных клиентов
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM clients 
            WHERE status = 'active'
            ORDER BY next_contact_date ASC
        ''')
        return [dict(row) for row in cursor.fetchall()]


def get_all_clients() -> List[Dict]:
    """
    Получение всех клиентов (включая завершённых).
    
    Returns:
        List[Dict]: Список всех клиентов
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM clients ORDER BY created_at DESC')
        return [dict(row) for row in cursor.fetchall()]


def get_statistics() -> Dict[str, Any]:
    """
    Получение статистики по клиентам.
    
    Returns:
        Dict: Статистика с разбивкой по статусам и каналам
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Общая статистика
        cursor.execute('SELECT COUNT(*) as total FROM clients')
        total = cursor.fetchone()['total']
        
        cursor.execute("SELECT COUNT(*) as active FROM clients WHERE status = 'active'")
        active = cursor.fetchone()['active']
        
        cursor.execute("SELECT COUNT(*) as done FROM clients WHERE status = 'done'")
        done = cursor.fetchone()['done']
        
        # Статистика по ответам
        cursor.execute("SELECT COUNT(*) as answered FROM clients WHERE response_status = 'answered'")
        answered = cursor.fetchone()['answered']
        
        cursor.execute("SELECT COUNT(*) as no_answer FROM clients WHERE response_status = 'no_answer'")
        no_answer = cursor.fetchone()['no_answer']
        
        cursor.execute("SELECT COUNT(*) as waiting FROM clients WHERE response_status = 'waiting'")
        waiting = cursor.fetchone()['waiting']
        
        # Статистика по каналам
        cursor.execute('''
            SELECT channel, COUNT(*) as count 
            FROM clients 
            GROUP BY channel
        ''')
        channels = {row['channel']: row['count'] for row in cursor.fetchall()}
        
        # Статистика по сферам
        cursor.execute('''
            SELECT message_number, COUNT(*) as count 
            FROM clients 
            GROUP BY message_number
        ''')
        spheres = {row['message_number']: row['count'] for row in cursor.fetchall()}
        
        return {
            'total': total,
            'active': active,
            'done': done,
            'answered': answered,
            'no_answer': no_answer,
            'waiting': waiting,
            'channels': channels,
            'spheres': spheres
        }


def export_to_csv(filename: str = 'clients_export.csv') -> str:
    """
    Экспорт базы клиентов в CSV файл.
    
    Args:
        filename: имя файла для экспорта
        
    Returns:
        str: путь к созданному файлу
    """
    clients = get_all_clients()
    
    with open(filename, 'w', encoding='utf-8') as f:
        # Заголовки
        headers = ['ID', 'Username', 'Channel', 'Sphere', 'Status', 
                   'Response Status', 'Next Contact', 'Created At', 'Notes']
        f.write(','.join(headers) + '\n')
        
        # Данные
        for client in clients:
            row = [
                str(client['id']),
                client['username'],
                client['channel'],
                str(client['message_number']),
                client['status'],
                client['response_status'],
                client['next_contact_date'],
                client['created_at'],
                client['notes'] or ''
            ]
            # Экранирование запятых в данных
            row = [f'"{cell}"' if ',' in str(cell) else str(cell) for cell in row]
            f.write(','.join(row) + '\n')
    
    return filename


def import_clients_from_csv(filename: str) -> int:
    """
    Импорт клиентов из CSV файла.
    
    Args:
        filename: имя файла для импорта
        
    Returns:
        int: количество успешно импортированных клиентов
    """
    imported = 0
    
    with open(filename, 'r', encoding='utf-8') as f:
        lines = f.readlines()
        
        # Пропускаем заголовок
        for line in lines[1:]:
            try:
                # Парсинг CSV строки
                parts = line.strip().split(',')
                if len(parts) < 5:
                    continue
                
                username = parts[1].strip('"')
                channel = parts[2].strip('"')
                message_number = int(parts[3].strip('"'))
                next_contact_date = parts[6].strip('"') if len(parts) > 6 else datetime.now().strftime('%Y-%m-%d %H:%M')
                
                add_client({
                    'username': username,
                    'channel': channel,
                    'message_number': message_number,
                    'next_contact_date': next_contact_date
                })
                imported += 1
            except (ValueError, IndexError):
                continue
    
    return imported


def delete_client(client_id: int) -> bool:
    """
    Удаление клиента из базы данных.
    
    Args:
        client_id: ID клиента
        
    Returns:
        bool: True если успешно, False если клиент не найден
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM clients WHERE id = ?', (client_id,))
        conn.commit()
        return cursor.rowcount > 0


def search_clients(query: str) -> List[Dict]:
    """
    Поиск клиентов по username.
    
    Args:
        query: поисковый запрос
        
    Returns:
        List[Dict]: список найденных клиентов
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM clients 
            WHERE username LIKE ?
            ORDER BY next_contact_date ASC
        ''', (f'%{query}%',))
        return [dict(row) for row in cursor.fetchall()]
