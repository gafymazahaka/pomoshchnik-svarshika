import asyncio
import logging
import random
from datetime import date
from copy import deepcopy
from typing import Optional

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery, PreCheckoutQuery, LabeledPrice
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.exceptions import TelegramBadRequest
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
DB_PATH = "database.db"

# ================== СОСТОЯНИЯ ==================
class WeldModes(StatesGroup):
    process = State()
    tungsten = State()
    material = State()
    thickness = State()
    position = State()

class MaterialsSelect(StatesGroup):
    process = State()
    material = State()

class Calculator(StatesGroup):
    waiting_data = State()

class ExamState(StatesGroup):
    choosing = State()
    in_progress = State()

# ================== ЭКЗАМЕНЫ ==================
EXAMS = {
    "exam_base": {
        "title": "Основы сварки",
        "questions": [
            {"q": "Что такое сварочная дуга?", "a": ["Электрический разряд между электродом и изделием", "Пламя горелки", "Искровой разряд", "Магнитное поле"], "correct": 0},
            {"q": "Какой род тока чаще всего используется при ручной дуговой сварке покрытыми электродами?", "a": ["Постоянный", "Переменный", "Импульсный", "Высокочастотный"], "correct": 1},
            {"q": "Что означает аббревиатура MMA?", "a": ["Manual Metal Arc", "Metal MIG Arc", "Manual Machine Arc", "Multi Metal Arc"], "correct": 0},
            {"q": "Какой газ чаще всего используют для защиты сварочной ванны при сварке алюминия?", "a": ["Аргон", "Углекислый газ", "Азот", "Кислород"], "correct": 0},
            {"q": "Что такое катет углового шва?", "a": ["Сторона равнобедренного треугольника поперечного сечения шва", "Длина шва", "Глубина провара", "Ширина шва"], "correct": 0},
            {"q": "Какой полярностью обычно варят электродами УОНИ?", "a": ["Обратной", "Прямой", "Переменным током", "Любой"], "correct": 0},
            {"q": "Что такое вылет электродной проволоки?", "a": ["Расстояние от токоподводящего наконечника до конца проволоки", "Длина дуги", "Скорость подачи", "Диаметр проволоки"], "correct": 0},
            {"q": "Какой основной признак правильного режима сварки?", "a": ["Стабильное горение дуги и качественное формирование шва", "Сильное разбрызгивание", "Громкий треск", "Перегрев электрода"], "correct": 0},
            {"q": "Что такое провар?", "a": ["Глубина расплавления основного металла", "Высота усиления шва", "Ширина шва", "Длина шва"], "correct": 0},
            {"q": "Какой инструмент используют для очистки шва от шлака?", "a": ["Шлакоотделитель и металлическая щётка", "Напильник", "Наждачная бумага", "Растворитель"], "correct": 0},
            {"q": "Что означает положение PA?", "a": ["Нижнее", "Вертикальное", "Потолочное", "Горизонтальное"], "correct": 0},
            {"q": "Какой газ является активным?", "a": ["CO₂", "Аргон", "Гелий", "Неон"], "correct": 0},
            {"q": "Что такое присадочный материал?", "a": ["Металл, вводимый в сварочную ванну дополнительно", "Основной металл", "Электродное покрытие", "Флюс"], "correct": 0},
            {"q": "Какой ток используют при TIG сварке алюминия?", "a": ["Переменный (AC)", "Постоянный прямой полярности", "Постоянный обратной полярности", "Импульсный только"], "correct": 0},
            {"q": "Что такое кратер в конце шва?", "a": ["Углубление, образующееся при обрыве дуги", "Дефект провара", "Наплыв", "Подрез"], "correct": 0},
        ]
    },
    "exam_mma": {
        "title": "Ручная дуговая сварка (ММА)",
        "questions": [
            {"q": "Какие электроды относятся к рутиловым?", "a": ["МР-3, АНО-21", "УОНИ 13/55", "ЦЛ-11", "ОЗЛ-8"], "correct": 0},
            {"q": "Для чего нужно прокаливать электроды УОНИ?", "a": ["Удалить влагу из покрытия", "Увеличить диаметр", "Изменить состав покрытия", "Сделать дугу мягче"], "correct": 0},
            {"q": "Какой примерно ток для электрода Ø 3 мм при сварке в нижнем положении?", "a": ["90–130 А", "40–60 А", "180–220 А", "30–40 А"], "correct": 0},
            {"q": "Что будет, если варить длинной дугой?", "a": ["Увеличится разбрызгивание и ухудшится защита", "Шов станет прочнее", "Улучшится провар", "Дуга станет стабильнее"], "correct": 0},
            {"q": "Какой угол наклона электрода обычно используют «углом вперёд»?", "a": ["15–30°", "45–60°", "60–80°", "0°"], "correct": 0},
            {"q": "Что означает маркировка УОНИ 13/55?", "a": ["Электрод с основным покрытием, предел прочности 55 кгс/мм²", "Рутиловый электрод", "Для алюминия", "Для чугуна"], "correct": 0},
            {"q": "Можно ли варить электродами УОНИ на переменном токе?", "a": ["Плохо или невозможно, нужна обратная полярность постоянного тока", "Да, отлично", "Только на малом токе", "Только тонкими электродами"], "correct": 0},
            {"q": "Что такое «короткая дуга»?", "a": ["Длина дуги примерно равна диаметру электрода", "Длина дуги 10–15 мм", "Дуга с высоким напряжением", "Дуга без касания"], "correct": 0},
            {"q": "Какой дефект чаще возникает при завышенном токе?", "a": ["Подрез и прожог", "Непровар", "Поры от влаги", "Шлаковые включения"], "correct": 0},
            {"q": "Зачем делают возвратно-поступательные движения электродом?", "a": ["Для лучшего прогрева кромок и формирования шва", "Чтобы быстрее закончить", "Чтобы сэкономить электроды", "Это ошибка"], "correct": 0},
            {"q": "Какой диаметр электрода чаще выбирают для металла толщиной 3–4 мм?", "a": ["3.0 мм", "2.0 мм", "5.0 мм", "1.6 мм"], "correct": 0},
            {"q": "Что нужно сделать перед сваркой ответственного соединения электродами с основным покрытием?", "a": ["Прокалить электроды", "Охладить электроды", "Смочить покрытие", "Ничего"], "correct": 0},
            {"q": "Какой полярностью варят большинство рутиловых электродов?", "a": ["Можно и прямой, и обратной", "Только прямой", "Только обратной", "Только переменным"], "correct": 0},
            {"q": "Что такое «огарок» электрода?", "a": ["Остаток электрода после сварки", "Дефект шва", "Вид покрытия", "Тип дуги"], "correct": 0},
            {"q": "Почему нельзя сильно загибать электрод при сварке?", "a": ["Может повредиться покрытие и нарушиться защита дуги", "Ток станет меньше", "Дуга станет длиннее", "Ничего страшного"], "correct": 0},
        ]
    },
    "exam_mig": {
        "title": "Полуавтоматическая сварка (MIG/MAG)",
        "questions": [
            {"q": "Что означает MAG?", "a": ["Metal Active Gas", "Metal Argon Gas", "Manual Arc Gas", "Metal Auto Gas"], "correct": 0},
            {"q": "Какая проволока самая распространённая для сварки углеродистой стали?", "a": ["Св-08Г2С", "ER4043", "ER308L", "Св-06Х19Н9Т"], "correct": 0},
            {"q": "Что влияет на глубину провара при полуавтоматической сварке сильнее всего?", "a": ["Ток (скорость подачи проволоки)", "Напряжение", "Расход газа", "Вылет проволоки"], "correct": 0},
            {"q": "Какой вылет проволоки рекомендуется для проволоки Ø 1.0–1.2 мм?", "a": ["10–20 мм", "3–5 мм", "30–40 мм", "1–2 мм"], "correct": 0},
            {"q": "Что будет, если напряжение завышено?", "a": ["Шов станет широким и плоским, увеличится разбрызгивание", "Провар увеличится", "Дуга станет очень короткой", "Проволока перестанет плавиться"], "correct": 0},
            {"q": "Какой газ даёт больше всего брызг при сварке стали?", "a": ["100% CO₂", "Ar + 20% CO₂", "Чистый аргон", "Ar + He"], "correct": 0},
            {"q": "Для чего нужен импульсный режим?", "a": ["Для снижения тепловложения и сварки тонкого металла", "Только для увеличения скорости", "Только для толстого металла", "Чтобы не использовать газ"], "correct": 0},
            {"q": "Что такое «птичье гнездо» в механизме подачи?", "a": ["Спутывание проволоки в подающем устройстве", "Вид дефекта шва", "Тип наконечника", "Режим сварки"], "correct": 0},
            {"q": "Какой диаметр проволоки чаще используют для металла 1–2 мм?", "a": ["0.8 мм", "1.6 мм", "1.2 мм", "2.0 мм"], "correct": 0},
            {"q": "Что нужно проверить, если проволока идёт рывками?", "a": ["Состояние канала, роликов и выпрямленность проволоки", "Только ток", "Только газ", "Только напряжение"], "correct": 0},
            {"q": "Какой расход газа обычно ставят при сварке проволокой 1.0–1.2 мм?", "a": ["10–15 л/мин", "3–5 л/мин", "25–30 л/мин", "1–2 л/мин"], "correct": 0},
            {"q": "Можно ли варить без газа порошковой проволокой?", "a": ["Да, существует самозащитная порошковая проволока", "Нет, никогда", "Только на малом токе", "Только алюминий"], "correct": 0},
            {"q": "Что означает «обратная полярность» на полуавтомате?", "a": ["Плюс на горелке (проволоке)", "Минус на горелке", "Переменный ток", "Импульсный ток"], "correct": 0},
            {"q": "Какой основной признак правильного режима по звуку?", "a": ["Ровное «жужжание» или «шипение»", "Громкий треск", "Полная тишина", "Свист"], "correct": 0},
            {"q": "Что делать при сильном разбрызгивании?", "a": ["Проверить напряжение, вылет, состояние наконечника и состав газа", "Просто увеличить ток", "Уменьшить газ до минимума", "Сменить полярность"], "correct": 0},
        ]
    },
    "exam_tig": {
        "title": "Аргонодуговая сварка (TIG)",
        "questions": [
            {"q": "Какой газ используется при классической TIG сварке?", "a": ["Аргон", "CO₂", "Кислород", "Азот"], "correct": 0},
            {"q": "Какой вольфрамовый электрод чаще рекомендуют для стали и нержавейки?", "a": ["WT-20 (красный) или WC-20", "Чистый вольфрам", "WZ-8", "Только лантанированный"], "correct": 0},
            {"q": "Каким током варят алюминий способом TIG?", "a": ["Переменным током (AC)", "Постоянным прямой полярности", "Постоянным обратной полярности", "Только импульсным"], "correct": 0},
            {"q": "Зачем нужна высокочастотная поджига дуги?", "a": ["Чтобы зажигать дугу без касания электродом", "Чтобы увеличить ток", "Чтобы экономить газ", "Чтобы охлаждать горелку"], "correct": 0},
            {"q": "Что такое «линза» на конце вольфрамового электрода при сварке алюминия?", "a": ["Шарик, формирующийся на кончике при AC", "Дефект", "Вид присадки", "Тип цанги"], "correct": 0},
            {"q": "Какой примерно ток можно дать на вольфрам Ø 2.4 мм при сварке стали?", "a": ["до 150–180 А", "до 50 А", "до 300 А", "до 80 А"], "correct": 0},
            {"q": "Что будет, если варить алюминий на постоянном токе прямой полярности?", "a": ["Оксидная плёнка не будет разрушаться", "Шов будет идеальным", "Вольфрам быстро оплавится", "Ничего страшного"], "correct": 0},
            {"q": "Для чего нужен поддув аргона с обратной стороны шва при сварке нержавейки?", "a": ["Защита корня шва от окисления", "Охлаждение", "Увеличение провара", "Экономия аргона"], "correct": 0},
            {"q": "Какой угол заточки вольфрама обычно делают для сварки стали?", "a": ["20–30°", "60–90°", "5–10°", "Плоский торец"], "correct": 0},
            {"q": "Что такое «постпродувка» газом?", "a": ["Подача газа после обрыва дуги для защиты шва и электрода", "Подача газа до зажигания", "Увеличение расхода газа", "Отключение газа"], "correct": 0},
            {"q": "Можно ли касаться вольфрамовым электродом сварочной ванны?", "a": ["Нежелательно — происходит загрязнение электрода и шва", "Да, это нормально", "Только в начале", "Только при сварке алюминия"], "correct": 0},
            {"q": "Какой диаметр вольфрама лучше выбрать для тонкого металла 1–1.5 мм?", "a": ["1.6 мм", "3.2 мм", "4.0 мм", "2.4 мм и выше"], "correct": 0},
            {"q": "Что означает маркировка ER4043?", "a": ["Присадочная проволока/пруток для алюминия", "Электрод для стали", "Вольфрам", "Газ"], "correct": 0},
            {"q": "Какой расход аргона обычно ставят на горелке TIG?", "a": ["6–12 л/мин", "1–2 л/мин", "20–25 л/мин", "30–40 л/мин"], "correct": 0},
            {"q": "Почему при сварке алюминия важна предварительная зачистка?", "a": ["Удаляется тугоплавкая оксидная плёнка", "Чтобы металл блестел", "Чтобы уменьшить ток", "Это не важно"], "correct": 0},
        ]
    },
    "exam_defects": {
        "title": "Дефекты и контроль швов",
        "questions": [
            {"q": "Что такое подрез?", "a": ["Углубление вдоль границы шва в основном металле", "Непровар", "Пора", "Трещина"], "correct": 0},
            {"q": "Основная причина появления пор в шве?", "a": ["Влага, загрязнения, плохая газовая защита", "Слишком большой ток", "Слишком маленькая скорость", "Толстый металл"], "correct": 0},
            {"q": "Что такое непровар?", "a": ["Отсутствие сплавления между валиками или с основным металлом", "Лишний металл шва", "Трещина", "Шлак на поверхности"], "correct": 0},
            {"q": "Какой дефект чаще появляется при завышенном токе и длинной дуге?", "a": ["Подрез", "Непровар", "Шлаковые включения", "Холодная трещина"], "correct": 0},
            {"q": "Что такое шлаковые включения?", "a": ["Частицы шлака, оставшиеся внутри шва", "Пузырьки газа", "Трещины", "Наплывы"], "correct": 0},
            {"q": "Какой контроль позволяет выявить внутренние дефекты?", "a": ["Ультразвуковой или радиационный", "Визуальный", "Измерение катета", "Цветная дефектоскопия поверхности"], "correct": 0},
            {"q": "Что такое трещина?", "a": ["Нарушение сплошности металла шва или околошовной зоны", "Подрез", "Пора", "Наплыв"], "correct": 0},
            {"q": "Основная причина горячих трещин?", "a": ["Большое количество вредных примесей и высокий уровень напряжений при затвердевании", "Маленький ток", "Короткая дуга", "Хорошая очистка"], "correct": 0},
            {"q": "Что такое наплыв?", "a": ["Натекание металла шва на поверхность основного металла без сплавления", "Подрез", "Непровар", "Кратер"], "correct": 0},
            {"q": "Какой дефект особенно опасен в ответственных конструкциях?", "a": ["Трещина", "Небольшой подрез", "Неровная чешуйчатость", "Малое усиление"], "correct": 0},
            {"q": "Как можно уменьшить вероятность пор при полуавтоматической сварке?", "a": ["Обеспечить хорошую газовую защиту и чистоту металла", "Увеличить вылет проволоки", "Уменьшить газ", "Варить на максимальном напряжении"], "correct": 0},
            {"q": "Что проверяют визуально-измерительным контролем?", "a": ["Размеры шва, наличие поверхностных дефектов, форму", "Внутренние поры", "Химический состав", "Механические свойства"], "correct": 0},
            {"q": "Что такое кратерная трещина?", "a": ["Трещина, образующаяся в кратере в конце валика", "Подрез в начале шва", "Пора в кратере", "Наплыв"], "correct": 0},
            {"q": "Как правильно заваривать кратер?", "a": ["Заполнить его металлом, возвращаясь немного назад или используя кнопку снижения тока", "Просто оборвать дугу", "Увеличить ток в конце", "Убрать газ"], "correct": 0},
            {"q": "Какой дефект может появиться из-за грязного или ржавого металла?", "a": ["Поры и непровары", "Только подрезы", "Только трещины", "Никакие"], "correct": 0},
        ]
    }
}

