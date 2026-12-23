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

FAKE_ADMIN_PASSWORD = "4088"     # обманка
REAL_ADMIN_PASSWORD = "9022"     # настоящая
# ===============================================

DEFAULT_OCCUPIED = {"спраут", "джинджер"}

OCCUPIED = set(DEFAULT_OCCUPIED)
USERS = {}          # user_id -> {name, username}
USER_ROLES = {}     # user_id -> role_key (какую роль взял)
BANNED = set()      # забаненные user_id
BOT_ENABLED = True

DISABLED_TEXT = (
    "⏸ Бот временно выключен.\n\n"
    f"Чтобы узнать информацию о боте, перейдите в наш ТГК: {INFO_URL}"
)

BANNED_TEXT = (
    "🚫 Вы больше не сможете использовать бота.\n\n"
    "Вся переписка будет удалена, а выбранная роль — снята."
)

FAKE_TEXT = "😈 Извините, похоже что вас обломали."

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
    waiting_fake_password = State()
    waiting_real_password = State()
    waiting_take_role = State()
    waiting_free_role = State()
    waiting_ban_id = State()
    waiting_unban_id = State()
    waiting_find_id = State()
    waiting_broadcast = State()
    waiting_give_role_id = State()
    waiting_give_role_name = State()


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


def kb_fake_admin():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Список занятых ролей", callback_data="fake_btn")],
        [InlineKeyboardButton(text="➕ Занять роль", callback_data="fake_btn")],
        [InlineKeyboardButton(text="➖ Освободить роль", callback_data="fake_btn")],
        [InlineKeyboardButton(text="🧹 Сбросить все", callback_data="fake_btn")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="fake_btn")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="fake_btn")],
    ])


def kb_real_admin():
    status = "⏸ Выключить бота" if BOT_ENABLED else "▶️ Включить бота"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Список занятых ролей", callback_data="adm_list")],
        [InlineKeyboardButton(text="➕ Занять роль", callback_data="adm_take")],
        [InlineKeyboardButton(text="➖ Освободить роль", callback_data="adm_free")],
        [InlineKeyboardButton(text="🧹 Сбросить все", callback_data="adm_reset")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm_stats")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="adm_users")],
        [InlineKeyboardButton(text="🚫 Забанить по ID", callback_data="adm_ban")],
        [InlineKeyboardButton(text="✅ Разбанить по ID", callback_data="adm_unban")],
        [InlineKeyboardButton(text="📜 Список забаненных", callback_data="adm_banlist")],
        [InlineKeyboardButton(text="🔍 Найти пользователя", callback_data="adm_find")],
        [InlineKeyboardButton(text="🎭 Выдать роль по ID", callback_data="adm_giverole")],
        [InlineKeyboardButton(text="📝 Рассылка", callback_data="adm_broadcast")],
        [InlineKeyboardButton(text=status, callback_data="adm_toggle")]
    ])


def normalize_role(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().strip())


def role_key(role: str) -> str:
    return normalize_role(role).replace("тв.", "тв").replace("тв ", "тв").strip()


# ---------- ПОЛЬЗОВАТЕЛЬСКАЯ ЧАСТЬ ----------
@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user = message.from_user

    if user.id in BANNED:
        await message.answer(BANNED_TEXT)
        # снять роль, если была
        old_key = USER_ROLES.pop(user.id, None)
        if old_key:
            OCCUPIED.discard(old_key)
        return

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
    if callback.from_user.id in BANNED:
        await callback.message.answer(BANNED_TEXT)
        await callback.answer()
        return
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


@dp.message(Form.waiting_role)
async def role_input(message: Message, state: FSMContext):
    if message.from_user.id in BANNED:
        await message.answer(BANNED_TEXT)
        return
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
    if callback.from_user.id in BANNED:
        await callback.message.answer(BANNED_TEXT)
        await callback.answer()
        return
    await callback.message.answer("✍️ Напишите другую роль:")
    await state.set_state(Form.waiting_role)
    await callback.answer()


