# Telegram-бот магазина Fortnite (aiogram 3) — всё в одном файле.
# При первом запуске бот сам рисует картинки товаров (библиотекой Pillow)
# и сохраняет их в папку photos/. Свои скриншоты вставлять не обязательно.
#
# Установка: pip install aiogram pillow
# Запуск:    BOT_TOKEN=... ADMIN_ID=... python bot.py
import asyncio, os, math, sqlite3
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart, CommandObject, Command
from aiogram.types import (Message, CallbackQuery, InlineKeyboardMarkup,
                           InlineKeyboardButton, FSInputFile)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from PIL import Image, ImageDraw

TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])  # ваш Telegram ID (узнать: @userinfobot)
SITE_URL = "https://claude.ai/artifact/LbVDyc9kaKeTzTffarRbCD"  # ссылка на сайт-витрину

# ========================= ТОВАРЫ И ЦЕНЫ =========================
# id: (название, цена в ₽, описание, иконка)
# "icon" — какую картинку нарисовать: coins:N (N — число монет), "crew", "bp", "bpplus".
# Если хотите вставить своё фото вместо рисунка, положите файл в папку photos/
# и впишите путь, например "photos/vb1000.jpg" — он подставится вместо иконки.
PRODUCTS = {
    "vb1000":  ("1 000 В-баксов",  690,  "Базовый набор",                              "coins:1"),
    "vb2800":  ("2 800 В-баксов",  1790, "Выгоднее на 5%",                              "coins:3"),
    "vb5000":  ("5 000 В-баксов",  3090, "Для крупных покупок",                         "coins:5"),
    "vb13500": ("13 500 В-баксов", 7490, "Максимальный пакет",                          "coins:8"),
    "crew":    ("Fortnite Crew (1 месяц)", 1190, "Подписка: В-баксы, Боевой пропуск и скин", "crew"),
    "bp":      ("Боевой пропуск", 990,  "Текущий сезон",                                "bp"),
    "bpplus":  ("Боевой пропуск + 25 уровней", 1790, "Текущий сезон",                   "bpplus"),
}

DELIVERY = (
    "Как мы выдаём товар: через подарки Epic Games. Нужно добавить наш игровой "
    "аккаунт в друзья заранее — подарки доступны только через 48 часов дружбы.\n\n"
    "Мы никогда не просим пароль, коды входа и ссылки для «входа в аккаунт». "
    "Если кто-то в сообщениях от нашего имени просит такое — это мошенники, "
    "не переходите по ссылкам и не вводите данные."
)

PAY_INFO = (
    "Выберите способ оплаты и переведите сумму заказа.\n\n"
    "1) Перевод на карту (Т-Банк, ВТБ и другие банки, которые отправляют в Армению):\n"
    "Карта: XXXX XXXX XXXX XXXX\nПолучатель: NAME SURNAME\nБанк: ИМЯ БАНКА\n\n"
    "2) USDT (сеть TRC20):\nАдрес: ВАШ_АДРЕС_КОШЕЛЬКА\n"
    "Сумма в USDT = сумма в рублях / текущий курс. Комиссию сети платит покупатель.\n\n"
    "3) Через платёжного агента: отправьте на карту из пункта 1 и пришлите чек.\n\n"
    "После оплаты нажмите «Я оплатил» и пришлите скриншот чека."
)

# ========================= ГЕНЕРАЦИЯ ИКОНОК =========================
# Рисует простые фирменные значки для каждого товара. Это не логотипы Epic
# Games, а собственные нейтральные иконки — их можно использовать свободно.
W, H = 600, 400
BG = (26, 20, 70)
YELLOW, YELLOW_D = (255, 210, 63), (201, 147, 10)
CYAN, CYAN_D = (22, 182, 214), (14, 120, 142)
PURPLE, PURPLE_D = (106, 77, 240), (70, 48, 170)
WHITE = (255, 255, 255)

def _bg():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    for i in range(H):
        t = i / H
        d.line([(0, i), (W, i)], fill=tuple(int(BG[k] + 10 * t) for k in range(3)))
    return img, d