# ================== БАЗА ДАННЫХ ==================
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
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
        await db.execute("""
            CREATE TABLE IF NOT EXISTS exam_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                exam_id TEXT,
                correct INTEGER,
                total INTEGER,
                percent INTEGER,
                created_at TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                charge_id TEXT PRIMARY KEY,
                user_id INTEGER,
                amount_stars INTEGER,
                requests_added INTEGER,
                created_at TEXT
            )
        """)
        await db.commit()


async def get_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            return await cursor.fetchone()


async def add_user(user_id: int, username: Optional[str], full_name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT OR IGNORE INTO users 
               (user_id, username, full_name, free_requests, last_request_date) 
               VALUES (?, ?, ?, ?, ?)""",
            (user_id, username, full_name, DAILY_LIMIT, str(date.today()))
        )
        await db.commit()


async def reset_limit_if_new_day(user_id: int) -> int:
    today = str(date.today())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET free_requests = ?, last_request_date = ? "
            "WHERE user_id = ? AND last_request_date != ?",
            (DAILY_LIMIT, today, user_id, today)
        )
        await db.commit()
        async with db.execute("SELECT free_requests FROM users WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
    return row[0] if row else DAILY_LIMIT


async def get_free_requests(user_id: int) -> int:
    return await reset_limit_if_new_day(user_id)


async def try_decrease_requests(user_id: int) -> bool:
    await reset_limit_if_new_day(user_id)
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "UPDATE users SET free_requests = free_requests - 1 "
            "WHERE user_id = ? AND free_requests > 0",
            (user_id,)
        )
        await db.commit()
        return cursor.rowcount > 0


async def save_exam_result(user_id: int, exam_id: str, correct: int, total: int, percent: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO exam_results (user_id, exam_id, correct, total, percent, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, exam_id, correct, total, percent, str(date.today()))
        )
        await db.commit()


async def get_best_exam_result(user_id: int, exam_id: str) -> Optional[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT MAX(percent) FROM exam_results WHERE user_id = ? AND exam_id = ?",
            (user_id, exam_id)
        ) as cursor:
            row = await cursor.fetchone()
    return row[0] if row and row[0] is not None else None


async def add_purchased_requests(user_id: int, stars: int, charge_id: str) -> bool:
    """Начисляет запросы. False, если платёж уже обработан."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT 1 FROM payments WHERE charge_id = ?", (charge_id,)) as cur:
            if await cur.fetchone():
                return False

        if stars == 80:
            await db.execute(
                "UPDATE users SET free_requests = free_requests + 50 WHERE user_id = ?",
                (user_id,)
            )
            added = 50
        elif stars == 200:
            await db.execute(
                "UPDATE users SET free_requests = free_requests + 150 WHERE user_id = ?",
                (user_id,)
            )
            added = 150
        elif stars == 350:
            await db.execute(
                "UPDATE users SET is_premium = 1, free_requests = ? WHERE user_id = ?",
                (DAILY_LIMIT, user_id)
            )
            added = -1
        else:
            return False

        await db.execute(
            "INSERT INTO payments (charge_id, user_id, amount_stars, requests_added, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (charge_id, user_id, stars, added, str(date.today()))
        )
        await db.commit()
        return True

