import asyncio
import re
import os
import json
import threading
from datetime import datetime, timedelta
from flask import Flask
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    Message, CallbackQuery, FSInputFile,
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
FAKE_ADMIN_PASSWORD = "4088"
REAL_ADMIN_PASSWORD = "9022"

TEMP_BAN_HOURS = 24
COOLDOWN_MINUTES = 5

CREATOR_ID = 6857297111          # ты — создатель
FRIEND_ID = 8329980441           # подруга — Джинджер
ADMIN_IDS = {CREATOR_ID, FRIEND_ID}
# ===============================================

DEFAULT_OCCUPIED = {"спраут", "джинджер"}

OCCUPIED = set(DEFAULT_OCCUPIED)
USERS = {}
USER_ROLES = {}
USER_ROLE_HISTORY = {}
USER_COOLDOWN = {}
BANNED = set()
TEMP_BANS = {}
BOT_ENABLED = True
TEST_MODE = False
LOGS = []
ROLE_POPULARITY = {}
WATCH_ROLES = {}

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

MAIN_ROLES = ["астро", "шелли", "ви", "спраут", "пеббл", "бобетт", "горди", "бэсси"]
TUNE_ROLES = ["поппи", "бокстен", "шримпо", "тудлс", "тиша", "финн", "брайтни",
              "космо", "теаган", "флаттер", "роджер", "глистен", "гиги", "конни",
              "луи", "ятта", "блот", "скрапс", "губ", "раззл", "даззл", "бруша",
              "ваксвелл", "сквирм", "руди", "джинджер", "коул", "рибекка",
              "эклипс", "соулвестер", "эггсон", "флайт", "кокоа"]
LORE_ROLES = ["денди", "дайл", "десса", "диода", "артур", "делайла", "деван",
              "остин", "сэм", "вероника", "шанон"]

DISABLED_TEXT = "⏸ <b>Бот временно выключен</b>\n━━━━━━━━━━━━━━━━━━\n\n" f"🔗 {INFO_URL}"
BANNED_TEXT = (
    "🚫 <b>Вы забанены</b>\n"
    "━━━━━━━━━━━━━━━━━━\n\n"
    "Вы больше не сможете использовать бота.\n"
    "Вся переписка будет удалена, а роль — снята."
)
FAKE_TEXT = "😈 Извините, похоже что вас обломали."


class Form(StatesGroup):
    waiting_role = State()
    waiting_secret = State()
    waiting_fake_password = State()
    waiting_real_password = State()
    waiting_take_role = State()
    waiting_free_role = State()
    waiting_ban_id = State()
    waiting_unban_id = State()
    waiting_find = State()
    waiting_broadcast = State()
    waiting_give_role_id = State()
    waiting_give_role_name = State()
    waiting_temp_ban_id = State()
    waiting_temp_ban_hours = State()
    waiting_add_role = State()
    waiting_del_role = State()
    waiting_ban_username = State()
    waiting_unban_username = State()
    waiting_history_id = State()
    waiting_reset_cd_id = State()
    waiting_custom_role = State()


bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


# ---------- УТИЛИТЫ ----------
def log_action(text: str):
    LOGS.append(f"{datetime.now().strftime('%H:%M')} — {text}")
    if len(LOGS) > 100:
        del LOGS[:-100]


def normalize_role(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().strip())


def role_key(role: str) -> str:
    return normalize_role(role).replace("тв.", "тв").replace("тв ", "тв").strip()


def is_banned(uid: int) -> bool:
    if uid in BANNED:
        return True
    if uid in TEMP_BANS:
        if datetime.now() < TEMP_BANS[uid]:
            return True
        del TEMP_BANS[uid]
    return False


def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS


def is_creator(uid: int) -> bool:
    return uid == CREATOR_ID


def has_cooldown(uid: int) -> bool:
    if is_admin(uid):
        return False
    until = USER_COOLDOWN.get(uid)
    return bool(until and datetime.now() < until)


def set_cooldown(uid: int):
    if not is_admin(uid):
        USER_COOLDOWN[uid] = datetime.now() + timedelta(minutes=COOLDOWN_MINUTES)


def greeting(uid: int, first_name: str) -> str:
    if uid == CREATOR_ID:
        return "Привет, создатель! 👑"
    if uid == FRIEND_ID:
        return "Привет, Джинджер! 🧡"
    return f"Привет, {first_name}! 👋"


# ---------- КЛАВИАТУРЫ ----------
def kb_rules():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📖 Прочитать правила", url=RULES_URL)],
        [InlineKeyboardButton(text="❓ Помощь", callback_data="help")],
        [InlineKeyboardButton(text="✅ Я прочитал, продолжить", callback_data="read_ok")]
    ])


