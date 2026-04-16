import asyncio
import csv
import logging
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

# Бот не использует python-dotenv: все настройки берутся из переменных окружения.
def env_str(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def env_int(name: str, default: int = 0) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def env_bool(name: str, default: bool = False) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "on"}


def normalize_handle(value: str) -> str:
    return value.strip()


def telegram_url(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    if value.startswith("http://") or value.startswith("https://"):
        return value
    if value.startswith("@"):
        return f"https://t.me/{value[1:]}"
    return f"https://t.me/{value}"


def instagram_url(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    if value.startswith("http://") or value.startswith("https://"):
        return value
    if value.startswith("@"):
        return f"https://instagram.com/{value[1:]}"
    return f"https://instagram.com/{value}"


BOT_TOKEN = env_str("BOT_TOKEN")
ADMIN_ID = env_int("ADMIN_ID", 0)
DB_PATH = Path(env_str("DB_PATH", "service_bot.db"))
EXPORTS_DIR = Path(env_str("EXPORTS_DIR", "exports"))

BUSINESS_NAME = env_str("BUSINESS_NAME", "Maison Premium")
BUSINESS_CITY = env_str("BUSINESS_CITY", "Алматы")
BUSINESS_ADDRESS = env_str("BUSINESS_ADDRESS", "Укажите адрес")
BUSINESS_PHONE = env_str("BUSINESS_PHONE", "+7 700 000 00 00")
BUSINESS_TELEGRAM = normalize_handle(env_str("BUSINESS_TELEGRAM", "@your_username"))
BUSINESS_INSTAGRAM = normalize_handle(env_str("BUSINESS_INSTAGRAM", "@your_instagram"))
WORKING_HOURS = env_str("WORKING_HOURS", "Ежедневно с 10:00 до 20:00")
PREPAYMENT_INFO = env_str("PREPAYMENT_INFO", "По договоренности")
CANCELLATION_INFO = env_str("CANCELLATION_INFO", "Минимум за 2 часа")
GOOGLE_MAPS_LINK = env_str("GOOGLE_MAPS_LINK", "https://maps.google.com")

WELCOME_PHOTO_URL = env_str("WELCOME_PHOTO_URL")
SEND_WELCOME_BANNER = env_bool("SEND_WELCOME_BANNER", True)
BRAND_TAGLINE = env_str("BRAND_TAGLINE", "Премиальный сервис нового уровня")
BRAND_TONE = env_str("BRAND_TONE", "Эстетика • Удобство • Скорость")
THEME_ICON = env_str("THEME_ICON", "💎")

PAYMENTS_ENABLED = env_bool("PAYMENTS_ENABLED", False)
PAYMENT_PROVIDER_TOKEN = env_str("PAYMENT_PROVIDER_TOKEN")
PAYMENT_CURRENCY = env_str("PAYMENT_CURRENCY", "KZT")

REMINDER_CHECK_INTERVAL = env_int("REMINDER_CHECK_INTERVAL", 60)
REMINDER_BEFORE_MINUTES = env_int("REMINDER_BEFORE_MINUTES", 60)

WELCOME_TEXT = (
    f"<b>{THEME_ICON} {BUSINESS_NAME}</b>\n"
    f"<i>{BRAND_TAGLINE}</i>\n\n"
    f"{BRAND_TONE}\n"
    f"📍 {BUSINESS_CITY}\n\n"
    "Добро пожаловать в премиальный формат общения с клиентом. "
    "Здесь всё сделано так, чтобы человек быстро увидел услуги, почувствовал уровень бренда и легко оставил заявку.\n\n"
    "<b>Внутри бота:</b>\n"
    "• элегантный каталог услуг\n"
    "• премиальный прайс\n"
    "• блок преимуществ и отзывов\n"
    "• быстрая запись за пару шагов\n"
    "• личный раздел с заявками"
)

ADVANTAGES_TEXT = (
    "<b>🏆 Почему выбирают нас</b>\n"
    "<i>Не просто услуга, а сильный клиентский опыт</i>\n\n"
    "• <b>Премиальная подача</b> — аккуратная коммуникация и понятный путь клиента\n"
    "• <b>Скорость</b> — вся информация доступна в пару касаний\n"
    "• <b>Персональный подход</b> — запись и сопровождение под запрос клиента\n"
    "• <b>Доверие</b> — прозрачные цены, условия и статус заявок\n"
    "• <b>Комфорт</b> — минимум лишних сообщений, максимум пользы"
)

PROMO_TEXT = (
    "<b>🔥 Актуальные предложения</b>\n"
    "<i>Специальные условия для новых и постоянных клиентов</i>\n\n"
    "• <b>−10%</b> на первое обращение\n"
    "• <b>Бонус</b> за рекомендацию другу\n"
    "• <b>Пакетные условия</b> для тех, кто выбирает больше\n\n"
    "Для брони по акции перейдите в раздел записи."
)

REVIEWS_TEXT = (
    "<b>⭐ Отзывы клиентов</b>\n"
    "<i>Ощущение сервиса начинается с первого касания</i>\n\n"
    "💬 <b>Алина:</b> Очень красиво оформлено, сразу чувствуется дорогой уровень.\n\n"
    "💬 <b>Диас:</b> Понравилось, что всё в одном месте — услуги, цена, запись и контакты.\n\n"
    "💬 <b>Мадина:</b> Бот выглядит стильно и помогает записаться без лишней переписки."
)

FAQ_TEXT = (
    "<b>❓ Частые вопросы</b>\n\n"
    f"<b>⏰ График:</b> {WORKING_HOURS}\n"
    f"<b>💳 Предоплата:</b> {PREPAYMENT_INFO}\n"
    f"<b>🔁 Отмена записи:</b> {CANCELLATION_INFO}\n"
    "<b>🧾 Формат работы:</b> онлайн / офлайн\n"
    f"<b>📍 Локация:</b> {BUSINESS_ADDRESS}"
)

CONTACT_TEXT = (
    "<b>📍 Контакты</b>\n"
    "<i>Свяжитесь удобным способом</i>\n\n"
    f"<b>Город:</b> {BUSINESS_CITY}\n"
    f"<b>Адрес:</b> {BUSINESS_ADDRESS}\n"
    f"<b>Телефон:</b> {BUSINESS_PHONE}\n"
    f"<b>Telegram:</b> {BUSINESS_TELEGRAM}\n"
    f"<b>Instagram:</b> {BUSINESS_INSTAGRAM}\n"
    f"<b>Карта:</b> {GOOGLE_MAPS_LINK}"
)


@dataclass
class Service:
    code: str
    title: str
    price_kzt: int
    duration: str
    description: str
    icon: str = "✨"
    benefits: List[str] = field(default_factory=list)
    ideal_for: str = "Для клиентов, которым важен комфортный и понятный результат."
    photo_url: str = ""


SERVICES: List[Service] = [
    Service(
        code="consultation",
        title="Консультация",
        price_kzt=10000,
        duration="30 минут",
        description="Быстрый разбор запроса, рекомендации и индивидуальный вектор действий.",
        icon="🧠",
        benefits=[
            "Диагностика запроса",
            "Понятный план следующих шагов",
            "Комфортный формат для первого знакомства",
        ],
        ideal_for="Для новых клиентов, которые хотят начать с точного разбора ситуации.",
        photo_url="https://images.unsplash.com/photo-1556740749-887f6717d7e4",
    ),
    Service(
        code="basic",
        title="Signature",
        price_kzt=25000,
        duration="1 час",
        description="Сбалансированный пакет для качественного результата без лишней сложности.",
        icon="✨",
        benefits=[
            "Оптимальный формат обслуживания",
            "Структурированная работа по запросу",
            "Высокий уровень удобства и скорости",
        ],
        ideal_for="Для клиентов, которые хотят красивый и уверенный базовый премиум-сервис.",
        photo_url="https://images.unsplash.com/photo-1516321318423-f06f85e504b3",
    ),
    Service(
        code="premium",
        title="Premium",
        price_kzt=50000,
        duration="2 часа",
        description="Расширенное сопровождение с дополнительным вниманием к деталям и приоритету.",
        icon="👑",
        benefits=[
            "Приоритет в обработке",
            "Больше времени на задачу",
            "Персонализация и более глубокая проработка",
        ],
        ideal_for="Для тех, кому нужен уже не просто сервис, а выраженный premium-уровень.",
        photo_url="https://images.unsplash.com/photo-1521737604893-d14cc237f11d",
    ),
    Service(
        code="vip",
        title="VIP сопровождение",
        price_kzt=90000,
        duration="Индивидуально",
        description="Максимальный формат обслуживания с персональным сопровождением и высоким приоритетом.",
        icon="🏆",
        benefits=[
            "Персональный приоритет",
            "Индивидуальные условия и сценарий работы",
            "Максимально деликатное сопровождение",
        ],
        ideal_for="Для клиентов, которым нужен высокий класс сервиса и особое внимание.",
        photo_url="https://images.unsplash.com/photo-1552664730-d307ca884978",
    ),
]

SERVICES_MAP: Dict[str, Service] = {service.code: service for service in SERVICES}
ADMIN_STATUSES = ["new", "awaiting_payment", "confirmed", "completed", "cancelled"]
STATUS_LABELS = {
    "new": "🆕 Новая",
    "awaiting_payment": "💳 Ожидает оплату",
    "confirmed": "✅ Подтверждена",
    "completed": "🏁 Завершена",
    "cancelled": "❌ Отменена",
}


class BookingState(StatesGroup):
    choosing_service = State()
    waiting_name = State()
    waiting_phone = State()
    waiting_date = State()
    waiting_comment = State()


def format_price(amount_kzt: int) -> str:
    return f"{amount_kzt:,} ₸".replace(",", " ")


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def parse_booking_datetime(value: str) -> Optional[datetime]:
    formats = [
        "%Y-%m-%d %H:%M",
        "%d.%m.%Y %H:%M",
        "%d-%m-%Y %H:%M",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    with closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT,
                full_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                service_code TEXT NOT NULL,
                service_title TEXT NOT NULL,
                booking_date TEXT NOT NULL,
                booking_datetime TEXT,
                comment TEXT,
                status TEXT NOT NULL DEFAULT 'new',
                payment_status TEXT NOT NULL DEFAULT 'not_required',
                amount_kzt INTEGER NOT NULL DEFAULT 0,
                reminder_sent INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bot_users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def upsert_user(user_id: int, username: str, first_name: str, last_name: str) -> None:
    timestamp = now_str()
    with closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO bot_users (user_id, username, first_name, last_name, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                last_name = excluded.last_name,
                updated_at = excluded.updated_at
            """,
            (user_id, username, first_name, last_name, timestamp, timestamp),
        )
        conn.commit()


def create_booking(data: dict) -> int:
    timestamp = now_str()
    service = SERVICES_MAP.get(data["service_code"])
    if not service:
        raise ValueError("Услуга не найдена")

    payment_status = "pending" if PAYMENTS_ENABLED else "not_required"
    initial_status = "awaiting_payment" if PAYMENTS_ENABLED else "new"
    booking_dt = parse_booking_datetime(data["date"])
    booking_dt_str = booking_dt.strftime("%Y-%m-%d %H:%M:%S") if booking_dt else None

    with closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO bookings (
                user_id, username, full_name, phone, service_code, service_title,
                booking_date, booking_datetime, comment, status, payment_status,
                amount_kzt, reminder_sent, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                data["user_id"],
                data.get("username", ""),
                data["name"],
                data["phone"],
                service.code,
                service.title,
                data["date"],
                booking_dt_str,
                data.get("comment", "-"),
                initial_status,
                payment_status,
                service.price_kzt,
                timestamp,
                timestamp,
            ),
        )
        booking_id = cur.lastrowid
        conn.commit()
        return int(booking_id)


def get_booking(booking_id: int) -> Optional[sqlite3.Row]:
    with closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,))
        return cur.fetchone()


def get_recent_bookings(limit: int = 10) -> List[sqlite3.Row]:
    with closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM bookings ORDER BY id DESC LIMIT ?", (limit,))
        return cur.fetchall()


def get_bookings_by_user(user_id: int, limit: int = 10) -> List[sqlite3.Row]:
    with closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM bookings WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        )
        return cur.fetchall()


def count_bookings() -> dict:
    with closing(get_connection()) as conn:
        cur = conn.cursor()
        result = {}
        for status in ADMIN_STATUSES:
            cur.execute("SELECT COUNT(*) FROM bookings WHERE status = ?", (status,))
            result[status] = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM bot_users")
        result["users"] = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM bookings")
        result["all"] = cur.fetchone()[0]
        return result


def update_booking_status(booking_id: int, status: str) -> bool:
    if status not in ADMIN_STATUSES:
        return False
    with closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute(
            "UPDATE bookings SET status = ?, updated_at = ? WHERE id = ?",
            (status, now_str(), booking_id),
        )
        conn.commit()
        return cur.rowcount > 0


def mark_payment_paid(booking_id: int) -> bool:
    with closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE bookings
            SET payment_status = 'paid',
                status = 'confirmed',
                updated_at = ?
            WHERE id = ?
            """,
            (now_str(), booking_id),
        )
        conn.commit()
        return cur.rowcount > 0


def mark_reminder_sent(booking_id: int) -> None:
    with closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute(
            "UPDATE bookings SET reminder_sent = 1, updated_at = ? WHERE id = ?",
            (now_str(), booking_id),
        )
        conn.commit()


def get_due_reminders() -> List[sqlite3.Row]:
    now = datetime.now()
    start = now + timedelta(minutes=REMINDER_BEFORE_MINUTES - 5)
    end = now + timedelta(minutes=REMINDER_BEFORE_MINUTES + 5)
    with closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT * FROM bookings
            WHERE reminder_sent = 0
              AND booking_datetime IS NOT NULL
              AND status IN ('new', 'confirmed', 'awaiting_payment')
            """
        )
        rows = cur.fetchall()

    due: List[sqlite3.Row] = []
    for row in rows:
        try:
            booking_dt = datetime.strptime(row["booking_datetime"], "%Y-%m-%d %H:%M:%S")
        except (TypeError, ValueError):
            continue
        if start <= booking_dt <= end:
            due.append(row)
    return due


def export_bookings_to_csv() -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = EXPORTS_DIR / f"bookings_{timestamp}.csv"
    with closing(get_connection()) as conn, open(file_path, "w", newline="", encoding="utf-8-sig") as file_obj:
        cur = conn.cursor()
        cur.execute("SELECT * FROM bookings ORDER BY id DESC")
        rows = cur.fetchall()

        writer = csv.writer(file_obj)
        writer.writerow(
            [
                "id",
                "user_id",
                "username",
                "full_name",
                "phone",
                "service_code",
                "service_title",
                "booking_date",
                "booking_datetime",
                "comment",
                "status",
                "payment_status",
                "amount_kzt",
                "reminder_sent",
                "created_at",
                "updated_at",
            ]
        )
        for row in rows:
            writer.writerow([row[key] for key in row.keys()])
    return file_path


def is_admin(user_id: int) -> bool:
    return ADMIN_ID > 0 and user_id == ADMIN_ID


def service_label(service: Service) -> str:
    return f"{service.icon} {service.title}"


def main_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✨ Каталог", callback_data="menu_services")
    builder.button(text="💎 Прайс", callback_data="menu_prices")
    builder.button(text="🏆 Преимущества", callback_data="menu_advantages")
    builder.button(text="🔥 Акции", callback_data="menu_promos")
    builder.button(text="⭐ Отзывы", callback_data="menu_reviews")
    builder.button(text="📅 Записаться", callback_data="menu_book")
    builder.button(text="🧾 Мои заявки", callback_data="menu_my_bookings")
    builder.button(text="📍 Контакты", callback_data="menu_contacts")
    builder.button(text="❓ FAQ", callback_data="menu_faq")
    builder.adjust(2, 2, 2, 2, 1)
    return builder.as_markup()


def services_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for service in SERVICES:
        builder.button(text=service_label(service), callback_data=f"service_{service.code}")
    builder.button(text="📅 Оформить запись", callback_data="menu_book")
    builder.button(text="🏠 Главное меню", callback_data="back_main")
    builder.adjust(1, 1, 1, 1, 1, 1)
    return builder.as_markup()


def prices_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for service in SERVICES:
        builder.button(
            text=f"{service.icon} {service.title} • {format_price(service.price_kzt)}",
            callback_data=f"service_{service.code}",
        )
    builder.button(text="🏠 Главное меню", callback_data="back_main")
    builder.adjust(1)
    return builder.as_markup()


def book_services_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for service in SERVICES:
        builder.button(
            text=f"{service.icon} {service.title} • {format_price(service.price_kzt)}",
            callback_data=f"book_{service.code}",
        )
    builder.button(text="🏠 Главное меню", callback_data="back_main")
    builder.adjust(1)
    return builder.as_markup()


def simple_back_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_main")]]
    )


def cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Отмена")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def admin_booking_actions(booking_id: int, with_payment: bool = False) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if with_payment:
        builder.button(text="💳 Отметить оплату", callback_data=f"admin_paid_{booking_id}")
    builder.button(text="✅ Подтвердить", callback_data=f"admin_status_{booking_id}_confirmed")
    builder.button(text="🏁 Завершить", callback_data=f"admin_status_{booking_id}_completed")
    builder.button(text="❌ Отменить", callback_data=f"admin_status_{booking_id}_cancelled")
    builder.adjust(1)
    return builder.as_markup()


def user_payment_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="💳 Оплатить", callback_data=f"pay_{booking_id}")
    builder.button(text="🏠 Главное меню", callback_data="back_main")
    builder.adjust(1)
    return builder.as_markup()


def prices_text() -> str:
    lines = [
        "<b>💎 Прайс-лист</b>",
        "<i>Элегантная подача цен и форматов обслуживания</i>",
    ]
    for service in SERVICES:
        lines.append(
            f"\n{service.icon} <b>{service.title}</b> — {format_price(service.price_kzt)}"
            f"\n⏱ {service.duration}"
            f"\n{service.description}"
        )
    return "\n".join(lines)


def service_text(service: Service) -> str:
    perks = "\n".join(f"• {item}" for item in service.benefits)
    return (
        f"<b>{service.icon} {service.title}</b>\n"
        "<i>Пакет премиального сервиса</i>\n\n"
        f"{service.description}\n\n"
        f"<b>Идеально подходит:</b>\n{service.ideal_for}\n\n"
        f"<b>Что входит:</b>\n{perks}\n\n"
        f"<b>💰 Стоимость:</b> {format_price(service.price_kzt)}\n"
        f"<b>⏱ Длительность:</b> {service.duration}"
    )


def booking_summary(data: dict, booking_id: Optional[int] = None) -> str:
    service = SERVICES_MAP.get(data.get("service_code", ""))
    service_name = service.title if service else data.get("service_title", "Не выбрано")
    booking_line = f"<b>ID заявки:</b> #{booking_id}\n" if booking_id else ""
    username = data.get("username", "") or "-"
    if username != "-" and not username.startswith("@"):
        username = f"@{username}"
    return (
        "<b>📝 Заявка</b>\n\n"
        f"{booking_line}"
        f"<b>Услуга:</b> {service_name}\n"
        f"<b>Имя:</b> {data.get('name') or data.get('full_name', '-')}\n"
        f"<b>Телефон:</b> {data.get('phone', '-')}\n"
        f"<b>Дата/время:</b> {data.get('date') or data.get('booking_date', '-')}\n"
        f"<b>Комментарий:</b> {data.get('comment', '-')}\n"
        f"<b>Статус:</b> {STATUS_LABELS.get(data.get('status', 'new'), '🆕 Новая')}\n"
        f"<b>Оплата:</b> {data.get('payment_status', '-')}\n"
        f"<b>Сумма:</b> {format_price(int(data.get('amount_kzt', 0)))}\n\n"
        f"<b>Username:</b> {username}\n"
        f"<b>User ID:</b> {data.get('user_id', '-')}"
    )


def booking_row_text(row: sqlite3.Row) -> str:
    return (
        f"<b>🧾 Заявка #{row['id']}</b>\n"
        f"Услуга: {row['service_title']}\n"
        f"Дата/время: {row['booking_date']}\n"
        f"Статус: {STATUS_LABELS.get(row['status'], row['status'])}\n"
        f"Оплата: {row['payment_status']}\n"
        f"Сумма: {format_price(int(row['amount_kzt']))}\n"
        f"Создана: {row['created_at']}"
    )


def admin_stats_text() -> str:
    stats = count_bookings()
    return (
        "<b>📊 Статистика бота</b>\n\n"
        f"Пользователей: {stats['users']}\n"
        f"Всего заявок: {stats['all']}\n"
        f"Новых: {stats['new']}\n"
        f"Ожидают оплату: {stats['awaiting_payment']}\n"
        f"Подтвержденных: {stats['confirmed']}\n"
        f"Завершенных: {stats['completed']}\n"
        f"Отмененных: {stats['cancelled']}"
    )


async def send_main_menu(message: Message) -> None:
    if SEND_WELCOME_BANNER and WELCOME_PHOTO_URL:
        try:
            await message.answer_photo(WELCOME_PHOTO_URL, caption=WELCOME_TEXT, reply_markup=main_menu())
            return
        except Exception:
            pass
    await message.answer(WELCOME_TEXT, reply_markup=main_menu())


async def safe_edit_or_answer(callback: CallbackQuery, text: str, reply_markup: InlineKeyboardMarkup) -> None:
    try:
        await callback.message.edit_text(text, reply_markup=reply_markup)
    except Exception:
        await callback.message.answer(text, reply_markup=reply_markup)


async def send_service_card(message: Message, service: Service, reply_markup: InlineKeyboardMarkup) -> None:
    if service.photo_url:
        try:
            await message.answer_photo(
                photo=service.photo_url,
                caption=service_text(service),
                reply_markup=reply_markup,
            )
            return
        except Exception:
            pass
    await message.answer(service_text(service), reply_markup=reply_markup)


async def reminder_worker(bot: Bot) -> None:
    while True:
        try:
            due_rows = get_due_reminders()
            for row in due_rows:
                await bot.send_message(
                    int(row["user_id"]),
                    (
                        f"⏰ Напоминание о записи #{row['id']}\n\n"
                        f"Услуга: {row['service_title']}\n"
                        f"Дата/время: {row['booking_date']}\n"
                        f"Статус: {STATUS_LABELS.get(row['status'], row['status'])}"
                    ),
                )
                mark_reminder_sent(int(row["id"]))
        except Exception as exc:
            logging.warning("Ошибка reminder_worker: %s", exc)
        await asyncio.sleep(REMINDER_CHECK_INTERVAL)


async def main() -> None:
    if not BOT_TOKEN:
        raise ValueError("Укажите BOT_TOKEN в переменных окружения хостинга или в локальном окружении перед запуском.")

    init_db()
    logging.basicConfig(level=logging.INFO)

    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    @dp.message(CommandStart())
    async def cmd_start(message: Message, state: FSMContext) -> None:
        await state.clear()
        upsert_user(
            user_id=message.from_user.id,
            username=message.from_user.username or "",
            first_name=message.from_user.first_name or "",
            last_name=message.from_user.last_name or "",
        )
        await send_main_menu(message)

    @dp.message(Command("menu"))
    async def cmd_menu(message: Message, state: FSMContext) -> None:
        await state.clear()
        await send_main_menu(message)

    @dp.message(Command("admin"))
    async def cmd_admin(message: Message) -> None:
        if not is_admin(message.from_user.id):
            await message.answer("У вас нет доступа к этой команде.")
            return
        await message.answer(
            admin_stats_text()
            + "\n\nКоманды:\n"
            "/bookings — последние заявки\n"
            "/stats — статистика\n"
            "/export — выгрузка CSV\n"
            "/booking_номер — открыть заявку\n"
            "/confirm_номер — подтвердить\n"
            "/complete_номер — завершить\n"
            "/cancel_номер — отменить\n"
            "/paid_номер — отметить оплату"
        )

    @dp.message(Command("stats"))
    async def cmd_stats(message: Message) -> None:
        if not is_admin(message.from_user.id):
            await message.answer("У вас нет доступа к этой команде.")
            return
        await message.answer(admin_stats_text())

    @dp.message(Command("export"))
    async def cmd_export(message: Message) -> None:
        if not is_admin(message.from_user.id):
            await message.answer("У вас нет доступа к этой команде.")
            return
        path = export_bookings_to_csv()
        await message.answer_document(FSInputFile(path), caption="Экспорт заявок в CSV")

    @dp.message(Command("bookings"))
    async def cmd_bookings(message: Message) -> None:
        if not is_admin(message.from_user.id):
            await message.answer("У вас нет доступа к этой команде.")
            return

        rows = get_recent_bookings(limit=10)
        if not rows:
            await message.answer("Пока нет заявок.")
            return

        for row in rows:
            await message.answer(
                booking_row_text(row),
                reply_markup=admin_booking_actions(
                    int(row["id"]),
                    with_payment=PAYMENTS_ENABLED,
                ),
            )

    @dp.message(F.text.regexp(r"^/(booking|confirm|complete|cancel|paid)_\d+$"))
    async def handle_admin_inline_commands(message: Message) -> None:
        if not is_admin(message.from_user.id):
            await message.answer("У вас нет доступа к этой команде.")
            return

        text = (message.text or "").strip().lstrip("/")
        action, raw_id = text.split("_", 1)
        booking_id = int(raw_id)
        row = get_booking(booking_id)

        if row is None:
            await message.answer("Заявка не найдена.")
            return

        if action == "booking":
            await message.answer(
                booking_summary(dict(row), booking_id=booking_id),
                reply_markup=admin_booking_actions(booking_id, with_payment=PAYMENTS_ENABLED),
            )
            return

        if action == "paid":
            success = mark_payment_paid(booking_id)
            if not success:
                await message.answer("Не удалось отметить оплату.")
                return
            updated_row = get_booking(booking_id)
            await message.answer(
                f"Оплата заявки #{booking_id} отмечена.\n\n{booking_row_text(updated_row)}"
            )
            try:
                await bot.send_message(
                    int(updated_row["user_id"]),
                    f"Оплата по заявке #{booking_id} подтверждена. Статус: <b>Подтверждена</b>",
                )
            except Exception:
                pass
            return

        status_map = {
            "confirm": "confirmed",
            "complete": "completed",
            "cancel": "cancelled",
        }
        status = status_map[action]
        success = update_booking_status(booking_id, status)

        if not success:
            await message.answer("Не удалось обновить статус.")
            return

        updated_row = get_booking(booking_id)
        await message.answer(
            f"Статус заявки #{booking_id} обновлен: {STATUS_LABELS[status]}\n\n{booking_row_text(updated_row)}"
        )
        try:
            await bot.send_message(
                int(updated_row["user_id"]),
                f"Статус вашей заявки #{booking_id} обновлен: <b>{STATUS_LABELS[status]}</b>",
            )
        except Exception:
            pass

    @dp.callback_query(F.data == "back_main")
    async def back_main(callback: CallbackQuery, state: FSMContext) -> None:
        await state.clear()
        await safe_edit_or_answer(callback, WELCOME_TEXT, main_menu())
        await callback.answer()

    @dp.callback_query(F.data == "menu_services")
    async def show_services(callback: CallbackQuery) -> None:
        await safe_edit_or_answer(
            callback,
            "<b>✨ Каталог услуг</b>\n<i>Выберите пакет, чтобы открыть премиальную карточку и перейти к записи</i>",
            services_menu(),
        )
        await callback.answer()

    @dp.callback_query(F.data == "menu_prices")
    async def show_prices(callback: CallbackQuery) -> None:
        await safe_edit_or_answer(callback, prices_text(), prices_menu())
        await callback.answer()

    @dp.callback_query(F.data == "menu_advantages")
    async def show_advantages(callback: CallbackQuery) -> None:
        builder = InlineKeyboardBuilder()
        builder.button(text="📅 Хочу записаться", callback_data="menu_book")
        builder.button(text="🏠 Главное меню", callback_data="back_main")
        builder.adjust(1)
        await safe_edit_or_answer(callback, ADVANTAGES_TEXT, builder.as_markup())
        await callback.answer()

    @dp.callback_query(F.data == "menu_promos")
    async def show_promos(callback: CallbackQuery) -> None:
        builder = InlineKeyboardBuilder()
        builder.button(text="📅 Забронировать", callback_data="menu_book")
        builder.button(text="🏠 Главное меню", callback_data="back_main")
        builder.adjust(1)
        await safe_edit_or_answer(callback, PROMO_TEXT, builder.as_markup())
        await callback.answer()

    @dp.callback_query(F.data == "menu_reviews")
    async def show_reviews(callback: CallbackQuery) -> None:
        await safe_edit_or_answer(callback, REVIEWS_TEXT, simple_back_menu())
        await callback.answer()

    @dp.callback_query(F.data == "menu_faq")
    async def show_faq(callback: CallbackQuery) -> None:
        await safe_edit_or_answer(callback, FAQ_TEXT, simple_back_menu())
        await callback.answer()

    @dp.callback_query(F.data == "menu_contacts")
    async def show_contacts(callback: CallbackQuery) -> None:
        builder = InlineKeyboardBuilder()
        tg_url = telegram_url(BUSINESS_TELEGRAM)
        ig_url = instagram_url(BUSINESS_INSTAGRAM)
        if tg_url:
            builder.button(text="💬 Telegram", url=tg_url)
        if ig_url:
            builder.button(text="📸 Instagram", url=ig_url)
        if GOOGLE_MAPS_LINK.startswith("http"):
            builder.button(text="🗺 Открыть карту", url=GOOGLE_MAPS_LINK)
        builder.button(text="🏠 Главное меню", callback_data="back_main")
        builder.adjust(1)
        await safe_edit_or_answer(callback, CONTACT_TEXT, builder.as_markup())
        await callback.answer()

    @dp.callback_query(F.data == "menu_my_bookings")
    async def show_my_bookings(callback: CallbackQuery) -> None:
        rows = get_bookings_by_user(callback.from_user.id, limit=10)
        if not rows:
            await callback.message.answer("У вас пока нет заявок.", reply_markup=simple_back_menu())
            await callback.answer()
            return

        for row in rows:
            await callback.message.answer(booking_row_text(row))
        await callback.message.answer("Это ваши последние заявки.", reply_markup=simple_back_menu())
        await callback.answer()

    @dp.callback_query(F.data.startswith("service_"))
    async def show_service_detail(callback: CallbackQuery) -> None:
        service_code = callback.data.replace("service_", "")
        service = SERVICES_MAP.get(service_code)
        if not service:
            await callback.answer("Услуга не найдена", show_alert=True)
            return

        builder = InlineKeyboardBuilder()
        builder.button(text="📅 Записаться", callback_data=f"book_{service.code}")
        if PAYMENTS_ENABLED:
            builder.button(text="💳 Оплатить", callback_data=f"buy_service_{service.code}")
        builder.button(text="✨ Каталог", callback_data="menu_services")
        builder.button(text="🏠 Главное меню", callback_data="back_main")
        builder.adjust(1, 1)

        await send_service_card(callback.message, service, builder.as_markup())
        await callback.answer()

    @dp.callback_query(F.data == "menu_book")
    async def start_booking_from_menu(callback: CallbackQuery, state: FSMContext) -> None:
        await state.set_state(BookingState.choosing_service)
        await safe_edit_or_answer(
            callback,
            "<b>📅 Быстрая запись</b>\n<i>Выберите услугу и оставьте заявку в несколько шагов</i>",
            book_services_menu(),
        )
        await callback.answer()

    @dp.callback_query(F.data.startswith("book_"))
    async def choose_service(callback: CallbackQuery, state: FSMContext) -> None:
        service_code = callback.data.replace("book_", "")
        service = SERVICES_MAP.get(service_code)
        if not service:
            await callback.answer("Услуга не найдена", show_alert=True)
            return

        await state.update_data(
            service_code=service.code,
            username=callback.from_user.username or "",
            user_id=callback.from_user.id,
        )
        await state.set_state(BookingState.waiting_name)
        await callback.message.answer(
            f"{service.icon} <b>{service.title}</b>\n\nВведите ваше имя:",
            reply_markup=cancel_keyboard(),
        )
        await callback.answer()

    @dp.callback_query(F.data.startswith("pay_"))
    async def pay_booking(callback: CallbackQuery) -> None:
        if not PAYMENTS_ENABLED or not PAYMENT_PROVIDER_TOKEN:
            await callback.answer("Оплата сейчас недоступна", show_alert=True)
            return

        booking_id = int(callback.data.replace("pay_", ""))
        row = get_booking(booking_id)
        if row is None:
            await callback.answer("Заявка не найдена", show_alert=True)
            return

        prices = [LabeledPrice(label=row["service_title"], amount=int(row["amount_kzt"]) * 100)]
        await callback.message.answer_invoice(
            title=f"Оплата заявки #{booking_id}",
            description=f"Оплата услуги: {row['service_title']}",
            payload=f"booking:{booking_id}",
            provider_token=PAYMENT_PROVIDER_TOKEN,
            currency=PAYMENT_CURRENCY,
            prices=prices,
        )
        await callback.answer()

    @dp.callback_query(F.data.startswith("buy_service_"))
    async def buy_service_direct(callback: CallbackQuery) -> None:
        if not PAYMENTS_ENABLED or not PAYMENT_PROVIDER_TOKEN:
            await callback.answer("Оплата сейчас недоступна", show_alert=True)
            return

        service_code = callback.data.replace("buy_service_", "")
        service = SERVICES_MAP.get(service_code)
        if not service:
            await callback.answer("Услуга не найдена", show_alert=True)
            return

        prices = [LabeledPrice(label=service.title, amount=service.price_kzt * 100)]
        await callback.message.answer_invoice(
            title=f"Оплата услуги: {service.title}",
            description=service.description,
            payload=f"service:{service.code}",
            provider_token=PAYMENT_PROVIDER_TOKEN,
            currency=PAYMENT_CURRENCY,
            prices=prices,
        )
        await callback.answer()

    @dp.pre_checkout_query()
    async def process_pre_checkout(pre_checkout_query: PreCheckoutQuery) -> None:
        await pre_checkout_query.answer(ok=True)

    @dp.message(F.successful_payment)
    async def successful_payment(message: Message) -> None:
        payload = message.successful_payment.invoice_payload
        if payload.startswith("booking:"):
            booking_id = int(payload.split(":", 1)[1])
            mark_payment_paid(booking_id)
            row = get_booking(booking_id)
            if row:
                await message.answer(
                    f"✅ Оплата получена. Заявка #{booking_id} подтверждена.\n\n{booking_row_text(row)}"
                )
                try:
                    if ADMIN_ID > 0:
                        await bot.send_message(
                            ADMIN_ID,
                            f"Клиент оплатил заявку #{booking_id}.\n\n{booking_row_text(row)}",
                        )
                except Exception:
                    pass
            return

        await message.answer("✅ Оплата получена. Спасибо!")

    @dp.callback_query(F.data.regexp(r"^admin_status_\d+_(confirmed|completed|cancelled)$"))
    async def handle_admin_status_callback(callback: CallbackQuery) -> None:
        if not is_admin(callback.from_user.id):
            await callback.answer("Нет доступа", show_alert=True)
            return

        _, _, raw_id, status = callback.data.split("_", 3)
        booking_id = int(raw_id)
        success = update_booking_status(booking_id, status)

        if not success:
            await callback.answer("Не удалось обновить статус", show_alert=True)
            return

        updated_row = get_booking(booking_id)
        await callback.message.edit_text(
            booking_row_text(updated_row),
            reply_markup=admin_booking_actions(booking_id, with_payment=PAYMENTS_ENABLED),
        )
        await callback.answer(f"Статус: {STATUS_LABELS[status]}")

        try:
            await bot.send_message(
                int(updated_row["user_id"]),
                f"Статус вашей заявки #{booking_id} обновлен: <b>{STATUS_LABELS[status]}</b>",
            )
        except Exception:
            pass

    @dp.callback_query(F.data.regexp(r"^admin_paid_\d+$"))
    async def handle_admin_paid_callback(callback: CallbackQuery) -> None:
        if not is_admin(callback.from_user.id):
            await callback.answer("Нет доступа", show_alert=True)
            return

        booking_id = int(callback.data.replace("admin_paid_", ""))
        success = mark_payment_paid(booking_id)

        if not success:
            await callback.answer("Не удалось отметить оплату", show_alert=True)
            return

        updated_row = get_booking(booking_id)
        await callback.message.edit_text(
            booking_row_text(updated_row),
            reply_markup=admin_booking_actions(booking_id, with_payment=PAYMENTS_ENABLED),
        )
        await callback.answer("Оплата подтверждена")

        try:
            await bot.send_message(
                int(updated_row["user_id"]),
                f"Оплата по заявке #{booking_id} подтверждена. Статус: <b>Подтверждена</b>",
            )
        except Exception:
            pass

    @dp.message(F.text.casefold() == "отмена")
    async def cancel_any(message: Message, state: FSMContext) -> None:
        current_state = await state.get_state()
        if current_state is None:
            await message.answer("Действие уже отменено.", reply_markup=ReplyKeyboardRemove())
            return

        await state.clear()
        await message.answer("Запись отменена.", reply_markup=ReplyKeyboardRemove())
        await send_main_menu(message)

    @dp.message(BookingState.waiting_name)
    async def get_name(message: Message, state: FSMContext) -> None:
        name = (message.text or "").strip()
        if len(name) < 2:
            await message.answer("Пожалуйста, введите корректное имя.")
            return

        await state.update_data(name=name)
        await state.set_state(BookingState.waiting_phone)
        await message.answer("📞 Введите ваш номер телефона:")

    @dp.message(BookingState.waiting_phone)
    async def get_phone(message: Message, state: FSMContext) -> None:
        phone = (message.text or "").strip()
        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) < 7:
            await message.answer("Пожалуйста, введите корректный номер телефона.")
            return

        await state.update_data(phone=phone)
        await state.set_state(BookingState.waiting_date)
        await message.answer(
            "📅 Введите желаемую дату и время записи.\n"
            "<b>Форматы:</b>\n"
            "• 2026-04-20 15:00\n"
            "• 20.04.2026 15:00"
        )

    @dp.message(BookingState.waiting_date)
    async def get_date(message: Message, state: FSMContext) -> None:
        date_text = (message.text or "").strip()
        booking_dt = parse_booking_datetime(date_text)
        if not booking_dt:
            await message.answer(
                "Не удалось распознать дату и время.\n"
                "Попробуйте так: <b>2026-04-20 15:00</b>"
            )
            return

        if booking_dt < datetime.now():
            await message.answer("Указанное время уже прошло. Введите будущую дату и время.")
            return

        await state.update_data(date=date_text)
        await state.set_state(BookingState.waiting_comment)
        await message.answer("💬 Напишите комментарий к заявке или отправьте <b>-</b>, если комментария нет.")

    @dp.message(BookingState.waiting_comment)
    async def get_comment(message: Message, state: FSMContext) -> None:
        comment = (message.text or "").strip()
        await state.update_data(comment=comment if comment else "-")
        data = await state.get_data()

        booking_id = create_booking(data)
        row = get_booking(booking_id)

        if PAYMENTS_ENABLED:
            await message.answer(
                f"<b>✅ Спасибо! Заявка #{booking_id} создана.</b>\n\n"
                "Для подтверждения записи перейдите к оплате.",
                reply_markup=ReplyKeyboardRemove(),
            )
            await message.answer(
                f"Услуга: {row['service_title']}\nСумма: {format_price(int(row['amount_kzt']))}",
                reply_markup=user_payment_keyboard(booking_id),
            )
        else:
            await message.answer(
                f"<b>✅ Спасибо! Ваша заявка #{booking_id} принята.</b>\n\n"
                "Мы скоро свяжемся с вами для подтверждения записи.",
                reply_markup=ReplyKeyboardRemove(),
            )

        try:
            if ADMIN_ID > 0:
                await bot.send_message(
                    ADMIN_ID,
                    booking_summary(dict(row), booking_id=booking_id),
                    reply_markup=admin_booking_actions(booking_id, with_payment=PAYMENTS_ENABLED),
                )
        except Exception as exc:
            logging.warning("Не удалось отправить заявку админу: %s", exc)
            await message.answer(
                "Заявка сохранена, но уведомление админу не отправилось. "
                "Проверьте, написал ли администратор боту первым."
            )

        await state.clear()
        await send_main_menu(message)

    @dp.message()
    async def fallback(message: Message) -> None:
        upsert_user(
            user_id=message.from_user.id,
            username=message.from_user.username or "",
            first_name=message.from_user.first_name or "",
            last_name=message.from_user.last_name or "",
        )
        await message.answer(
            "Я могу помочь с услугами, ценами, отзывами, акциями и записью. "
            "Нажмите /start или /menu, чтобы открыть меню."
        )

    asyncio.create_task(reminder_worker(bot))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