def _coin(d, cx, cy, r):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=YELLOW, outline=YELLOW_D, width=4)
    s = r * 0.45
    d.polygon([(cx, cy - s), (cx + s, cy), (cx, cy + s), (cx - s, cy)], fill=YELLOW_D)

def _coins(n):
    img, d = _bg()
    r = 46
    rows, remaining = [], n
    while remaining > 0:
        cnt = min(4, remaining)
        rows.append(cnt)
        remaining -= cnt
    for ri, cnt in enumerate(rows):
        cy = H - 90 - ri * (r * 1.3)
        start_x = W / 2 - (cnt - 1) * r
        for i in range(cnt):
            _coin(d, start_x + i * r * 2, cy, r)
    return img

def _crew():
    img, d = _bg()
    pts = [(170, 260), (170, 140), (240, 190), (300, 110), (360, 190), (430, 140), (430, 260)]
    d.polygon(pts, fill=YELLOW, outline=YELLOW_D, width=5)
    d.rectangle([170, 260, 430, 290], fill=YELLOW_D)
    for px, py in [(240, 190), (300, 110), (360, 190)]:
        d.ellipse([px - 10, py - 10, px + 10, py + 10], fill=WHITE)
    return img

def _ticket(plus):
    img, d = _bg()
    col, cold = (PURPLE, PURPLE_D) if plus else (CYAN, CYAN_D)
    d.rounded_rectangle([140, 110, 460, 290], radius=30, fill=col, outline=cold, width=6)
    d.ellipse([125, 185, 155, 215], fill=BG)
    d.ellipse([445, 185, 475, 215], fill=BG)
    cx, cy = 300, 200
    if plus:
        d.line([cx - 40, cy, cx + 40, cy], fill=WHITE, width=16)
        d.line([cx, cy - 40, cx, cy + 40], fill=WHITE, width=16)
    else:
        pts = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            rad = 38 if i % 2 == 0 else 16
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        d.polygon(pts, fill=WHITE)
    return img

def ensure_photos():
    """Рисует картинки один раз и кладёт их в photos/, если их там ещё нет."""
    os.makedirs("photos", exist_ok=True)
    for pid, (_, _, _, icon) in PRODUCTS.items():
        path = f"photos/{pid}.png"
        if os.path.exists(path):
            continue
        if icon.startswith("coins:"):
            _coins(int(icon.split(":")[1])).save(path)
        elif icon == "crew":
            _crew().save(path)
        elif icon == "bp":
            _ticket(False).save(path)
        elif icon == "bpplus":
            _ticket(True).save(path)

def photo_path(pid):
    custom = PRODUCTS[pid][3]
    # Если в PRODUCTS вписан свой путь к файлу (не "coins:.."/"crew"/"bp"/"bpplus"),
    # используем его вместо нарисованной иконки.
    if custom not in ("crew", "bp", "bpplus") and not custom.startswith("coins:"):
        return custom
    return f"photos/{pid}.png"

# ========================= БАЗА ЗАКАЗОВ =========================
db = sqlite3.connect("shop.db")
db.execute("""CREATE TABLE IF NOT EXISTS orders(
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INT, username TEXT,
    items TEXT, total INT, epic_nick TEXT, status TEXT DEFAULT 'new')""")
db.commit()

router = Router()

class Order(StatesGroup):
    nick = State()
    receipt = State()

def catalog_kb():
    rows = [[InlineKeyboardButton(text=f"{v[0]} — {v[1]} ₽", callback_data=f"item:{k}")]
            for k, v in PRODUCTS.items()]
    rows.append([InlineKeyboardButton(text="Открыть сайт", url=SITE_URL)])
    return InlineKeyboardMarkup(inline_keyboard=rows)

async def show_item(m: Message, pid: str):
    name, price, desc, _ = PRODUCTS[pid]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Купить", callback_data=f"buy:{pid}")],
        [InlineKeyboardButton(text="Назад в каталог", callback_data="catalog")]])
    caption = f"{name}\n{desc}\nЦена: {price} ₽"
    path = photo_path(pid)
    src = FSInputFile(path) if os.path.exists(path) else path
    await m.answer_photo(src, caption=caption, reply_markup=kb)

