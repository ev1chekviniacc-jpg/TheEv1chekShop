# Telegram-бот магазина Fortnite (aiogram 3) — всё в одном файле.
# При первом запуске бот сам рисует картинки товаров (библиотекой Pillow)
# и сохраняет их в папку photos/. Свои скриншоты вставлять не обязательно.
#
# Установка: pip install aiogram pillow
# Запуск:    BOT_TOKEN=... ADMIN_ID=... python bot.py
import asyncio, os, math, sqlite3
import aiohttp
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

# Токен приложения Crypto Pay (не обязателен). Получить:
# 1. Откройте в Telegram @CryptoBot -> Crypto Pay -> Create App
# 2. Привяжите бота, он выдаст токен вида 12345:AA...
# 3. Вставьте его в переменную окружения CRYPTO_PAY_TOKEN на Railway
CRYPTO_PAY_TOKEN = os.environ.get("CRYPTO_PAY_TOKEN", "")
CRYPTO_PAY_API = "https://pay.crypt.bot/api"  # для теста: https://testnet-pay.crypt.bot/api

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

# ========================= CRYPTO PAY (@CryptoBot) =========================
async def cp_call(method: str, **params):
    if not CRYPTO_PAY_TOKEN:
        return None
    headers = {"Crypto-Pay-API-Token": CRYPTO_PAY_TOKEN}
    async with aiohttp.ClientSession() as s:
        async with s.post(f"{CRYPTO_PAY_API}/{method}", json=params, headers=headers) as r:
            data = await r.json()
            return data.get("result") if data.get("ok") else None

async def create_crypto_invoice(amount_rub: int, description: str):
    """Создаёт счёт в рублях — CryptoBot сам пересчитывает в крипту по курсу."""
    result = await cp_call(
        "createInvoice",
        currency_type="fiat",
        fiat="RUB",
        amount=str(amount_rub),
        description=description[:1024],
        paid_btn_name="callback",
        paid_btn_url=SITE_URL,
    )
    if result:
        return result["invoice_id"], result["bot_invoice_url"]
    return None, None

async def check_crypto_invoice(invoice_id: int) -> str:
    """Возвращает 'paid', 'active' или 'unknown'."""
    result = await cp_call("getInvoices", invoice_ids=str(invoice_id))
    items = (result or {}).get("items", [])
    return items[0]["status"] if items else "unknown"

# ========================= БАЗА ЗАКАЗОВ И ОТЗЫВОВ =========================
db = sqlite3.connect("shop.db")
db.execute("""CREATE TABLE IF NOT EXISTS orders(
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INT, username TEXT,
    items TEXT, total INT, epic_nick TEXT, status TEXT DEFAULT 'new')""")
db.execute("""CREATE TABLE IF NOT EXISTS reviews(
    id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INT, username TEXT,
    item TEXT, rating INT, text TEXT, ts TEXT DEFAULT CURRENT_TIMESTAMP)""")
db.commit()

def save_order(user_id, username, item, total, nick, status="new"):
    cur = db.execute(
        "INSERT INTO orders(user_id,username,items,total,epic_nick,status) VALUES(?,?,?,?,?,?)",
        (user_id, username, item, total, nick, status))
    db.commit()
    return cur.lastrowid

# Связь "сообщение, пересланное админу" -> (чат покупателя, номер заказа).
# Нужна, чтобы ответ админа (как Reply в Telegram) ушёл нужному покупателю.
CHAT_MAP = {}

router = Router()

class Order(StatesGroup):
    nick = State()
    receipt = State()
    chat = State()

class Review(StatesGroup):
    text = State()

def site_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Открыть сайт", url=SITE_URL)]])

async def show_item(m: Message, pid: str):
    name, price, desc, _ = PRODUCTS[pid]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Купить", callback_data=f"buy:{pid}")],
        [InlineKeyboardButton(text="Открыть сайт", url=SITE_URL)]])
    caption = f"{name}\n{desc}\nЦена: {price} ₽"
    path = photo_path(pid)
    src = FSInputFile(path) if os.path.exists(path) else path
    await m.answer_photo(src, caption=caption, reply_markup=kb)

async def begin_purchase(m: Message, state: FSMContext, pid: str):
    name, price = PRODUCTS[pid][0], PRODUCTS[pid][1]
    await state.update_data(item=name, total=price)
    await state.set_state(Order.nick)
    await m.answer(f"Заказ: {name}\nИтого: {price} ₽\n\n"
                   "Напишите ваш ник в Epic Games. Пароль не отправляйте!")

@router.message(CommandStart())
async def start(m: Message, command: CommandObject):
    # Ссылка с сайта вида t.me/BOT?start=buy_vb1000 сразу открывает карточку товара.
    pid = command.args[4:] if command.args and command.args.startswith("buy_") else None
    if pid and pid in PRODUCTS:
        await m.answer(DELIVERY)
        await show_item(m, pid)
    else:
        await m.answer("Привет! Чтобы выбрать товар, откройте сайт:", reply_markup=site_kb())

