
import os
import sqlite3
import asyncio
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup,
    InlineKeyboardButton, LabeledPrice, PreCheckoutQuery
)

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

bot = Bot(TOKEN)
dp = Dispatcher()

db = sqlite3.connect("simora.db")
db.execute("""CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 0
)""")
db.execute("""CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER, country TEXT, price INTEGER,
    status TEXT DEFAULT 'Ожидает выдачи'
)""")
db.commit()

countries = {
    "Европа": {"Германия": 60, "Франция": 60,
               "Великобритания": 60},
    "Азия": {"Япония": 70, "Турция": 50},
    "Америка": {"США": 50, "Канада": 65},
    "Другие страны": {"ОАЭ": 70}
}

def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌍 Купить eSIM", callback_data="catalog")],
        [InlineKeyboardButton(text="⭐ Пополнить баланс", callback_data="topup")],
        [InlineKeyboardButton(text="🛒 Мои покупки", callback_data="orders")],
        [InlineKeyboardButton(text="👤 Профиль", callback_data="profile")],
        [InlineKeyboardButton(text="💬 Поддержка", callback_data="support")]
    ])

def balance(uid):
    db.execute("INSERT OR IGNORE INTO users(id) VALUES(?)", (uid,))
    db.commit()
    return db.execute(
        "SELECT balance FROM users WHERE id=?", (uid,)
    ).fetchone()[0]

@dp.message(CommandStart())
async def start(message: Message):
    balance(message.from_user.id)
    await message.answer(
        "🌍 SIMORA\n\n"
        "Добро пожаловать в магазин eSIM!\n"
        "Выбирай страну и оформляй заказ.\n\n"
        "⭐ Оплата и баланс\n"
        "📦 Выдача пока отключена.",
        reply_markup=main_menu()
    )

@dp.callback_query(F.data == "catalog")
async def catalog(call: CallbackQuery):
    buttons = [
        [InlineKeyboardButton(text=f"🌍 {name}", callback_data=f"region:{name}")]
        for name in countries
    ]
    buttons.append([InlineKeyboardButton(
        text="⬅️ Назад", callback_data="home")])
    await call.message.edit_text(
        "🌍 Выбери регион:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    await call.answer()

@dp.callback_query(F.data.startswith("region:"))
async def region(call: CallbackQuery):
    name = call.data.split(":", 1)[1]
    buttons = [
        [InlineKeyboardButton(
            text=f"🌐 {country} — {price} ⭐",
            callback_data=f"buy:{country}:{price}"
        )]
        for country, price in countries[name].items()
    ]
    buttons.append([InlineKeyboardButton(
        text="⬅️ Назад", callback_data="catalog")])
    await call.message.edit_text(
        f"🌍 Регион: {name}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    await call.answer()

@dp.callback_query(F.data.startswith("buy:"))
async def buy(call: CallbackQuery):
    _, country, price = call.data.split(":")
    price = int(price)
    uid = call.from_user.id
    current = balance(uid)

    if current < price:
        await call.answer("Недостаточно ⭐. Пополни баланс.", show_alert=True)
        return

    db.execute("UPDATE users SET balance=balance-? WHERE id=?",
               (price, uid))
    db.execute(
        "INSERT INTO orders(user_id,country,price) VALUES(?,?,?)",
        (uid, country, price)
    )
    db.commit()

    await call.message.edit_text(
        f"✅ Заказ оформлен!\n\n"
        f"Страна: {country}\n"
        f"Стоимость: {price} ⭐\n"
        f"Статус: Ожидает выдачи\n\n"
        f"Автовыдача пока отключена."
    )
    await call.answer()

@dp.callback_query(F.data == "topup")
async def topup(call: CallbackQuery):
    buttons = [[
        InlineKeyboardButton(text=f"{n} ⭐", callback_data=f"pay:{n}")
        for n in (50, 100, 250, 500)
    ]]
    await call.message.edit_text(
        "⭐ Выбери сумму пополнения:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    await call.answer()

@dp.callback_query(F.data.startswith("pay:"))
async def pay(call: CallbackQuery):
    amount = int(call.data.split(":")[1])
    await bot.send_invoice(
        chat_id=call.from_user.id,
        title="SIMORA — пополнение",
        description=f"Пополнение баланса на {amount} Stars",
        payload=f"topup:{amount}",
        currency="XTR",
        prices=[LabeledPrice(label="Пополнение SIMORA", amount=amount)]
    )
    await call.answer()

@dp.pre_checkout_query()
async def checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)

@dp.message(F.successful_payment)
async def payment(message: Message):
    payment = message.successful_payment
    if payment.currency != "XTR":
        return

    payload = payment.invoice_payload
    if payload.startswith("topup:"):
        amount = int(payload.split(":")[1])
        if payment.total_amount != amount:
            return

        uid = message.from_user.id
        balance(uid)
        db.execute("UPDATE users SET balance=balance+? WHERE id=?",
                   (amount, uid))
        db.commit()

        await message.answer(
            f"✅ Баланс пополнен на {amount} ⭐!\n"
            f"Текущий баланс: {balance(uid)} ⭐",
            reply_markup=main_menu()
        )

@dp.callback_query(F.data == "profile")
async def profile(call: CallbackQuery):
    uid = call.from_user.id
    await call.message.edit_text(
        f"👤 Твой профиль\n\nID: {uid}\n"
        f"Баланс: {balance(uid)} ⭐",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="home")]
        ])
    )
    await call.answer()

@dp.callback_query(F.data == "orders")
async def orders(call: CallbackQuery):
    rows = db.execute(
        "SELECT id,country,price,status FROM orders "
        "WHERE user_id=? ORDER BY id DESC LIMIT 10",
        (call.from_user.id,)
    ).fetchall()

    text = "🛒 Твои заказы:\n\n"
    text += "\n".join(
        f"#{r[0]} — {r[1]} — {r[2]} ⭐\nСтатус: {r[3]}"
        for r in rows
    ) if rows else "Покупок пока нет."

    await call.message.edit_text(text, reply_markup=main_menu())
    await call.answer()

@dp.callback_query(F.data == "support")
async def support(call: CallbackQuery):
    await call.answer("Поддержка скоро появится.", show_alert=True)

@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await call.message.edit_text(
        "🌍 SIMORA — главное меню",
        reply_markup=main_menu()
    )
    await call.answer()

@dp.message(Command("admin"))
async def admin(message: Message):
    if message.from_user.id != ADMIN_ID:
        return

    rows = db.execute(
        "SELECT id,user_id,country,price FROM orders "
        "WHERE status='Ожидает выдачи' ORDER BY id DESC LIMIT 20"
    ).fetchall()

    text = "⚙️ SIMORA ADMIN\n\n"
    text += "\n".join(
        f"Заказ #{r[0]} | Пользователь {r[1]} | "
        f"{r[2]} | {r[3]} ⭐"
        for r in rows
    ) if rows else "Ожидающих заказов нет."

    await message.answer(text)

async def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN не задан")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