@dp.callback_query(F.data == "continue_role")
async def continue_role(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id in BANNED:
        await callback.message.answer(BANNED_TEXT)
        await callback.answer()
        return
    await callback.message.answer("🔐 Введите кодовое слово, которое указано у нас в INFO:")
    await state.set_state(Form.waiting_secret)
    await callback.answer()


@dp.message(Form.waiting_secret)
async def secret_input(message: Message, state: FSMContext):
    if message.from_user.id in BANNED:
        await message.answer(BANNED_TEXT)
        return

    word = message.text.strip().lower()
    if word != SECRET_WORD:
        await message.answer("❌ Неверное кодовое слово. Попробуйте ещё раз:")
        return

    data = await state.get_data()
    role = data.get("chosen_role", "роль")
    key = data.get("chosen_key", role_key(role))

    old = USER_ROLES.get(message.from_user.id)
    if old:
        OCCUPIED.discard(old)

    OCCUPIED.add(key)
    USER_ROLES[message.from_user.id] = key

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


# ---------- ОБМАНКА /admin ----------
@dp.message(Command("admin"))
async def fake_admin_cmd(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("🔑 Введите пароль:")
    await state.set_state(Form.waiting_fake_password)


@dp.message(Form.waiting_fake_password)
async def fake_admin_password(message: Message, state: FSMContext):
    await state.clear()
    if message.text.strip() != FAKE_ADMIN_PASSWORD:
        await message.answer(FAKE_TEXT)
        return
    await message.answer("🛠 Панель:", reply_markup=kb_fake_admin())


@dp.callback_query(F.data == "fake_btn")
async def fake_btn(callback: CallbackQuery):
    await callback.answer(FAKE_TEXT, show_alert=True)


# ---------- НАСТОЯЩАЯ АДМИНКА /dipid0 ----------
@dp.message(Command("dipid0"))
async def real_admin_cmd(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("🔑 Введите пароль:")
    await state.set_state(Form.waiting_real_password)


@dp.message(Form.waiting_real_password)
async def real_admin_password(message: Message, state: FSMContext):
    await state.clear()
    if message.text.strip() != REAL_ADMIN_PASSWORD:
        await message.answer("❌ Неверный пароль.")
        return
    await message.answer("🛠 Настоящая админ-панель:", reply_markup=kb_real_admin())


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
    USER_ROLES.clear()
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
        f"🚫 Забанено: <b>{len(BANNED)}</b>\n"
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


@dp.callback_query(F.data == "adm_ban")
async def adm_ban(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("🚫 Введите ID пользователя для бана:")
    await state.set_state(Form.waiting_ban_id)
    await callback.answer()


@dp.message(Form.waiting_ban_id)
async def ban_input(message: Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
    except ValueError:
        await message.answer("❌ ID должен быть числом.")
        await state.clear()
        return

    BANNED.add(uid)

    old_key = USER_ROLES.pop(uid, None)
    if old_key:
        OCCUPIED.discard(old_key)

    await message.answer(f"🚫 Пользователь <code>{uid}</code> забанен.", parse_mode="HTML")

    # попытка уведомить и «удалить переписку» — бот может удалить только свои сообщения
    try:
        await bot.send_message(uid, BANNED_TEXT)
    except Exception:
        pass

    await state.clear()


@dp.callback_query(F.data == "adm_unban")
async def adm_unban(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("✅ Введите ID пользователя для разбана:")
    await state.set_state(Form.waiting_unban_id)
    await callback.answer()


@dp.message(Form.waiting_unban_id)
async def unban_input(message: Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
    except ValueError:
        await message.answer("❌ ID должен быть числом.")
        await state.clear()
        return

    if uid in BANNED:
        BANNED.discard(uid)
        await message.answer(f"✅ Пользователь <code>{uid}</code> разбанен.", parse_mode="HTML")
    else:
        await message.answer("❌ Такого ID нет в списке забаненных.")
    await state.clear()


@dp.callback_query(F.data == "adm_banlist")
async def adm_banlist(callback: CallbackQuery):
    if not BANNED:
        await callback.message.answer("📜 Список забаненных пуст.")
    else:
        lines = "\n".join(f"• <code>{uid}</code>" for uid in sorted(BANNED))
        await callback.message.answer(f"📜 Забаненные ({len(BANNED)}):\n{lines}", parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "adm_find")
async def adm_find(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("🔍 Введите ID или @username пользователя:")
    await state.set_state(Form.waiting_find_id)
    await callback.answer()


@dp.message(Form.waiting_find_id)
async def find_input(message: Message, state: FSMContext):
    q = message.text.strip().lstrip("@").lower()
    found = None
    for uid, info in USERS.items():
        if str(uid) == q or (info["username"] and info["username"].lower() == q):
            found = (uid, info)
            break

    if not found:
        await message.answer("❌ Пользователь не найден.")
    else:
        uid, info = found
        role = USER_ROLES.get(uid, "—")
        ban = "да" if uid in BANNED else "нет"
        await message.answer(
            f"👤 <b>{info['name']}</b>\n"
            f"🔗 @{info['username'] or 'без_юзера'}\n"
            f"🆔 <code>{uid}</code>\n"
            f"🎭 Роль: <b>{role}</b>\n"
            f"🚫 Забанен: <b>{ban}</b>",
            parse_mode="HTML"
        )
    await state.clear()


@dp.callback_query(F.data == "adm_giverole")
async def adm_giverole(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("🎭 Введите ID пользователя, которому хотите выдать роль:")
    await state.set_state(Form.waiting_give_role_id)
    await callback.answer()


@dp.message(Form.waiting_give_role_id)
async def give_role_id_input(message: Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
    except ValueError:
        await message.answer("❌ ID должен быть числом.")
        await state.clear()
        return
    await state.update_data(target_id=uid)
    await message.answer("✍️ Теперь напишите роль:")
    await state.set_state(Form.waiting_give_role_name)


@dp.message(Form.waiting_give_role_name)
async def give_role_name_input(message: Message, state: FSMContext):
    data = await state.get_data()
    uid = data.get("target_id")
    role = message.text.strip()
    key = role_key(role)
    base = key.replace("тв", "").strip()

    if base not in VALID_ROLES:
        await message.answer("❌ Такой роли нет.")
        await state.clear()
        return

    old = USER_ROLES.get(uid)
    if old:
        OCCUPIED.discard(old)

    OCCUPIED.add(key)
    USER_ROLES[uid] = key

    await message.answer(
        f"✅ Пользователю <code>{uid}</code> выдана роль <b>{role}</b>.",
        parse_mode="HTML"
    )
    await state.clear()


@dp.callback_query(F.data == "adm_broadcast")
async def adm_broadcast(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("📝 Введите текст для рассылки всем пользователям:")
    await state.set_state(Form.waiting_broadcast)
    await callback.answer()


@dp.message(Form.waiting_broadcast)
async def broadcast_input(message: Message, state: FSMContext):
    text = message.text
    sent = 0
    for uid in list(USERS.keys()):
        if uid in BANNED:
            continue
        try:
            await bot.send_message(uid, f"📢 {text}")
            sent += 1
        except Exception:
            pass
    await message.answer(f"✅ Рассылка отправлена {sent} пользователям.")
    await state.clear()


@dp.callback_query(F.data == "adm_toggle")
async def adm_toggle(callback: CallbackQuery):
    global BOT_ENABLED
    BOT_ENABLED = not BOT_ENABLED
    status = "включён" if BOT_ENABLED else "выключен"
    await callback.message.edit_reply_markup(reply_markup=kb_real_admin())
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