@router.message(CommandStart())
async def start(m: Message, command: CommandObject):
    await m.answer("Привет! Здесь можно купить В-баксы, Fortnite Crew и Боевой пропуск.\n\n"
                   + DELIVERY + "\n\nВыберите товар:", reply_markup=catalog_kb())

@router.message(Command("help"))
async def help_(m: Message):
    await m.answer(DELIVERY + "\n\nКаталог: /start")

@router.callback_query(F.data == "catalog")
async def catalog(c: CallbackQuery):
    await c.answer()
    await c.message.answer("Выберите товар:", reply_markup=catalog_kb())

@router.callback_query(F.data.startswith("item:"))
async def item(c: CallbackQuery):
    await c.answer()
    pid = c.data[5:]
    if pid in PRODUCTS:
        await show_item(c.message, pid)

@router.callback_query(F.data.startswith("buy:"))
async def buy(c: CallbackQuery, state: FSMContext):
    pid = c.data[4:]
    await c.answer()
    if pid not in PRODUCTS:
        return
    name, price = PRODUCTS[pid][0], PRODUCTS[pid][1]
    await state.update_data(item=name, total=price)
    await state.set_state(Order.nick)
    await c.message.answer(f"Заказ: {name}\nИтого: {price} ₽\n\n"
                           "Напишите ваш ник в Epic Games. Пароль не отправляйте!")

@router.message(Order.nick, F.text)
async def got_nick(m: Message, state: FSMContext):
    await state.update_data(nick=m.text.strip()[:64])
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Я оплатил", callback_data="paid")]])
    await m.answer(PAY_INFO, reply_markup=kb)

@router.callback_query(F.data == "paid")
async def paid(c: CallbackQuery, state: FSMContext):
    await state.set_state(Order.receipt)
    await c.answer()
    await c.message.answer("Отправьте скриншот чека одним фото.")

@router.message(Order.receipt, F.photo)
async def got_receipt(m: Message, state: FSMContext, bot: Bot):
    d = await state.get_data()
    cur = db.execute("INSERT INTO orders(user_id,username,items,total,epic_nick) VALUES(?,?,?,?,?)",
                     (m.from_user.id, m.from_user.username, d["item"], d["total"], d["nick"]))
    db.commit()
    oid = cur.lastrowid
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Выдано", callback_data=f"done:{oid}"),
        InlineKeyboardButton(text="Отклонить", callback_data=f"reject:{oid}")]])
    await bot.send_photo(ADMIN_ID, m.photo[-1].file_id, reply_markup=kb,
        caption=f"Заказ #{oid}\n@{m.from_user.username} (id {m.from_user.id})\n"
                f"Epic: {d['nick']}\n{d['item']}\nИтого: {d['total']} ₽")
    await state.clear()
    await m.answer(f"Заказ #{oid} принят. Проверим оплату и отправим подарок в игре.")

@router.callback_query(F.data.regexp(r"^(done|reject):\d+$"))
async def admin_action(c: CallbackQuery, bot: Bot):
    if c.from_user.id != ADMIN_ID:
        return await c.answer("Нет доступа", show_alert=True)
    action, oid = c.data.split(":")
    row = db.execute("SELECT user_id FROM orders WHERE id=?", (oid,)).fetchone()
    if not row:
        return await c.answer("Заказ не найден")
    status = "done" if action == "done" else "rejected"
    db.execute("UPDATE orders SET status=? WHERE id=?", (status, oid)); db.commit()
    msg = (f"Заказ #{oid} выдан. Спасибо за покупку!" if status == "done"
           else f"Заказ #{oid} отклонён: оплата не подтверждена. Напишите нам, если это ошибка.")
    await bot.send_message(row[0], msg)
    await c.message.edit_caption(caption=(c.message.caption or "") + f"\n\nСтатус: {status}")
    await c.answer("Готово")

async def main():
    ensure_photos()
    bot = Bot(TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
