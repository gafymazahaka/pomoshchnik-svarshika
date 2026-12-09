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

def process_kb(back="main_menu"):
    builder = InlineKeyboardBuilder()
    builder.button(text="Ручная дуговая (ММА)", callback_data="proc_mma")
    builder.button(text="Полуавтомат (MIG/MAG)", callback_data="proc_mig")
    builder.button(text="Аргонодуговая (TIG)", callback_data="proc_tig")
    builder.button(text="⬅️ Назад", callback_data=back)
    builder.adjust(1)
    return builder.as_markup()

def material_kb(back="modes"):
    builder = InlineKeyboardBuilder()
    builder.button(text="Чёрный металл (сталь)", callback_data="mat_steel")
    builder.button(text="Нержавеющая сталь", callback_data="mat_stainless")
    builder.button(text="Алюминий", callback_data="mat_alu")
    builder.button(text="⬅️ Назад", callback_data=back)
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
    builder.button(text="Расход газа (ротаметр)", callback_data="calc_gas_flow")
    builder.button(text="Расход газа (манометр)", callback_data="calc_gas_pressure")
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

# ================== ТОЧНЫЕ РЕКОМЕНДАЦИИ ==================
def get_recommendation(process: str, material: str, thickness: str, position: str) -> str:
    pos_names = {
        "pos_pa": "Нижнее (PA)",
        "pos_pc": "Горизонтальное (PC)",
        "pos_pf": "Вертикальное снизу-вверх (PF)",
        "pos_pg": "Вертикальное сверху-вниз (PG)",
        "pos_pe": "Потолочное (PE)"
    }
    pos = pos_names.get(position, "")

    # ===== ММА + ЧЁРНЫЙ МЕТАЛЛ =====
    if process == "proc_mma" and material == "mat_steel":
        if thickness == "th_1_2":
            currents = {
                "pos_pa": "50–70 А",
                "pos_pc": "45–65 А",
                "pos_pf": "40–55 А",
                "pos_pg": "40–55 А",
                "pos_pe": "35–50 А"
            }
            return (
                f"<b>ММА · Чёрный металл · 1–2 мм · {pos}</b>\n\n"
                f"• Электрод: АНО-21, МР-3, ОЗС-12 Ø 2.0–2.5 мм\n"
                f"• Ток: <b>{currents.get(position, '45–65 А')}</b>\n"
                f"• Полярность: обратная\n"
                f"• Дуга максимально короткая\n"
                f"• В потолке и вертикали — только короткие валики"
            )
        if thickness == "th_3_4":
            currents = {
                "pos_pa": "100–130 А",
                "pos_pc": "95–120 А",
                "pos_pf": "90–115 А",
                "pos_pg": "85–110 А",
                "pos_pe": "80–105 А"
            }
            return (
                f"<b>ММА · Чёрный металл · 3–4 мм · {pos}</b>\n\n"
                f"• Электрод: МР-3, АНО-21, УОНИ 13/55 Ø 3.0 мм\n"
                f"• Ток: <b>{currents.get(position, '90–120 А')}</b>\n"
                f"• Полярность: обратная (для УОНИ обязательно)\n"
                f"• В вертикали и потолке ток держать ближе к нижней границе"
            )
        if thickness == "th_5_6":
            currents = {
                "pos_pa": "140–180 А",
                "pos_pc": "135–170 А",
                "pos_pf": "125–155 А",
                "pos_pg": "120–150 А",
                "pos_pe": "115–145 А"
            }
            return (
                f"<b>ММА · Чёрный металл · 5–6 мм · {pos}</b>\n\n"
                f"• Электрод: УОНИ 13/55, АНО-4 Ø 3.0–4.0 мм\n"
                f"• Ток: <b>{currents.get(position, '130–170 А')}</b>\n"
                f"• Полярность: обратная\n"
                f"• Рекомендуется разделка кромок при толщине от 5 мм"
            )
        if thickness in ("th_8_10", "th_12"):
            currents = {
                "pos_pa": "180–230 А",
                "pos_pc": "170–220 А",
                "pos_pf": "160–200 А",
                "pos_pg": "155–195 А",
                "pos_pe": "150–190 А"
            }
            return (
                f"<b>ММА · Чёрный металл · 8+ мм · {pos}</b>\n\n"
                f"• Электрод: УОНИ 13/55 Ø 4.0–5.0 мм\n"
                f"• Ток: <b>{currents.get(position, '160–210 А')}</b>\n"
                f"• Полярность: обратная\n"
                f"• Многопроходная сварка, обязательная разделка кромок"
            )

    # ===== ММА + НЕРЖАВЕЙКА =====
    if process == "proc_mma" and material == "mat_stainless":
        currents = {
            "pos_pa": "базовый ток",
            "pos_pc": "−5–10%",
            "pos_pf": "−10–15%",
            "pos_pg": "−10–15%",
            "pos_pe": "−15–20%"
        }
        return (
            f"<b>ММА · Нержавейка · {pos}</b>\n\n"
            f"• Электрод: ЦЛ-11, ОЗЛ-8, НЖ-13\n"
            f"• Ток: на 10–20% ниже, чем для углеродистой стали той же толщины\n"
            f"• Корректировка по положению: {currents.get(position, '')}\n"
            f"• Полярность: обратная\n"
            f"• Дуга короткая, без поперечных колебаний\n"
            f"• Межпроходная температура не выше 150 °C"
        )

    # ===== MIG/MAG + ЧЁРНЫЙ МЕТАЛЛ =====
    if process == "proc_mig" and material == "mat_steel":
        if thickness == "th_1_2":
            currents = {
                "pos_pa": "80–110 А",
                "pos_pc": "75–105 А",
                "pos_pf": "70–95 А",
                "pos_pg": "70–95 А",
                "pos_pe": "65–90 А"
            }
            return (
                f"<b>MIG/MAG · Чёрный металл · 1–2 мм · {pos}</b>\n\n"
                f"• Проволока: Св-08Г2С Ø 0.8 мм\n"
                f"• Ток: <b>{currents.get(position, '75–100 А')}</b>\n"
                f"• Напряжение: 16–19 В\n"
                f"• Газ: CO₂ или Ar+20% CO₂\n"
                f"• Вылет проволоки: 8–12 мм"
            )
        if thickness == "th_3_4":
            currents = {
                "pos_pa": "140–180 А",
                "pos_pc": "130–170 А",
                "pos_pf": "120–160 А",
                "pos_pg": "120–155 А",
                "pos_pe": "115–150 А"
            }
            return (
                f"<b>MIG/MAG · Чёрный металл · 3–4 мм · {pos}</b>\n\n"
                f"• Проволока: Св-08Г2С Ø 1.0 мм\n"
                f"• Ток: <b>{currents.get(position, '130–170 А')}</b>\n"
                f"• Напряжение: 19–22 В\n"
                f"• Газ: CO₂ или Ar+20% CO₂"
            )
        if thickness in ("th_5_6", "th_8_10", "th_12"):
            currents = {
                "pos_pa": "200–280 А",
                "pos_pc": "190–270 А",
                "pos_pf": "180–250 А",
                "pos_pg": "175–245 А",
                "pos_pe": "170–240 А"
            }
            return (
                f"<b>MIG/MAG · Чёрный металл · 5+ мм · {pos}</b>\n\n"
                f"• Проволока: Св-08Г2С Ø 1.2 мм\n"
                f"• Ток: <b>{currents.get(position, '190–260 А')}</b>\n"
                f"• Напряжение: 23–28 В\n"
                f"• Газ: CO₂ или Ar+20% CO₂\n"
                f"• Желательно импульсный режим"
            )

    # ===== MIG + АЛЮМИНИЙ =====
    if process == "proc_mig" and material == "mat_alu":
        return (
            f"<b>MIG · Алюминий · {pos}</b>\n\n"
            f"• Проволока: ER4043 или ER5356 Ø 1.0–1.2 мм\n"
            f"• Газ: чистый Аргон\n"
            f"• Ток: импульсный режим предпочтительнее\n"
            f"• В вертикали и потолке ток снижают на 10–15%\n"
            f"• Обязательна качественная зачистка оксидной плёнки"
        )

    # ===== TIG =====
    if process == "proc_tig":
        if material == "mat_steel":
            return (
                f"<b>TIG · Чёрный металл · {pos}</b>\n\n"
                f"• Вольфрам: WT-20 / WC-20 Ø 1.6–2.4 мм\n"
                f"• Присадка: Св-08Г2С\n"
                f"• Газ: Аргон 8–12 л/мин\n"
                f"• Ток: постоянный, прямая полярность\n"
                f"• В вертикали и потолке ток снижают на 10–15%\n"
                f"• Для тонкого металла — импульсный режим"
            )
        if material == "mat_stainless":
            return (
                f"<b>TIG · Нержавейка · {pos}</b>\n\n"
                f"• Вольфрам: WT-20 / WC-20\n"
                f"• Присадка: ER308L / ER316L\n"
                f"• Газ: Аргон (+ поддув корня)\n"
                f"• Ток: постоянный, прямая полярность\n"
                f"• В потолке и вертикали ток ближе к нижней границе\n"
                f"• Межпроходная температура ≤ 150 °C"
            )
        if material == "mat_alu":
            return (
                f"<b>TIG · Алюминий · {pos}</b>\n\n"
                f"• Вольфрам: чистый или с цирконием\n"
                f"• Присадка: ER4043 / ER5356\n"
                f"• Газ: чистый Аргон\n"
                f"• Ток: переменный (AC)\n"
                f"• В сложных положениях ток снижают\n"
                f"• Обязательная зачистка оксидной плёнки"
            )

    return "Для этой комбинации пока нет точной рекомендации."