def kb_role_categories():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎯 Мейны", callback_data="cat_main"),
         InlineKeyboardButton(text="🎵 Туны", callback_data="cat_tune")],
        [InlineKeyboardButton(text="📜 Лорные", callback_data="cat_lore"),
         InlineKeyboardButton(text="✍️ Ввести вручную", callback_data="manual_role")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_start")]
    ])


def kb_change_continue():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔁 Изменить", callback_data="change_role")],
        [InlineKeyboardButton(text="➡️ Продолжить", callback_data="continue_role")]
    ])


def kb_fake_admin():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Список", callback_data="fake_btn")],
        [InlineKeyboardButton(text="➕ Занять", callback_data="fake_btn")],
        [InlineKeyboardButton(text="➖ Освободить", callback_data="fake_btn")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="fake_btn")],
    ])


def kb_real_admin():
    status = "⏸ Выключить бота" if BOT_ENABLED else "▶️ Включить бота"
    test = "🧪 Тест: ВКЛ" if TEST_MODE else "🧪 Тест: ВЫКЛ"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Занятые роли", callback_data="adm_list"),
         InlineKeyboardButton(text="📊 Статистика", callback_data="adm_stats")],
        [InlineKeyboardButton(text="➕ Занять роль", callback_data="adm_take"),
         InlineKeyboardButton(text="➖ Освободить роль", callback_data="adm_free")],
        [InlineKeyboardButton(text="🧹 Сбросить все", callback_data="adm_reset"),
         InlineKeyboardButton(text="👥 Пользователи", callback_data="adm_users")],
        [InlineKeyboardButton(text="🚫 Бан навсегда", callback_data="adm_ban"),
         InlineKeyboardButton(text="⏳ Врем. бан", callback_data="adm_temp_ban")],
        [InlineKeyboardButton(text="✅ Разбанить", callback_data="adm_unban"),
         InlineKeyboardButton(text="📜 Бан-лист", callback_data="adm_banlist")],
        [InlineKeyboardButton(text="🔍 Найти", callback_data="adm_find"),
         InlineKeyboardButton(text="🎭 Выдать роль", callback_data="adm_giverole")],
        [InlineKeyboardButton(text="📝 Рассылка", callback_data="adm_broadcast"),
         InlineKeyboardButton(text="📜 Логи", callback_data="adm_logs")],
        [InlineKeyboardButton(text="📤 Экспорт", callback_data="adm_export"),
         InlineKeyboardButton(text="📥 Импорт", callback_data="adm_import")],
        [InlineKeyboardButton(text="➕ Добавить роль", callback_data="adm_addrole"),
         InlineKeyboardButton(text="➖ Удалить роль", callback_data="adm_delrole")],
        [InlineKeyboardButton(text="🧪 Тест", callback_data="adm_test"),
         InlineKeyboardButton(text=status, callback_data="adm_toggle")],
        [InlineKeyboardButton(text="🚫 Бан по @username", callback_data="adm_ban_un"),
         InlineKeyboardButton(text="✅ Разбан по @username", callback_data="adm_unban_un")],
        [InlineKeyboardButton(text="📊 Топ ролей", callback_data="adm_toppop"),
         InlineKeyboardButton(text="🌐 Онлайн", callback_data="adm_online")],
        [InlineKeyboardButton(text="🔄 Сброс КД", callback_data="adm_resetcd"),
         InlineKeyboardButton(text="📈 История", callback_data="adm_history")],
        [InlineKeyboardButton(text="🧽 Сбросить роль игрока", callback_data="adm_clear_role")]
    ])