# ================== КЛАВИАТУРЫ ==================
def main_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="⚙️ Подбор режимов сварки", callback_data="modes")
    builder.button(text="🔩 Подбор электродов / проволоки", callback_data="materials")
    builder.button(text="🧮 Калькуляторы", callback_data="calculators")
    builder.button(text="📚 Справочник", callback_data="handbook")
    builder.button(text="📝 Экзамены по сварке", callback_data="exams")
    builder.button(text="⭐ Купить запросы", callback_data="premium")
    builder.button(text="ℹ️ Мой профиль", callback_data="profile")
    builder.adjust(1)
    return builder.as_markup()


def back_to_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ В главное меню", callback_data="main_menu")
    return builder.as_markup()


def exams_kb():
    builder = InlineKeyboardBuilder()
    for key, exam in EXAMS.items():
        builder.button(text=exam["title"], callback_data=key)
    builder.button(text="⬅️ В главное меню", callback_data="main_menu")
    builder.adjust(1)
    return builder.as_markup()


def answer_kb(answers, idx: int):
    builder = InlineKeyboardBuilder()
    for i, ans in enumerate(answers):
        builder.button(text=f"{chr(65+i)}. {ans}", callback_data=f"ans_{idx}_{i}")
    builder.adjust(1)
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
    builder.button(text="⬅️ Назад", callback_data="modes_process_back")
    builder.adjust(2)
    return builder.as_markup()