# ================== ПОДБОР МАТЕРИАЛОВ ==================
def get_materials_recommendation(process: str, material: str) -> str:
    if process == "proc_mma" and material == "mat_steel":
        return (
            "<b>Электроды ММА для чёрного металла</b>\n\n"
            "• <b>АНО-21 / МР-3</b> — самые ходовые, для неответственных работ\n"
            "• <b>УОНИ 13/55</b> — для ответственных конструкций\n"
            "• <b>ОЗС-12</b> — хорошие сварочно-технологические свойства\n"
            "• <b>АНО-4</b> — повышенная производительность"
        )
    if process == "proc_mma" and material == "mat_stainless":
        return (
            "<b>Электроды ММА для нержавейки</b>\n\n"
            "• <b>ЦЛ-11</b> — классика для 12Х18Н10Т и аналогов\n"
            "• <b>ОЗЛ-8</b> — хорошая стойкость к МКК\n"
            "• <b>НЖ-13</b> — высоколегированные стали"
        )
    if process == "proc_mig" and material == "mat_steel":
        return (
            "<b>Проволока и газ MIG/MAG (чёрный металл)</b>\n\n"
            "• Проволока: <b>Св-08Г2С</b> Ø 0.8 / 1.0 / 1.2 мм\n"
            "• Газ:\n"
            "  – 100% CO₂ — дешевле\n"
            "  – Ar + 18–25% CO₂ — лучше качество, меньше брызг"
        )
    if process == "proc_mig" and material == "mat_alu":
        return (
            "<b>Проволока и газ для алюминия (MIG)</b>\n\n"
            "• Проволока: ER4043 (универсальная) или ER5356 (прочнее)\n"
            "• Газ: чистый Аргон 99.99%"
        )
    if process == "proc_tig":
        return (
            "<b>Материалы для TIG</b>\n\n"
            "• Вольфрам: WT-20 (красный), WC-20 (серый)\n"
            "• Газ: чистый Аргон\n"
            "• Присадка подбирается под основной металл"
        )
    return "Нет данных."

