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

DAILY_LIMIT = 30

# ================== СОСТОЯНИЯ ==================
class WeldModes(StatesGroup):
    process = State()
    material = State()
    thickness = State()
    position = State()

class MaterialsSelect(StatesGroup):
    process = State()
    material = State()

class Calculator(StatesGroup):
    type = State()
    waiting_data = State()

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

async def force_reset_limit(user_id: int):
    async with aiosqlite.connect("database.db") as db:
        await db.execute(
            "UPDATE users SET free_requests = ?, last_request_date = ? WHERE user_id = ?",
            (DAILY_LIMIT, str(date.today()), user_id)
        )
        await db.commit()

async def get_free_requests(user_id: int) -> int:
    user = await get_user(user_id)
    if not user:
        return DAILY_LIMIT
    today = str(date.today())
    if user[4] != today:
        await force_reset_limit(user_id)
        return DAILY_LIMIT
    return user[3]

async def decrease_requests(user_id: int):
    async with aiosqlite.connect("database.db") as db:
        await db.execute(
            "UPDATE users SET free_requests = free_requests - 1 WHERE user_id = ? AND free_requests > 0",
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
    builder.button(text="⭐ Купить запросы", callback_data="premium")
    builder.button(text="ℹ️ Мой профиль", callback_data="profile")
    builder.adjust(1)
    return builder.as_markup()

def back_to_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ В главное меню", callback_data="main_menu")
    return builder.as_markup()

def process_kb(back_data="main_menu"):
    builder = InlineKeyboardBuilder()
    builder.button(text="Ручная дуговая (ММА)", callback_data="proc_mma")
    builder.button(text="Полуавтомат (MIG/MAG)", callback_data="proc_mig")
    builder.button(text="Аргонодуговая (TIG)", callback_data="proc_tig")
    builder.button(text="⬅️ Назад", callback_data=back_data)
    builder.adjust(1)
    return builder.as_markup()

def material_kb(back_data="modes"):
    builder = InlineKeyboardBuilder()
    builder.button(text="Чёрный металл (сталь)", callback_data="mat_steel")
    builder.button(text="Нержавеющая сталь", callback_data="mat_stainless")
    builder.button(text="Алюминий", callback_data="mat_alu")
    builder.button(text="⬅️ Назад", callback_data=back_data)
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

def calculators_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="Расход электродов", callback_data="calc_electrode")
    builder.button(text="Расход проволоки", callback_data="calc_wire")
    builder.button(text="Расход газа", callback_data="calc_gas")
    builder.button(text="⬅️ В главное меню", callback_data="main_menu")
    builder.adjust(1)
    return builder.as_markup()

def handbook_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="Электроды для ММА", callback_data="hb_electrodes")
    builder.button(text="Проволока MIG/MAG", callback_data="hb_wire")
    builder.button(text="Газы", callback_data="hb_gas")
    builder.button(text="Марки сталей", callback_data="hb_steels")
    builder.button(text="⬅️ В главное меню", callback_data="main_menu")
    builder.adjust(1)
    return builder.as_markup()

