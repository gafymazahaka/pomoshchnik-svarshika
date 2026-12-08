import asyncio
import logging
from datetime import date
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.enums import ParseMode
import aiosqlite
from dotenv import load_dotenv
import os

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")

if not TOKEN:
    raise ValueError("Не указан BOT_TOKEN в файле .env")

bot = Bot(token=TOKEN)
dp = Dispatcher()

# ================== БАЗА ДАННЫХ ==================
async def init_db():
    async with aiosqlite.connect("database.db") as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                free_requests INTEGER DEFAULT 7,
                last_request_date TEXT,
                is_premium INTEGER DEFAULT 0
            )
        """)
        await db.commit()

async def get_user(user_id: int):
    async with aiosqlite.connect("database.db") as db:
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            return await cursor.fetchone()

async def add_user(user_id: int, username: str | None, full_name: str):
    async with aiosqlite.connect("database.db") as db:
        await db.execute(
            """INSERT OR IGNORE INTO users 
               (user_id, username, full_name, free_requests, last_request_date) 
               VALUES (?, ?, ?, 7, ?)""",
            (user_id, username, full_name, str(date.today()))
        )
        await db.commit()

async def get_free_requests(user_id: int) -> int:
    user = await get_user(user_id)
    if not user:
        return 0
    
    today = str(date.today())
    last_date = user[4]  # last_request_date
    free_requests = user[3]

    if last_date != today:
        # Новый день — обновляем лимит
        async with aiosqlite.connect("database.db") as db:
            await db.execute(
                "UPDATE users SET free_requests = 7, last_request_date = ? WHERE user_id = ?",
                (today, user_id)
            )
            await db.commit()
        return 7
    return free_requests

async def decrease_requests(user_id: int):
    async with aiosqlite.connect("database.db") as db:
        await db.execute(
            "UPDATE users SET free_requests = free_requests - 1 WHERE user_id = ?",
            (user_id,)
        )
        await db.commit()

# ================== КЛАВИАТУРЫ ==================
def main_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="⚙️ Подбор режимов сварки", callback_data="modes")
    builder.button(text="🔩 Подбор электродов / проволоки", callback_data="materials")
    builder.button(text="🧮 Калькуляторы", callback_data="calculators")
    builder.button(text="📚 Справочник", callback_data="handbook")
    builder.button(text="📸 Анализ фото шва", callback_data="photo_analysis")
    builder.button(text="⭐ Купить запросы", callback_data="premium")
    builder.button(text="ℹ️ Мой профиль", callback_data="profile")
    builder.adjust(1)
    return builder.as_markup()

def back_button():
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ В главное меню", callback_data="main_menu")
    return builder.as_markup()

# ================== ОБРАБОТЧИКИ ==================
@dp.message(CommandStart())
async def cmd_start(message: Message):
    await add_user(
        message.from_user.id,
        message.from_user.username,
        message.from_user.full_name
    )
    
    text = (
        f"<b>Привет, {message.from_user.first_name}!</b>\n\n"
        "Я — <b>Помощник сварщика</b> 🛠\n\n"
        "Помогу подобрать режимы сварки, электроды, проволоку, газ, "
        "рассчитать расход материалов и проанализировать шов по фото.\n\n"
        "Каждый день у тебя есть <b>7 бесплатных запросов</b>."
    )
    await message.answer(text, reply_markup=main_menu(), parse_mode=ParseMode.HTML)

@dp.callback_query(F.data == "main_menu")
async def go_main_menu(callback: CallbackQuery):
    await callback.message.edit_text(
        "<b>Главное меню</b>\n\nВыбери нужный раздел:",
        reply_markup=main_menu(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(F.data == "profile")
async def show_profile(callback: CallbackQuery):
    requests_left = await get_free_requests(callback.from_user.id)
    
    text = (
        f"<b>Твой профиль</b>\n\n"
        f"ID: <code>{callback.from_user.id}</code>\n"
        f"Осталось запросов сегодня: <b>{requests_left}</b>\n\n"
        "Лимит обновляется каждый день в 00:00."
    )
    await callback.message.edit_text(text, reply_markup=back_button(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data == "premium")
async def premium_info(callback: CallbackQuery):
    text = (
        "<b>⭐ Расширенный доступ</b>\n\n"
        "• <b>50 запросов</b> — 80 Stars\n"
        "• <b>150 запросов</b> — 200 Stars\n"
        "• <b>Безлимит на 30 дней</b> — 350 Stars\n\n"
        "<i>Оплата через Stars скоро будет подключена.</i>"
    )
    await callback.message.edit_text(text, reply_markup=back_button(), parse_mode=ParseMode.HTML)
    await callback.answer()

# Заглушки разделов
@dp.callback_query(F.data.in_({"modes", "materials", "calculators", "handbook", "photo_analysis"}))
async def placeholder_sections(callback: CallbackQuery):
    titles = {
        "modes": "⚙️ Подбор режимов сварки",
        "materials": "🔩 Подбор электродов / проволоки / газа",
        "calculators": "🧮 Калькуляторы",
        "handbook": "📚 Справочник",
        "photo_analysis": "📸 Анализ фото шва"
    }
    
    text = (
        f"<b>{titles[callback.data]}</b>\n\n"
        "Этот раздел сейчас в разработке.\n"
        "Скоро здесь появится полноценный функционал."
    )
    await callback.message.edit_text(text, reply_markup=back_button(), parse_mode=ParseMode.HTML)
    await callback.answer()

# ================== ЗАПУСК ==================
async def main():
    await init_db()
    print("Бот «Помощник сварщика» успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
