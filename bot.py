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
    tungsten = State()      # только для TIG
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

def tungsten_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="Ø 1.6 мм", callback_data="tung_1.6")
    builder.button(text="Ø 2.0 мм", callback_data="tung_2.0")
    builder.button(text="Ø 2.4 мм", callback_data="tung_2.4")
    builder.button(text="Ø 3.2 мм", callback_data="tung_3.2")
    builder.button(text="⬅️ Назад", callback_data="modes")
    builder.adjust(2)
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

# ================== РЕКОМЕНДАЦИИ ==================
def get_recommendation(process, material, thickness, position, tungsten=None):
    pos_names = {
        "pos_pa": "Нижнее (PA)",
        "pos_pc": "Горизонтальное (PC)",
        "pos_pf": "Вертикальное снизу-вверх (PF)",
        "pos_pg": "Вертикальное сверху-вниз (PG)",
        "pos_pe": "Потолочное (PE)"
    }
    pos = pos_names.get(position, "")

    # ===== ММА =====
    if process == "proc_mma" and material == "mat_steel":
        table = {
            "th_1_2": {"pos_pa": "50–70 А", "pos_pc": "45–65 А", "pos_pf": "40–55 А", "pos_pg": "40–55 А", "pos_pe": "35–50 А"},
            "th_3_4": {"pos_pa": "100–130 А", "pos_pc": "95–120 А", "pos_pf": "90–115 А", "pos_pg": "85–110 А", "pos_pe": "80–105 А"},
            "th_5_6": {"pos_pa": "140–180 А", "pos_pc": "135–170 А", "pos_pf": "125–155 А", "pos_pg": "120–150 А", "pos_pe": "115–145 А"},
            "th_8_10": {"pos_pa": "180–230 А", "pos_pc": "170–220 А", "pos_pf": "160–200 А", "pos_pg": "155–195 А", "pos_pe": "150–190 А"},
            "th_12": {"pos_pa": "180–230 А", "pos_pc": "170–220 А", "pos_pf": "160–200 А", "pos_pg": "155–195 А", "pos_pe": "150–190 А"},
        }
        current = table.get(thickness, {}).get(position, "—")
        electrode = "АНО-21, МР-3 Ø 2.0–2.5" if thickness == "th_1_2" else "УОНИ 13/55, МР-3 Ø 3.0–4.0" if thickness in ("th_3_4", "th_5_6") else "УОНИ 13/55 Ø 4.0–5.0"
        return (
            f"<b>ММА · Чёрный металл · {pos}</b>\n\n"
            f"• Электрод: {electrode}\n"
            f"• Ток: <b>{current}</b>\n"
            f"• Полярность: обратная\n"
            f"• Дуга короткая"
        )

    if process == "proc_mma" and material == "mat_stainless":
        return (
            f"<b>ММА · Нержавейка · {pos}</b>\n\n"
            f"• Электрод: ЦЛ-11, ОЗЛ-8\n"
            f"• Ток: на 10–20% ниже, чем для обычной стали\n"
            f"• Полярность: обратная\n"
            f"• Межпроходная температура ≤ 150 °C"
        )

    # ===== MIG =====
    if process == "proc_mig" and material == "mat_steel":
        table = {
            "th_1_2": {"pos_pa": "80–110 А", "pos_pc": "75–105 А", "pos_pf": "70–95 А", "pos_pg": "70–95 А", "pos_pe": "65–90 А"},
            "th_3_4": {"pos_pa": "140–180 А", "pos_pc": "130–170 А", "pos_pf": "120–160 А", "pos_pg": "120–155 А", "pos_pe": "115–150 А"},
            "th_5_6": {"pos_pa": "200–260 А", "pos_pc": "190–250 А", "pos_pf": "180–240 А", "pos_pg": "175–235 А", "pos_pe": "170–230 А"},
            "th_8_10": {"pos_pa": "220–280 А", "pos_pc": "210–270 А", "pos_pf": "200–260 А", "pos_pg": "195–255 А", "pos_pe": "190–250 А"},
            "th_12": {"pos_pa": "220–280 А", "pos_pc": "210–270 А", "pos_pf": "200–260 А", "pos_pg": "195–255 А", "pos_pe": "190–250 А"},
        }
        current = table.get(thickness, {}).get(position, "—")
        wire = "Ø 0.8 мм" if thickness == "th_1_2" else "Ø 1.0 мм" if thickness == "th_3_4" else "Ø 1.2 мм"
        return (
            f"<b>MIG/MAG · Чёрный металл · {pos}</b>\n\n"
            f"• Проволока: Св-08Г2С {wire}\n"
            f"• Ток: <b>{current}</b>\n"
            f"• Газ: CO₂ или Ar+20% CO₂"
        )

    if process == "proc_mig" and material == "mat_alu":
        return (
            f"<b>MIG · Алюминий · {pos}</b>\n\n"
            f"• Проволока: ER4043 / ER5356 Ø 1.0–1.2 мм\n"
            f"• Газ: чистый Аргон\n"
            f"• Режим: импульсный предпочтительнее\n"
            f"• В вертикали и потолке ток снижают на 10–15%"
        )

    # ===== TIG (с учётом диаметра вольфрама) =====
    if process == "proc_tig":
        # Примерные токи в зависимости от диаметра вольфрама и толщины
        # Формат: tungsten -> thickness -> base current for PA
        tig_currents = {
            "tung_1.6": {
                "th_1_2": {"pa": "40–70 А", "other": "35–60 А"},
                "th_3_4": {"pa": "70–100 А", "other": "60–90 А"},
                "th_5_6": {"pa": "90–130 А", "other": "80–120 А"},
            },
            "tung_2.0": {
                "th_1_2": {"pa": "50–80 А", "other": "45–70 А"},
                "th_3_4": {"pa": "80–120 А", "other": "70–110 А"},
                "th_5_6": {"pa": "110–150 А", "other": "100–140 А"},
                "th_8_10": {"pa": "140–180 А", "other": "130–170 А"},
            },
            "tung_2.4": {
                "th_1_2": {"pa": "60–90 А", "other": "55–80 А"},
                "th_3_4": {"pa": "90–140 А", "other": "80–130 А"},
                "th_5_6": {"pa": "130–180 А", "other": "120–170 А"},
                "th_8_10": {"pa": "160–220 А", "other": "150–210 А"},
                "th_12": {"pa": "180–250 А", "other": "170–240 А"},
            },
            "tung_3.2": {
                "th_3_4": {"pa": "110–160 А", "other": "100–150 А"},
                "th_5_6": {"pa": "150–210 А", "other": "140–200 А"},
                "th_8_10": {"pa": "180–250 А", "other": "170–240 А"},
                "th_12": {"pa": "200–300 А", "other": "190–280 А"},
            }
        }

        tung = tungsten or "tung_2.4"
        th_data = tig_currents.get(tung, {}).get(thickness, {})
        if position == "pos_pa":
            current = th_data.get("pa", "подбирается опытным путём")
        else:
            current = th_data.get("other", "подбирается опытным путём")

        tung_name = tung.replace("tung_", "Ø ") + " мм"

        if material == "mat_steel":
            polarity = "постоянный ток, прямая полярность"
            filler = "Св-08Г2С"
        elif material == "mat_stainless":
            polarity = "постоянный ток, прямая полярность"
            filler = "ER308L / ER316L"
        else:  # alu
            polarity = "переменный ток (AC)"
            filler = "ER4043 / ER5356"

        return (
            f"<b>TIG · {material.replace('mat_', '')} · {pos}</b>\n\n"
            f"• Вольфрам: <b>{tung_name}</b>\n"
            f"• Ток: <b>{current}</b>\n"
            f"• Полярность / род тока: {polarity}\n"
            f"• Присадка: {filler}\n"
            f"• Газ: чистый Аргон 8–12 л/мин\n"
            f"• В вертикали и потолке ток держать ближе к нижней границе"
        )

    return "Нет точной рекомендации для этой комбинации."