# ================== РЕКОМЕНДАЦИИ РЕЖИМОВ ==================
def get_recommendation(process: str, material: str, thickness: str, position: str) -> str:
    pos_name = {
        "pos_pa": "нижнее",
        "pos_pc": "горизонтальное",
        "pos_pf": "вертикальное снизу-вверх",
        "pos_pg": "вертикальное сверху-вниз",
        "pos_pe": "потолочное"
    }.get(position, "")

    # Корректировка тока по положению
    pos_note = ""
    if position in ("pos_pf", "pos_pe"):
        pos_note = "\n• Ток снижен на 10–15% относительно нижнего положения"
    elif position == "pos_pg":
        pos_note = "\n• Ток немного снижен, используется техника сверху-вниз"

    if process == "proc_mma" and material == "mat_steel":
        if thickness == "th_1_2":
            current = "40–65 А" if position != "pos_pa" else "45–70 А"
            return (
                f"<b>ММА · Чёрный металл · 1–2 мм · {pos_name}</b>\n\n"
                f"• Электрод: АНО-21, МР-3, ОЗС-12 Ø 2.0–2.5 мм\n"
                f"• Ток: {current}\n"
                f"• Полярность: обратная (рекомендуется)\n"
                f"• Дуга короткая{pos_note}"
            )
        if thickness == "th_3_4":
            current = "90–110 А" if position in ("pos_pf", "pos_pe") else "100–130 А"
            return (
                f"<b>ММА · Чёрный металл · 3–4 мм · {pos_name}</b>\n\n"
                f"• Электрод: МР-3, АНО-21, УОНИ 13/55 Ø 3.0 мм\n"
                f"• Ток: {current}\n"
                f"• Полярность: обратная\n"
                f"• Для УОНИ — только обратная полярность{pos_note}"
            )
        if thickness == "th_5_6":
            current = "130–160 А" if position in ("pos_pf", "pos_pe") else "140–180 А"
            return (
                f"<b>ММА · Чёрный металл · 5–6 мм · {pos_name}</b>\n\n"
                f"• Электрод: УОНИ 13/55, АНО-4 Ø 3–4 мм\n"
                f"• Ток: {current}\n"
                f"• Полярность: обратная\n"
                f"• Возможна разделка кромок{pos_note}"
            )
        if thickness in ("th_8_10", "th_12"):
            return (
                f"<b>ММА · Чёрный металл · 8+ мм · {pos_name}</b>\n\n"
                f"• Электрод: УОНИ 13/55 Ø 4–5 мм\n"
                f"• Ток: 170–220 А (в потолке и вертикали ближе к нижней границе)\n"
                f"• Полярность: обратная\n"
                f"• Многопроходная сварка, разделка кромок{pos_note}"
            )

    if process == "proc_mma" and material == "mat_stainless":
        return (
            f"<b>ММА · Нержавейка · {pos_name}</b>\n\n"
            "• Электрод: ЦЛ-11, ОЗЛ-8, НЖ-13\n"
            "• Ток: на 10–20% ниже, чем для углеродистой стали\n"
            "• Полярность: обратная\n"
            "• Короткая дуга, без поперечных колебаний\n"
            "• Межпроходная температура ≤ 150 °C"
            + pos_note
        )

    if process == "proc_mig" and material == "mat_steel":
        gas = "CO₂ или смесь Ar+CO₂ (80/20)"
        if thickness == "th_1_2":
            return (
                f"<b>MIG/MAG · Чёрный металл · 1–2 мм · {pos_name}</b>\n\n"
                f"• Проволока: Св-08Г2С Ø 0.8 мм\n"
                f"• Ток: 70–110 А\n"
                f"• Напряжение: 16–19 В\n"
                f"• Газ: {gas}\n"
                f"• Вылет: 8–12 мм{pos_note}"
            )
        if thickness == "th_3_4":
            return (
                f"<b>MIG/MAG · Чёрный металл · 3–4 мм · {pos_name}</b>\n\n"
                f"• Проволока: Св-08Г2С Ø 1.0 мм\n"
                f"• Ток: 120–170 А\n"
                f"• Напряжение: 19–22 В\n"
                f"• Газ: {gas}{pos_note}"
            )
        if thickness in ("th_5_6", "th_8_10", "th_12"):
            return (
                f"<b>MIG/MAG · Чёрный металл · 5+ мм · {pos_name}</b>\n\n"
                f"• Проволока: Св-08Г2С Ø 1.2 мм\n"
                f"• Ток: 180–280 А\n"
                f"• Напряжение: 23–28 В\n"
                f"• Газ: {gas}\n"
                f"• Рекомендуется импульсный режим{pos_note}"
            )

    if process == "proc_mig" and material == "mat_alu":
        return (
            f"<b>MIG · Алюминий · {pos_name}</b>\n\n"
            "• Проволока: ER4043 или ER5356 Ø 1.0–1.2 мм\n"
            "• Газ: чистый Аргон\n"
            "• Режим: импульсный предпочтительнее\n"
            "• Обязательна качественная зачистка оксидной плёнки"
            + pos_note
        )

    if process == "proc_tig":
        if material == "mat_steel":
            return (
                f"<b>TIG · Чёрный металл · {pos_name}</b>\n\n"
                "• Вольфрам: WT-20 / WC-20 Ø 1.6–2.4 мм\n"
                "• Присадка: Св-08Г2С\n"
                "• Газ: Аргон 8–12 л/мин\n"
                "• Ток: постоянный, прямая полярность\n"
                "• Для тонкого металла — импульсный режим"
                + pos_note
            )
        if material == "mat_stainless":
            return (
                f"<b>TIG · Нержавейка · {pos_name}</b>\n\n"
                "• Вольфрам: WT-20 / WC-20\n"
                "• Присадка: ER308L / ER316L\n"
                "• Газ: Аргон (+ поддув корня)\n"
                "• Ток: постоянный, прямая полярность\n"
                "• Межпроходная температура ≤ 150 °C"
                + pos_note
            )
        if material == "mat_alu":
            return (
                f"<b>TIG · Алюминий · {pos_name}</b>\n\n"
                "• Вольфрам: чистый или циркониевый\n"
                "• Присадка: ER4043 / ER5356\n"
                "• Газ: чистый Аргон\n"
                "• Ток: переменный (AC)\n"
                "• Обязательная зачистка оксидной плёнки"
                + pos_note
            )

    return "Комбинация пока без точной рекомендации. Напиши, что именно нужно доработать."