def material_kb(back="modes_process_back"):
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
    builder.button(text="⬅️ Назад", callback_data="modes_material_back")
    builder.adjust(2)
    return builder.as_markup()


def position_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="Нижнее (PA)", callback_data="pos_pa")
    builder.button(text="Горизонтальное (PC)", callback_data="pos_pc")
    builder.button(text="Вертикальное снизу-вверх (PF)", callback_data="pos_pf")
    builder.button(text="Вертикальное сверху-вниз (PG)", callback_data="pos_pg")
    builder.button(text="Потолочное (PE)", callback_data="pos_pe")
    builder.button(text="⬅️ Назад", callback_data="modes_thickness_back")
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


def premium_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="50 запросов — 80 ⭐", callback_data="buy_80")
    builder.button(text="150 запросов — 200 ⭐", callback_data="buy_200")
    builder.button(text="Безлимит 30 дней — 350 ⭐", callback_data="buy_350")
    builder.button(text="⬅️ В главное меню", callback_data="main_menu")
    builder.adjust(1)
    return builder.as_markup()

# ================== РЕКОМЕНДАЦИИ ==================
POS_NAMES = {
    "pos_pa": "Нижнее (PA)",
    "pos_pc": "Горизонтальное (PC)",
    "pos_pf": "Вертикальное снизу-вверх (PF)",
    "pos_pg": "Вертикальное сверху-вниз (PG)",
    "pos_pe": "Потолочное (PE)",
}
MAT_NAMES = {
    "mat_steel": "Чёрный металл",
    "mat_stainless": "Нержавеющая сталь",
    "mat_alu": "Алюминий",
}
TH_NAMES = {
    "th_1_2": "1–2 мм",
    "th_3_4": "3–4 мм",
    "th_5_6": "5–6 мм",
    "th_8_10": "8–10 мм",
    "th_12": "12+ мм",
}


def get_recommendation(process: str, material: str, thickness: str, position: str, tungsten: Optional[str] = None) -> str:
    pos = POS_NAMES.get(position, "—")
    mat = MAT_NAMES.get(material, "—")
    th = TH_NAMES.get(thickness, "—")

    if process == "proc_mma":
        return _rec_mma(material, thickness, position, pos, mat, th)
    if process == "proc_mig":
        return _rec_mig(material, thickness, position, pos, mat, th)
    if process == "proc_tig":
        return _rec_tig(material, thickness, position, pos, mat, th, tungsten)
    return "<b>Неизвестный процесс.</b>"


def _rec_mma(material, thickness, position, pos, mat, th):
    if material == "mat_steel":
        currents = {
            "th_1_2": {"pos_pa": "50–70 А", "pos_pc": "45–65 А", "pos_pf": "40–55 А", "pos_pg": "40–55 А", "pos_pe": "35–50 А"},
            "th_3_4": {"pos_pa": "100–130 А", "pos_pc": "95–120 А", "pos_pf": "90–115 А", "pos_pg": "85–110 А", "pos_pe": "80–105 А"},
            "th_5_6": {"pos_pa": "140–180 А", "pos_pc": "135–170 А", "pos_pf": "125–155 А", "pos_pg": "120–150 А", "pos_pe": "115–145 А"},
            "th_8_10": {"pos_pa": "180–230 А", "pos_pc": "170–220 А", "pos_pf": "160–200 А", "pos_pg": "155–195 А", "pos_pe": "150–190 А"},
            "th_12": {"pos_pa": "180–230 А", "pos_pc": "170–220 А", "pos_pf": "160–200 А", "pos_pg": "155–195 А", "pos_pe": "150–190 А"},
        }
        current = currents.get(thickness, {}).get(position, "—")
        electrode = {
            "th_1_2": "Ø 2.0–2.5 мм (МР-3 / АНО-21)",
            "th_3_4": "Ø 3.0 мм (МР-3 / АНО-21)",
            "th_5_6": "Ø 3.2–4.0 мм (МР-3 / УОНИ 13/55)",
            "th_8_10": "Ø 4.0 мм (УОНИ 13/55)",
            "th_12": "Ø 4.0–5.0 мм (УОНИ 13/55)",
        }.get(thickness, "—")
        polarity = "Обратная (DC+) для УОНИ; рутиловые — AC/DC"
        return (
            f"<b>ММА · {mat} · {th} · {pos}</b>\n\n"
            f"• Ток: <b>{current}</b>\n"
            f"• Электрод: {electrode}\n"
            f"• Полярность: {polarity}\n"
            f"• Прокалка УОНИ: 200–250 °C, 1–2 ч\n"
            f"• Дуга: короткая, ≈ диаметр электрода"
        )
    if material == "mat_stainless":
        return (
            f"<b>ММА · {mat} · {th} · {pos}</b>\n\n"
            f"• Электрод: <b>ЦЛ-11 / ОЗЛ-8</b> (Ø 2.5–3.2 мм)\n"
            f"• Ток: <b>70–110 А</b> (ниже, чем для стали — меньше тепловложения)\n"
            f"• Полярность: обратная (DC+)\n"
            f"• Важно: минимальная погонная энергия, без поперечных колебаний\n"
            f"• Зачистка шва и околошовной зоны до блеска"
        )
    if material == "mat_alu":
        return (
            f"<b>ММА · {mat} · {th} · {pos}</b>\n\n"
            f"• ММА для алюминия — <b>крайне не рекомендуется</b>\n"
            f"• Лучше: TIG (AC) или MIG (импульсный)\n"
            f"• Если иначе никак: электроды ОЗА-1/ОЗА-2, обратная полярность, ток 80–120 А\n"
            f"• Обязательна зачистка оксидной плёнки щёткой по нерж."
        )
    return f"<b>ММА · {pos}</b>\n\nНет данных для выбранного металла."