@router.message(Command("reviews"))
async def reviews_cmd(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    rows = db.execute("SELECT rating, item, text, username FROM reviews ORDER BY id DESC LIMIT 20").fetchall()
    if not rows:
        return await m.answer("Отзывов пока нет.")
    lines = []
    for rating, item, text, username in rows:
        stars = "★" * rating + "☆" * (5 - rating)
        line = f"{stars} — {item} (@{username})"
        if text:
            line += f"\n«{text}»"
        lines.append(line)
    avg = db.execute("SELECT AVG(rating) FROM reviews").fetchone()[0]
    await m.answer(f"Средняя оценка: {avg:.1f} ★\n\n" + "\n\n".join(lines))

@router.message(Command("help"))
async def help_(m: Message):
    await m.answer(DELIVERY + "\n\nСайт с товарами:", reply_markup=site_kb())

@router.callback_query(F.data.startswith("buy:"))
async def buy(c: CallbackQuery, state: FSMContext):
    pid = c.data[4:]
    await c.answer()
    if pid not in PRODUCTS:
        return
    await begin_purchase(c.message, state, pid)

@router.message(Order.nick, F.text)
async def got_nick(m: Message, state: FSMContext):
    await state.update_data(nick=m.text.strip()[:64])
    buttons = [[InlineKeyboardButton(text="Перевод на карту (вручную)", callback_data="pay_card")]]
    if CRYPTO_PAY_TOKEN:
        buttons.append([InlineKeyboardButton(text="Крипта — автоматически", callback_data="pay_crypto")])
    await m.answer("Выберите способ оплаты:", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))

# ---- Вариант 1: карта, подтверждение вручную по скриншоту ----
@router.callback_query(F.data == "pay_card")
async def pay_card(c: CallbackQuery, state: FSMContext):
    await state.set_state(Order.receipt)
    await c.answer()
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Я оплатил", callback_data="paid")]])
    await c.message.answer(PAY_INFO, reply_markup=kb)

@router.callback_query(F.data == "paid")
async def paid(c: CallbackQuery):
    await c.answer()
    await c.message.answer("Отправьте скриншот чека одним фото.")

@router.message(Order.receipt, F.photo)
async def got_receipt(m: Message, state: FSMContext, bot: Bot):
    d = await state.get_data()
    oid = save_order(m.from_user.id, m.from_user.username, d["item"], d["total"], d["nick"])
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Выдано", callback_data=f"done:{oid}"),
        InlineKeyboardButton(text="Отклонить", callback_data=f"reject:{oid}")]])
    await bot.send_photo(ADMIN_ID, m.photo[-1].file_id, reply_markup=kb,
        caption=f"Заказ #{oid} (оплата картой, нужна проверка)\n"
                f"@{m.from_user.username} (id {m.from_user.id})\n"
                f"Epic: {d['nick']}\n{d['item']}\nИтого: {d['total']} ₽")
    await state.set_state(Order.chat)
    await state.update_data(order_id=oid)
    await m.answer(f"Заказ #{oid} принят. Проверим оплату и отправим подарок в игре.\n\n"
                   "Если есть вопросы по заказу — просто напишите сюда, сообщение дойдёт до продавца.")

# ---- Вариант 2: крипта через @CryptoBot, подтверждение автоматическое ----
@router.callback_query(F.data == "pay_crypto")
async def pay_crypto(c: CallbackQuery, state: FSMContext):
    await c.answer()
    d = await state.get_data()
    invoice_id, pay_url = await create_crypto_invoice(d["total"], d["item"])
    if not pay_url:
        await c.message.answer("Не получилось создать счёт на оплату. Попробуйте оплату картой.")
        return
    await state.update_data(invoice_id=invoice_id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Оплатить", url=pay_url)],
        [InlineKeyboardButton(text="Я оплатил — проверить", callback_data=f"check:{invoice_id}")]])
    await c.message.answer(
        "Нажмите «Оплатить», выберите любую криптовалюту (USDT, TON и другие) — "
        "сумма в рублях пересчитается по курсу автоматически. После оплаты нажмите «Я оплатил — проверить».",
        reply_markup=kb)

@router.callback_query(F.data.startswith("check:"))
async def check_payment(c: CallbackQuery, state: FSMContext, bot: Bot):
    invoice_id = int(c.data.split(":")[1])
    status = await check_crypto_invoice(invoice_id)
    if status != "paid":
        return await c.answer("Оплата ещё не поступила. Если уже оплатили — подождите немного и нажмите снова.", show_alert=True)
    await c.answer("Оплата подтверждена!")
    d = await state.get_data()
    oid = save_order(c.from_user.id, c.from_user.username, d["item"], d["total"], d["nick"], status="paid")
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Выдано", callback_data=f"done:{oid}"),
        InlineKeyboardButton(text="Отклонить", callback_data=f"reject:{oid}")]])
    await bot.send_message(ADMIN_ID,
        f"Заказ #{oid} — ОПЛАЧЕН АВТОМАТИЧЕСКИ (крипта)\n"
        f"@{c.from_user.username} (id {c.from_user.id})\n"
        f"Epic: {d['nick']}\n{d['item']}\nИтого: {d['total']} ₽",
        reply_markup=kb)
    await state.set_state(Order.chat)
    await state.update_data(order_id=oid)
    await c.message.answer(f"Заказ #{oid} оплачен и принят. Отправим подарок в игре в ближайшее время.\n\n"
                           "Если есть вопросы по заказу — просто напишите сюда, сообщение дойдёт до продавца.")