# ================== ОСТАЛЬНЫЕ ФУНКЦИИ (материалы, справочник, калькуляторы) ==================
def get_materials_recommendation(process: str, material: str) -> str:
    if process == "proc_mma" and material == "mat_steel":
        return "<b>Электроды ММА (чёрный металл)</b>\n\n• АНО-21 / МР-3 — ходовые\n• УОНИ 13/55 — ответственные конструкции\n• ОЗС-12 — хорошие характеристики"
    if process == "proc_mma" and material == "mat_stainless":
        return "<b>Электроды ММА (нержавейка)</b>\n\n• ЦЛ-11\n• ОЗЛ-8\n• НЖ-13"
    if process == "proc_mig" and material == "mat_steel":
        return "<b>Проволока MIG/MAG</b>\n\n• Св-08Г2С Ø 0.8 / 1.0 / 1.2 мм\n• Газ: CO₂ или Ar+20% CO₂"
    if process == "proc_mig" and material == "mat_alu":
        return "<b>Проволока MIG (алюминий)</b>\n\n• ER4043 / ER5356\n• Газ: чистый Аргон"
    if process == "proc_tig":
        return "<b>Материалы TIG</b>\n\n• Вольфрам: WT-20, WC-20, чистый\n• Газ: чистый Аргон\n• Присадка под основной металл"
    return "Нет данных"