# ---------- ПОЛЬЗОВАТЕЛЬСКАЯ ЧАСТЬ ----------
async def check_subscription(uid: int) -> bool:
    try:
        member = await bot.get_chat_member(CHANNEL_ID, uid)
        return member.status in ("member", "administrator", "creator")
    except Exception:
        return False


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user = message.from_user

    if is_banned(user.id):
        await message.answer(BANNED_TEXT, parse_mode="HTML")
        old_key = USER_ROLES.pop(user.id, None)
        if old_key:
            OCCUPIED.discard(old_key)
        return

    if user.id in USERS:
        USERS[user.id]["visits"] += 1
        USERS[user.id]["last_active"] = datetime.now()
    else:
        USERS[user.id] = {
            "name": user.full_name,
            "username": user.username or "",
            "visits": 1,
            "last_active": datetime.now()
        }
    log_action(f"start: {user.full_name} ({user.id})")

    if TEST_MODE and not is_admin(user.id):
        await message.answer("⏳ <b>Скоро</b>\nБот пока в тест-режиме.", parse_mode="HTML")
        return

    if not BOT_ENABLED:
        await message.answer(DISABLED_TEXT, parse_mode="HTML", disable_web_page_preview=True)
        return

    extra_buttons = []
    if is_admin(user.id):
        extra_buttons.append([InlineKeyboardButton(text="🛠 Админ-панель", callback_data="adm_open")])

    rows = [
        [InlineKeyboardButton(text="📖 Прочитать правила", url=RULES_URL)],
        [InlineKeyboardButton(text="❓ Помощь", callback_data="help")],
        [InlineKeyboardButton(text="✅ Я прочитал, продолжить", callback_data="read_ok")],
    ] + extra_buttons

    await message.answer(
        "✨ <b>G&S Cookery</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"{greeting(user.id, user.first_name)}\n"
        "Ты попал в бота по флуду <b>G&S Cookery</b>.\n\n"
        "📖 Сначала прочитай правила в канале,\n"
        "а затем нажми кнопку ниже 👇",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="HTML"
    )


@dp.callback_query(F.data == "help")
async def cb_help(callback: CallbackQuery):
    await callback.message.answer(
        "❓ <b>Помощь</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "• Выбери роль кнопками или вручную\n"
        "• Введи кодовое слово из INFO\n"
        "• Получи ссылку на флуд\n\n"
        "👤 Создатель: @Sprout322",
        parse_mode="HTML",
        disable_web_page_preview=True
    )
    await callback.answer()