# ================== СПРАВОЧНИК ==================
HANDBOOK = {
    "hb_electrodes": (
        "<b>Электроды ММА</b>\n\n"
        "• МР-3 / АНО-21 — рутиловые, лёгкое зажигание\n"
        "• УОНИ 13/55 — основные, высокие механические свойства\n"
        "• ЦЛ-11 — нержавейка 18-10\n"
        "• ОЗЛ-8 — нержавейка с хорошей стойкостью к коррозии"
    ),
    "hb_wire": (
        "<b>Сварочная проволока</b>\n\n"
        "• Св-08Г2С — основная для полуавтомата по стали\n"
        "• ER4043 / ER5356 — алюминий\n"
        "• ER308LSi / ER316LSi — нержавейка"
    ),
    "hb_gas": (
        "<b>Сварочные газы</b>\n\n"
        "• CO₂ — дешёвый вариант для MAG\n"
        "• Ar + 20% CO₂ — оптимальная смесь для стали\n"
        "• Чистый Аргон — TIG и алюминий"
    ),
    "hb_steels": (
        "<b>Частые марки</b>\n\n"
        "• Ст3, 20, 09Г2С — конструкционные\n"
        "• 12Х18Н10Т — классическая нержавейка\n"
        "• АМг2, АМг5, АМг6, Д16 — алюминиевые сплавы"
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
        f"Доступно <b>{DAILY_LIMIT} запросов</b> в день."
    )
    await message.answer(text, reply_markup=main_menu(), parse_mode=ParseMode.HTML)

@dp.callback_query(F.data == "main_menu")
async def go_main_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("<b>Главное меню</b>\n\nВыбери раздел:", reply_markup=main_menu(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data == "profile")
async def show_profile(callback: CallbackQuery):
    left = await get_free_requests(callback.from_user.id)
    await callback.message.edit_text(
        f"<b>Профиль</b>\n\nОсталось запросов: <b>{left}</b> из {DAILY_LIMIT}",
        reply_markup=back_to_menu(), parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(F.data == "premium")
async def premium_info(callback: CallbackQuery):
    await callback.message.edit_text(
        "<b>⭐ Расширенный доступ</b>\n\n"
        "• 50 запросов — 80 Stars\n"
        "• 150 запросов — 200 Stars\n"
        "• Безлимит 30 дней — 350 Stars\n\n"
        "<i>Подключение оплаты — в следующих обновлениях</i>",
        reply_markup=back_to_menu(), parse_mode=ParseMode.HTML
    )
    await callback.answer()

# ===== РЕЖИМЫ =====
@dp.callback_query(F.data == "modes")
async def start_modes(callback: CallbackQuery, state: FSMContext):
    await state.set_state(WeldModes.process)
    await callback.message.edit_text("<b>⚙️ Подбор режимов</b>\n\nВыбери вид сварки:", reply_markup=process_kb(), parse_mode=ParseMode.HTML)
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
    await callback.message.edit_text("<b>Выбери толщину:</b>", reply_markup=thickness_kb(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(WeldModes.thickness, F.data.startswith("th_"))
async def modes_thickness(callback: CallbackQuery, state: FSMContext):
    await state.update_data(thickness=callback.data)
    await state.set_state(WeldModes.position)
    await callback.message.edit_text("<b>Выбери положение:</b>", reply_markup=position_kb(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(WeldModes.position, F.data.startswith("pos_"))
async def modes_position(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    left = await get_free_requests(callback.from_user.id)
    if left <= 0:
        await callback.message.edit_text("Лимит запросов исчерпан.", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
        await state.clear()
        await callback.answer()
        return
    await decrease_requests(callback.from_user.id)
    rec = get_recommendation(data["process"], data["material"], data["thickness"], callback.data)
    left = await get_free_requests(callback.from_user.id)
    await callback.message.edit_text(rec + f"\n\n<i>Осталось запросов: {left}</i>", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
    await state.clear()
    await callback.answer()

# ===== МАТЕРИАЛЫ =====
@dp.callback_query(F.data == "materials")
async def start_materials(callback: CallbackQuery, state: FSMContext):
    await state.set_state(MaterialsSelect.process)
    await callback.message.edit_text("<b>🔩 Подбор материалов</b>\n\nВыбери вид сварки:", reply_markup=process_kb("main_menu"), parse_mode=ParseMode.HTML)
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
        await callback.message.edit_text("Лимит запросов исчерпан.", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
        await state.clear()
        await callback.answer()
        return
    await decrease_requests(callback.from_user.id)
    rec = get_materials_recommendation(data["process"], callback.data)
    left = await get_free_requests(callback.from_user.id)
    await callback.message.edit_text(rec + f"\n\n<i>Осталось запросов: {left}</i>", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
    await state.clear()
    await callback.answer()

# ===== КАЛЬКУЛЯТОРЫ =====
@dp.callback_query(F.data == "calculators")
async def start_calculators(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("<b>🧮 Калькуляторы</b>\n\nВыбери расчёт:", reply_markup=calculators_kb(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data == "calc_electrode")
async def calc_electrode(callback: CallbackQuery, state: FSMContext):
    await state.set_state(Calculator.waiting_data)
    await state.update_data(calc_type="electrode")
    await callback.message.edit_text(
        "<b>Расход электродов</b>\n\n"
        "Формат: <code>длина_шва_мм диаметр_электрода_мм</code>\n\n"
        "Пример: <code>1500 3.0</code>",
        reply_markup=back_to_menu(), parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(F.data == "calc_wire")
async def calc_wire(callback: CallbackQuery, state: FSMContext):
    await state.set_state(Calculator.waiting_data)
    await state.update_data(calc_type="wire")
    await callback.message.edit_text(
        "<b>Расход проволоки</b>\n\n"
        "Формат: <code>длина_шва_мм катет_мм</code>\n\n"
        "Пример: <code>2000 5</code>",
        reply_markup=back_to_menu(), parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(F.data == "calc_gas_flow")
async def calc_gas_flow(callback: CallbackQuery, state: FSMContext):
    await state.set_state(Calculator.waiting_data)
    await state.update_data(calc_type="gas_flow")
    await callback.message.edit_text(
        "<b>Расход газа по ротаметру</b>\n\n"
        "Формат: <code>время_мин расход_л/мин</code>\n\n"
        "Пример: <code>40 12</code>",
        reply_markup=back_to_menu(), parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.callback_query(F.data == "calc_gas_pressure")
async def calc_gas_pressure(callback: CallbackQuery, state: FSMContext):
    await state.set_state(Calculator.waiting_data)
    await state.update_data(calc_type="gas_pressure")
    await callback.message.edit_text(
        "<b>Расход газа по манометру</b>\n\n"
        "Формат: <code>объём_баллона_л начальное_давление_атм конечное_давление_атм</code>\n\n"
        "Пример: <code>40 150 50</code>\n\n"
        "Бот посчитает, сколько литров газа израсходовано.",
        reply_markup=back_to_menu(), parse_mode=ParseMode.HTML
    )
    await callback.answer()

@dp.message(Calculator.waiting_data)
async def process_calc(message: Message, state: FSMContext):
    data = await state.get_data()
    calc_type = data.get("calc_type")
    left = await get_free_requests(message.from_user.id)
    if left <= 0:
        await message.answer("Лимит запросов исчерпан.", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
        await state.clear()
        return

    try:
        parts = [float(x.replace(",", ".")) for x in message.text.strip().split()]
        
        if calc_type == "electrode" and len(parts) == 2:
            length_mm, diameter = parts
            meters = length_mm / 1000
            # Более реалистичный расход с учётом потерь
            if diameter <= 2.5:
                kg_per_meter = 0.035
            elif diameter <= 3.25:
                kg_per_meter = 0.055
            else:
                kg_per_meter = 0.08
            kg = meters * kg_per_meter
            text = (
                f"<b>Расход электродов</b>\n\n"
                f"Длина шва: {length_mm:.0f} мм\n"
                f"Диаметр: {diameter} мм\n\n"
                f"Примерный расход: <b>{kg:.2f} кг</b>\n"
                f"(с учётом потерь на огарки и разбрызгивание)"
            )
        elif calc_type == "wire" and len(parts) == 2:
            length_mm, leg = parts
            area = (leg * leg) / 2          # мм²
            volume_cm3 = (length_mm * area) / 1000
            kg_theoretical = volume_cm3 * 0.00785
            kg = kg_theoretical * 1.25      # +25% на потери и усиление
            text = (
                f"<b>Расход проволоки</b>\n\n"
                f"Длина шва: {length_mm:.0f} мм\n"
                f"Катет: {leg} мм\n\n"
                f"Примерный расход: <b>{kg:.2f} кг</b>\n"
                f"(теоретический + 25% на потери и усиление шва)"
            )
        elif calc_type == "gas_flow" and len(parts) == 2:
            minutes, flow = parts
            liters = minutes * flow
            text = (
                f"<b>Расход газа (ротаметр)</b>\n\n"
                f"Время: {minutes:.0f} мин\n"
                f"Расход: {flow} л/мин\n\n"
                f"Израсходовано: <b>{liters:.0f} литров</b> ({liters/1000:.2f} м³)"
            )
        elif calc_type == "gas_pressure" and len(parts) == 3:
            volume, p_start, p_end = parts
            liters = volume * (p_start - p_end)
            text = (
                f"<b>Расход газа (манометр)</b>\n\n"
                f"Объём баллона: {volume:.0f} л\n"
                f"Давление: {p_start:.0f} → {p_end:.0f} атм\n\n"
                f"Израсходовано: <b>{liters:.0f} литров</b> ({liters/1000:.2f} м³)"
            )
        else:
            await message.answer("Неверный формат. Проверь данные и попробуй снова.", reply_markup=back_to_menu())
            return

        await decrease_requests(message.from_user.id)
        left = await get_free_requests(message.from_user.id)
        await message.answer(text + f"\n\n<i>Осталось запросов: {left}</i>", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
        await state.clear()
    except Exception:
        await message.answer("Ошибка в данных. Проверь формат.", reply_markup=back_to_menu())

# ===== СПРАВОЧНИК =====
@dp.callback_query(F.data == "handbook")
async def start_handbook(callback: CallbackQuery):
    await callback.message.edit_text("<b>📚 Справочник</b>\n\nВыбери раздел:", reply_markup=handbook_kb(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data.in_(HANDBOOK.keys()))
async def show_handbook(callback: CallbackQuery):
    await callback.message.edit_text(HANDBOOK[callback.data], reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
    await callback.answer()

# ================== ЗАПУСК ==================
async def main():
    await init_db()
    print("Бот «Помощник сварщика» запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