HANDBOOK = {
    "hb_electrodes": "<b>Электроды ММА</b>\n\n• МР-3 / АНО-21 — рутиловые\n• УОНИ 13/55 — основные\n• ЦЛ-11 — нержавейка",
    "hb_wire": "<b>Проволока</b>\n\n• Св-08Г2С — сталь\n• ER4043 / ER5356 — алюминий\n• ER308LSi / ER316LSi — нержавейка",
    "hb_gas": "<b>Газы</b>\n\n• CO₂ — дешёвый вариант\n• Ar + 20% CO₂ — оптимально для стали\n• Чистый Аргон — TIG и алюминий",
    "hb_steels": "<b>Марки</b>\n\n• Ст3, 20, 09Г2С\n• 12Х18Н10Т\n• АМг2, АМг5, АМг6, Д16"
}

# ================== ОБРАБОТЧИКИ ==================
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await add_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    await force_reset_limit(message.from_user.id)
    await message.answer(
        f"<b>Привет, {message.from_user.first_name}!</b>\n\nЯ — <b>Помощник сварщика</b> 🛠\n\nДоступно <b>{DAILY_LIMIT} запросов</b> в день.",
        reply_markup=main_menu(), parse_mode=ParseMode.HTML
    )

@dp.callback_query(F.data == "main_menu")
async def go_main_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("<b>Главное меню</b>\n\nВыбери раздел:", reply_markup=main_menu(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data == "profile")
async def show_profile(callback: CallbackQuery):
    left = await get_free_requests(callback.from_user.id)
    await callback.message.edit_text(f"<b>Профиль</b>\n\nОсталось запросов: <b>{left}</b> из {DAILY_LIMIT}", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data == "premium")
async def premium_info(callback: CallbackQuery):
    await callback.message.edit_text(
        "<b>⭐ Расширенный доступ</b>\n\n• 50 запросов — 80 Stars\n• 150 запросов — 200 Stars\n• Безлимит 30 дней — 350 Stars",
        reply_markup=back_to_menu(), parse_mode=ParseMode.HTML
    )
    await callback.answer()

# ===== ПОДБОР РЕЖИМОВ =====
@dp.callback_query(F.data == "modes")
async def start_modes(callback: CallbackQuery, state: FSMContext):
    await state.set_state(WeldModes.process)
    await callback.message.edit_text("<b>⚙️ Подбор режимов сварки</b>\n\nВыбери вид сварки:", reply_markup=process_kb(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(WeldModes.process, F.data.startswith("proc_"))
async def modes_process(callback: CallbackQuery, state: FSMContext):
    process = callback.data
    await state.update_data(process=process)
    
    if process == "proc_tig":
        # Для TIG сначала выбираем диаметр вольфрама
        await state.set_state(WeldModes.tungsten)
        await callback.message.edit_text("<b>Выбери диаметр вольфрама:</b>", reply_markup=tungsten_kb(), parse_mode=ParseMode.HTML)
    else:
        await state.set_state(WeldModes.material)
        await callback.message.edit_text("<b>Выбери металл:</b>", reply_markup=material_kb(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(WeldModes.tungsten, F.data.startswith("tung_"))
async def modes_tungsten(callback: CallbackQuery, state: FSMContext):
    await state.update_data(tungsten=callback.data)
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
        await callback.message.edit_text("Лимит запросов исчерпан.", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
        await state.clear()
        await callback.answer()
        return

    await decrease_requests(callback.from_user.id)
    rec = get_recommendation(
        data.get("process"),
        data.get("material"),
        data.get("thickness"),
        callback.data,
        data.get("tungsten")
    )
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

@dp.callback_query(F.data.in_({"calc_electrode", "calc_wire", "calc_gas_flow", "calc_gas_pressure"}))
async def start_calc(callback: CallbackQuery, state: FSMContext):
    await state.set_state(Calculator.waiting_data)
    await state.update_data(calc_type=callback.data)
    
    texts = {
        "calc_electrode": ("Расход электродов", "длина_шва_мм диаметр_электрода_мм", "1500 3.0"),
        "calc_wire": ("Расход проволоки", "длина_шва_мм катет_мм", "2000 5"),
        "calc_gas_flow": ("Расход газа (ротаметр)", "время_мин расход_л/мин", "40 12"),
        "calc_gas_pressure": ("Расход газа (манометр)", "объём_баллона_л начальное_атм конечное_атм", "40 150 50"),
    }
    title, fmt, example = texts[callback.data]
    await callback.message.edit_text(
        f"<b>{title}</b>\n\nФормат: <code>{fmt}</code>\n\nПример: <code>{example}</code>",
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
        
        if calc_type == "calc_electrode" and len(parts) == 2:
            length_mm, diameter = parts
            meters = length_mm / 1000
            kg_per_m = 0.035 if diameter <= 2.5 else 0.055 if diameter <= 3.25 else 0.08
            kg = meters * kg_per_m
            text = f"<b>Расход электродов</b>\n\nДлина: {length_mm:.0f} мм\nДиаметр: {diameter} мм\n\nРасход: <b>{kg:.2f} кг</b>"
        elif calc_type == "calc_wire" and len(parts) == 2:
            length_mm, leg = parts
            area = (leg * leg) / 2
            kg = (length_mm * area / 1000) * 0.00785 * 1.25
            text = f"<b>Расход проволоки</b>\n\nДлина: {length_mm:.0f} мм\nКатет: {leg} мм\n\nРасход: <b>{kg:.2f} кг</b> (с учётом потерь)"
        elif calc_type == "calc_gas_flow" and len(parts) == 2:
            minutes, flow = parts
            liters = minutes * flow
            text = f"<b>Расход газа (ротаметр)</b>\n\nВремя: {minutes:.0f} мин\nРасход: {flow} л/мин\n\nИтого: <b>{liters:.0f} л</b>"
        elif calc_type == "calc_gas_pressure" and len(parts) == 3:
            volume, p_start, p_end = parts
            liters = volume * (p_start - p_end)
            text = f"<b>Расход газа (манометр)</b>\n\nБаллон: {volume:.0f} л\nДавление: {p_start:.0f} → {p_end:.0f} атм\n\nИтого: <b>{liters:.0f} л</b>"
        else:
            await message.answer("Неверный формат данных.", reply_markup=back_to_menu())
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