def _rec_mig(material, thickness, position, pos, mat, th):
    if material == "mat_steel":
        wire = {
            "th_1_2": "Ø 0.8 мм, Св-08Г2С",
            "th_3_4": "Ø 0.8–1.0 мм, Св-08Г2С",
            "th_5_6": "Ø 1.0–1.2 мм, Св-08Г2С",
            "th_8_10": "Ø 1.2 мм, Св-08Г2С",
            "th_12": "Ø 1.2–1.6 мм, Св-08Г2С",
        }.get(thickness, "—")
        current = {
            "th_1_2": "60–100 А", "th_3_4": "120–160 А", "th_5_6": "160–220 А",
            "th_8_10": "220–280 А", "th_12": "260–320 А",
        }.get(thickness, "—")
        voltage = {
            "th_1_2": "16–18 В", "th_3_4": "18–20 В", "th_5_6": "20–24 В",
            "th_8_10": "24–28 В", "th_12": "26–30 В",
        }.get(thickness, "—")
        gas = "Ar + 18–20% CO₂ (или 100% CO₂ — дешевле, но больше брызг)"
        return (
            f"<b>MIG/MAG · {mat} · {th} · {pos}</b>\n\n"
            f"• Проволока: <b>{wire}</b>\n"
            f"• Ток: <b>{current}</b>\n"
            f"• Напряжение: <b>{voltage}</b>\n"
            f"• Газ: {gas}, 10–15 л/мин\n"
            f"• Полярность: обратная (DC+, плюс на горелке)\n"
            f"• Вылет: 10–15 мм\n"
            f"• Скорость подачи подбирается по звуку (ровное «жужжание»)"
        )
    if material == "mat_stainless":
        return (
            f"<b>MIG/MAG · {mat} · {th} · {pos}</b>\n\n"
            f"• Проволока: <b>ER308L / Св-06Х19Н9Т</b> (Ø 0.8–1.0 мм)\n"
            f"• Газ: <b>Ar + 2–3% CO₂</b> (или Ar + 2% O₂) — не чистый CO₂!\n"
            f"• Ток: 90–150 А\n"
            f"• Напряжение: 17–22 В\n"
            f"• Полярность: обратная (DC+)\n"
            f"• Короткие валики, охлаждение между проходами\n"
            f"• Поддув аргона с обратной стороны"
        )
    if material == "mat_alu":
        return (
            f"<b>MIG/MAG · {mat} · {th} · {pos}</b>\n\n"
            f"• Проволока: <b>ER4043 или ER5356</b> (Ø 1.0–1.2 мм)\n"
            f"• Газ: <b>чистый аргон</b>, 14–18 л/мин\n"
            f"• Режим: <b>импульсный</b> (обязательно)\n"
            f"• Ток: 120–200 А\n"
            f"• Полярность: обратная (DC+)\n"
            f"• Зачистка оксида щёткой по нерж. перед сваркой\n"
            f"• Пистолет вести «толкая» (push), угол 10–15°"
        )
    return f"<b>MIG/MAG · {pos}</b>\n\nНет данных."


def _rec_tig(material, thickness, position, pos, mat, th, tungsten):
    tung_name = (tungsten or "tung_2.4").replace("tung_", "Ø ") + " мм"
    if material == "mat_steel":
        current = {
            "th_1_2": "60–90 А", "th_3_4": "90–130 А", "th_5_6": "130–170 А",
            "th_8_10": "160–200 А", "th_12": "180–230 А",
        }.get(thickness, "—")
        return (
            f"<b>TIG · {mat} · {th} · {pos}</b>\n\n"
            f"• Вольфрам: <b>{tung_name}</b> (WT-20 / WC-20)\n"
            f"• Ток: <b>{current}</b>, DC− (прямая полярность)\n"
            f"• Газ: аргон, 6–10 л/мин\n"
            f"• Присадка: Св-08Г2С / ER70S-6\n"
            f"• Заточка вольфрама: 20–30°"
        )
    if material == "mat_stainless":
        current = {
            "th_1_2": "50–80 А", "th_3_4": "80–110 А", "th_5_6": "110–140 А",
            "th_8_10": "130–170 А", "th_12": "150–190 А",
        }.get(thickness, "—")
        return (
            f"<b>TIG · {mat} · {th} · {pos}</b>\n\n"
            f"• Вольфрам: <b>{tung_name}</b> (WC-20)\n"
            f"• Ток: <b>{current}</b>, DC−\n"
            f"• Газ: аргон, 8–12 л/мин + поддув с обратной стороны\n"
            f"• Присадка: ER308L / ER316L\n"
            f"• Минимальное тепловложение, без колебаний"
        )
    if material == "mat_alu":
        current = {
            "th_1_2": "70–110 А", "th_3_4": "110–150 А", "th_5_6": "150–200 А",
            "th_8_10": "190–240 А", "th_12": "220–280 А",
        }.get(thickness, "—")
        return (
            f"<b>TIG · {mat} · {th} · {pos}</b>\n\n"
            f"• Вольфрам: <b>{tung_name}</b> (WZ-8 / лантанированный)\n"
            f"• Ток: <b>{current}</b>, <b>AC</b> (переменный)\n"
            f"• Баланс AC: 30–35% DCEN\n"
            f"• Газ: аргон, 10–14 л/мин\n"
            f"• Присадка: ER4043 / ER5356\n"
            f"• Зачистка оксида + шарик на конце вольфрама"
        )
    return f"<b>TIG · {pos}</b>\n\nНет данных."


