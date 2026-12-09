import asyncio
import logging
from datetime import date
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
import aiosqlite
from dotenv import load_dotenv
import os

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise ValueError("Не указан BOT_TOKEN в файле .env")

bot = Bot(token=TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# ================== НАСТРОЙКИ ==================
DAILY_LIMIT = 30   # Временный лимит для тестирования

# ================== СОСТОЯНИЯ ==================
class WeldModes(StatesGroup):
    process = State()
    material = State()
    thickness = State()
    position = State()

# ================== БАЗА ДАННЫХ ==================
async def init_db():
    async with aiosqlite.connect("database.db") as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                free_requests INTEGER DEFAULT 30,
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
               VALUES (?, ?, ?, ?, ?)""",
            (user_id, username, full_name, DAILY_LIMIT, str(date.today()))
        )
        await db.commit()

async def get_free_requests(user_id: int) -> int:
    user = await get_user(user_id)
    if not user:
        return DAILY_LIMIT

    today = str(date.today())
    last_date = user[4]
    free_requests = user[3]

    if last_date != today:
        async with aiosqlite.connect("database.db") as db:
            await db.execute(
                "UPDATE users SET free_requests = ?, last_request_date = ? WHERE user_id = ?",
                (DAILY_LIMIT, today, user_id)
            )
            await db.commit()
        return DAILY_LIMIT

    return free_requests

async def decrease_requests(user_id: int):
    async with aiosqlite.connect("database.db") as db:
        await db.execute(
            "UPDATE users SET free_requests = free_requests - 1 WHERE user_id = ? AND free_requests > 0",
            (user_id,)
        )
        await db.commit()

async def force_reset_limit(user_id: int):
    async with aiosqlite.connect("database.db") as db:
        await db.execute(
            "UPDATE users SET free_requests = ?, last_request_date = ? WHERE user_id = ?",
            (DAILY_LIMIT, str(date.today()), user_id)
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

def back_to_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ В главное меню", callback_data="main_menu")
    return builder.as_markup()

def process_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="Ручная дуговая (ММА)", callback_data="proc_mma")
    builder.button(text="Полуавтомат (MIG/MAG)", callback_data="proc_mig")
    builder.button(text="Аргонодуговая (TIG)", callback_data="proc_tig")
    builder.button(text="⬅️ Назад", callback_data="main_menu")
    builder.adjust(1)
    return builder.as_markup()

def material_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="Чёрный металл (сталь)", callback_data="mat_steel")
    builder.button(text="Нержавеющая сталь", callback_data="mat_stainless")
    builder.button(text="Алюминий", callback_data="mat_alu")
    builder.button(text="⬅️ Назад", callback_data="modes")
    builder.adjust(1)
    return builder.as_markup()

def thickness_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="1–2 мм", callback_data="th_1_2")
    builder.button(text="3–4 мм", callback_data="th_3_4")
    builder.button(text="5–6 мм", callback_data="th_5_6")
    builder.button(text="8–10 мм", callback_data="th_8_10")
    builder.button(text="12+ мм", callback_data="th_12")
    builder.button(text="⬅️ Назад", callback_data="modes")
    builder.adjust(2)
    return builder.as_markup()

def position_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="Нижнее (PA)", callback_data="pos_pa")
    builder.button(text="Горизонтальное (PC)", callback_data="pos_pc")
    builder.button(text="Вертикальное снизу-вверх (PF)", callback_data="pos_pf")
    builder.button(text="Вертикальное сверху-вниз (PG)", callback_data="pos_pg")
    builder.button(text="Потолочное (PE)", callback_data="pos_pe")
    builder.button(text="⬅️ Назад", callback_data="modes")
    builder.adjust(1)
    return builder.as_markup()

# ================== РЕКОМЕНДАЦИИ ==================
def get_recommendation(process: str, material: str, thickness: str, position: str) -> str:
    pos_name = {
        "pos_pa": "нижнее",
        "pos_pc": "горизонтальное",
        "pos_pf": "вертикальное снизу-вверх",
        "pos_pg": "вертикальное сверху-вниз",
        "pos_pe": "потолочное"
    }.get(position, "")

    if process == "proc_mma":
        if material == "mat_steel":
            if thickness == "th_1_2":
                return (
                    f"<b>ММА · Чёрный металл · 1–2 мм · {pos_name}</b>\n\n"
                    "• Электрод: АНО-21, МР-3, ОЗС-12 Ø 2.0–2.5 мм\n"
                    "• Ток: 40–70 А\n"
                    "• Полярность: прямая или обратная (зависит от электрода)\n"
                    "• Короткий дуговой промежуток\n"
                    "• Лучше всего нижнее и горизонтальное положение"
                )
            if thickness == "th_3_4":
                return (
                    f"<b>ММА · Чёрный металл · 3–4 мм · {pos_name}</b>\n\n"
                    "• Электрод: АНО-21, МР-3, УОНИ 13/55 Ø 3.0 мм\n"
                    "• Ток: 80–120 А\n"
                    "• Полярность: обратная (для УОНИ — обязательно)\n"
                    "• В вертикальном и потолочном положении ток немного снизить"
                )
            if thickness == "th_5_6":
                return (
                    f"<b>ММА · Чёрный металл · 5–6 мм · {pos_name}</b>\n\n"
                    "• Электрод: УОНИ 13/55, АНО-4 Ø 3.0–4.0 мм\n"
                    "• Ток: 120–170 А\n"
                    "• Полярность: обратная\n"
                    "• Возможна разделка кромок"
                )
            if thickness in ("th_8_10", "th_12"):
                return (
                    f"<b>ММА · Чёрный металл · 8+ мм · {pos_name}</b>\n\n"
                    "• Электрод: УОНИ 13/55 Ø 4.0–5.0 мм\n"
                    "• Ток: 160–220 А\n"
                    "• Полярность: обратная\n"
                    "• Обязательна разделка кромок, многопроходная сварка"
                )
        if material == "mat_stainless":
            return (
                f"<b>ММА · Нержавейка · {pos_name}</b>\n\n"
                "• Электрод: ЦЛ-11, ОЗЛ-8, НЖ-13\n"
                "• Ток: на 10–20% ниже, чем для обычной стали той же толщины\n"
                "• Полярность: обратная\n"
                "• Короткая дуга, минимальные колебания\n"
                "• Межпроходная температура не выше 150°C"
            )

    if process == "proc_mig":
        if material == "mat_steel":
            gas = "CO₂ или смесь Ar+CO₂ (80/20)"
            if thickness == "th_1_2":
                return (
                    f"<b>MIG/MAG · Чёрный металл · 1–2 мм · {pos_name}</b>\n\n"
                    f"• Проволока: Св-08Г2С Ø 0.8 мм\n"
                    f"• Ток: 60–100 А\n"
                    f"• Напряжение: 16–19 В\n"
                    f"• Скорость подачи: 3–5 м/мин\n"
                    f"• Газ: {gas}\n"
                    "• Вылет проволоки: 8–12 мм"
                )
            if thickness == "th_3_4":
                return (
                    f"<b>MIG/MAG · Чёрный металл · 3–4 мм · {pos_name}</b>\n\n"
                    f"• Проволока: Св-08Г2С Ø 1.0 мм\n"
                    f"• Ток: 120–160 А\n"
                    f"• Напряжение: 19–22 В\n"
                    f"• Газ: {gas}"
                )
            if thickness in ("th_5_6", "th_8_10", "th_12"):
                return (
                    f"<b>MIG/MAG · Чёрный металл · 5+ мм · {pos_name}</b>\n\n"
                    f"• Проволока: Св-08Г2С Ø 1.2 мм\n"
                    f"• Ток: 180–280 А\n"
                    f"• Напряжение: 22–28 В\n"
                    f"• Газ: {gas}\n"
                    "• Желательно импульсный режим"
                )
        if material == "mat_alu":
            return (
                f"<b>MIG · Алюминий · {pos_name}</b>\n\n"
                "• Проволока: ER4043 или ER5356 Ø 1.0–1.2 мм\n"
                "• Газ: чистый Аргон\n"
                "• Режим: импульсный предпочтительнее\n"
                "• Обязательна качественная зачистка"
            )

    if process == "proc_tig":
        if material == "mat_steel":
            return (
                f"<b>TIG · Чёрный металл · {pos_name}</b>\n\n"
                "• Вольфрам: WT-20 или WC-20 Ø 1.6–2.4 мм\n"
                "• Присадка: Св-08Г2С\n"
                "• Газ: Аргон 8–12 л/мин\n"
                "• Ток: постоянный, прямая полярность\n"
                "• Для тонкого металла — импульс"
            )
        if material == "mat_stainless":
            return (
                f"<b>TIG · Нержавейка · {pos_name}</b>\n\n"
                "• Вольфрам: WT-20 / WC-20\n"
                "• Присадка: ER308L / ER316L\n"
                "• Газ: Аргон (+ поддув корня желательно)\n"
                "• Ток: постоянный, прямая полярность\n"
                "• Межпроходная температура ≤ 150°C"
            )
        if material == "mat_alu":
            return (
                f"<b>TIG · Алюминий · {pos_name}</b>\n\n"
                "• Вольфрам: чистый или с цирконием\n"
                "• Присадка: ER4043 / ER5356\n"
                "• Газ: чистый Аргон\n"
                "• Ток: переменный (AC)\n"
                "• Обязательна зачистка оксидной плёнки"
            )

    return "Пока нет точной рекомендации для этой комбинации. Напиши, какие именно параметры тебе нужны — доработаем."

# ================== ОБРАБОТЧИКИ ==================
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await add_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    await force_reset_limit(message.from_user.id)
    
    text = (
        f"<b>Привет, {message.from_user.first_name}!</b>\n\n"
        "Я — <b>Помощник сварщика</b> 🛠\n\n"
        "Помогу подобрать режимы сварки, электроды, проволоку, газ и рассчитать параметры.\n\n"
        f"Сейчас у тебя <b>{DAILY_LIMIT} бесплатных запросов</b> в день."
    )
    await message.answer(text, reply_markup=main_menu(), parse_mode=ParseMode.HTML)

@dp.callback_query(F.data == "main_menu")
async def go_main_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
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
        f"Дневной лимит: {DAILY_LIMIT}"
    )
    await callback.message.edit_text(text, reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data == "premium")
async def premium_info(callback: CallbackQuery):
    text = (
        "<b>⭐ Расширенный доступ</b>\n\n"
        "• 50 запросов — 80 Stars\n"
        "• 150 запросов — 200 Stars\n"
        "• Безлимит на 30 дней — 350 Stars\n\n"
        "<i>Оплата через Stars будет подключена позже.</i>"
    )
    await callback.message.edit_text(text, reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data == "modes")
async def start_modes(callback: CallbackQuery, state: FSMContext):
    await state.set_state(WeldModes.process)
    await callback.message.edit_text(
        "<b>⚙️ Подбор режимов сварки</b>\n\nВыбери вид сварки:",
        reply_markup=process_kb(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("proc_"))
async def choose_process(callback: CallbackQuery, state: FSMContext):
    await state.update_data(process=callback.data)
    await state.set_state(WeldModes.material)
    await callback.message.edit_text(
        "<b>Выбери металл:</b>",
        reply_markup=material_kb(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("mat_"))
async def choose_material(callback: CallbackQuery, state: FSMContext):
    await state.update_data(material=callback.data)
    await state.set_state(WeldModes.thickness)
    await callback.message.edit_text(
        "<b>Выбери толщину металла:</b>",
        reply_markup=thickness_kb(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("th_"))
async def choose_thickness(callback: CallbackQuery, state: FSMContext):
    await state.update_data(thickness=callback.data)
    await state.set_state(WeldModes.position)
    await callback.message.edit_text(
        "<b>Выбери положение сварки:</b>",
        reply_markup=position_kb(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("pos_"))
async def choose_position(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    process = data.get("process")
    material = data.get("material")
    thickness = data.get("thickness")
    position = callback.data

    requests_left = await get_free_requests(callback.from_user.id)
    if requests_left <= 0:
        await callback.message.edit_text(
            "У тебя закончились бесплатные запросы на сегодня.\n\n"
            "Лимит обновится завтра или купи дополнительные запросы.",
            reply_markup=back_to_menu(),
            parse_mode=ParseMode.HTML
        )
        await state.clear()
        await callback.answer()
        return

    await decrease_requests(callback.from_user.id)
    recommendation = get_recommendation(process, material, thickness, position)
    
    left = await get_free_requests(callback.from_user.id)
    
    await callback.message.edit_text(
        recommendation + f"\n\n<i>Осталось запросов сегодня: {left}</i>\n\n"
        "<i>Рекомендации носят общий характер. Учитывай конкретные условия и требования к шву.</i>",
        reply_markup=back_to_menu(),
        parse_mode=ParseMode.HTML
    )
    await state.clear()
    await callback.answer()

@dp.callback_query(F.data.in_({"materials", "calculators", "handbook", "photo_analysis"}))
async def placeholder(callback: CallbackQuery):
    titles = {
        "materials": "🔩 Подбор электродов / проволоки / газа",
        "calculators": "🧮 Калькуляторы",
        "handbook": "📚 Справочник",
        "photo_analysis": "📸 Анализ фото шва"
    }
    await callback.message.edit_text(
        f"<b>{titles[callback.data]}</b>\n\nРаздел в разработке. Скоро появится.",
        reply_markup=back_to_menu(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

async def main():
    await init_db()
    print("Бот «Помощник сварщика» успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