# ================== ПОДБОР МАТЕРИАЛОВ ==================
def get_materials_recommendation(process: str, material: str) -> str:
    if process == "proc_mma":
        if material == "mat_steel":
            return (
                "<b>Электроды для ММА (чёрный металл)</b>\n\n"
                "• <b>АНО-21, МР-3</b> — самые ходовые, для неответственных конструкций\n"
                "• <b>УОНИ 13/55</b> — для ответственных конструкций, высокий ресурс шва\n"
                "• <b>ОЗС-12</b> — хорошие сварочно-технологические свойства\n"
                "• <b>АНО-4, АНО-6</b> — повышенная производительность\n\n"
                "Диаметр выбирается по толщине металла."
            )
        if material == "mat_stainless":
            return (
                "<b>Электроды для нержавейки (ММА)</b>\n\n"
                "• <b>ЦЛ-11</b> — классика для 12Х18Н9Т и аналогов\n"
                "• <b>ОЗЛ-8</b> — хорошая стойкость к межкристаллитной коррозии\n"
                "• <b>НЖ-13</b> — для высоколегированных сталей\n"
                "• <b>ЭА-400/10У</b> — для особо ответственных конструкций"
            )
    if process == "proc_mig":
        if material == "mat_steel":
            return (
                "<b>Проволока и газ для MIG/MAG (чёрный металл)</b>\n\n"
                "• Проволока: <b>Св-08Г2С</b> (самая распространённая)\n"
                "• Диаметр: 0.8 / 1.0 / 1.2 мм\n"
                "• Газ:\n"
                "  – 100% CO₂ — дешевле, больше брызг\n"
                "  – смесь Ar + 18–25% CO₂ — лучше качество шва, меньше брызг"
            )
        if material == "mat_alu":
            return (
                "<b>Проволока и газ для алюминия (MIG)</b>\n\n"
                "• Проволока: <b>ER4043</b> (универсальная) или <b>ER5356</b> (выше прочность)\n"
                "• Газ: <b>чистый Аргон</b> (99.99%)\n"
                "• Обязательна хорошая зачистка и иногда подогрев"
            )
        if material == "mat_stainless":
            return (
                "<b>Проволока для нержавейки (MIG)</b>\n\n"
                "• ER308LSi / ER308L — для большинства аустенитных сталей\n"
                "• ER316LSi — для сталей с молибденом\n"
                "• Газ: смесь Ar + 2–3% CO₂ или Ar + He + CO₂"
            )
    if process == "proc_tig":
        return (
            "<b>Материалы для TIG</b>\n\n"
            "• Вольфрамовые электроды: WT-20 (красный), WC-20 (серый), чистый вольфрам\n"
            "• Присадочные прутки подбираются под основной металл\n"
            "• Газ: чистый Аргон (для алюминия и нержавейки — высокая чистота)"
        )
    return "Нет данных по этой комбинации."