def get_materials_recommendation(process: str, material: str) -> str:
    if process == "proc_mma":
        if material == "mat_steel":
            return (
                "<b>Электроды для ММА · чёрный металл</b>\n\n"
                "• <b>МР-3 / АНО-21</b> — рутиловые, универсальные, AC/DC, лёгкий поджиг\n"
                "• <b>УОНИ 13/55</b> — основные, DC+ (обратная), прокалка 200–250 °C\n"
                "• <b>АНО-4</b> — рутиловые, для тонкого металла\n\n"
                "Толщина → диаметр:\n"
                "• 1–2 мм → Ø 2.0–2.5\n"
                "• 3–4 мм → Ø 3.0\n"
                "• 5–6 мм → Ø 3.2–4.0\n"
                "• 8+ мм → Ø 4.0–5.0"
            )
        if material == "mat_stainless":
            return (
                "<b>Электроды для ММА · нержавейка</b>\n\n"
                "• <b>ЦЛ-11</b> — для 12Х18Н10Т, DC+\n"
                "• <b>ОЗЛ-8</b> — для нержавейки, стойкая к МКК\n"
                "• <b>ОЗЛ-6</b> — для жаропрочных\n\n"
                "Ток ниже на 10–20%, чем для стали. Минимальные колебания."
            )
        if material == "mat_alu":
            return (
                "<b>Электроды для ММА · алюминий</b>\n\n"
                "• <b>ОЗА-1 / ОЗА-2</b> — специальные для алюминия\n"
                "• Полярность: обратная (DC+)\n"
                "• ММА для алюминия — крайний вариант. Лучше TIG/MIG."
            )
    if process == "proc_mig":
        if material == "mat_steel":
            return (
                "<b>Проволока MIG/MAG · чёрный металл</b>\n\n"
                "• <b>Св-08Г2С</b> — универсальная для углеродистых сталей\n"
                "• <b>ER70S-6</b> — аналог, омеднённая\n"
                "• Газ: Ar + 18–20% CO₂ или 100% CO₂\n\n"
                "Ø проволоки: 0.8 мм (1–3 мм), 1.0–1.2 мм (3–10 мм), 1.2–1.6 мм (10+ мм)"
            )
        if material == "mat_stainless":
            return (
                "<b>Проволока MIG/MAG · нержавейка</b>\n\n"
                "• <b>ER308L</b> — для 304/12Х18Н10Т\n"
                "• <b>ER316L</b> — для 316/10Х17Н13М2\n"
                "• Газ: Ar + 2–3% CO₂ (не чистый CO₂!)\n"
                "• Режим: короткие валики, охлаждение"
            )
        if material == "mat_alu":
            return (
                "<b>Проволока MIG/MAG · алюминий</b>\n\n"
                "• <b>ER4043 (AlSi5)</b> — универсальная, мягче\n"
                "• <b>ER5356 (AlMg5)</b> — прочнее, для конструкций\n"
                "• Газ: чистый аргон\n"
                "• Режим: импульсный, пистолет «толкая»"
            )
    if process == "proc_tig":
        if material == "mat_steel":
            return (
                "<b>TIG · чёрный металл</b>\n\n"
                "• Вольфрам: <b>WT-20 (красный)</b> или WC-20\n"
                "• Присадка: <b>Св-08Г2С / ER70S-6</b>\n"
                "• Ток: DC−, заточка 20–30°\n"
                "• Газ: аргон 6–10 л/мин"
            )
        if material == "mat_stainless":
            return (
                "<b>TIG · нержавейка</b>\n\n"
                "• Вольфрам: <b>WC-20</b> (лантанированный)\n"
                "• Присадка: <b>ER308L / ER316L</b>\n"
                "• Ток: DC−, минимальное тепловложение\n"
                "• Обязателен поддув аргона с обратной стороны"
            )
        if material == "mat_alu":
            return (
                "<b>TIG · алюминий</b>\n\n"
                "• Вольфрам: <b>WZ-8 (зелёный)</b> или лантанированный\n"
                "• Присадка: <b>ER4043 / ER5356</b>\n"
                "• Ток: <b>AC</b>, баланс 30–35% DCEN\n"
                "• Зачистка оксида перед сваркой обязательна"
            )
    return "<b>Нет данных для выбранной комбинации.</b>"

# ================== СПРАВОЧНИК ==================
HANDBOOK = {
    "hb_electrodes": "<b>Электроды ММА</b>\n\n• МР-3 / АНО-21 — рутиловые\n• УОНИ 13/55 — основные\n• ЦЛ-11 — нержавейка\n• ОЗА-1 — алюминий",
    "hb_wire": "<b>Проволока</b>\n\n• Св-08Г2С — сталь\n• ER4043 / ER5356 — алюминий\n• ER308L / ER316L — нержавейка",
    "hb_gas": "<b>Газы</b>\n\n• CO₂ — активный, дешёвый, больше брызг\n• Ar + 18–20% CO₂ — универсальный для стали\n• Чистый Ar — TIG и алюминий MIG\n• Ar + 2–3% CO₂ — нержавейка MIG",
    "hb_steels": "<b>Марки</b>\n\n• Ст3, 09Г2С — углеродистые/низколегированные\n• 12Х18Н10Т — нержавейка (аналог 304)\n• 10Х17Н13М2 — нержавейка (аналог 316)\n• АМг, АД31 — алюминиевые сплавы",
}

