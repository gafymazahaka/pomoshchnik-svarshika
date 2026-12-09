import asyncio
import logging
import random
from datetime import date
from copy import deepcopy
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
            {"q": "Какой род тока чаще всего используется при ручной дуговой сварке покрытыми электродами?", "a": ["Постоянный", "Переменный", "Импульсный", "Высокочастотный"], "correct": 0},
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

def answer_kb(answers):
    builder = InlineKeyboardBuilder()
    for i, ans in enumerate(answers):
        builder.button(text=f"{chr(65+i)}. {ans}", callback_data=f"ans_{i}")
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

# ================== РЕКОМЕНДАЦИИ (упрощённо) ==================
def get_recommendation(process, material, thickness, position, tungsten=None):
    pos_names = {"pos_pa": "Нижнее (PA)", "pos_pc": "Горизонтальное (PC)", "pos_pf": "Вертикальное снизу-вверх (PF)", "pos_pg": "Вертикальное сверху-вниз (PG)", "pos_pe": "Потолочное (PE)"}
    pos = pos_names.get(position, "")
    if process == "proc_mma" and material == "mat_steel":
        currents = {
            "th_1_2": {"pos_pa": "50–70 А", "pos_pc": "45–65 А", "pos_pf": "40–55 А", "pos_pg": "40–55 А", "pos_pe": "35–50 А"},
            "th_3_4": {"pos_pa": "100–130 А", "pos_pc": "95–120 А", "pos_pf": "90–115 А", "pos_pg": "85–110 А", "pos_pe": "80–105 А"},
            "th_5_6": {"pos_pa": "140–180 А", "pos_pc": "135–170 А", "pos_pf": "125–155 А", "pos_pg": "120–150 А", "pos_pe": "115–145 А"},
            "th_8_10": {"pos_pa": "180–230 А", "pos_pc": "170–220 А", "pos_pf": "160–200 А", "pos_pg": "155–195 А", "pos_pe": "150–190 А"},
            "th_12": {"pos_pa": "180–230 А", "pos_pc": "170–220 А", "pos_pf": "160–200 А", "pos_pg": "155–195 А", "pos_pe": "150–190 А"},
        }
        current = currents.get(thickness, {}).get(position, "—")
        return f"<b>ММА · Чёрный металл · {pos}</b>\n\n• Ток: <b>{current}</b>\n• Полярность: обратная"
    if process == "proc_tig":
        tung_name = (tungsten or "tung_2.4").replace("tung_", "Ø ") + " мм"
        return f"<b>TIG · {pos}</b>\n\n• Вольфрам: <b>{tung_name}</b>\n• Газ: Аргон"
    return f"<b>Рекомендация · {pos}</b>"

def get_materials_recommendation(process, material):
    return "Рекомендации по материалам."