# ================== СПРАВОЧНИК ==================
HANDBOOK = {
    "hb_electrodes": (
        "<b>Основные электроды ММА</b>\n\n"
        "• <b>МР-3 / АНО-21</b> — рутиловые, лёгкое зажигание, для повседневных работ\n"
        "• <b>УОНИ 13/55</b> — основные, высокие механические свойства, для ответственных конструкций\n"
        "• <b>ОЗС-12</b> — рутиловые с хорошими сварочными характеристиками\n"
        "• <b>ЦЛ-11</b> — для нержавеющих сталей типа 18-10\n"
        "• <b>ОЗЛ-8</b> — нержавейка, хорошая стойкость к коррозии"
    ),
    "hb_wire": (
        "<b>Сварочная проволока</b>\n\n"
        "• <b>Св-08Г2С</b> — самая массовая для полуавтомата по углеродистой стали\n"
        "• <b>ER4043</b> — алюминий (кремнистая), хорошая текучесть\n"
        "• <b>ER5356</b> — алюминий (магниевая), выше прочность\n"
        "• <b>ER308L / ER308LSi</b> — нержавейка 18-8\n"
        "• <b>ER316L / ER316LSi</b> — нержавейка с молибденом"
    ),
    "hb_gas": (
        "<b>Сварочные газы</b>\n\n"
        "• <b>CO₂</b> — дешёвый, для MAG по чёрному металлу, больше брызг\n"
        "• <b>Ar + 18–25% CO₂</b> — оптимальная смесь для большинства работ по стали\n"
        "• <b>Чистый Аргон</b> — TIG (все металлы), MIG алюминия и цветных\n"
        "• <b>Ar + He</b> — для алюминия и толстых нержавеек (лучше провар)"
    ),
    "hb_steels": (
        "<b>Частые марки сталей</b>\n\n"
        "• <b>Ст3, 20, 09Г2С</b> — обычные конструкционные\n"
        "• <b>09Г2С, 10ХСНД</b> — низколегированные повышенной прочности\n"
        "• <b>12Х18Н10Т, 08Х18Н10</b> — классическая нержавейка\n"
        "• <b>10Х17Н13М2Т, 03Х17Н14М3</b> — нержавейка с молибденом\n"
        "• Алюминий: АД31, АМг2, АМг5, АМг6, Д16"
    )
}