@dp.callback_query(F.data == "back_start")
async def cb_back_start(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await cmd_start(callback.message, state)
    await callback.answer()


# ---------- ВЫБОР РОЛИ (КНОПКИ) ----------
@dp.callback_query(F.data == "read_ok")
async def read_ok(callback: CallbackQuery, state: FSMContext):
    if is_banned(callback.from_user.id):
        await callback.message.answer(BANNED_TEXT, parse_mode="HTML")
        await callback.answer()
        return
    if TEST_MODE and not is_admin(callback.from_user.id):
        await callback.answer("Скоро.", show_alert=True)
        return
    if not BOT_ENABLED:
        await callback.answer("Бот временно выключен.", show_alert=True)
        await callback.message.answer(DISABLED_TEXT, parse_mode="HTML", disable_web_page_preview=True)
        return

    if not is_admin(callback.from_user.id) and not await check_subscription(callback.from_user.id):
        await callback.message.answer(
            "❌ <b>Ты не подписан на INFO</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"Подпишись: {INFO_URL}\n\n"
            "После подписки нажми кнопку ещё раз 👇",
            parse_mode="HTML", disable_web_page_preview=True
        )
        await callback.answer()
        return

    # если роль уже выбрана — нельзя менять (кроме админов)
    if callback.from_user.id in USER_ROLES and not is_admin(callback.from_user.id):
        await callback.answer("Роль уже выбрана. Сменить нельзя.", show_alert=True)
        return

    await callback.message.answer(
        "🎭 <b>Выбери категорию</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Выбери роль кнопками или введи вручную:",
        reply_markup=kb_role_categories(),
        parse_mode="HTML"
    )
    await callback.answer()


def role_buttons(roles):
    rows = []
    row = []
    for r in roles:
        row.append(InlineKeyboardButton(text=r, callback_data=f"pick_{r}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="🔙 Назад", callback_data="read_ok")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@dp.callback_query(F.data == "cat_main")
async def cat_main(callback: CallbackQuery):
    await callback.message.edit_reply_markup(reply_markup=role_buttons(MAIN_ROLES))
    await callback.answer()


@dp.callback_query(F.data == "cat_tune")
async def cat_tune(callback: CallbackQuery):
    await callback.message.edit_reply_markup(reply_markup=role_buttons(TUNE_ROLES))
    await callback.answer()


@dp.callback_query(F.data == "cat_lore")
async def cat_lore(callback: CallbackQuery):
    await callback.message.edit_reply_markup(reply_markup=role_buttons(LORE_ROLES))
    await callback.answer()


@dp.callback_query(F.data == "manual_role")
async def manual_role(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("✍️ Напиши название роли (например: спраут или тв. спраут):")
    await state.set_state(Form.waiting_role)
    await callback.answer()


@dp.callback_query(F.data.startswith("pick_"))
async def pick_role(callback: CallbackQuery, state: FSMContext):
    role = callback.data[5:]
    key = role_key(role)
    uid = callback.from_user.id

    if uid in USER_ROLES and not is_admin(uid):
        await callback.answer("Роль уже выбрана.", show_alert=True)
        return
    if key in OCCUPIED:
        await callback.answer("🚫 Роль занята.", show_alert=True)
        return

    await state.update_data(chosen_role=role, chosen_key=key)
    await callback.message.answer(
        f"✅ <b>Роль «{role}» выбрана!</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Хочешь её поменять?",
        reply_markup=kb_change_continue(),
        parse_mode="HTML"
    )
    await callback.answer()


@dp.message(Form.waiting_role)
async def role_input(message: Message, state: FSMContext):
    if is_banned(message.from_user.id):
        await message.answer(BANNED_TEXT, parse_mode="HTML")
        return
    if message.from_user.id in USER_ROLES and not is_admin(message.from_user.id):
        await message.answer("🚫 Ты уже выбрал роль. Сменить нельзя.")
        await state.clear()
        return

    role = message.text.strip()
    key = role_key(role)
    base = key.replace("тв", "").strip()
    if base not in VALID_ROLES:
        await message.answer("❌ Такой роли нет.")
        return
    if key in OCCUPIED:
        await message.answer("🚫 Роль занята. Попробуй другую.")
        return

    await state.update_data(chosen_role=role, chosen_key=key)
    await message.answer(
        f"✅ <b>Роль «{role}» выбрана!</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Хочешь её поменять?",
        reply_markup=kb_change_continue(),
        parse_mode="HTML"
    )


@dp.callback_query(F.data == "change_role")
async def change_role(callback: CallbackQuery, state: FSMContext):
    if is_banned(callback.from_user.id):
        await callback.message.answer(BANNED_TEXT, parse_mode="HTML")
        await callback.answer()
        return
    if callback.from_user.id in USER_ROLES and not is_admin(callback.from_user.id):
        await callback.answer("Сменить роль нельзя.", show_alert=True)
        return
    await callback.message.answer(
        "🔁 Выбери категорию:", reply_markup=kb_role_categories()
    )
    await callback.answer()


@dp.callback_query(F.data == "continue_role")
async def continue_role(callback: CallbackQuery, state: FSMContext):
    if is_banned(callback.from_user.id):
        await callback.message.answer(BANNED_TEXT, parse_mode="HTML")
        await callback.answer()
        return
    await callback.message.answer(
        "🔐 <b>Кодовое слово</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Введи кодовое слово, которое указано у нас в INFO:",
        parse_mode="HTML"
    )
    await state.set_state(Form.waiting_secret)
    await callback.answer()


@dp.message(Form.waiting_secret)
async def secret_input(message: Message, state: FSMContext):
    if is_banned(message.from_user.id):
        await message.answer(BANNED_TEXT, parse_mode="HTML")
        return

    word = message.text.strip().lower()
    if word != SECRET_WORD:
        await message.answer("❌ Неверное кодовое слово. Попробуй ещё раз:")
        log_action(f"неверное слово: {message.from_user.full_name}")
        return

    data = await state.get_data()
    role = data.get("chosen_role", "роль")
    key = data.get("chosen_key", role_key(role))

    old = USER_ROLES.get(message.from_user.id)
    if old:
        OCCUPIED.discard(old)
        await notify_watchers(old)

    OCCUPIED.add(key)
    USER_ROLES[message.from_user.id] = key
    USER_ROLE_HISTORY.setdefault(message.from_user.id, []).append(role)
    ROLE_POPULARITY[key] = ROLE_POPULARITY.get(key, 0) + 1
    set_cooldown(message.from_user.id)
    log_action(f"роль: {message.from_user.full_name} → {role}")

    user = message.from_user
    report = (
        "🎭 <b>Новый выбор роли</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"👤 {user.full_name}\n"
        f"🔗 @{user.username or 'без_юзера'}\n"
        f"🆔 <code>{user.id}</code>\n"
        f"🎯 Роль: <b>{role}</b>\n"
        f"🕒 {datetime.now().strftime('%H:%M')}"
    )
    try:
        await bot.send_message(REPORT_CHAT_ID, report, parse_mode="HTML")
    except Exception as e:
        print("report error:", e)

    await message.answer(
        "🎉 <b>Кодовое слово верное!</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"Роль <b>{role}</b> закреплена за тобой!\n\n"
        f"👉 Переходи в наш флуд-чат:\n{FLOOD_URL}",
        parse_mode="HTML"
    )
    await state.clear()


async def notify_watchers(role_key_str: str):
    watchers = WATCH_ROLES.pop(role_key_str, set())
    for uid in watchers:
        try:
            await bot.send_message(
                uid,
                f"🔔 Роль <b>{role_key_str}</b> освободилась! Напиши /start чтобы выбрать.",
                parse_mode="HTML"
            )
        except Exception:
            pass


# ---------- ОБМАНКА ----------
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


# ---------- НАСТОЯЩАЯ АДМИНКА ----------
@dp.message(Command("dipid0"))
async def real_admin_cmd(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer("🔑 Введите пароль:")
    await state.set_state(Form.waiting_real_password)


@dp.callback_query(F.data == "adm_open")
async def adm_open(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer(FAKE_TEXT, show_alert=True)
        return
    await callback.message.answer(
        "🛠 <b>Админ-панель</b>\n━━━━━━━━━━━━━━━━━━\nВыбери действие:",
        reply_markup=kb_real_admin(),
        parse_mode="HTML"
    )
    await callback.answer()


@dp.message(Form.waiting_real_password)
async def real_admin_password(message: Message, state: FSMContext):
    await state.clear()
    if message.text.strip() != REAL_ADMIN_PASSWORD:
        await message.answer("❌ Неверный пароль.")
        return
    await message.answer(
        "🛠 <b>Админ-панель</b>\n━━━━━━━━━━━━━━━━━━\nВыбери действие:",
        reply_markup=kb_real_admin(),
        parse_mode="HTML"
    )


@dp.callback_query(F.data == "adm_list")
async def adm_list(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    lines = "\n".join(f"• {r}" for r in sorted(OCCUPIED)) or "пусто"
    await callback.message.answer(f"📋 <b>Занятые роли ({len(OCCUPIED)})</b>\n━━━━━━━━━━━━━━━━━━\n{lines}", parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "adm_take")
async def adm_take(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("➕ Напиши роль:")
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
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("➖ Напиши роль:")
    await state.set_state(Form.waiting_free_role)
    await callback.answer()


@dp.message(Form.waiting_free_role)
async def admin_free_input(message: Message, state: FSMContext):
    role = message.text.strip()
    key = role_key(role)
    if key in OCCUPIED:
        OCCUPIED.discard(key)
        await notify_watchers(key)
        await message.answer(f"✅ Роль <b>{role}</b> освобождена.", parse_mode="HTML")
    else:
        await message.answer("❌ Эта роль и так свободна.")
    await state.clear()


@dp.callback_query(F.data == "adm_reset")
async def adm_reset(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    OCCUPIED.clear()
    OCCUPIED.update(DEFAULT_OCCUPIED)
    USER_ROLES.clear()
    await callback.message.answer("🧹 Сброшено!")
    await callback.answer()


@dp.callback_query(F.data == "adm_stats")
async def adm_stats(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer(
        "📊 <b>Статистика</b>\n━━━━━━━━━━━━━━━━━━\n"
        f"👥 Пользователей: <b>{len(USERS)}</b>\n"
        f"🔒 Занято ролей: <b>{len(OCCUPIED)}</b>\n"
        f"📦 Всего ролей: <b>{len(VALID_ROLES)}</b>\n"
        f"🚫 Бан: <b>{len(BANNED)}</b>\n"
        f"⏳ Врем. бан: <b>{len(TEMP_BANS)}</b>\n"
        f"⚙️ Бот: <b>{'вкл' if BOT_ENABLED else 'выкл'}</b>\n"
        f"🧪 Тест: <b>{'вкл' if TEST_MODE else 'выкл'}</b>",
        parse_mode="HTML"
    )
    await callback.answer()


@dp.callback_query(F.data == "adm_users")
async def adm_users(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    if not USERS:
        await callback.message.answer("👥 Пользователей пока нет.")
    else:
        lines = []
        for uid, info in USERS.items():
            un = f"@{info['username']}" if info["username"] else "без_юзера"
            lines.append(f"• {info['name']} ({un}) — <code>{uid}</code>")
        text = f"👥 <b>Пользователи ({len(USERS)})</b>\n━━━━━━━━━━━━━━━━━━\n" + "\n".join(lines)
        if len(text) > 4000:
            text = text[:4000] + "\n... (обрезано)"
        await callback.message.answer(text, parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "adm_ban")
async def adm_ban(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("🚫 Введи ID:")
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
        await notify_watchers(old_key)
    await message.answer(f"🚫 <code>{uid}</code> забанен навсегда.", parse_mode="HTML")
    try:
        await bot.send_message(uid, BANNED_TEXT, parse_mode="HTML")
    except Exception:
        pass
    await state.clear()


@dp.callback_query(F.data == "adm_temp_ban")
async def adm_temp_ban(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("⏳ Введи ID:")
    await state.set_state(Form.waiting_temp_ban_id)
    await callback.answer()


@dp.message(Form.waiting_temp_ban_id)
async def temp_ban_id_input(message: Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
    except ValueError:
        await message.answer("❌ ID должен быть числом.")
        await state.clear()
        return
    await state.update_data(ban_id=uid)
    await message.answer(f"⏳ На сколько часов? (по умолч. {TEMP_BAN_HOURS}):")
    await state.set_state(Form.waiting_temp_ban_hours)


@dp.message(Form.waiting_temp_ban_hours)
async def temp_ban_hours_input(message: Message, state: FSMContext):
    try:
        hours = int(message.text.strip())
    except ValueError:
        hours = TEMP_BAN_HOURS
    data = await state.get_data()
    uid = data.get("ban_id")
    TEMP_BANS[uid] = datetime.now() + timedelta(hours=hours)
    old_key = USER_ROLES.pop(uid, None)
    if old_key:
        OCCUPIED.discard(old_key)
        await notify_watchers(old_key)
    await message.answer(f"⏳ <code>{uid}</code> забанен на {hours} ч.", parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "adm_unban")
async def adm_unban(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("✅ Введи ID:")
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
    ok = False
    if uid in BANNED:
        BANNED.discard(uid); ok = True
    if uid in TEMP_BANS:
        del TEMP_BANS[uid]; ok = True
    await message.answer("✅ Разбанен." if ok else "❌ Не был забанен.")
    await state.clear()


@dp.callback_query(F.data == "adm_banlist")
async def adm_banlist(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    lines = []
    if BANNED:
        lines.append("Навсегда:")
        lines += [f"• <code>{u}</code>" for u in sorted(BANNED)]
    if TEMP_BANS:
        lines.append("\nВременные:")
        for u, until in TEMP_BANS.items():
            lines.append(f"• <code>{u}</code> до {until.strftime('%H:%M %d.%m')}")
    await callback.message.answer(
        "📜 <b>Бан-лист</b>\n━━━━━━━━━━━━━━━━━━\n" +
        ("\n".join(lines) if lines else "пусто"),
        parse_mode="HTML"
    )
    await callback.answer()


@dp.callback_query(F.data == "adm_find")
async def adm_find(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("🔍 Введи ID или @username:")
    await state.set_state(Form.waiting_find)
    await callback.answer()


@dp.message(Form.waiting_find)
async def find_input(message: Message, state: FSMContext):
    q = message.text.strip().lstrip("@").lower()
    found = None
    for uid, info in USERS.items():
        if str(uid) == q or (info["username"] and info["username"].lower() == q):
            found = (uid, info)
            break
    if not found:
        await message.answer("❌ Не найден.")
    else:
        uid, info = found
        role = USER_ROLES.get(uid, "—")
        ban = "да" if uid in BANNED else ("врем." if uid in TEMP_BANS else "нет")
        await message.answer(
            "👤 <b>Профиль</b>\n━━━━━━━━━━━━━━━━━━\n"
            f"Имя: <b>{info['name']}</b>\n"
            f"Юзер: @{info['username'] or 'без_юзера'}\n"
            f"ID: <code>{uid}</code>\n"
            f"Роль: <b>{role}</b>\n"
            f"Бан: <b>{ban}</b>\n"
            f"Заходов: <b>{info['visits']}</b>",
            parse_mode="HTML"
        )
    await state.clear()


@dp.callback_query(F.data == "adm_giverole")
async def adm_giverole(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("🎭 Введи ID:")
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
    await message.answer("✍️ Напиши роль:")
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
        await notify_watchers(old)
    OCCUPIED.add(key)
    USER_ROLES[uid] = key
    USER_ROLE_HISTORY.setdefault(uid, []).append(role)
    await message.answer(f"✅ <code>{uid}</code> → <b>{role}</b>", parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "adm_broadcast")
async def adm_broadcast(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("📝 Текст рассылки:")
    await state.set_state(Form.waiting_broadcast)
    await callback.answer()


@dp.message(Form.waiting_broadcast)
async def broadcast_input(message: Message, state: FSMContext):
    sent = 0
    for uid in list(USERS.keys()):
        if is_banned(uid):
            continue
        try:
            await bot.send_message(uid, f"📢 <b>Рассылка</b>\n━━━━━━━━━━━━━━━━━━\n\n{message.text}", parse_mode="HTML")
            sent += 1
        except Exception:
            pass
    await message.answer(f"✅ Отправлено: {sent}")
    await state.clear()


@dp.callback_query(F.data == "adm_logs")
async def adm_logs(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    if not LOGS:
        await callback.message.answer("📜 Логов нет.")
    else:
        await callback.message.answer("📜 <b>Логи</b>\n━━━━━━━━━━━━━━━━━━\n" + "\n".join(LOGS[-30:]), parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "adm_export")
async def adm_export(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    data = {
        "occupied": list(OCCUPIED),
        "users": {str(k): {
            "name": v["name"], "username": v["username"],
            "visits": v["visits"], "last_active": v["last_active"].isoformat()
        } for k, v in USERS.items()},
        "user_roles": {str(k): v for k, v in USER_ROLES.items()},
        "user_role_history": {str(k): v for k, v in USER_ROLE_HISTORY.items()},
        "banned": list(BANNED),
        "temp_bans": {str(k): v.isoformat() for k, v in TEMP_BANS.items()},
        "valid_roles": list(VALID_ROLES),
        "role_popularity": ROLE_POPULARITY,
    }
    path = "/tmp/export.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    await callback.message.answer_document(FSInputFile(path, filename="export.json"))
    await callback.answer()


@dp.callback_query(F.data == "adm_import")
async def adm_import(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("📥 Отправь JSON-файл как документ.")
    await callback.answer()


@dp.message(F.document)
async def import_file(message: Message):
    if not is_admin(message.from_user.id):
        return
    try:
        file = await bot.get_file(message.document.file_id)
        data = json.loads((await bot.download_file(file.file_path)).read().decode("utf-8"))
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}")
        return
    OCCUPIED.clear()
    OCCUPIED.update(data.get("occupied", DEFAULT_OCCUPIED))
    USERS.clear()
    for k, v in data.get("users", {}).items():
        USERS[int(k)] = {
            "name": v["name"], "username": v.get("username", ""),
            "visits": v.get("visits", 1),
            "last_active": datetime.fromisoformat(v["last_active"]) if v.get("last_active") else datetime.now()
        }
    USER_ROLES.clear()
    USER_ROLES.update({int(k): v for k, v in data.get("user_roles", {}).items()})
    USER_ROLE_HISTORY.clear()
    USER_ROLE_HISTORY.update({int(k): v for k, v in data.get("user_role_history", {}).items()})
    BANNED.clear()
    BANNED.update(data.get("banned", []))
    TEMP_BANS.clear()
    for k, v in data.get("temp_bans", {}).items():
        TEMP_BANS[int(k)] = datetime.fromisoformat(v)
    VALID_ROLES.clear()
    VALID_ROLES.update(data.get("valid_roles", VALID_ROLES))
    ROLE_POPULARITY.clear()
    ROLE_POPULARITY.update(data.get("role_popularity", {}))
    await message.answer("✅ Импорт выполнен.")


@dp.callback_query(F.data == "adm_addrole")
async def adm_addrole(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("➕ Введи новую роль:")
    await state.set_state(Form.waiting_add_role)
    await callback.answer()


@dp.message(Form.waiting_add_role)
async def addrole_input(message: Message, state: FSMContext):
    role = message.text.strip().lower()
    VALID_ROLES.add(role)
    await message.answer(f"✅ Роль <b>{role}</b> добавлена.", parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "adm_delrole")
async def adm_delrole(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("➖ Введи роль для удаления:")
    await state.set_state(Form.waiting_del_role)
    await callback.answer()


@dp.message(Form.waiting_del_role)
async def delrole_input(message: Message, state: FSMContext):
    role = message.text.strip().lower()
    if role in VALID_ROLES:
        VALID_ROLES.discard(role)
        await message.answer(f"✅ Роль <b>{role}</b> удалена.", parse_mode="HTML")
    else:
        await message.answer("❌ Такой роли нет.")
    await state.clear()


@dp.callback_query(F.data == "adm_test")
async def adm_test(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    global TEST_MODE
    TEST_MODE = not TEST_MODE
    await callback.message.edit_reply_markup(reply_markup=kb_real_admin())
    await callback.answer(f"Тест: {'вкл' if TEST_MODE else 'выкл'}", show_alert=True)


@dp.callback_query(F.data == "adm_toggle")
async def adm_toggle(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    global BOT_ENABLED
    BOT_ENABLED = not BOT_ENABLED
    await callback.message.edit_reply_markup(reply_markup=kb_real_admin())
    await callback.answer(f"Бот {'включён' if BOT_ENABLED else 'выключен'}", show_alert=True)


@dp.callback_query(F.data == "adm_ban_un")
async def adm_ban_un(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("🚫 Введи @username:")
    await state.set_state(Form.waiting_ban_username)
    await callback.answer()


@dp.message(Form.waiting_ban_username)
async def ban_un_input(message: Message, state: FSMContext):
    q = message.text.strip().lstrip("@").lower()
    found = None
    for uid, info in USERS.items():
        if info["username"] and info["username"].lower() == q:
            found = uid
            break
    if not found:
        await message.answer("❌ Пользователь не найден.")
    else:
        BANNED.add(found)
        old_key = USER_ROLES.pop(found, None)
        if old_key:
            OCCUPIED.discard(old_key)
            await notify_watchers(old_key)
        await message.answer(f"🚫 <code>{found}</code> (@{q}) забанен.", parse_mode="HTML")
        try:
            await bot.send_message(found, BANNED_TEXT, parse_mode="HTML")
        except Exception:
            pass
    await state.clear()


@dp.callback_query(F.data == "adm_unban_un")
async def adm_unban_un(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("✅ Введи @username:")
    await state.set_state(Form.waiting_unban_username)
    await callback.answer()


@dp.message(Form.waiting_unban_username)
async def unban_un_input(message: Message, state: FSMContext):
    q = message.text.strip().lstrip("@").lower()
    found = None
    for uid, info in USERS.items():
        if info["username"] and info["username"].lower() == q:
            found = uid
            break
    if not found:
        await message.answer("❌ Пользователь не найден.")
    else:
        ok = False
        if found in BANNED:
            BANNED.discard(found); ok = True
        if found in TEMP_BANS:
            del TEMP_BANS[found]; ok = True
        await message.answer("✅ Разбанен." if ok else "❌ Не был забанен.")
    await state.clear()


@dp.callback_query(F.data == "adm_toppop")
async def adm_toppop(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    if not ROLE_POPULARITY:
        await callback.message.answer("📊 Пока нет данных.")
    else:
        top = sorted(ROLE_POPULARITY.items(), key=lambda x: x[1], reverse=True)[:15]
        lines = "\n".join(f"{i}. {r} — <b>{c}</b>" for i, (r, c) in enumerate(top, 1))
        await callback.message.answer("📊 <b>Топ ролей</b>\n━━━━━━━━━━━━━━━━━━\n" + lines, parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "adm_online")
async def adm_online(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    now = datetime.now()
    online = [
        (uid, info) for uid, info in USERS.items()
        if info.get("last_active") and (now - info["last_active"]).total_seconds() < 86400
    ]
    if not online:
        await callback.message.answer("🌐 За последние 24 часа никого.")
    else:
        lines = "\n".join(
            f"• {info['name']} (@{info['username'] or 'без_юзера'}) — <code>{uid}</code>"
            for uid, info in online[:30]
        )
        await callback.message.answer(
            f"🌐 <b>Активные за 24ч ({len(online)})</b>\n━━━━━━━━━━━━━━━━━━\n" + lines,
            parse_mode="HTML"
        )
    await callback.answer()


@dp.callback_query(F.data == "adm_resetcd")
async def adm_resetcd(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("🔄 Введи ID:")
    await state.set_state(Form.waiting_reset_cd_id)
    await callback.answer()


@dp.message(Form.waiting_reset_cd_id)
async def reset_cd_input(message: Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
    except ValueError:
        await message.answer("❌ ID должен быть числом.")
        await state.clear()
        return
    USER_COOLDOWN.pop(uid, None)
    await message.answer(f"✅ КД для <code>{uid}</code> сброшен.", parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "adm_history")
async def adm_history(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("📈 Введи ID:")
    await state.set_state(Form.waiting_history_id)
    await callback.answer()


@dp.message(Form.waiting_history_id)
async def history_input(message: Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
    except ValueError:
        await message.answer("❌ ID должен быть числом.")
        await state.clear()
        return
    hist = USER_ROLE_HISTORY.get(uid, [])
    if not hist:
        await message.answer("📈 История пуста.")
    else:
        lines = "\n".join(f"• {r}" for r in hist[-20:])
        await callback.message.answer(
            f"📈 <b>История ({uid})</b>\n━━━━━━━━━━━━━━━━━━\n" + lines,
            parse_mode="HTML"
        )
    await state.clear()


@dp.callback_query(F.data == "adm_clear_role")
async def adm_clear_role(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.answer("🧽 Введи ID игрока, у которого снять роль:")
    await state.set_state(Form.waiting_custom_role)
    await callback.answer()


@dp.message(Form.waiting_custom_role)
async def clear_role_input(message: Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
    except ValueError:
        await message.answer("❌ ID должен быть числом.")
        await state.clear()
        return
    old = USER_ROLES.pop(uid, None)
    if old:
        OCCUPIED.discard(old)
        await notify_watchers(old)
        await message.answer(f"✅ Роль у <code>{uid}</code> снята.", parse_mode="HTML")
    else:
        await message.answer("❌ У него нет роли.")
    await state.clear()


# ---------- FLASK ----------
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
