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
INFO_URL = "https://t.me/+3yz5MEvm9uxmNTBi"
FLOOD_URL = "https://t.me/+RZzJyznFuB4zOTI6"

SECRET_WORD = "котёнок"
ADMIN_PASSWORD = "4088"
# ===============================================

DEFAULT_OCCUPIED = {
    "спраут",
    "джинджер",
}

OCCUPIED = set(DEFAULT_OCCUPIED)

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

USERS = {}
BOT_ENABLED = True

DISABLED_TEXT = (
    "⏸ Бот временно выключен.\n\n"
    f"Чтобы узнать информацию о боте, перейдите в наш ТГК: {INFO_URL}"
)


class Form(StatesGroup):
    waiting_role = State()
    waiting_secret = State()
    waiting_admin_password = State()
    waiting_take_role = State()
    waiting_free_role = State()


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


def kb_admin():
    status = "⏸ Выключить бота" if BOT_ENABLED else "▶️ Включить бота"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Список занятых ролей", callback_data="adm_list")],
        [InlineKeyboardButton(text="➕ Занять роль", callback_data="adm_take")],
        [InlineKeyboardButton(text="➖ Освободить роль", callback_data="adm_free")],
        [InlineKeyboardButton(text="🧹 Сбросить все", callback_data="adm_reset")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm_stats")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="adm_users")],
        [InlineKeyboardButton(text=status, callback_data="adm_toggle")]
    ])


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user = message.from_user
    USERS[user.id] = {"name": user.full_name, "username": user.username or ""}

    if not BOT_ENABLED:
        await message.answer(DISABLED_TEXT, disable_web_page_preview=True)
        return

    await message.answer(
        "👋 Здравствуйте! Вы попали в бота по флуду <b>G&S Cookery</b>!\n\n"
        "📖 Прочитайте наши правила в канале, затем нажмите кнопку ниже.",
        reply_markup=kb_rules(),
        parse_mode="HTML"
    )


@dp.callback_query(F.data == "read_ok")
async def read_ok(callback: CallbackQuery, state: FSMContext):
    if not BOT_ENABLED:
        await callback.answer("Бот временно выключен.", show_alert=True)
        await callback.message.answer(DISABLED_TEXT, disable_web_page_preview=True)
        return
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
    if not BOT_ENABLED:
        await message.answer(DISABLED_TEXT, disable_web_page_preview=True)
        return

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
    if not BOT_ENABLED:
        await callback.answer("Бот временно выключен.", show_alert=True)
        await callback.message.answer(DISABLED_TEXT, disable_web_page_preview=True)
        return
    await callback.message.answer("✍️ Напишите другую роль:")
    await state.set_state(Form.waiting_role)
    await callback.answer()


@dp.callback_query(F.data == "continue_role")
async def continue_role(callback: CallbackQuery, state: FSMContext):
    if not BOT_ENABLED:
        await callback.answer("Бот временно выключен.", show_alert=True)
        await callback.message.answer(DISABLED_TEXT, disable_web_page_preview=True)
        return
    await callback.message.answer("🔐 Введите кодовое слово, которое указано у нас в INFO:")
    await state.set_state(Form.waiting_secret)
    await callback.answer()


@dp.message(Form.waiting_secret)
async def secret_input(message: Message, state: FSMContext):
    if not BOT_ENABLED:
        await message.answer(DISABLED_TEXT, disable_web_page_preview=True)
        return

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


@dp.message(Command("admin"))
async def admin_cmd(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("🔑 Введите пароль:")
    await state.set_state(Form.waiting_admin_password)


@dp.message(Form.waiting_admin_password)
async def admin_password_input(message: Message, state: FSMContext):
    if message.text.strip() != ADMIN_PASSWORD:
        await message.answer("❌ Неверный пароль.")
        await state.clear()
        return
    await message.answer("🛠 Админ-панель:", reply_markup=kb_admin())
    await state.clear()


@dp.callback_query(F.data == "adm_list")
async def adm_list(callback: CallbackQuery):
    if not OCCUPIED:
        await callback.message.answer("📋 Занятых ролей нет.")
    else:
        lines = "\n".join(f"• {r}" for r in sorted(OCCUPIED))
        await callback.message.answer(f"📋 Занятые роли ({len(OCCUPIED)}):\n{lines}")
    await callback.answer()


@dp.callback_query(F.data == "adm_take")
async def adm_take(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("➕ Напишите роль, которую хотите занять:")
    await state.set_state(Form.waiting_take_role)
    await callback.answer()


@dp.message(Form.waiting_take_role)
async def admin_take_input(message: Message, state: FSMContext):
    role = message.text.strip()
    key = role_key(role)
    base = key.replace("тв", "").strip()
    if base not in VALID_ROLES:
        await message.answer("❌ Такой роли нет.")
        await state.clear()
        return
    OCCUPIED.add(key)
    await message.answer(f"✅ Роль <b>{role}</b> занята.", parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "adm_free")
async def adm_free(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("➖ Напишите роль, которую хотите освободить:")
    await state.set_state(Form.waiting_free_role)
    await callback.answer()


@dp.message(Form.waiting_free_role)
async def admin_free_input(message: Message, state: FSMContext):
    role = message.text.strip()
    key = role_key(role)
    if key in OCCUPIED:
        OCCUPIED.discard(key)
        await message.answer(f"✅ Роль <b>{role}</b> освобождена.", parse_mode="HTML")
    else:
        await message.answer("❌ Эта роль и так свободна.")
    await state.clear()


@dp.callback_query(F.data == "adm_reset")
async def adm_reset(callback: CallbackQuery):
    OCCUPIED.clear()
    OCCUPIED.update(DEFAULT_OCCUPIED)
    await callback.message.answer(
        "🧹 Сброшено! Остались только жёстко занятые: спраут, джинджер."
    )
    await callback.answer()


@dp.callback_query(F.data == "adm_stats")
async def adm_stats(callback: CallbackQuery):
    await callback.message.answer(
        f"📊 Статистика:\n"
        f"👥 Пользователей в боте: <b>{len(USERS)}</b>\n"
        f"🔒 Занято ролей: <b>{len(OCCUPIED)}</b>\n"
        f"📦 Всего ролей: <b>{len(VALID_ROLES)}</b>\n"
        f"⚙️ Бот: <b>{'включён' if BOT_ENABLED else 'выключен'}</b>",
        parse_mode="HTML"
    )
    await callback.answer()


@dp.callback_query(F.data == "adm_users")
async def adm_users(callback: CallbackQuery):
    if not USERS:
        await callback.message.answer("👥 Пользователей пока нет.")
    else:
        lines = []
        for uid, info in USERS.items():
            un = f"@{info['username']}" if info["username"] else "без_юзера"
            lines.append(f"• {info['name']} ({un}) — <code>{uid}</code>")
        text = f"👥 Пользователи ({len(USERS)}):\n" + "\n".join(lines)
        if len(text) > 4000:
            text = text[:4000] + "\n... (обрезано)"
        await callback.message.answer(text, parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "adm_toggle")
async def adm_toggle(callback: CallbackQuery):
    global BOT_ENABLED
    BOT_ENABLED = not BOT_ENABLED
    status = "включён" if BOT_ENABLED else "выключен"
    await callback.message.edit_reply_markup(reply_markup=kb_admin())
    await callback.answer(f"Бот {status}", show_alert=True)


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