# ================== ОБРАБОТЧИКИ ==================
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await add_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    await force_reset_limit(message.from_user.id)
    
    text = (
        f"<b>Привет, {message.from_user.first_name}!</b>\n\n"
        "Я — <b>Помощник сварщика</b> 🛠\n\n"
        "Помогу подобрать режимы, электроды, проволоку, газ и рассчитать расход материалов.\n\n"
        f"Доступно <b>{DAILY_LIMIT} запросов</b> в день."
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
    left = await get_free_requests(callback.from_user.id)
    text = (
        f"<b>Твой профиль</b>\n\n"
        f"ID: <code>{callback.from_user.id}</code>\n"
        f"Осталось запросов: <b>{left}</b> из {DAILY_LIMIT}"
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
        "<i>Подключение оплаты Stars — в следующих обновлениях.</i>"
    )
    await callback.message.edit_text(text, reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
    await callback.answer()

# ===== ПОДБОР РЕЖИМОВ =====
@dp.callback_query(F.data == "modes")
async def start_modes(callback: CallbackQuery, state: FSMContext):
    await state.set_state(WeldModes.process)
    await callback.message.edit_text(
        "<b>⚙️ Подбор режимов сварки</b>\n\nВыбери вид сварки:",
        reply_markup=process_kb(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(WeldModes.process, F.data.startswith("proc_"))
async def modes_process(callback: CallbackQuery, state: FSMContext):
    await state.update_data(process=callback.data)
    await state.set_state(WeldModes.material)
    await callback.message.edit_text("<b>Выбери металл:</b>", reply_markup=material_kb(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(WeldModes.material, F.data.startswith("mat_"))
async def modes_material(callback: CallbackQuery, state: FSMContext):
    await state.update_data(material=callback.data)
    await state.set_state(WeldModes.thickness)
    await callback.message.edit_text("<b>Выбери толщину металла:</b>", reply_markup=thickness_kb(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(WeldModes.thickness, F.data.startswith("th_"))
async def modes_thickness(callback: CallbackQuery, state: FSMContext):
    await state.update_data(thickness=callback.data)
    await state.set_state(WeldModes.position)
    await callback.message.edit_text("<b>Выбери положение сварки:</b>", reply_markup=position_kb(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(WeldModes.position, F.data.startswith("pos_"))
async def modes_position(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    left = await get_free_requests(callback.from_user.id)
    if left <= 0:
        await callback.message.edit_text("Лимит запросов на сегодня исчерпан.", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
        await state.clear()
        await callback.answer()
        return

    await decrease_requests(callback.from_user.id)
    rec = get_recommendation(data["process"], data["material"], data["thickness"], callback.data)
    left = await get_free_requests(callback.from_user.id)
    
    await callback.message.edit_text(
        rec + f"\n\n<i>Осталось запросов: {left}</i>",
        reply_markup=back_to_menu(),
        parse_mode=ParseMode.HTML
    )
    await state.clear()
    await callback.answer()

# ===== ПОДБОР МАТЕРИАЛОВ =====
@dp.callback_query(F.data == "materials")
async def start_materials(callback: CallbackQuery, state: FSMContext):
    await state.set_state(MaterialsSelect.process)
    await callback.message.edit_text(
        "<b>🔩 Подбор электродов / проволоки / газа</b>\n\nВыбери вид сварки:",
        reply_markup=process_kb("main_menu"),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(MaterialsSelect.process, F.data.startswith("proc_"))
async def materials_process(callback: CallbackQuery, state: FSMContext):
    await state.update_data(process=callback.data)
    await state.set_state(MaterialsSelect.material)
    await callback.message.edit_text("<b>Выбери металл:</b>", reply_markup=material_kb("materials"), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(MaterialsSelect.material, F.data.startswith("mat_"))
async def materials_material(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    left = await get_free_requests(callback.from_user.id)
    if left <= 0:
        await callback.message.edit_text("Лимит запросов на сегодня исчерпан.", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
        await state.clear()
        await callback.answer()
        return

    await decrease_requests(callback.from_user.id)
    rec = get_materials_recommendation(data["process"], callback.data)
    left = await get_free_requests(callback.from_user.id)
    
    await callback.message.edit_text(
        rec + f"\n\n<i>Осталось запросов: {left}</i>",
        reply_markup=back_to_menu(),
        parse_mode=ParseMode.HTML
    )
    await state.clear()
    await callback.answer()

# ===== КАЛЬКУЛЯТОРЫ =====
@dp.callback_query(F.data == "calculators")
async def start_calculators(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "<b>🧮 Калькуляторы</b>\n\nВыбери, что рассчитать:",
        reply_markup=calculators_kb(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(F.data == "calc_electrode")
async def calc_electrode(callback: CallbackQuery, state: FSMContext):
    await state.set_state(Calculator.waiting_data)
    await state.update_data(calc_type="electrode")
    await callback.message.edit_text(
        "<b>Расход электродов</b>\n\n"
        "Пришли данные в формате:\n"
        "<code>длина шва (мм) диаметр электрода (мм)</code>\n\n"
        "Пример:\n<code>1500 3.0</code>\n\n"
        "Бот посчитает примерный расход в штуках и кг.",
        reply_markup=back_to_menu(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(F.data == "calc_wire")
async def calc_wire(callback: CallbackQuery, state: FSMContext):
    await state.set_state(Calculator.waiting_data)
    await state.update_data(calc_type="wire")
    await callback.message.edit_text(
        "<b>Расход проволоки</b>\n\n"
        "Пришли данные в формате:\n"
        "<code>длина шва (мм) катет шва (мм)</code>\n\n"
        "Пример:\n<code>2000 5</code>",
        reply_markup=back_to_menu(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(F.data == "calc_gas")
async def calc_gas(callback: CallbackQuery, state: FSMContext):
    await state.set_state(Calculator.waiting_data)
    await state.update_data(calc_type="gas")
    await callback.message.edit_text(
        "<b>Расход газа</b>\n\n"
        "Пришли данные в формате:\n"
        "<code>время сварки (мин) расход газа (л/мин)</code>\n\n"
        "Пример:\n<code>45 12</code>",
        reply_markup=back_to_menu(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.message(Calculator.waiting_data)
async def process_calc(message: Message, state: FSMContext):
    data = await state.get_data()
    calc_type = data.get("calc_type")
    left = await get_free_requests(message.from_user.id)
    
    if left <= 0:
        await message.answer("Лимит запросов на сегодня исчерпан.", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
        await state.clear()
        return

    try:
        parts = message.text.strip().replace(",", ".").split()
        if calc_type == "electrode" and len(parts) == 2:
            length_mm = float(parts[0])
            diameter = float(parts[1])
            # Грубая оценка: 1 кг электродов ≈ 25–40 м шва в зависимости от диаметра
            meters = length_mm / 1000
            if diameter <= 2.5:
                kg = meters * 0.03
            elif diameter <= 3.25:
                kg = meters * 0.045
            else:
                kg = meters * 0.07
            pcs = kg / 0.1  # примерно
            text = (
                f"<b>Расход электродов</b>\n\n"
                f"Длина шва: {length_mm:.0f} мм\n"
                f"Диаметр: {diameter} мм\n\n"
                f"Примерный расход: <b>{kg:.2f} кг</b>\n"
                f"(примерно {pcs:.0f} электродов по 0.1 кг)"
            )
        elif calc_type == "wire" and len(parts) == 2:
            length_mm = float(parts[0])
            leg = float(parts[1])
            # Упрощённая формула площади сечения углового шва
            area_mm2 = (leg * leg) / 2
            volume_cm3 = (length_mm * area_mm2) / 1000
            kg = volume_cm3 * 0.0078  # плотность стали
            text = (
                f"<b>Расход проволоки</b>\n\n"
                f"Длина шва: {length_mm:.0f} мм\n"
                f"Катет: {leg} мм\n\n"
                f"Примерный расход проволоки: <b>{kg:.2f} кг</b>"
            )
        elif calc_type == "gas" and len(parts) == 2:
            minutes = float(parts[0])
            flow = float(parts[1])
            liters = minutes * flow
            text = (
                f"<b>Расход газа</b>\n\n"
                f"Время: {minutes:.0f} мин\n"
                f"Расход: {flow} л/мин\n\n"
                f"Всего газа: <b>{liters:.0f} литров</b>\n"
                f"(примерно {liters/10:.1f} м³)"
            )
        else:
            await message.answer("Неправильный формат данных. Попробуй ещё раз или вернись в меню.", reply_markup=back_to_menu())
            return

        await decrease_requests(message.from_user.id)
        left = await get_free_requests(message.from_user.id)
        await message.answer(text + f"\n\n<i>Осталось запросов: {left}</i>", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
        await state.clear()

    except Exception:
        await message.answer("Ошибка в данных. Проверь формат и попробуй снова.", reply_markup=back_to_menu())

# ===== СПРАВОЧНИК =====
@dp.callback_query(F.data == "handbook")
async def start_handbook(callback: CallbackQuery):
    await callback.message.edit_text(
        "<b>📚 Справочник</b>\n\nВыбери раздел:",
        reply_markup=handbook_kb(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(F.data.in_(HANDBOOK.keys()))
async def show_handbook(callback: CallbackQuery):
    text = HANDBOOK[callback.data]
    await callback.message.edit_text(text, reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
    await callback.answer()

# ================== ЗАПУСК ==================
async def main():
    await init_db()
    print("Бот «Помощник сварщика» успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
