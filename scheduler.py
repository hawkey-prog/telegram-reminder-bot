"""
Планировщик напоминаний для бота.
Использует APScheduler для периодической проверки базы данных.
"""
import logging
from datetime import datetime
from typing import Callable, Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from database import get_clients_for_reminder, update_client_status
from utils import get_now, logger

logger = logging.getLogger(__name__)


class ReminderScheduler:
    """
    Класс планировщика напоминаний.
    Управляет периодической проверкой базы данных
    и отправкой напоминаний пользователям.
    """
    
    def __init__(self, send_reminder_callback: Callable):
        """
        Инициализация планировщика.
        
        Args:
            send_reminder_callback: функция обратного вызова для отправки напоминания
        """
        self.scheduler = AsyncIOScheduler(timezone='Europe/Moscow')
        self.send_reminder_callback = send_reminder_callback
        self._is_running = False
    
    def start(self):
        """
        Запуск планировщика.
        """
        if self._is_running:
            logger.warning("Планировщик уже запущен")
            return
        
        # Добавляем задачу проверки напоминаний каждую минуту
        self.scheduler.add_job(
            self._check_reminders,
            trigger=IntervalTrigger(minutes=1),
            id='check_reminders',
            name='Проверка напоминаний',
            replace_existing=True
        )
        
        # Добавляем задачу проверки напоминаний на сегодня каждое утро в 9:00
        self.scheduler.add_job(
            self._daily_reminder,
            trigger=CronTrigger(hour=9, minute=0),
            id='daily_reminder',
            name='Ежедневное напоминание',
            replace_existing=True
        )
        
        self.scheduler.start()
        self._is_running = True
        logger.info("Планировщик запущен")
    
    def stop(self):
        """
        Остановка планировщика.
        """
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            self._is_running = False
            logger.info("Планировщик остановлен")
    
    def add_one_time_job(self, func: Callable, run_date: datetime):
        """
        Добавление одноразовой задачи.
        
        Args:
            func: функция для выполнения
            run_date: дата и время выполнения
        """
        self.scheduler.add_job(
            func,
            trigger='date',
            run_date=run_date,
            replace_existing=True
        )
        logger.info(f"Добавлена одноразовая задача на {run_date}")
    
    async def _check_reminders(self):
        """
        Проверка базы данных на наличие клиентов для напоминания.
        Запускается каждую минуту.
        """
        try:
            clients = get_clients_for_reminder()
            
            if clients:
                logger.info(f"Найдено {len(clients)} клиентов для напоминания")
                
                for client in clients:
                    try:
                        await self.send_reminder_callback(client)
                        # Обновляем статус чтобы не отправлять повторное напоминание
                        update_client_status(client['id'], 'reminded')
                    except Exception as e:
                        logger.error(f"Ошибка отправки напоминания для клиента {client['id']}: {e}")
            else:
                logger.debug("Клиентов для напоминания не найдено")
                
        except Exception as e:
            logger.error(f"Ошибка при проверке напоминаний: {e}")
    
    async def _daily_reminder(self):
        """
        Ежедневное напоминание о клиентах на сегодня.
        Запускается каждое утро в 9:00.
        """
        try:
            from database import get_clients_for_today
            
            clients = get_clients_for_today()
            
            if clients:
                logger.info(f"Ежедневное напоминание: {len(clients)} клиентов на сегодня")
                # Здесь можно отправить сводное сообщение администратору
                # await send_daily_summary(clients)
            else:
                logger.info("Ежедневное напоминание: на сегодня нет клиентов")
                
        except Exception as e:
            logger.error(f"Ошибка при ежедневном напоминании: {e}")
    
    def get_next_run_time(self, job_id: str) -> Optional[datetime]:
        """
        Получение времени следующего выполнения задачи.
        
        Args:
            job_id: ID задачи
            
        Returns:
            datetime или None: время следующего выполнения
        """
        job = self.scheduler.get_job(job_id)
        if job:
            return job.next_run_time
        return None
    
    def get_all_jobs(self) -> list:
        """
        Получение списка всех задач.
        
        Returns:
            list: список задач
        """
        return self.scheduler.get_jobs()
    
    @property
    def is_running(self) -> bool:
        """
        Проверка статуса планировщика.
        
        Returns:
            bool: True если планировщик запущен
        """
        return self._is_running and self.scheduler.running


# Глобальный экземпляр планировщика (будет инициализирован в bot.py)
scheduler: Optional[ReminderScheduler] = None


def init_scheduler(send_reminder_callback: Callable) -> ReminderScheduler:
    """
    Инициализация глобального планировщика.
    
    Args:
        send_reminder_callback: функция обратного вызова для отправки напоминания
        
    Returns:
        ReminderScheduler: экземпляр планировщика
    """
    global scheduler
    scheduler = ReminderScheduler(send_reminder_callback)
    return scheduler


def get_scheduler() -> Optional[ReminderScheduler]:
    """
    Получение глобального планировщика.
    
    Returns:
        ReminderScheduler или None: экземпляр планировщика
    """
    return scheduler