# ================== ХЕЛПЕРЫ ==================
async def safe_edit(message: Message, text: str, reply_markup=None):
    try:
        await message.edit_text(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            logging.warning(f"edit_text failed: {e}")

# ================== ОБРАБОТЧИКИ ==================
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await add_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    left = await get_free_requests(message.from_user.id)
    await message.answer(
        f"<b>Привет, {message.from_user.first_name}!</b>\n\n"
        f"Я — <b>Помощник сварщика</b> 🛠\n\n"
        f"Доступно запросов сегодня: <b>{left}</b> из {DAILY_LIMIT}.",
        reply_markup=main_menu(), parse_mode=ParseMode.HTML
    )


@dp.callback_query(F.data == "main_menu")
async def go_main_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await safe_edit(callback.message, "<b>Главное меню</b>\n\nВыбери раздел:", main_menu())
    await callback.answer()


@dp.callback_query(F.data == "profile")
async def show_profile(callback: CallbackQuery):
    left = await get_free_requests(callback.from_user.id)
    best = await get_best_exam_result(callback.from_user.id, "exam_base")
    best_line = f"\nЛучший результат (Основы): <b>{best}%</b>" if best is not None else ""
    await safe_edit(
        callback.message,
        f"<b>Профиль</b>\n\nОсталось запросов: <b>{left}</b> из {DAILY_LIMIT}{best_line}",
        back_to_menu()
    )
    await callback.answer()


@dp.callback_query(F.data == "premium")
async def premium_info(callback: CallbackQuery):
    await safe_edit(
        callback.message,
        "<b>⭐ Расширенный доступ</b>\n\n"
        "Выбери пакет. Оплата в Telegram Stars:\n\n"
        "• 50 запросов — 80 ⭐\n"
        "• 150 запросов — 200 ⭐\n"
        "• Безлимит 30 дней — 350 ⭐",
        premium_kb()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("buy_"))
async def send_stars_invoice(callback: CallbackQuery):
    stars = int(callback.data.split("_")[1])
    offers = {
        80: ("50 запросов", "Пакет на 50 дополнительных запросов к боту."),
        200: ("150 запросов", "Пакет на 150 дополнительных запросов к боту."),
        350: ("Безлимит 30 дней", "Неограниченный доступ к боту на 30 дней."),
    }
    title, description = offers.get(stars, (None, None))
    if not title:
        await callback.answer()
        return

    try:
        await bot.send_invoice(
            chat_id=callback.from_user.id,
            title=title,
            description=description,
            payload=f"stars_{stars}_{callback.from_user.id}",
            currency="XTR",
            prices=[LabeledPrice(label=title, amount=stars)],
            provider_token="",
        )
        await callback.answer()
    except Exception as e:
        logging.error(f"Invoice error: {e}")
        await callback.answer("Не удалось создать счёт. Попробуй позже.", show_alert=True)


@dp.pre_checkout_query()
async def process_pre_checkout(pre_checkout_q: PreCheckoutQuery):
    await pre_checkout_q.answer(ok=True)


@dp.message(F.successful_payment)
async def process_successful_payment(message: Message):
    payment = message.successful_payment
    stars = payment.total_amount
    charge_id = payment.telegram_payment_charge_id
    user_id = message.from_user.id

    added = await add_purchased_requests(user_id, stars, charge_id)

    if added:
        if stars == 350:
            await message.answer(
                "✅ Оплата прошла! Безлимит активирован на 30 дней.",
                parse_mode=ParseMode.HTML
            )
        else:
            left = await get_free_requests(user_id)
            await message.answer(
                f"✅ Оплата прошла! Начислено запросов.\n\n"
                f"Текущий баланс: <b>{left}</b>",
                parse_mode=ParseMode.HTML
            )
    else:
        await message.answer("✅ Этот платёж уже был учтён. Спасибо!")

# ===== ЭКЗАМЕНЫ =====
@dp.callback_query(F.data == "exams")
async def start_exams(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ExamState.choosing)
    await safe_edit(
        callback.message,
        "<b>📝 Экзамены по сварке</b>\n\nВыбери тему (по 15 вопросов):",
        exams_kb()
    )
    await callback.answer()


@dp.callback_query(ExamState.choosing, F.data.in_(EXAMS.keys()))
async def start_exam(callback: CallbackQuery, state: FSMContext):
    exam_id = callback.data
    exam = EXAMS[exam_id]
    questions = deepcopy(exam["questions"])
    random.shuffle(questions)
    prepared = []
    for q in questions:
        answers = q["a"][:]
        correct_text = answers[q["correct"]]
        random.shuffle(answers)
        new_correct = answers.index(correct_text)
        prepared.append({"q": q["q"], "a": answers, "correct": new_correct})
    await state.set_state(ExamState.in_progress)
    await state.update_data(
        exam_id=exam_id,
        questions=prepared,
        current=0,
        correct=0,
        total=len(prepared)
    )
    await send_question(callback.message, state)
    await callback.answer()


async def send_question(message: Message, state: FSMContext):
    data = await state.get_data()
    idx = data["current"]
    questions = data["questions"]
    if idx >= len(questions):
        correct = data["correct"]
        total = data["total"]
        percent = int(correct / total * 100) if total else 0
        exam_id = data.get("exam_id", "")
        await save_exam_result(message.chat.id, exam_id, correct, total, percent)
        best = await get_best_exam_result(message.chat.id, exam_id)
        mistakes = total - correct
        text = (
            f"<b>Экзамен завершён!</b>\n\n"
            f"Правильных: <b>{correct}</b> из {total}\n"
            f"Ошибок: <b>{mistakes}</b>\n"
            f"Результат: <b>{percent}%</b>\n"
        )
        if best is not None:
            text += f"Лучший результат: <b>{best}%</b>\n\n"
        if percent >= 85:
            text += "Отличный результат! 💪"
        elif percent >= 70:
            text += "Хорошо, но есть что подтянуть."
        else:
            text += "Стоит повторить материал."
        await safe_edit(message, text, back_to_menu())
        await state.clear()
        return
    q = questions[idx]
    text = f"<b>Вопрос {idx+1} из {len(questions)}</b>\n\n{q['q']}"
    await safe_edit(message, text, answer_kb(q["a"], idx))


@dp.callback_query(ExamState.in_progress, F.data.startswith("ans_"))
async def process_answer(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    if len(parts) != 3:
        await callback.answer()
        return
    q_idx = int(parts[1])
    chosen = int(parts[2])
    data = await state.get_data()
    current = data["current"]
    if q_idx != current:
        await callback.answer("Этот вопрос уже неактуален.", show_alert=False)
        return
    q = data["questions"][current]
    if chosen == q["correct"]:
        await state.update_data(correct=data["correct"] + 1)
        await callback.answer("✅ Верно!")
    else:
        correct_text = q["a"][q["correct"]]
        await callback.answer(f"❌ Неверно. Правильно: {correct_text}", show_alert=True)
    await state.update_data(current=current + 1)
    await send_question(callback.message, state)

# ===== ПОДБОР РЕЖИМОВ =====
@dp.callback_query(F.data == "modes")
async def start_modes(callback: CallbackQuery, state: FSMContext):
    await state.set_state(WeldModes.process)
    await safe_edit(
        callback.message,
        "<b>⚙️ Подбор режимов</b>\n\nВыбери вид сварки:",
        process_kb()
    )
    await callback.answer()


@dp.callback_query(F.data == "modes_process_back")
async def modes_process_back(callback: CallbackQuery, state: FSMContext):
    await state.set_state(WeldModes.process)
    await safe_edit(callback.message, "<b>Выбери вид сварки:</b>", process_kb())
    await callback.answer()


@dp.callback_query(WeldModes.process, F.data.startswith("proc_"))
async def modes_process(callback: CallbackQuery, state: FSMContext):
    process = callback.data
    await state.update_data(process=process)
    if process == "proc_tig":
        await state.set_state(WeldModes.tungsten)
        await safe_edit(callback.message, "<b>Выбери диаметр вольфрама:</b>", tungsten_kb())
    else:
        await state.set_state(WeldModes.material)
        await safe_edit(callback.message, "<b>Выбери металл:</b>", material_kb())
    await callback.answer()


@dp.callback_query(WeldModes.tungsten, F.data.startswith("tung_"))
async def modes_tungsten(callback: CallbackQuery, state: FSMContext):
    await state.update_data(tungsten=callback.data)
    await state.set_state(WeldModes.material)
    await safe_edit(callback.message, "<b>Выбери металл:</b>", material_kb())
    await callback.answer()


@dp.callback_query(F.data == "modes_material_back")
async def modes_material_back(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if data.get("process") == "proc_tig":
        await state.set_state(WeldModes.tungsten)
        await safe_edit(callback.message, "<b>Выбери диаметр вольфрама:</b>", tungsten_kb())
    else:
        await state.set_state(WeldModes.process)
        await safe_edit(callback.message, "<b>Выбери вид сварки:</b>", process_kb())
    await callback.answer()


@dp.callback_query(WeldModes.material, F.data.startswith("mat_"))
async def modes_material(callback: CallbackQuery, state: FSMContext):
    await state.update_data(material=callback.data)
    await state.set_state(WeldModes.thickness)
    await safe_edit(callback.message, "<b>Выбери толщину:</b>", thickness_kb())
    await callback.answer()


@dp.callback_query(F.data == "modes_thickness_back")
async def modes_thickness_back(callback: CallbackQuery, state: FSMContext):
    await state.set_state(WeldModes.material)
    await safe_edit(callback.message, "<b>Выбери металл:</b>", material_kb())
    await callback.answer()


@dp.callback_query(WeldModes.thickness, F.data.startswith("th_"))
async def modes_thickness(callback: CallbackQuery, state: FSMContext):
    await state.update_data(thickness=callback.data)
    await state.set_state(WeldModes.position)
    await safe_edit(callback.message, "<b>Выбери положение:</b>", position_kb())
    await callback.answer()


@dp.callback_query(WeldModes.position, F.data.startswith("pos_"))
async def modes_position(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    ok = await try_decrease_requests(callback.from_user.id)
    if not ok:
        await safe_edit(callback.message, "Лимит запросов исчерпан на сегодня.", back_to_menu())
        await state.clear()
        await callback.answer()
        return
    rec = get_recommendation(
        data.get("process"), data.get("material"),
        data.get("thickness"), callback.data, data.get("tungsten")
    )
    left = await get_free_requests(callback.from_user.id)
    await safe_edit(callback.message, rec + f"\n\n<i>Осталось запросов: {left}</i>", back_to_menu())
    await state.clear()
    await callback.answer()

# ===== ПОДБОР МАТЕРИАЛОВ =====
@dp.callback_query(F.data == "materials")
async def start_materials(callback: CallbackQuery, state: FSMContext):
    await state.set_state(MaterialsSelect.process)
    await safe_edit(
        callback.message,
        "<b>🔩 Подбор материалов</b>\n\nВыбери вид сварки:",
        process_kb("main_menu")
    )
    await callback.answer()


@dp.callback_query(MaterialsSelect.process, F.data.startswith("proc_"))
async def materials_process(callback: CallbackQuery, state: FSMContext):
    await state.update_data(process=callback.data)
    await state.set_state(MaterialsSelect.material)
    await safe_edit(callback.message, "<b>Выбери металл:</b>", material_kb("materials"))
    await callback.answer()


@dp.callback_query(MaterialsSelect.material, F.data.startswith("mat_"))
async def materials_material(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    ok = await try_decrease_requests(callback.from_user.id)
    if not ok:
        await safe_edit(callback.message, "Лимит запросов исчерпан на сегодня.", back_to_menu())
        await state.clear()
        await callback.answer()
        return
    rec = get_materials_recommendation(data["process"], callback.data)
    left = await get_free_requests(callback.from_user.id)
    await safe_edit(callback.message, rec + f"\n\n<i>Осталось запросов: {left}</i>", back_to_menu())
    await state.clear()
    await callback.answer()

# ===== КАЛЬКУЛЯТОРЫ =====
@dp.callback_query(F.data == "calculators")
async def start_calculators(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await safe_edit(
        callback.message,
        "<b>🧮 Калькуляторы</b>\n\nВыбери расчёт:",
        calculators_kb()
    )
    await callback.answer()


CALC_TEXTS = {
    "calc_electrode": ("Расход электродов", "длина_шва_мм диаметр_мм", "1500 3.0"),
    "calc_wire": ("Расход проволоки", "длина_шва_мм катет_мм", "2000 5"),
    "calc_gas_flow": ("Расход газа (ротаметр)", "время_мин расход_л/мин", "40 12"),
    "calc_gas_pressure": ("Расход газа (манометр)", "объём_л давление_начало давление_конец", "40 150 50"),
}


@dp.callback_query(F.data.in_(CALC_TEXTS.keys()))
async def start_calc(callback: CallbackQuery, state: FSMContext):
    await state.set_state(Calculator.waiting_data)
    await state.update_data(calc_type=callback.data)
    title, fmt, example = CALC_TEXTS[callback.data]
    await safe_edit(
        callback.message,
        f"<b>{title}</b>\n\nФормат: <code>{fmt}</code>\n\nПример: <code>{example}</code>",
        back_to_menu()
    )
    await callback.answer()


@dp.message(Calculator.waiting_data)
async def process_calc(message: Message, state: FSMContext):
    data = await state.get_data()
    calc_type = data.get("calc_type")
    ok = await try_decrease_requests(message.from_user.id)
    if not ok:
        await message.answer("Лимит запросов исчерпан на сегодня.", reply_markup=back_to_menu())
        await state.clear()
        return
    try:
        parts = [float(x.replace(",", ".")) for x in message.text.strip().split()]
        if calc_type == "calc_electrode" and len(parts) == 2:
            length_mm, diameter = parts
            if diameter <= 2.5:
                k = 0.035
            elif diameter <= 3.25:
                k = 0.055
            else:
                k = 0.08
            kg = (length_mm / 1000) * k
            text = f"<b>Расход электродов</b>\n\n{length_mm:.0f} мм, Ø {diameter}\n\nРасход: <b>{kg:.2f} кг</b>"
        elif calc_type == "calc_wire" and len(parts) == 2:
            length_mm, leg = parts
            kg = (length_mm * (leg * leg / 2) / 1000) * 0.00785 * 1.25
            text = f"<b>Расход проволоки</b>\n\n{length_mm:.0f} мм, катет {leg}\n\nРасход: <b>{kg:.2f} кг</b>"
        elif calc_type == "calc_gas_flow" and len(parts) == 2:
            minutes, flow = parts
            text = f"<b>Расход газа</b>\n\n{minutes:.0f} мин × {flow} л/мин = <b>{minutes*flow:.0f} л</b>"
        elif calc_type == "calc_gas_pressure" and len(parts) == 3:
            volume, p1, p2 = parts
            text = f"<b>Расход газа</b>\n\n{volume:.0f} л × ({p1:.0f}−{p2:.0f}) = <b>{volume*(p1-p2):.0f} л</b>"
        else:
            await message.answer(
                "Неверный формат. Попробуй ещё раз или вернись в меню.",
                reply_markup=back_to_menu()
            )
            return
        left = await get_free_requests(message.from_user.id)
        await message.answer(text + f"\n\n<i>Осталось: {left}</i>", reply_markup=back_to_menu())
        await state.clear()
    except (ValueError, IndexError):
        await message.answer(
            "Не удалось разобрать числа. Проверь формат и попробуй снова.",
            reply_markup=back_to_menu()
        )

# ===== СПРАВОЧНИК =====
@dp.callback_query(F.data == "handbook")
async def start_handbook(callback: CallbackQuery):
    await safe_edit(
        callback.message,
        "<b>📚 Справочник</b>\n\nВыбери раздел:",
        handbook_kb()
    )
    await callback.answer()


@dp.callback_query(F.data.in_(HANDBOOK.keys()))
async def show_handbook(callback: CallbackQuery):
    await safe_edit(callback.message, HANDBOOK[callback.data], back_to_menu())
    await callback.answer()

# ================== ЗАПУСК ==================
async def main():
    await init_db()
    print("Бот «Помощник сварщика» запущен!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
