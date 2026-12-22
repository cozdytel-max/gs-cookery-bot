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
ROLES_MESSAGE_ID = 10
REPORT_CHAT_ID = -1005892691224

RULES_URL = "https://t.me/+3yz5MEvm9uxmNTBi"
FLOOD_URL = "https://t.me/+RZzJyznFuB4zOTI6"
# ===============================================


class Form(StatesGroup):
    waiting_role = State()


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


async def get_roles_text():
    # в aiogram 3 нет get_message, используем историю чата
    async for msg in bot.get_chat_history(chat_id=CHANNEL_ID, limit=50):
        if msg.message_id == ROLES_MESSAGE_ID:
            return msg.text or msg.caption or ""
    return ""


def normalize_role(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().strip())


def find_role(text: str, role: str):
    target = normalize_role(role)
    is_tv = target.startswith("тв")
    word = target.replace("тв.", "").replace("тв ", "").strip()

    for line in text.split("\n"):
        low = normalize_role(line)
        if word not in low:
            continue

        idx = low.find("тв.")
        if is_tv:
            if idx == -1:
                continue
            before = line[:idx]
            occupied = "★" in before
            return line, occupied
        else:
            segment = line[:idx] if idx != -1 else line
            occupied = "★" in segment
            return line, occupied

    return None, None


async def set_star_for_role(role: str):
    text = await get_roles_text()
    target = normalize_role(role)
    is_tv = target.startswith("тв")
    word = target.replace("тв.", "").replace("тв ", "").strip()

    new_lines = []
    changed = False

    for line in text.split("\n"):
        low = normalize_role(line)
        if word in low:
            if "★" in line:
                new_lines.append(line)
                continue
            if is_tv:
                m = re.search(r"(тв\.\s*" + re.escape(word) + r")", line, flags=re.IGNORECASE)
                if m:
                    new_lines.append(line[:m.start()] + "★ " + line[m.start():])
                    changed = True
                    continue
            else:
                m = re.search(r"\sтв\.", line, flags=re.IGNORECASE)
                if m:
                    new_lines.append(line[:m.start()] + " ★ " + line[m.start():])
                    changed = True
                    continue
        new_lines.append(line)

    if changed:
        await bot.edit_message_text(
            chat_id=CHANNEL_ID,
            message_id=ROLES_MESSAGE_ID,
            text="\n".join(new_lines)
        )
        return True
    return False


@dp.message(Form.waiting_role)
async def role_input(message: Message, state: FSMContext):
    role = message.text.strip()
    try:
        text = await get_roles_text()
    except Exception as e:
        await message.answer(f"⚠️ Ошибка доступа к каналу: {e}")
        return

    if not text:
        await message.answer("⚠️ Не удалось получить список ролей из канала. Проверьте, что бот админ.")
        return

    line, occupied = find_role(text, role)

    if line is None:
        await message.answer("❌ Такой роли нет. Проверьте название и напишите ещё раз.")
        return

    if occupied:
        await message.answer("🚫 Данная роль занята другим участником, попробуйте другую.")
        return

    await state.update_data(chosen_role=role)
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
    data = await state.get_data()
    role = data.get("chosen_role", "роль")

    try:
        await set_star_for_role(role)
    except Exception as e:
        print("star error:", e)

    user = callback.from_user
    report = (
        f"📢 <b>Новый выбор роли</b>\n"
        f"👤 {user.full_name} (@{user.username or 'без_юзернейма'})\n"
        f"🆔 <code>{user.id}</code>\n"
        f"🎭 Роль: <b>{role}</b>"
    )
    try:
        await bot.send_message(REPORT_CHAT_ID, report, parse_mode="HTML")
    except Exception as e:
        print("report error:", e)

    await callback.message.answer(
        f"🎉 Роль <b>{role}</b> закреплена!\n\n"
        f"👉 Переходите в наш флуд-чат: {FLOOD_URL}",
        parse_mode="HTML"
    )
    await state.clear()
    await callback.answer()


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