@router.callback_query(F.data.regexp(r"^(done|reject):\d+$"))
async def admin_action(c: CallbackQuery, bot: Bot):
    if c.from_user.id != ADMIN_ID:
        return await c.answer("Нет доступа", show_alert=True)
    action, oid = c.data.split(":")
    row = db.execute("SELECT user_id, items FROM orders WHERE id=?", (oid,)).fetchone()
    if not row:
        return await c.answer("Заказ не найден")
    buyer_id, item_name = row
    status = "seller_done" if action == "done" else "rejected"
    db.execute("UPDATE orders SET status=? WHERE id=?", (status, oid)); db.commit()
    if status == "seller_done":
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Я получил заказ", callback_data=f"received:{oid}")]])
        await bot.send_message(buyer_id,
            f"Заказ #{oid} выдан продавцом. Проверьте, пожалуйста, что всё пришло, "
            "и подтвердите получение кнопкой ниже.", reply_markup=kb)
    else:
        await bot.send_message(buyer_id,
            f"Заказ #{oid} отклонён: оплата не подтверждена. Напишите нам, если это ошибка.")
    await c.message.edit_caption(caption=(c.message.caption or "") + f"\n\nСтатус: {status}")
    await c.answer("Готово")

@router.callback_query(F.data.startswith("received:"))
async def received(c: CallbackQuery, bot: Bot):
    oid = c.data.split(":")[1]
    db.execute("UPDATE orders SET status='completed' WHERE id=?", (oid,)); db.commit()
    await c.answer()
    await bot.send_message(ADMIN_ID, f"Покупатель подтвердил получение заказа #{oid}.")
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="★" * n + "☆" * (5 - n), callback_data=f"rate:{oid}:{n}")]
        for n in (5, 4, 3, 2, 1)])
    await c.message.answer("Спасибо! Оцените, пожалуйста, покупку от 1 до 5 звёзд:", reply_markup=kb)

@router.callback_query(F.data.startswith("rate:"))
async def rate(c: CallbackQuery, state: FSMContext):
    _, oid, stars = c.data.split(":")
    await state.set_state(Review.text)
    await state.update_data(order_id=oid, rating=int(stars))
    await c.answer()
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Без комментария", callback_data=f"skip_review:{oid}")]])
    await c.message.answer("Хотите добавить пару слов отзыва? Напишите текст, или пропустите.", reply_markup=kb)

def save_review(oid, username, rating, text):
    row = db.execute("SELECT items FROM orders WHERE id=?", (oid,)).fetchone()
    item_name = row[0] if row else ""
    db.execute("INSERT INTO reviews(order_id, username, item, rating, text) VALUES(?,?,?,?,?)",
               (oid, username, item_name, rating, text))
    db.commit()

@router.message(Review.text, F.text)
async def review_text(m: Message, state: FSMContext):
    d = await state.get_data()
    save_review(d["order_id"], m.from_user.username, d["rating"], m.text.strip()[:500])
    await state.clear()
    await m.answer("Спасибо за отзыв!")

@router.callback_query(F.data.startswith("skip_review:"))
async def skip_review(c: CallbackQuery, state: FSMContext):
    d = await state.get_data()
    save_review(d.get("order_id", c.data.split(":")[1]), c.from_user.username, d.get("rating", 5), "")
    await state.clear()
    await c.answer()
    await c.message.answer("Спасибо за оценку!")

# ---- Чат покупатель <-> продавец по текущему заказу ----
@router.message(Order.chat, F.text)
async def buyer_chat(m: Message, state: FSMContext, bot: Bot):
    d = await state.get_data()
    oid = d.get("order_id", "?")
    sent = await bot.send_message(ADMIN_ID, f"Заказ #{oid}, покупатель @{m.from_user.username}:\n{m.text}")
    CHAT_MAP[sent.message_id] = (m.from_user.id, oid)

@router.message(F.from_user.id == ADMIN_ID, F.reply_to_message, F.text)
async def seller_chat_reply(m: Message, bot: Bot):
    origin = CHAT_MAP.get(m.reply_to_message.message_id)
    if not origin:
        return
    buyer_id, oid = origin
    await bot.send_message(buyer_id, f"Продавец (заказ #{oid}):\n{m.text}")

async def main():
    ensure_photos()
    bot = Bot(TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
