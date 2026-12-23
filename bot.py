import asyncio
import re
import os
import threading
from flask import Flask
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

# ================== НАСТРОЙКИ ==================
BOT_TOKEN = "9035469671:AAGn0qvOZSIkuKCSl-ImGAKNZd7wkOdoAgk"

CHANNEL_ID = -1003566622582
REPORT_CHAT_ID = -1005892691224

RULES_URL = "https://t.me/+3yz5MEvm9uxmNTBi"
FLOOD_URL = "https://t.me/+RZzJyznFuB4zOTI6"

SECRET_WORD = "котёнок"
# ===============================================

OCCUPIED = {
    "спраут",
    "джинджер",
}

VALID_ROLES = {
    "астро", "шелли", "ви", "спраут", "пеббл", "бобетт", "горди", "бэсси",
    "поппи", "бокстен", "шримпо", "тудлс", "тиша", "финн", "брайтни", "космо",
    "теаган", "флаттер", "роджер", "глистен", "гиги", "конни", "луи", "ятта",
    "блот", "скрапс", "губ", "раззл", "даззл", "бруша", "ваксвелл", "сквирм",
    "руди", "джинджер", "коул", "рибекка", "эклипс", "соулвестер", "эггсон",
    "флайт", "кокоа",
    "денди", "дайл", "десса", "диода", "артур", "делайла", "деван", "остин",
    "сэм", "вероника", "шанон",
}


class Form(StatesGroup):
    waiting_role = State()
    waiting_secret = State()


bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


def kb_rules():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📖 Прочитать правила", url=RULES_URL)],
        [InlineKeyboardButton(text="✅ Я прочитал, продолжить", callback_data="read_ok")]
    ])


def kb_change_continue():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Изменить", callback_data="change_role")],
        [InlineKeyboardButton(text="Продолжить", callback_data="continue_role")]
    ])


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "👋 Здравствуйте! Вы попали в бота по флуду <b>G&S Cookery</b>!\n\n"
        "📖 Прочитайте наши правила в канале, затем нажмите кнопку ниже.",
        reply_markup=kb_rules(),
        parse_mode="HTML"
    )


@dp.callback_query(F.data == "read_ok")
async def read_ok(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer(
        "✍️ Напишите, какую роль вы хотите (например: <b>спраут</b> или <b>тв. спраут</b>):",
        parse_mode="HTML"
    )
    await state.set_state(Form.waiting_role)
    await callback.answer()


def normalize_role(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().strip())


def role_key(role: str) -> str:
    return normalize_role(role).replace("тв.", "тв").replace("тв ", "тв").strip()


@dp.message(Form.waiting_role)
async def role_input(message: Message, state: FSMContext):
    role = message.text.strip()
    key = role_key(role)
    base = key.replace("тв", "").strip()

    if base not in VALID_ROLES:
        await message.answer("❌ Такой роли нет. Проверьте название и напишите ещё раз.")
        return

    if key in OCCUPIED:
        await message.answer("🚫 Данная роль занята другим участником, попробуйте другую.")
        return

    await state.update_data(chosen_role=role, chosen_key=key)
    await message.answer(
        f"✅ Ваша роль <b>{role}</b> выбрана!\n\nХотите ли вы её поменять?",
        reply_markup=kb_change_continue(),
        parse_mode="HTML"
    )


@dp.callback_query(F.data == "change_role")
async def change_role(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("✍️ Напишите другую роль:")
    await state.set_state(Form.waiting_role)
    await callback.answer()


@dp.callback_query(F.data == "continue_role")
async def continue_role(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer(
        "🔐 Введите кодовое слово, которое указано у нас в INFO:"
    )
    await state.set_state(Form.waiting_secret)
    await callback.answer()


@dp.message(Form.waiting_secret)
async def secret_input(message: Message, state: FSMContext):
    word = message.text.strip().lower()

    if word != SECRET_WORD:
        await message.answer("❌ Неверное кодовое слово. Попробуйте ещё раз:")
        return

    data = await state.get_data()
    role = data.get("chosen_role", "роль")
    key = data.get("chosen_key", role_key(role))

    OCCUPIED.add(key)

    user = message.from_user
    report = (
        f"📢 <b>Новый выбор роли</b>\n"
        f"👤 {user.full_name} (@{user.username or 'без_юзера'})\n"
        f"🆔 <code>{user.id}</code>\n"
        f"🎭 Роль: <b>{role}</b>"
    )

    try:
        await bot.send_message(REPORT_CHAT_ID, report, parse_mode="HTML")
    except Exception as e:
        print("report error:", e)

    await message.answer(
        f"🎉 Кодовое слово верное! Роль <b>{role}</b> закреплена!\n\n"
        f"👉 Переходите в наш флуд-чат: {FLOOD_URL}",
        parse_mode="HTML"
    )
    await state.clear()


# Flask для Render
app = Flask(__name__)


@app.route("/")
def index():
    return "Bot is running"


def run_flask():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)


async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    asyncio.run(main())