HANDBOOK = {
    "hb_electrodes": "<b>Электроды ММА</b>\n\n• МР-3 / АНО-21 — рутиловые\n• УОНИ 13/55 — основные\n• ЦЛ-11 — нержавейка",
    "hb_wire": "<b>Проволока</b>\n\n• Св-08Г2С — сталь\n• ER4043 / ER5356 — алюминий",
    "hb_gas": "<b>Газы</b>\n\n• CO₂, Ar+CO₂, чистый Аргон",
    "hb_steels": "<b>Марки</b>\n\n• Ст3, 09Г2С, 12Х18Н10Т, АМг"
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
    await callback.message.edit_text("<b>⭐ Расширенный доступ</b>\n\n• 50 запросов — 80 Stars\n• 150 запросов — 200 Stars\n• Безлимит 30 дней — 350 Stars", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
    await callback.answer()

# ===== ЭКЗАМЕНЫ =====
@dp.callback_query(F.data == "exams")
async def start_exams(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ExamState.choosing)
    await callback.message.edit_text("<b>📝 Экзамены по сварке</b>\n\nВыбери тему (по 15 вопросов):", reply_markup=exams_kb(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data.in_(EXAMS.keys()))
async def start_exam(callback: CallbackQuery, state: FSMContext):
    exam_id = callback.data
    exam = EXAMS[exam_id]
    
    # Глубокая копия и перемешивание вопросов + ответов
    questions = deepcopy(exam["questions"])
    random.shuffle(questions)
    
    prepared = []
    for q in questions:
        answers = q["a"][:]
        correct_text = answers[q["correct"]]
        random.shuffle(answers)
        new_correct = answers.index(correct_text)
        prepared.append({
            "q": q["q"],
            "a": answers,
            "correct": new_correct
        })
    
    await state.set_state(ExamState.in_progress)
    await state.update_data(questions=prepared, current=0, correct=0, total=len(prepared))
    
    await send_question(callback.message, state)
    await callback.answer()

async def send_question(message, state: FSMContext):
    data = await state.get_data()
    idx = data["current"]
    questions = data["questions"]
    
    if idx >= len(questions):
        correct = data["correct"]
        total = data["total"]
        mistakes = total - correct
        percent = int(correct / total * 100) if total > 0 else 0
        
        text = (
            f"<b>Экзамен завершён!</b>\n\n"
            f"Правильных ответов: <b>{correct}</b> из {total}\n"
            f"Ошибок: <b>{mistakes}</b>\n"
            f"Результат: <b>{percent}%</b>\n\n"
        )
        if percent >= 85:
            text += "Отличный результат! 💪"
        elif percent >= 70:
            text += "Хорошо, но есть что подтянуть."
        else:
            text += "Стоит повторить материал."
        
        await message.edit_text(text, reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
        await state.clear()
        return
    
    q = questions[idx]
    text = f"<b>Вопрос {idx+1} из {len(questions)}</b>\n\n{q['q']}"
    await message.edit_text(text, reply_markup=answer_kb(q["a"]), parse_mode=ParseMode.HTML)

@dp.callback_query(ExamState.in_progress, F.data.startswith("ans_"))
async def process_answer(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    idx = data["current"]
    questions = data["questions"]
    q = questions[idx]
    
    chosen = int(callback.data.split("_")[1])
    if chosen == q["correct"]:
        await state.update_data(correct=data["correct"] + 1)
    
    await state.update_data(current=idx + 1)
    await send_question(callback.message, state)
    await callback.answer()

# ===== ОСТАЛЬНЫЕ РАЗДЕЛЫ =====
@dp.callback_query(F.data == "modes")
async def start_modes(callback: CallbackQuery, state: FSMContext):
    await state.set_state(WeldModes.process)
    await callback.message.edit_text("<b>⚙️ Подбор режимов</b>\n\nВыбери вид сварки:", reply_markup=process_kb(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(WeldModes.process, F.data.startswith("proc_"))
async def modes_process(callback: CallbackQuery, state: FSMContext):
    process = callback.data
    await state.update_data(process=process)
    if process == "proc_tig":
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
    rec = get_recommendation(data.get("process"), data.get("material"), data.get("thickness"), callback.data, data.get("tungsten"))
    left = await get_free_requests(callback.from_user.id)
    await callback.message.edit_text(rec + f"\n\n<i>Осталось запросов: {left}</i>", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
    await state.clear()
    await callback.answer()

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
        "calc_electrode": ("Расход электродов", "длина_шва_мм диаметр_мм", "1500 3.0"),
        "calc_wire": ("Расход проволоки", "длина_шва_мм катет_мм", "2000 5"),
        "calc_gas_flow": ("Расход газа (ротаметр)", "время_мин расход_л/мин", "40 12"),
        "calc_gas_pressure": ("Расход газа (манометр)", "объём_л давление_начало давление_конец", "40 150 50"),
    }
    title, fmt, example = texts[callback.data]
    await callback.message.edit_text(f"<b>{title}</b>\n\nФормат: <code>{fmt}</code>\n\nПример: <code>{example}</code>", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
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
            kg = (length_mm / 1000) * (0.035 if diameter <= 2.5 else 0.055 if diameter <= 3.25 else 0.08)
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
            text = f"<b>Расход газа</b>\n\n{volume:.0f} л × ({p1:.0f}-{p2:.0f}) = <b>{volume*(p1-p2):.0f} л</b>"
        else:
            await message.answer("Неверный формат.", reply_markup=back_to_menu())
            return
        await decrease_requests(message.from_user.id)
        left = await get_free_requests(message.from_user.id)
        await message.answer(text + f"\n\n<i>Осталось: {left}</i>", reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
        await state.clear()
    except:
        await message.answer("Ошибка в данных.", reply_markup=back_to_menu())

@dp.callback_query(F.data == "handbook")
async def start_handbook(callback: CallbackQuery):
    await callback.message.edit_text("<b>📚 Справочник</b>\n\nВыбери раздел:", reply_markup=handbook_kb(), parse_mode=ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data.in_(HANDBOOK.keys()))
async def show_handbook(callback: CallbackQuery):
    await callback.message.edit_text(HANDBOOK[callback.data], reply_markup=back_to_menu(), parse_mode=ParseMode.HTML)
    await callback.answer()

async def main():
    await init_db()
    print("Бот «Помощник сварщика» запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
