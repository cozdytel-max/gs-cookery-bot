import asyncio
import re
import os
import json
import random
import threading
import psycopg2
from psycopg2.extras import RealDictCursor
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
HELPER_CHAT_ID = -1005828034484
LOG_CHAT_ID = -5368840476

RULES_URL = "https://t.me/+3yz5MEvm9uxmNTBi"
INFO_URL = "https://t.me/+3yz5MEvm9uxmNTBi"
FLOOD_URL = "https://t.me/+RZzJyznFuB4zOTI6"

SECRET_WORD = "котёнок"
FAKE_ADMIN_PASSWORD = "4088"
REAL_ADMIN_PASSWORD = "9022"

TEMP_BAN_HOURS = 24
HELPER_COOLDOWN_MINUTES = 5
HELPER_AUTO_DELETE_SECONDS = 300

CREATOR_ID = 6857297111
FRIEND_ID = 8329980441

DATABASE_URL = os.environ.get("DATABASE_URL")
# ===============================================

DEFAULT_OCCUPIED = {"спраут", "джинджер"}
BOT_ENABLED = True
TEST_MODE = False
TEST_PAUSED = False
TEST_START_TIME = None
TEST_LOGS = []
HELPER_ENABLED = True

CREATOR_IDS = {CREATOR_ID, FRIEND_ID}

VALID_ROLES = {
    "астро", "шелли", "ви", "спраут", "пеббл", "бобетт", "горди", "бэсси",
    "поппи", "бокстен", "шримпо", "тудлс", "тиша", "финн", "брайтни", "космо",
    "теаган", "флаттер", "роджер", "глистен", "гиги", "конни", "луи", "ятта",
    "блот", "скрапс", "губ", "раззл", "даззл", "бруша", "ваксвелл", "сквирм",
    "руди", "джинджер", "коул", "рибекка", "эклипс", "соулвестер", "эггсон",
    "флайт", "кокоа", "денди", "дайл", "десса", "диода", "артур", "делайла",
    "деван", "остин", "сэм", "вероника", "шанон",
}

MAIN_ROLES = ["астро", "шелли", "ви", "спраут", "пеббл", "бобетт", "горди", "бэсси"]
TUNE_ROLES = ["поппи", "бокстен", "шримпо", "тудлс", "тиша", "финн", "брайтни",
              "космо", "теаган", "флаттер", "роджер", "глистен", "гиги", "конни",
              "луи", "ятта", "блот", "скрапс", "губ", "раззл", "даззл", "бруша",
              "ваксвелл", "сквирм", "руди", "джинджер", "коул", "рибекка",
              "эклипс", "соулвестер", "эггсон", "флайт", "кокоа"]
LORE_ROLES = ["денди", "дайл", "десса", "диода", "артур", "делайла", "деван",
              "остин", "сэм", "вероника", "шанон"]

DISABLED_TEXT = f"🚧 <b>Бот на паузе</b>\n━━━━━━━━━━━━━━━━━━\n\nМы скоро вернёмся! 😉\n🔗 {INFO_URL}"
BANNED_TEXT = ("🚫 <b>Вы заблокированы</b>\n━━━━━━━━━━━━━━━━━━\n\n"
               "Вы больше не сможете использовать бота.\n"
               "Вся переписка удалена, роль снята. 🥀")
FAKE_TEXT = "😈 Извините, похоже что вас обломали."
TEST_PAUSED_TEXT = "⏳ Тест-режим на паузе. Попробуйте позже."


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
    waiting_clear_role_id = State()
    waiting_who = State()
    waiting_helper_text = State()
    waiting_admin_answer = State()
    waiting_ban_duration = State()
    waiting_chat_message = State()
    waiting_allow_chat_id = State()
    waiting_allow_role_id = State()
    waiting_make_admin_id = State()
    waiting_remove_admin_id = State()


bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


# ---------- ЛОГИ В ГРУППУ ----------
async def log_to_group(text: str):
    try:
        await bot.send_message(LOG_CHAT_ID, text, parse_mode="HTML")
    except Exception:
        pass


async def log_user_message(message: Message):
    user = message.from_user
    text = message.text or message.caption or "(без текста)"
    tag = ""
    if is_creator(user.id):
        tag = "👑 <b>Создатель</b>\n"
    elif is_admin_db(user.id):
        tag = "🛡 <b>Админ</b>\n"
    await log_to_group(
        "📥 <b>Входящее</b>\n" + tag +
        f"👤 {user.full_name} (@{user.username or 'без_юзера'})\n"
        f"🆔 <code>{user.id}</code>\n"
        f"💬 {text}"
    )


async def log_bot_message(user_id: int, text: str):
    await log_to_group(
        "📤 <b>Ответ бота</b>\n"
        f"🆔 <code>{user_id}</code>\n"
        f"💬 {text}"
    )


# ---------- БАЗА ДАННЫХ ----------
def get_conn():
    return psycopg2.connect(DATABASE_URL, sslmode="require")


def init_db():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    uid BIGINT PRIMARY KEY, name TEXT, username TEXT,
                    visits INTEGER DEFAULT 1, last_active TIMESTAMP DEFAULT NOW()
                )
            """)
            cur.execute("CREATE TABLE IF NOT EXISTS roles (uid BIGINT PRIMARY KEY, role TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS occupied (role TEXT PRIMARY KEY)")
            cur.execute("CREATE TABLE IF NOT EXISTS banned (uid BIGINT PRIMARY KEY)")
            cur.execute("CREATE TABLE IF NOT EXISTS temp_bans (uid BIGINT PRIMARY KEY, until TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS history (uid BIGINT, role TEXT, ts TIMESTAMP DEFAULT NOW())")
            cur.execute("CREATE TABLE IF NOT EXISTS popularity (role TEXT PRIMARY KEY, cnt INTEGER DEFAULT 0)")
            cur.execute("CREATE TABLE IF NOT EXISTS logs (ts TIMESTAMP DEFAULT NOW(), text TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS test_snapshot (id INTEGER PRIMARY KEY, data JSONB)")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS helper_requests (
                    id SERIAL PRIMARY KEY, uid BIGINT, name TEXT, username TEXT,
                    text TEXT, status TEXT DEFAULT 'open', admin_answer TEXT,
                    created_at TIMESTAMP DEFAULT NOW(), closed_at TIMESTAMP,
                    group_msg_id BIGINT
                )
            """)
            cur.execute("ALTER TABLE helper_requests ADD COLUMN IF NOT EXISTS group_msg_id BIGINT")
            cur.execute("CREATE TABLE IF NOT EXISTS helper_cooldown (uid BIGINT PRIMARY KEY, until TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS helper_chat (uid BIGINT PRIMARY KEY, req_id INTEGER)")
            cur.execute("CREATE TABLE IF NOT EXISTS chat_blocked (uid BIGINT PRIMARY KEY)")
            cur.execute("CREATE TABLE IF NOT EXISTS role_change_allowed (uid BIGINT PRIMARY KEY)")
            cur.execute("CREATE TABLE IF NOT EXISTS admins (uid BIGINT PRIMARY KEY)")
            cur.execute("SELECT COUNT(*) FROM occupied")
            if cur.fetchone()[0] == 0:
                for r in DEFAULT_OCCUPIED:
                    cur.execute("INSERT INTO occupied (role) VALUES (%s) ON CONFLICT DO NOTHING", (r,))
        conn.commit()


def db_get_occupied():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT role FROM occupied")
            return {row[0] for row in cur.fetchall()}


def db_add_occupied(role):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO occupied (role) VALUES (%s) ON CONFLICT DO NOTHING", (role,))
        conn.commit()


def db_remove_occupied(role):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM occupied WHERE role = %s", (role,))
        conn.commit()


def db_get_user_role(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT role FROM roles WHERE uid = %s", (uid,))
            row = cur.fetchone()
            return row[0] if row else None


def db_set_user_role(uid, role):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO roles (uid, role) VALUES (%s, %s) ON CONFLICT (uid) DO UPDATE SET role = %s",
                        (uid, role, role))
        conn.commit()


def db_remove_user_role(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT role FROM roles WHERE uid = %s", (uid,))
            row = cur.fetchone()
            cur.execute("DELETE FROM roles WHERE uid = %s", (uid,))
        conn.commit()
        return row[0] if row else None


def db_upsert_user(uid, name, username):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO users (uid, name, username) VALUES (%s, %s, %s)
                ON CONFLICT (uid) DO UPDATE SET visits = users.visits + 1, last_active = NOW(),
                name = %s, username = %s
            """, (uid, name, username, name, username))
        conn.commit()


def db_get_user(uid):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM users WHERE uid = %s", (uid,))
            return cur.fetchone()


def db_get_all_users():
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM users ORDER BY last_active DESC")
            return cur.fetchall()


def db_find_user(q):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM users WHERE LOWER(username) = %s OR CAST(uid AS TEXT) = %s", (q.lower(), q))
            return cur.fetchone()


def db_add_history(uid, role):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO history (uid, role) VALUES (%s, %s)", (uid, role))
        conn.commit()


def db_get_history(uid, limit=20):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT role FROM history WHERE uid = %s ORDER BY ts DESC LIMIT %s", (uid, limit))
            return [row[0] for row in cur.fetchall()][::-1]


def db_add_popularity(role):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO popularity (role, cnt) VALUES (%s, 1) ON CONFLICT (role) DO UPDATE SET cnt = popularity.cnt + 1", (role,))
        conn.commit()


def db_get_popularity():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT role, cnt FROM popularity ORDER BY cnt DESC LIMIT 15")
            return cur.fetchall()


def db_is_banned(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM banned WHERE uid = %s", (uid,))
            if cur.fetchone():
                return True
            cur.execute("SELECT until FROM temp_bans WHERE uid = %s", (uid,))
            row = cur.fetchone()
            if row:
                if datetime.now() < row[0]:
                    return True
                cur.execute("DELETE FROM temp_bans WHERE uid = %s", (uid,))
                conn.commit()
    return False


def db_ban(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO banned (uid) VALUES (%s) ON CONFLICT DO NOTHING", (uid,))
            cur.execute("DELETE FROM temp_bans WHERE uid = %s", (uid,))
        conn.commit()


def db_temp_ban(uid, hours):
    until = datetime.now() + timedelta(hours=hours)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO temp_bans (uid, until) VALUES (%s, %s) ON CONFLICT (uid) DO UPDATE SET until = %s",
                        (uid, until, until))
        conn.commit()


def db_unban(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM banned WHERE uid = %s", (uid,))
            cur.execute("DELETE FROM temp_bans WHERE uid = %s", (uid,))
        conn.commit()


def db_get_banlist():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT uid FROM banned")
            banned = [row[0] for row in cur.fetchall()]
            cur.execute("SELECT uid, until FROM temp_bans")
            temp = cur.fetchall()
    return banned, temp


def db_log(text):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO logs (text) VALUES (%s)", (text,))
        conn.commit()


def db_get_logs(limit=30):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT ts, text FROM logs ORDER BY ts DESC LIMIT %s", (limit,))
            return [(row[0].strftime("%H:%M"), row[1]) for row in cur.fetchall()][::-1]


def db_clear_logs():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM logs")
        conn.commit()


def db_save_snapshot():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT role FROM occupied")
            occ = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT uid, role FROM roles")
            roles = {str(u): r for u, r in cur.fetchall()}
            cur.execute("SELECT uid FROM banned")
            banned = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT uid, until FROM temp_bans")
            temp = [(u, until.isoformat()) for u, until in cur.fetchall()]
            data = {"occupied": occ, "roles": roles, "banned": banned, "temp": temp}
            cur.execute("INSERT INTO test_snapshot (id, data) VALUES (1, %s) ON CONFLICT (id) DO UPDATE SET data = %s",
                        (json.dumps(data), json.dumps(data)))
        conn.commit()


def db_restore_snapshot():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT data FROM test_snapshot WHERE id = 1")
            row = cur.fetchone()
            if not row:
                return
            data = row[0]
            cur.execute("DELETE FROM occupied")
            for r in data.get("occupied", DEFAULT_OCCUPIED):
                cur.execute("INSERT INTO occupied (role) VALUES (%s) ON CONFLICT DO NOTHING", (r,))
            cur.execute("DELETE FROM roles")
            for uid, role in data.get("roles", {}).items():
                cur.execute("INSERT INTO roles (uid, role) VALUES (%s, %s)", (int(uid), role))
            cur.execute("DELETE FROM banned")
            for uid in data.get("banned", []):
                cur.execute("INSERT INTO banned (uid) VALUES (%s) ON CONFLICT DO NOTHING", (uid,))
            cur.execute("DELETE FROM temp_bans")
            for uid, until in data.get("temp", []):
                cur.execute("INSERT INTO temp_bans (uid, until) VALUES (%s, %s)", (uid, datetime.fromisoformat(until)))
            cur.execute("DELETE FROM test_snapshot WHERE id = 1")
        conn.commit()


# ---------- ПОДДЕРЖКА ----------
def db_create_helper_request(uid, name, username, text):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO helper_requests (uid, name, username, text) VALUES (%s, %s, %s, %s) RETURNING id",
                (uid, name, username, text)
            )
            req_id = cur.fetchone()[0]
        conn.commit()
        return req_id


def db_get_helper_request(req_id):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM helper_requests WHERE id = %s", (req_id,))
            return cur.fetchone()


def db_close_helper_request(req_id, answer):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE helper_requests SET status = 'closed', admin_answer = %s, closed_at = NOW() WHERE id = %s",
                        (answer, req_id))
        conn.commit()


def db_get_open_helper_requests():
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM helper_requests WHERE status = 'open' ORDER BY created_at DESC")
            return cur.fetchall()


def db_helper_cooldown(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT until FROM helper_cooldown WHERE uid = %s", (uid,))
            row = cur.fetchone()
            if row and datetime.now() < row[0]:
                return (row[0] - datetime.now()).total_seconds()
            cur.execute("DELETE FROM helper_cooldown WHERE uid = %s", (uid,))
            conn.commit()
    return 0


def db_set_helper_cooldown(uid):
    until = datetime.now() + timedelta(minutes=HELPER_COOLDOWN_MINUTES)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO helper_cooldown (uid, until) VALUES (%s, %s) ON CONFLICT (uid) DO UPDATE SET until = %s",
                        (uid, until, until))
        conn.commit()


def db_set_chat(uid, req_id):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO helper_chat (uid, req_id) VALUES (%s, %s) ON CONFLICT (uid) DO UPDATE SET req_id = %s",
                        (uid, req_id, req_id))
        conn.commit()


def db_get_chat(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT req_id FROM helper_chat WHERE uid = %s", (uid,))
            row = cur.fetchone()
            return row[0] if row else None


def db_clear_chat(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM helper_chat WHERE uid = %s", (uid,))
        conn.commit()


def db_block_chat(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO chat_blocked (uid) VALUES (%s) ON CONFLICT DO NOTHING", (uid,))
        conn.commit()


def db_unblock_chat(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM chat_blocked WHERE uid = %s", (uid,))
        conn.commit()


def db_is_chat_blocked(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM chat_blocked WHERE uid = %s", (uid,))
            return bool(cur.fetchone())


def db_allow_role_change(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO role_change_allowed (uid) VALUES (%s) ON CONFLICT DO NOTHING", (uid,))
        conn.commit()


def db_is_role_change_allowed(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM role_change_allowed WHERE uid = %s", (uid,))
            ok = bool(cur.fetchone())
            if ok:
                cur.execute("DELETE FROM role_change_allowed WHERE uid = %s", (uid,))
                conn.commit()
            return ok


def db_add_admin(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO admins (uid) VALUES (%s) ON CONFLICT DO NOTHING", (uid,))
        conn.commit()


def db_remove_admin(uid):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM admins WHERE uid = %s", (uid,))
        conn.commit()


def db_get_admins():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT uid FROM admins")
            return [row[0] for row in cur.fetchall()]


def is_creator(uid: int) -> bool:
    return uid in CREATOR_IDS


def is_admin_db(uid: int) -> bool:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM admins WHERE uid = %s", (uid,))
            return bool(cur.fetchone())


def is_admin(uid: int) -> bool:
    return is_creator(uid) or is_admin_db(uid)


# ---------- УТИЛИТЫ ----------
def normalize_role(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().strip())


def role_key(role: str) -> str:
    return normalize_role(role).replace("тв.", "тв").replace("тв ", "тв").strip()


def greeting(uid: int, first_name: str) -> str:
    if uid == CREATOR_ID: return "Привет, создатель! 👑"
    if uid == FRIEND_ID: return "Привет, Джинджер! 🧡"
    return f"Привет, {first_name}! 👋"


def pick_random_free():
    occupied = db_get_occupied()
    free = [r for r in VALID_ROLES if r not in occupied]
    return random.choice(free) if free else None


def log_action(text: str):
    db_log(text)
    if TEST_MODE:
        TEST_LOGS.append(text)
    if len(TEST_LOGS) > 200:
        del TEST_LOGS[:-200]


def kb_rules():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📖 Прочитать правила", url=RULES_URL)],
        [InlineKeyboardButton(text="❓ Помощь", callback_data="help")],
        [InlineKeyboardButton(text="📨 Связаться с админом", callback_data="contact_admin")],
        [InlineKeyboardButton(text="✅ Я прочитал(а), продолжить", callback_data="read_ok")]
    ])


def kb_role_categories():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎯 Мейны", callback_data="cat_main"),
         InlineKeyboardButton(text="🎵 Туны", callback_data="cat_tune")],
        [InlineKeyboardButton(text="📜 Лорные", callback_data="cat_lore"),
         InlineKeyboardButton(text="✍️ Ввести вручную", callback_data="manual_role")],
        [InlineKeyboardButton(text="🎲 Мне повезёт", callback_data="random_role"),
         InlineKeyboardButton(text="👀 Все роли", callback_data="all_roles")],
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
    if is_creator(callback.from_user.id):
        rows = [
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
            [InlineKeyboardButton(text="🧪 Тест-панель", callback_data="adm_testpanel"),
             InlineKeyboardButton(text="⏸ Выключить бота" if BOT_ENABLED else "▶️ Включить бота", callback_data="adm_toggle")],
            [InlineKeyboardButton(text="🚫 Бан по @username", callback_data="adm_ban_un"),
             InlineKeyboardButton(text="✅ Разбан по @username", callback_data="adm_unban_un")],
            [InlineKeyboardButton(text="📊 Топ ролей", callback_data="adm_toppop"),
             InlineKeyboardButton(text="🌐 Онлайн", callback_data="adm_online")],
            [InlineKeyboardButton(text="📈 История", callback_data="adm_history"),
             InlineKeyboardButton(text="🧽 Снять роль", callback_data="adm_clear_role")],
            [InlineKeyboardButton(text="🎭 Кто взял роль", callback_data="adm_who"),
             InlineKeyboardButton(text="🧹 Очистить логи", callback_data="adm_clearlogs")],
            [InlineKeyboardButton(text="✅ Разрешить чат", callback_data="adm_allow_chat"),
             InlineKeyboardButton(text="🎭 Разрешить смену", callback_data="adm_allow_role")],
            [InlineKeyboardButton(text="🛡 Назначить админа", callback_data="adm_make_admin"),
             InlineKeyboardButton(text="❌ Снять админа", callback_data="adm_remove_admin")],
            [InlineKeyboardButton(text="📜 Логи в ЛС", callback_data="adm_logs_ls")],
            [InlineKeyboardButton(text="🧪 Тест: ВКЛ" if TEST_MODE else "🧪 Тест: ВЫКЛ", callback_data="adm_test_toggle")]
        ]
    else:
        rows = [
            [InlineKeyboardButton(text="📋 Занятые роли", callback_data="adm_list"),
             InlineKeyboardButton(text="📊 Статистика", callback_data="adm_stats")],
            [InlineKeyboardButton(text="👥 Пользователи", callback_data="adm_users"),
             InlineKeyboardButton(text="🔍 Найти", callback_data="adm_find")],
            [InlineKeyboardButton(text="📜 Логи", callback_data="adm_logs"),
             InlineKeyboardButton(text="🌐 Онлайн", callback_data="adm_online")],
            [InlineKeyboardButton(text="📊 Топ ролей", callback_data="adm_toppop"),
             InlineKeyboardButton(text="📈 История", callback_data="adm_history")],
            [InlineKeyboardButton(text="🎭 Кто взял роль", callback_data="adm_who"),
             InlineKeyboardButton(text="🧹 Очистить логи", callback_data="adm_clearlogs")],
        ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_test_panel():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="▶️ Включить тест", callback_data="test_on"),
         InlineKeyboardButton(text="⏹ Выключить тест", callback_data="test_off")],
        [InlineKeyboardButton(text="⏸ Пауза", callback_data="test_pause"),
         InlineKeyboardButton(text="▶️ Продолжить", callback_data="test_resume")],
        [InlineKeyboardButton(text="🎲 Случайная роль себе", callback_data="test_random_self"),
         InlineKeyboardButton(text="🧹 Сброс тестовых", callback_data="test_reset")],
        [InlineKeyboardButton(text="📊 Что в тесте", callback_data="test_status"),
         InlineKeyboardButton(text="📜 Тест-логи", callback_data="test_logs")],
        [InlineKeyboardButton(text="🔁 Снимок", callback_data="test_resnapshot"),
         InlineKeyboardButton(text="🧽 Массовый сброс", callback_data="test_mass_clear")],
        [InlineKeyboardButton(text="🎭 Массовая выдача", callback_data="test_mass_give"),
         InlineKeyboardButton(text="🗑 Очистить тест-логи", callback_data="test_cleardata")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")]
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
    await log_user_message(message)
    user = message.from_user
    if db_is_banned(user.id):
        await message.answer(BANNED_TEXT, parse_mode="HTML")
        old = db_remove_user_role(user.id)
        if old: db_remove_occupied(old)
        return
    db_upsert_user(user.id, user.full_name, user.username or "")
    log_action(f"start: {user.full_name} ({user.id})")
    if TEST_MODE and TEST_PAUSED and not is_admin(user.id):
        await message.answer(TEST_PAUSED_TEXT); return
    if TEST_MODE and not is_admin(user.id):
        await message.answer("⏳ <b>Скоро</b>\nБот пока в тест-режиме.", parse_mode="HTML"); return
    if not BOT_ENABLED:
        await message.answer(DISABLED_TEXT, parse_mode="HTML", disable_web_page_preview=True); return

    rows = [
        [InlineKeyboardButton(text="📖 Прочитать правила", url=RULES_URL)],
        [InlineKeyboardButton(text="❓ Помощь", callback_data="help")],
        [InlineKeyboardButton(text="📨 Связаться с админом", callback_data="contact_admin")],
        [InlineKeyboardButton(text="✅ Я прочитал(а), продолжить", callback_data="read_ok")],
    ]
    if is_admin(user.id):
        rows.append([InlineKeyboardButton(text="🛠 Админ-панель", callback_data="adm_open")])

    await message.answer(
        "✨ <b>G&S Cookery</b>\n━━━━━━━━━━━━━━━━━━\n\n"
        f"{greeting(user.id, user.first_name)}\n"
        "Ты попал в бота по флуду <b>G&S Cookery</b>.\n\n"
        "📖 Сначала прочитай правила в канале,\nа затем нажми кнопку ниже 👇",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="HTML"
    )


@dp.callback_query(F.data == "help")
async def cb_help(callback: CallbackQuery):
    await callback.message.answer(
        "❓ <b>Помощь</b>\n━━━━━━━━━━━━━━━━━━\n\n"
        "• Выбери роль кнопками или вручную\n"
        "• Есть «Мне повезёт» — случайная роль\n"
        "• Введи кодовое слово из INFO\n"
        "• Получи ссылку на флуд\n\n"
        "👤 Создатель: @Sprout322",
        parse_mode="HTML", disable_web_page_preview=True
    )
    await callback.answer()


@dp.callback_query(F.data == "back_start")
async def cb_back_start(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await cmd_start(callback.message, state)
    await callback.answer()


@dp.callback_query(F.data == "all_roles")
async def cb_all_roles(callback: CallbackQuery):
    occupied = db_get_occupied()
    lines = []
    for cat, roles in [("Мейны", MAIN_ROLES), ("Туны", TUNE_ROLES), ("Лорные", LORE_ROLES)]:
        lines.append(f"<b>{cat}:</b>")
        for r in roles:
            lines.append(f"{'🔒' if r in occupied else '🟢'} {r}")
    text = "👀 <b>Все роли</b>\n━━━━━━━━━━━━━━━━━━\n" + "\n".join(lines)
    if len(text) > 4000: text = text[:4000] + "\n..."
    await callback.message.answer(text, parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "random_role")
async def cb_random_role(callback: CallbackQuery, state: FSMContext):
    uid = callback.from_user.id
    if db_get_user_role(uid) and not is_admin(uid) and not db_is_role_change_allowed(uid):
        await callback.answer("Роль уже выбрана.", show_alert=True); return
    r = pick_random_free()
    if not r:
        await callback.answer("Все роли заняты.", show_alert=True); return
    key = role_key(r)
    await state.update_data(chosen_role=r, chosen_key=key)
    await callback.message.answer(
        f"🎲 <b>Случайная роль: {r}</b>\n━━━━━━━━━━━━━━━━━━\n\nХочешь её поменять?",
        reply_markup=kb_change_continue(), parse_mode="HTML"
    )
    await callback.answer()


@dp.callback_query(F.data == "read_ok")
async def read_ok(callback: CallbackQuery, state: FSMContext):
    if db_is_banned(callback.from_user.id):
        await callback.message.answer(BANNED_TEXT, parse_mode="HTML"); await callback.answer(); return
    if TEST_MODE and TEST_PAUSED and not is_admin(callback.from_user.id):
        await callback.answer("Тест на паузе.", show_alert=True); return
    if TEST_MODE and not is_admin(callback.from_user.id):
        await callback.answer("Скоро.", show_alert=True); return
    if not BOT_ENABLED:
        await callback.answer("Бот выключен.", show_alert=True)
        await callback.message.answer(DISABLED_TEXT, parse_mode="HTML", disable_web_page_preview=True); return
    if not is_admin(callback.from_user.id) and not await check_subscription(callback.from_user.id):
        await callback.message.answer(
            "❌ <b>Ты не подписан на INFO</b>\n━━━━━━━━━━━━━━━━━━\n\n"
            f"Подпишись: {INFO_URL}\n\nПосле подписки нажми кнопку ещё раз 👇",
            parse_mode="HTML", disable_web_page_preview=True
        ); await callback.answer(); return
    if db_get_user_role(callback.from_user.id) and not is_admin(callback.from_user.id) and not db_is_role_change_allowed(callback.from_user.id):
        await callback.answer("Роль уже выбрана. Сменить может только админ.", show_alert=True); return
    await callback.message.answer(
        "🎭 <b>Выбери категорию</b>\n━━━━━━━━━━━━━━━━━━\n\n"
        "Выбери роль кнопками, «Мне повезёт» или вручную:",
        reply_markup=kb_role_categories(), parse_mode="HTML"
    )
    await callback.answer()


def role_buttons(roles):
    rows = []; row = []
    for r in roles:
        row.append(InlineKeyboardButton(text=r, callback_data=f"pick_{r}"))
        if len(row) == 2:
            rows.append(row); row = []
    if row: rows.append(row)
    rows.append([InlineKeyboardButton(text="🔙 Назад", callback_data="read_ok")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@dp.callback_query(F.data == "cat_main")
async def cat_main(callback: CallbackQuery):
    await callback.message.edit_reply_markup(reply_markup=role_buttons(MAIN_ROLES)); await callback.answer()


@dp.callback_query(F.data == "cat_tune")
async def cat_tune(callback: CallbackQuery):
    await callback.message.edit_reply_markup(reply_markup=role_buttons(TUNE_ROLES)); await callback.answer()


@dp.callback_query(F.data == "cat_lore")
async def cat_lore(callback: CallbackQuery):
    await callback.message.edit_reply_markup(reply_markup=role_buttons(LORE_ROLES)); await callback.answer()


@dp.callback_query(F.data == "manual_role")
async def manual_role(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("✍️ Напиши название роли:")
    await state.set_state(Form.waiting_role); await callback.answer()


@dp.callback_query(F.data.startswith("pick_"))
async def pick_role(callback: CallbackQuery, state: FSMContext):
    role = callback.data[5:]; key = role_key(role); uid = callback.from_user.id
    if db_get_user_role(uid) and not is_admin(uid) and not db_is_role_change_allowed(uid):
        await callback.answer("Роль уже выбрана.", show_alert=True); return
    if key in db_get_occupied():
        await callback.answer("🚫 Роль занята.", show_alert=True); return
    await state.update_data(chosen_role=role, chosen_key=key)
    await callback.message.answer(
        f"✅ <b>Роль «{role}» выбрана!</b>\n━━━━━━━━━━━━━━━━━━\n\nХочешь её поменять?",
        reply_markup=kb_change_continue(), parse_mode="HTML"
    ); await callback.answer()


@dp.message(Form.waiting_role)
async def role_input(message: Message, state: FSMContext):
    await log_user_message(message)
    if db_is_banned(message.from_user.id):
        await message.answer(BANNED_TEXT, parse_mode="HTML"); return
    if db_get_user_role(message.from_user.id) and not is_admin(message.from_user.id) and not db_is_role_change_allowed(message.from_user.id):
        await message.answer("🚫 Ты уже выбрал роль. Сменить может только админ."); await state.clear(); return
    role = message.text.strip(); key = role_key(role)
    if key.replace("тв", "").strip() not in VALID_ROLES:
        await message.answer("❌ Такой роли нет."); return
    if key in db_get_occupied():
        await message.answer("🚫 Роль занята. Попробуй другую."); return
    await state.update_data(chosen_role=role, chosen_key=key)
    await message.answer(
        f"✅ <b>Роль «{role}» выбрана!</b>\n━━━━━━━━━━━━━━━━━━\n\nХочешь её поменять?",
        reply_markup=kb_change_continue(), parse_mode="HTML"
    )


@dp.callback_query(F.data == "change_role")
async def change_role(callback: CallbackQuery, state: FSMContext):
    if db_get_user_role(callback.from_user.id) and not is_admin(callback.from_user.id) and not db_is_role_change_allowed(callback.from_user.id):
        await callback.answer("Сменить роль может только админ.", show_alert=True); return
    await callback.message.answer("🔁 Выбери категорию:", reply_markup=kb_role_categories()); await callback.answer()


@dp.callback_query(F.data == "continue_role")
async def continue_role(callback: CallbackQuery, state: FSMContext):
    if is_admin(callback.from_user.id):
        await finalize_role(callback.message, state, callback.from_user); await callback.answer(); return
    await callback.message.answer(
        "🔐 <b>Кодовое слово</b>\n━━━━━━━━━━━━━━━━━━\n\nВведи кодовое слово из INFO:",
        parse_mode="HTML"
    )
    await state.set_state(Form.waiting_secret); await callback.answer()


@dp.message(Form.waiting_secret)
async def secret_input(message: Message, state: FSMContext):
    await log_user_message(message)
    if message.text.strip().lower() != SECRET_WORD:
        await message.answer("❌ Неверное кодовое слово.")
        log_action(f"неверное слово: {message.from_user.full_name}"); return
    await finalize_role(message, state, message.from_user)


async def finalize_role(target_message: Message, state: FSMContext, user):
    data = await state.get_data()
    role = data.get("chosen_role", "роль"); key = data.get("chosen_key", role_key(role))
    old = db_remove_user_role(user.id)
    if old: db_remove_occupied(old)
    db_add_occupied(key); db_set_user_role(user.id, key)
    db_add_history(user.id, role); db_add_popularity(key)
    log_action(f"роль: {user.full_name} → {role}")
    report = (
        "🎭 <b>Новый выбор роли</b>\n━━━━━━━━━━━━━━━━━━\n"
        f"👤 {user.full_name}\n🔗 @{user.username or 'без_юзера'}\n"
        f"🆔 <code>{user.id}</code>\n🎯 Роль: <b>{role}</b>\n"
        f"🕒 {datetime.now().strftime('%H:%M')}"
    )
    try: await bot.send_message(REPORT_CHAT_ID, report, parse_mode="HTML")
    except Exception as e: print("report error:", e)
    msg = (
        "🎉 <b>Роль закреплена!</b>\n━━━━━━━━━━━━━━━━━━\n\n"
        f"Роль <b>{role}</b> закреплена за тобой!\n\n👉 Переходи в наш флуд-чат:\n{FLOOD_URL}"
    )
    await target_message.answer(msg, parse_mode="HTML")
    await log_bot_message(user.id, msg)
    await state.clear()


# ---------- ЧАТ С АДМИНОМ ----------
@dp.callback_query(F.data == "contact_admin")
async def cb_contact_admin(callback: CallbackQuery, state: FSMContext):
    if db_is_banned(callback.from_user.id):
        await callback.answer("Ты забанен.", show_alert=True); return
    if db_is_chat_blocked(callback.from_user.id) and not is_admin(callback.from_user.id):
        await callback.answer("⏳ Поддержка для тебя временно закрыта. Жди, пока админ разрешит.", show_alert=True); return
    if not HELPER_ENABLED:
        await callback.answer("Поддержка сейчас недоступна.", show_alert=True); return
    if not is_admin(callback.from_user.id):
        cd = db_helper_cooldown(callback.from_user.id)
        if cd > 0:
            mins = int(cd // 60) + 1
            await callback.answer(f"⏳ Подожди ~{mins} мин.", show_alert=True); return
    msg = (
        "📨 <b>Обращение в поддержку</b>\n━━━━━━━━━━━━━━━━━━\n\n"
        "Вы обратились в поддержку. На вашу просьбу отреагирует админ! Ожидайте…\n\n"
        "⚠️ Переписка удалится через 5 минут.\n\n"
        "Напиши свой вопрос одним сообщением:"
    )
    await callback.message.answer(msg, parse_mode="HTML")
    await callback.answer()
    await state.set_state(Form.waiting_helper_text)


@dp.message(Form.waiting_helper_text)
async def helper_text_input(message: Message, state: FSMContext):
    await log_user_message(message)
    uid = message.from_user.id
    if db_is_banned(uid):
        await message.answer(BANNED_TEXT, parse_mode="HTML"); await state.clear(); return
    text = message.text.strip()
    if len(text) < 3:
        await message.answer("❌ Слишком короткое сообщение."); return
    req_id = db_create_helper_request(uid, message.from_user.full_name, message.from_user.username or "", text)
    if not is_admin(uid): db_set_helper_cooldown(uid)
    db_set_chat(uid, req_id)
    if not is_creator(uid):
        db_block_chat(uid)
    log_action(f"обращение #{req_id} от {message.from_user.full_name}")

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Принять", callback_data=f"accept_req_{req_id}"),
         InlineKeyboardButton(text="🚫 Заблокировать", callback_data=f"ban_req_{req_id}")],
        [InlineKeyboardButton(text="👤 Профиль", callback_data=f"profile_req_{req_id}"),
         InlineKeyboardButton(text="🗑 Закрыть", callback_data=f"close_req_{req_id}")]
    ])
    try:
        sent = await bot.send_message(
            HELPER_CHAT_ID,
            "📨 <b>Новый запрос в поддержку</b>\n━━━━━━━━━━━━━━━━━━\n"
            f"👤 {message.from_user.full_name}\n"
            f"🔗 @{message.from_user.username or 'без_юзера'}\n"
            f"🆔 <code>{uid}</code>\n🕒 {datetime.now().strftime('%H:%M')}\n\n"
            f"💬 {text}\n\n<i>#{req_id}</i>",
            parse_mode="HTML", reply_markup=kb
        )
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE helper_requests SET group_msg_id = %s WHERE id = %s", (sent.message_id, req_id))
            conn.commit()
    except Exception as e:
        await message.answer(f"⚠️ Не удалось передать: {e}"); await state.clear(); return

    reply_msg = await message.answer(
        "📨 Ваше обращение отправлено!\n"
        "Админ ответит сюда. Через 5 минут переписка удалится, и писать снова можно будет только после разрешения админа. 👇"
    )
    await log_bot_message(uid, "Обращение отправлено")
    if not is_creator(uid):
        asyncio.create_task(auto_delete_chat(uid, [reply_msg.message_id, sent.message_id]))
    await state.clear()


async def auto_delete_chat(uid: int, message_ids: list):
    await asyncio.sleep(HELPER_AUTO_DELETE_SECONDS)
    for mid in message_ids:
        try:
            await bot.delete_message(chat_id=uid, message_id=mid)
        except Exception:
            pass
    if not is_creator(uid):
        db_block_chat(uid)
        try:
            await bot.send_message(uid, "🕒 Переписка удалена. Чтобы написать снова — попроси админа разрешить чат.")
        except Exception:
            pass


# ---------- КНОПКИ В ГРУППЕ ПОДДЕРЖКИ ----------
@dp.callback_query(F.data.startswith("close_req_"))
async def cb_close_request(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    req_id = int(callback.data.split("_")[2])
    req = db_get_helper_request(req_id)
    if not req: await callback.answer("Не найдено.", show_alert=True); return
    if req["status"] == "closed":
        await callback.answer("Уже закрыт.", show_alert=True); return
    db_close_helper_request(req_id, "Закрыто админом")
    db_clear_chat(req["uid"])
    await callback.message.answer(f"🔒 Обращение #{req_id} закрыто.")
    try:
        await bot.send_message(req["uid"], "🔒 Ваше обращение закрыто администрацией.")
    except Exception:
        pass
    await callback.answer()


@dp.callback_query(F.data.startswith("accept_req_"))
async def cb_accept_request(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Только для админов.", show_alert=True); return
    req_id = int(callback.data.split("_")[2])
    req = db_get_helper_request(req_id)
    if not req: await callback.answer("Не найдено.", show_alert=True); return
    if req["status"] == "closed":
        await callback.answer("Уже закрыт.", show_alert=True); return
    await callback.message.answer(
        f"✍️ Введите ответ для <b>{req['name']}</b> (обращение #{req_id}):",
        parse_mode="HTML"
    )
    await state.update_data(req_id=req_id); await state.set_state(Form.waiting_admin_answer); await callback.answer()


@dp.message(Form.waiting_admin_answer)
async def admin_answer_input(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    data = await state.get_data(); req_id = data.get("req_id")
    req = db_get_helper_request(req_id)
    if not req: await message.answer("❌ Запрос не найден."); await state.clear(); return
    answer = message.text.strip()
    db_close_helper_request(req_id, answer)
    try:
        await bot.send_message(req["uid"],
            f"📬 <b>Ответ администрации</b>\n━━━━━━━━━━━━━━━━━━\n\n{answer}", parse_mode="HTML")
    except Exception: pass
    await message.answer(f"✅ Ответ отправлен. Обращение #{req_id} закрыто.")
    await state.clear()


@dp.callback_query(F.data.startswith("profile_req_"))
async def cb_profile_request(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    req_id = int(callback.data.split("_")[2])
    req = db_get_helper_request(req_id)
    if not req: await callback.answer("Не найдено.", show_alert=True); return
    u = db_get_user(req["uid"]); role = db_get_user_role(req["uid"]) or "—"
    ban = "да" if db_is_banned(req["uid"]) else "нет"; visits = u["visits"] if u else 0
    await callback.message.answer(
        "👤 <b>Профиль игрока</b>\n━━━━━━━━━━━━━━━━━━\n"
        f"Имя: <b>{req['name']}</b>\nЮзер: @{req['username'] or 'без_юзера'}\n"
        f"ID: <code>{req['uid']}</code>\nРоль: <b>{role}</b>\nБан: <b>{ban}</b>\nЗаходов: <b>{visits}</b>",
        parse_mode="HTML"
    ); await callback.answer()


@dp.callback_query(F.data.startswith("ban_req_"))
async def cb_ban_request(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id):
        await callback.answer("Только для создателей.", show_alert=True); return
    req_id = int(callback.data.split("_")[2])
    req = db_get_helper_request(req_id)
    if not req: await callback.answer("Не найдено.", show_alert=True); return
    await callback.message.answer(
        f"🚫 На сколько заблокировать <b>{req['name']}</b>?\n"
        "Введи часы (например: `24`) или `навсегда`:",
        parse_mode="HTML"
    )
    await state.update_data(ban_uid=req["uid"], req_id=req_id)
    await state.set_state(Form.waiting_ban_duration); await callback.answer()


@dp.message(Form.waiting_ban_duration)
async def ban_duration_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    data = await state.get_data(); uid = data.get("ban_uid"); req_id = data.get("req_id")
    arg = message.text.strip().lower()
    if arg in ("навсегда", "forever", "0"):
        db_ban(uid); await message.answer(f"🚫 <code>{uid}</code> забанен навсегда.", parse_mode="HTML")
    else:
        try: hours = int(arg)
        except ValueError: await message.answer("❌ Введи число часов или «навсегда»."); return
        db_temp_ban(uid, hours); await message.answer(f"⏳ <code>{uid}</code> забанен на {hours} ч.", parse_mode="HTML")
    old = db_remove_user_role(uid)
    if old: db_remove_occupied(old)
    try: await bot.send_message(uid, BANNED_TEXT, parse_mode="HTML")
    except Exception: pass
    if req_id: db_close_helper_request(req_id, "Заблокирован")
    await state.clear()


# ---------- КОМАНДЫ В ГРУППЕ ОБРАЩЕНИЙ ----------
@dp.message(Command("!"))
async def helper_toggle(message: Message):
    if message.chat.id != HELPER_CHAT_ID or not is_admin(message.from_user.id): return
    global HELPER_ENABLED
    HELPER_ENABLED = not HELPER_ENABLED
    await message.answer(f"📨 Приём обращений: <b>{'ВКЛ' if HELPER_ENABLED else 'ВЫКЛ'}</b>", parse_mode="HTML")


@dp.message(Command("fun"))
async def helper_fun(message: Message):
    if message.chat.id != HELPER_CHAT_ID or not is_admin(message.from_user.id): return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Активные обращения", callback_data="help_list")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="help_stats")],
        [InlineKeyboardButton(text="🧹 Очистить", callback_data="help_clear")],
        [InlineKeyboardButton(text="🔕 Приём: ВКЛ/ВЫКЛ", callback_data="help_toggle")]
    ])
    await message.answer("🛠 <b>Действия поддержки</b>", reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data == "help_list")
async def cb_help_list(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    reqs = db_get_open_helper_requests()
    if not reqs: await callback.message.answer("📋 Активных обращений нет.")
    else:
        lines = [f"#{r['id']} — {r['name']}: {r['text'][:50]}..." for r in reqs]
        await callback.message.answer("📋 <b>Активные обращения</b>\n" + "\n".join(lines), parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "help_stats")
async def cb_help_stats(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM helper_requests"); total = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM helper_requests WHERE status='closed'"); closed = cur.fetchone()[0]
    await callback.message.answer(
        f"📊 Всего: <b>{total}</b>\nЗакрыто: <b>{closed}</b>\nОткрыто: <b>{total - closed}</b>", parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "help_clear")
async def cb_help_clear(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    with get_conn() as conn:
        with conn.cursor() as cur: cur.execute("DELETE FROM helper_requests")
        conn.commit()
    await callback.message.answer("🧹 Все обращения очищены."); await callback.answer()


@dp.callback_query(F.data == "help_toggle")
async def cb_help_toggle(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    global HELPER_ENABLED
    HELPER_ENABLED = not HELPER_ENABLED
    await callback.answer(f"Приём: {'ВКЛ' if HELPER_ENABLED else 'ВЫКЛ'}", show_alert=True)


# ---------- ОБМАНКА ----------
@dp.message(Command("admin"))
async def fake_admin_cmd(message: Message, state: FSMContext):
    await state.clear(); await message.answer("🔑 Введите пароль:")
    await state.set_state(Form.waiting_fake_password)


@dp.message(Form.waiting_fake_password)
async def fake_admin_password(message: Message, state: FSMContext):
    await state.clear()
    if message.text.strip() != FAKE_ADMIN_PASSWORD:
        await message.answer(FAKE_TEXT); return
    await message.answer("🛠 Панель:", reply_markup=kb_fake_admin())


@dp.callback_query(F.data == "fake_btn")
async def fake_btn(callback: CallbackQuery):
    await callback.answer(FAKE_TEXT, show_alert=True)


# ---------- НАСТОЯЩАЯ АДМИНКА ----------
@dp.message(Command("dipid0"))
async def real_admin_cmd(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    await state.clear(); await message.answer("🔑 Введите пароль:")
    await state.set_state(Form.waiting_real_password)


@dp.callback_query(F.data == "adm_open")
async def adm_open(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer(FAKE_TEXT, show_alert=True); return
    await callback.message.answer(
        "🛠 <b>Админ-панель</b>\n━━━━━━━━━━━━━━━━━━\nВыбери действие:",
        reply_markup=kb_real_admin(), parse_mode="HTML"
    ); await callback.answer()


@dp.callback_query(F.data == "adm_back")
async def adm_back(callback: CallbackQuery):
    await callback.message.edit_reply_markup(reply_markup=kb_real_admin()); await callback.answer()


@dp.message(Form.waiting_real_password)
async def real_admin_password(message: Message, state: FSMContext):
    await state.clear()
    if message.text.strip() != REAL_ADMIN_PASSWORD:
        await message.answer("❌ Неверный пароль."); return
    await message.answer(
        "🛠 <b>Админ-панель</b>\n━━━━━━━━━━━━━━━━━━\nВыбери действие:",
        reply_markup=kb_real_admin(), parse_mode="HTML"
    )# ---------- ТЕСТ-ПАНЕЛЬ ----------
@dp.callback_query(F.data == "adm_testpanel")
async def adm_testpanel(callback: CallbackQuery):
    if not is_creator(callback.from_user.id): return
    await callback.message.edit_reply_markup(reply_markup=kb_test_panel()); await callback.answer()


@dp.callback_query(F.data == "test_on")
async def test_on(callback: CallbackQuery):
    global TEST_MODE, TEST_START_TIME
    if not is_creator(callback.from_user.id): return
    if not TEST_MODE:
        db_save_snapshot(); TEST_MODE = True; TEST_START_TIME = datetime.now()
    await callback.answer("Тест включён. Снимок сохранён.", show_alert=True)


@dp.callback_query(F.data == "test_off")
async def test_off(callback: CallbackQuery):
    global TEST_MODE, TEST_PAUSED, TEST_START_TIME
    if not is_creator(callback.from_user.id): return
    if TEST_MODE:
        db_restore_snapshot(); TEST_MODE = False; TEST_PAUSED = False; TEST_START_TIME = None
    await callback.answer("Тест выключен. Данные восстановлены.", show_alert=True)


@dp.callback_query(F.data == "test_pause")
async def test_pause(callback: CallbackQuery):
    global TEST_PAUSED
    if not is_creator(callback.from_user.id): return
    TEST_PAUSED = True; await callback.answer("Пауза.", show_alert=True)


@dp.callback_query(F.data == "test_resume")
async def test_resume(callback: CallbackQuery):
    global TEST_PAUSED
    if not is_creator(callback.from_user.id): return
    TEST_PAUSED = False; await callback.answer("Продолжено.", show_alert=True)


@dp.callback_query(F.data == "test_random_self")
async def test_random_self(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    r = pick_random_free()
    if not r: await callback.answer("Все заняты.", show_alert=True); return
    key = role_key(r); await state.update_data(chosen_role=r, chosen_key=key)
    await finalize_role(callback.message, state, callback.from_user); await callback.answer()


@dp.callback_query(F.data == "test_reset")
async def test_reset(callback: CallbackQuery):
    if not is_creator(callback.from_user.id): return
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM roles")
            cur.execute("DELETE FROM occupied")
            for r in DEFAULT_OCCUPIED:
                cur.execute("INSERT INTO occupied (role) VALUES (%s) ON CONFLICT DO NOTHING", (r,))
        conn.commit()
    await callback.answer("Тестовые роли сброшены.", show_alert=True)


@dp.callback_query(F.data == "test_status")
async def test_status(callback: CallbackQuery):
    if not is_creator(callback.from_user.id): return
    elapsed = str(datetime.now() - TEST_START_TIME).split(".")[0] if TEST_START_TIME else "—"
    await callback.message.answer(
        f"📊 <b>Тест-режим</b>: {'ВКЛ' if TEST_MODE else 'ВЫКЛ'}\n"
        f"⏸ Пауза: {'да' if TEST_PAUSED else 'нет'}\n"
        f"⏱ Длительность: {elapsed}\n"
        f"👥 Пользователей: {len(db_get_all_users())}\n"
        f"🔒 Занято: {len(db_get_occupied())}\n"
        f"📜 Тест-логов: {len(TEST_LOGS)}",
        parse_mode="HTML"
    ); await callback.answer()


@dp.callback_query(F.data == "test_logs")
async def test_logs(callback: CallbackQuery):
    if not is_creator(callback.from_user.id): return
    if not TEST_LOGS: await callback.message.answer("📜 Тест-логов нет.")
    else: await callback.message.answer("📜 <b>Тест-логи</b>\n" + "\n".join(TEST_LOGS[-30:]), parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "adm_test_toggle")
async def adm_test_toggle(callback: CallbackQuery):
    global TEST_MODE
    if not is_creator(callback.from_user.id): return
    if not TEST_MODE:
        db_save_snapshot(); TEST_MODE = True
    else:
        db_restore_snapshot(); TEST_MODE = False
    await callback.message.edit_reply_markup(reply_markup=kb_real_admin())
    await callback.answer(f"Тест: {'ВКЛ' if TEST_MODE else 'ВЫКЛ'}", show_alert=True)


@dp.callback_query(F.data == "test_resnapshot")
async def test_resnapshot(callback: CallbackQuery):
    if not is_creator(callback.from_user.id): return
    db_save_snapshot(); await callback.answer("Снимок обновлён.", show_alert=True)


@dp.callback_query(F.data == "test_mass_clear")
async def test_mass_clear(callback: CallbackQuery):
    if not is_creator(callback.from_user.id): return
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM roles")
            cur.execute("DELETE FROM occupied")
            for r in DEFAULT_OCCUPIED:
                cur.execute("INSERT INTO occupied (role) VALUES (%s) ON CONFLICT DO NOTHING", (r,))
        conn.commit()
    await callback.answer("Массовый сброс ролей.", show_alert=True)


@dp.callback_query(F.data == "test_mass_give")
async def test_mass_give(callback: CallbackQuery):
    if not is_creator(callback.from_user.id): return
    free = [r for r in VALID_ROLES if r not in db_get_occupied()]
    for u in db_get_all_users():
        uid = u["uid"]
        if is_admin(uid) or db_is_banned(uid) or db_get_user_role(uid): continue
        if not free: break
        r = free.pop(0); key = role_key(r)
        db_add_occupied(key); db_set_user_role(uid, key); db_add_history(uid, r)
    await callback.answer("Массовая выдача выполнена.", show_alert=True)


@dp.callback_query(F.data == "test_cleardata")
async def test_cleardata(callback: CallbackQuery):
    if not is_creator(callback.from_user.id): return
    TEST_LOGS.clear(); await callback.answer("Тест-логи очищены.", show_alert=True)


# ---------- ОСТАЛЬНЫЕ АДМИН-ФУНКЦИИ ----------
@dp.callback_query(F.data == "adm_list")
async def adm_list(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    occ = db_get_occupied(); lines = "\n".join(f"• {r}" for r in sorted(occ)) or "пусто"
    await callback.message.answer(f"📋 <b>Занятые роли ({len(occ)})</b>\n{lines}", parse_mode="HTML"); await callback.answer()


@dp.callback_query(F.data == "adm_stats")
async def adm_stats(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    occ = db_get_occupied(); users = db_get_all_users(); banned, temp = db_get_banlist()
    await callback.message.answer(
        f"📊 <b>Статистика</b>\n👥 Пользователей: <b>{len(users)}</b>\n🔒 Занято: <b>{len(occ)}</b>\n"
        f"📦 Всего: <b>{len(VALID_ROLES)}</b>\n🚫 Бан: <b>{len(banned)}</b>\n⏳ Врем: <b>{len(temp)}</b>\n"
        f"⚙️ Бот: <b>{'вкл' if BOT_ENABLED else 'выкл'}</b>\n🧪 Тест: <b>{'вкл' if TEST_MODE else 'выкл'}</b>",
        parse_mode="HTML"
    ); await callback.answer()


@dp.callback_query(F.data == "adm_users")
async def adm_users(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    users = db_get_all_users()
    if not users: await callback.message.answer("👥 Пользователей пока нет."); return
    lines = [f"• {u['name']} (@{u['username'] or 'без_юзера'}) — <code>{u['uid']}</code>" for u in users]
    text = f"👥 <b>Пользователи ({len(users)})</b>\n" + "\n".join(lines)
    if len(text) > 4000: text = text[:4000] + "\n..."
    await callback.message.answer(text, parse_mode="HTML"); await callback.answer()


@dp.callback_query(F.data == "adm_ban")
async def adm_ban(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("🚫 Введи ID:"); await state.set_state(Form.waiting_ban_id); await callback.answer()


@dp.message(Form.waiting_ban_id)
async def ban_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    try: uid = int(message.text.strip())
    except ValueError: await message.answer("❌ ID должен быть числом."); await state.clear(); return
    db_ban(uid); old = db_remove_user_role(uid)
    if old: db_remove_occupied(old)
    await message.answer(f"🚫 <code>{uid}</code> забанен навсегда.", parse_mode="HTML")
    try: await bot.send_message(uid, BANNED_TEXT, parse_mode="HTML")
    except Exception: pass
    await state.clear()


@dp.callback_query(F.data == "adm_temp_ban")
async def adm_temp_ban(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("⏳ Введи ID:"); await state.set_state(Form.waiting_temp_ban_id); await callback.answer()


@dp.message(Form.waiting_temp_ban_id)
async def temp_ban_id_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    try: uid = int(message.text.strip())
    except ValueError: await message.answer("❌ ID должен быть числом."); await state.clear(); return
    await state.update_data(ban_id=uid)
    await message.answer(f"⏳ На сколько часов? (по умолч. {TEMP_BAN_HOURS}):")
    await state.set_state(Form.waiting_temp_ban_hours)


@dp.message(Form.waiting_temp_ban_hours)
async def temp_ban_hours_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    try: hours = int(message.text.strip())
    except ValueError: hours = TEMP_BAN_HOURS
    data = await state.get_data(); uid = data.get("ban_id")
    db_temp_ban(uid, hours); old = db_remove_user_role(uid)
    if old: db_remove_occupied(old)
    await message.answer(f"⏳ <code>{uid}</code> забанен на {hours} ч.", parse_mode="HTML"); await state.clear()


@dp.callback_query(F.data == "adm_unban")
async def adm_unban(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("✅ Введи ID:"); await state.set_state(Form.waiting_unban_id); await callback.answer()


@dp.message(Form.waiting_unban_id)
async def unban_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    try: uid = int(message.text.strip())
    except ValueError: await message.answer("❌ ID должен быть числом."); await state.clear(); return
    db_unban(uid); await message.answer("✅ Разбанен."); await state.clear()


@dp.callback_query(F.data == "adm_banlist")
async def adm_banlist(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    banned, temp = db_get_banlist(); lines = []
    if banned: lines.append("Навсегда:"); lines += [f"• <code>{u}</code>" for u in banned]
    if temp:
        lines.append("\nВременные:")
        for u, until in temp: lines.append(f"• <code>{u}</code> до {until.strftime('%H:%M %d.%m')}")
    await callback.message.answer("📜 <b>Бан-лист</b>\n" + ("\n".join(lines) if lines else "пусто"), parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "adm_find")
async def adm_find(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id): return
    await callback.message.answer("🔍 Введи ID или @username:"); await state.set_state(Form.waiting_find); await callback.answer()


@dp.message(Form.waiting_find)
async def find_input(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    q = message.text.strip().lstrip("@").lower(); u = db_find_user(q)
    if not u: await message.answer("❌ Не найден.")
    else:
        role = db_get_user_role(u["uid"]) or "—"; ban = "да" if db_is_banned(u["uid"]) else "нет"
        await message.answer(
            f"👤 <b>Профиль</b>\nИмя: <b>{u['name']}</b>\nЮзер: @{u['username'] or 'без_юзера'}\n"
            f"ID: <code>{u['uid']}</code>\nРоль: <b>{role}</b>\nБан: <b>{ban}</b>\nЗаходов: <b>{u['visits']}</b>",
            parse_mode="HTML"
        )
    await state.clear()


@dp.callback_query(F.data == "adm_giverole")
async def adm_giverole(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("🎭 Введи ID:"); await state.set_state(Form.waiting_give_role_id); await callback.answer()


@dp.message(Form.waiting_give_role_id)
async def give_role_id_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    try: uid = int(message.text.strip())
    except ValueError: await message.answer("❌ ID должен быть числом."); await state.clear(); return
    await state.update_data(target_id=uid); await message.answer("✍️ Напиши роль:")
    await state.set_state(Form.waiting_give_role_name)


@dp.message(Form.waiting_give_role_name)
async def give_role_name_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    data = await state.get_data(); uid = data.get("target_id")
    role = message.text.strip(); key = role_key(role)
    if key.replace("тв", "").strip() not in VALID_ROLES:
        await message.answer("❌ Такой роли нет."); await state.clear(); return
    old = db_remove_user_role(uid)
    if old: db_remove_occupied(old)
    db_add_occupied(key); db_set_user_role(uid, key); db_add_history(uid, role)
    await message.answer(f"✅ <code>{uid}</code> → <b>{role}</b>", parse_mode="HTML"); await state.clear()


@dp.callback_query(F.data == "adm_broadcast")
async def adm_broadcast(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("📝 Текст рассылки:"); await state.set_state(Form.waiting_broadcast); await callback.answer()


@dp.message(Form.waiting_broadcast)
async def broadcast_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    sent = 0
    for u in db_get_all_users():
        if db_is_banned(u["uid"]): continue
        try:
            await bot.send_message(u["uid"], f"📢 <b>Рассылка</b>\n\n{message.text}", parse_mode="HTML"); sent += 1
        except Exception: pass
    await message.answer(f"✅ Отправлено: {sent}"); await state.clear()


@dp.callback_query(F.data == "adm_logs")
async def adm_logs(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    logs = db_get_logs(30)
    if not logs: await callback.message.answer("📜 Логов нет.")
    else: await callback.message.answer("📜 <b>Логи</b>\n" + "\n".join(f"{t} — {txt}" for t, txt in logs), parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "adm_clearlogs")
async def adm_clearlogs(callback: CallbackQuery):
    if not is_creator(callback.from_user.id): return
    db_clear_logs(); await callback.answer("Логи очищены.", show_alert=True)


@dp.callback_query(F.data == "adm_export")
async def adm_export(callback: CallbackQuery):
    if not is_creator(callback.from_user.id): return
    occ = list(db_get_occupied()); users = db_get_all_users(); banned, temp = db_get_banlist()
    data = {"occupied": occ, "users": [dict(u) for u in users], "banned": banned,
            "temp": [(u, until.isoformat()) for u, until in temp]}
    path = "/tmp/export.json"
    with open(path, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    await callback.message.answer_document(FSInputFile(path, filename="export.json")); await callback.answer()


@dp.callback_query(F.data == "adm_import")
async def adm_import(callback: CallbackQuery):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("📥 Отправь JSON-файл как документ."); await callback.answer()


@dp.message(F.document)
async def import_file(message: Message):
    if not is_creator(message.from_user.id): return
    try:
        file = await bot.get_file(message.document.file_id)
        data = json.loads((await bot.download_file(file.file_path)).read().decode("utf-8"))
    except Exception as e: await message.answer(f"❌ Ошибка: {e}"); return
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM occupied")
            for r in data.get("occupied", DEFAULT_OCCUPIED):
                cur.execute("INSERT INTO occupied (role) VALUES (%s) ON CONFLICT DO NOTHING", (r,))
            cur.execute("DELETE FROM banned")
            for uid in data.get("banned", []):
                cur.execute("INSERT INTO banned (uid) VALUES (%s) ON CONFLICT DO NOTHING", (uid,))
        conn.commit()
    await message.answer("✅ Импорт выполнен.")


@dp.callback_query(F.data == "adm_addrole")
async def adm_addrole(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("➕ Введи новую роль:"); await state.set_state(Form.waiting_add_role); await callback.answer()


@dp.message(Form.waiting_add_role)
async def addrole_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    role = message.text.strip().lower(); VALID_ROLES.add(role)
    await message.answer(f"✅ Роль <b>{role}</b> добавлена.", parse_mode="HTML"); await state.clear()


@dp.callback_query(F.data == "adm_delrole")
async def adm_delrole(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("➖ Введи роль:"); await state.set_state(Form.waiting_del_role); await callback.answer()


@dp.message(Form.waiting_del_role)
async def delrole_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    role = message.text.strip().lower()
    if role in VALID_ROLES:
        VALID_ROLES.discard(role); await message.answer(f"✅ Роль <b>{role}</b> удалена.", parse_mode="HTML")
    else: await message.answer("❌ Такой роли нет.")
    await state.clear()


@dp.callback_query(F.data == "adm_toggle")
async def adm_toggle(callback: CallbackQuery):
    global BOT_ENABLED
    if not is_creator(callback.from_user.id): return
    BOT_ENABLED = not BOT_ENABLED
    await callback.message.edit_reply_markup(reply_markup=kb_real_admin())
    await callback.answer(f"Бот {'включён' if BOT_ENABLED else 'выключен'}", show_alert=True)


@dp.callback_query(F.data == "adm_ban_un")
async def adm_ban_un(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("🚫 Введи @username:"); await state.set_state(Form.waiting_ban_username); await callback.answer()


@dp.message(Form.waiting_ban_username)
async def ban_un_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    q = message.text.strip().lstrip("@").lower(); u = db_find_user(q)
    if not u: await message.answer("❌ Пользователь не найден.")
    else:
        db_ban(u["uid"]); old = db_remove_user_role(u["uid"])
        if old: db_remove_occupied(old)
        await message.answer(f"🚫 <code>{u['uid']}</code> (@{q}) забанен.", parse_mode="HTML")
        try: await bot.send_message(u["uid"], BANNED_TEXT, parse_mode="HTML")
        except Exception: pass
    await state.clear()


@dp.callback_query(F.data == "adm_unban_un")
async def adm_unban_un(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("✅ Введи @username:"); await state.set_state(Form.waiting_unban_username); await callback.answer()


@dp.message(Form.waiting_unban_username)
async def unban_un_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    q = message.text.strip().lstrip("@").lower(); u = db_find_user(q)
    if not u: await message.answer("❌ Пользователь не найден.")
    else: db_unban(u["uid"]); await message.answer("✅ Разбанен.")
    await state.clear()


@dp.callback_query(F.data == "adm_toppop")
async def adm_toppop(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    pop = db_get_popularity()
    if not pop: await callback.message.answer("📊 Пока нет данных.")
    else:
        lines = "\n".join(f"{i}. {r} — <b>{c}</b>" for i, (r, c) in enumerate(pop, 1))
        await callback.message.answer("📊 <b>Топ ролей</b>\n" + lines, parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "adm_online")
async def adm_online(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    users = db_get_all_users(); now = datetime.now()
    online = [u for u in users if u["last_active"] and (now - u["last_active"]).total_seconds() < 86400]
    if not online: await callback.message.answer("🌐 За последние 24 часа никого.")
    else:
        lines = "\n".join(f"• {u['name']} (@{u['username'] or 'без_юзера'}) — <code>{u['uid']}</code>" for u in online[:30])
        await callback.message.answer(f"🌐 <b>Активные за 24ч ({len(online)})</b>\n" + lines, parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "adm_history")
async def adm_history(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id): return
    await callback.message.answer("📈 Введи ID:"); await state.set_state(Form.waiting_history_id); await callback.answer()


@dp.message(Form.waiting_history_id)
async def history_input(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    try: uid = int(message.text.strip())
    except ValueError: await message.answer("❌ ID должен быть числом."); await state.clear(); return
    hist = db_get_history(uid)
    if not hist: await message.answer("📈 История пуста.")
    else: await callback.message.answer(f"📈 <b>История ({uid})</b>\n" + "\n".join(f"• {r}" for r in hist), parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "adm_clear_role")
async def adm_clear_role(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("🧽 Введи ID игрока:"); await state.set_state(Form.waiting_clear_role_id); await callback.answer()


@dp.message(Form.waiting_clear_role_id)
async def clear_role_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    try: uid = int(message.text.strip())
    except ValueError: await message.answer("❌ ID должен быть числом."); await state.clear(); return
    old = db_remove_user_role(uid)
    if old: db_remove_occupied(old); await message.answer(f"✅ Роль у <code>{uid}</code> снята.", parse_mode="HTML")
    else: await message.answer("❌ У него нет роли.")
    await state.clear()


@dp.callback_query(F.data == "adm_who")
async def adm_who(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id): return
    await callback.message.answer("🎭 Введи название роли:"); await state.set_state(Form.waiting_who); await callback.answer()


@dp.message(Form.waiting_who)
async def who_input(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    role = role_key(message.text.strip())
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT u.* FROM roles r JOIN users u ON r.uid = u.uid WHERE r.role = %s", (role,))
            u = cur.fetchone()
    if not u: await message.answer("❌ Роль никем не занята или не найдена.")
    else:
        await message.answer(
            f"🎭 <b>Кто взял роль</b>\nИмя: <b>{u['name']}</b>\nЮзер: @{u['username'] or 'без_юзера'}\nID: <code>{u['uid']}</code>",
            parse_mode="HTML"
        )
    await state.clear()


@dp.callback_query(F.data == "adm_allow_chat")
async def adm_allow_chat(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("✅ Введи ID игрока, которому разрешить чат:")
    await state.set_state(Form.waiting_allow_chat_id); await callback.answer()


@dp.message(Form.waiting_allow_chat_id)
async def allow_chat_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    try: uid = int(message.text.strip())
    except ValueError: await message.answer("❌ ID должен быть числом."); await state.clear(); return
    db_unblock_chat(uid)
    await message.answer(f"✅ Игроку <code>{uid}</code> разрешено писать снова.", parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "adm_allow_role")
async def adm_allow_role(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("🎭 Введи ID игрока, которому разрешить смену роли:")
    await state.set_state(Form.waiting_allow_role_id); await callback.answer()


@dp.message(Form.waiting_allow_role_id)
async def allow_role_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    try: uid = int(message.text.strip())
    except ValueError: await message.answer("❌ ID должен быть числом."); await state.clear(); return
    db_allow_role_change(uid)
    await message.answer(f"✅ Игроку <code>{uid}</code> разрешена смена роли.", parse_mode="HTML")
    await state.clear()


# ---------- НАЗНАЧЕНИЕ АДМИНОВ ----------
@dp.callback_query(F.data == "adm_make_admin")
async def adm_make_admin(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("🛡 Введи ID пользователя, которого сделать админом:")
    await state.set_state(Form.waiting_make_admin_id); await callback.answer()


@dp.message(Form.waiting_make_admin_id)
async def make_admin_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    try: uid = int(message.text.strip())
    except ValueError: await message.answer("❌ ID должен быть числом."); await state.clear(); return
    db_add_admin(uid)
    await message.answer(f"🛡 Пользователь <code>{uid}</code> теперь админ (урезанный доступ).", parse_mode="HTML")
    try:
        await bot.send_message(uid, "🛡 Вам выдан доступ к админ-панели (ограниченный).")
    except Exception: pass
    await state.clear()


@dp.callback_query(F.data == "adm_remove_admin")
async def adm_remove_admin(callback: CallbackQuery, state: FSMContext):
    if not is_creator(callback.from_user.id): return
    await callback.message.answer("❌ Введи ID админа для снятия:")
    await state.set_state(Form.waiting_remove_admin_id); await callback.answer()


@dp.message(Form.waiting_remove_admin_id)
async def remove_admin_input(message: Message, state: FSMContext):
    if not is_creator(message.from_user.id): return
    try: uid = int(message.text.strip())
    except ValueError: await message.answer("❌ ID должен быть числом."); await state.clear(); return
    db_remove_admin(uid)
    await message.answer(f"❌ Пользователь <code>{uid}</code> больше не админ.", parse_mode="HTML")
    await state.clear()


# ---------- РУЧНЫЕ КОМАНДЫ С ТОЧКОЙ ----------
@dp.message(F.text.startswith("."))
async def dot_command(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    text = message.text[1:].strip().lower()
    parts = text.split(maxsplit=1); cmd = parts[0] if parts else ""; arg = parts[1].strip() if len(parts) > 1 else ""
    global BOT_ENABLED, TEST_MODE, TEST_PAUSED, TEST_START_TIME

    if cmd in ("список", "list"):
        occ = db_get_occupied(); lines = "\n".join(f"• {r}" for r in sorted(occ)) or "пусто"
        await message.answer(f"📋 <b>Занятые роли ({len(occ)})</b>\n{lines}", parse_mode="HTML"); return

    if cmd == "занять" and arg and is_creator(message.from_user.id):
        key = role_key(arg)
        if key.replace("тв", "").strip() not in VALID_ROLES: await message.answer("❌ Такой роли нет."); return
        db_add_occupied(key); await message.answer(f"✅ Роль <b>{arg}</b> занята.", parse_mode="HTML"); return

    if cmd == "освободить" and arg and is_creator(message.from_user.id):
        key = role_key(arg); db_remove_occupied(key)
        await message.answer(f"✅ Роль <b>{arg}</b> освобождена.", parse_mode="HTML"); return

    if cmd == "сброс" and is_creator(message.from_user.id):
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM occupied")
                for r in DEFAULT_OCCUPIED:
                    cur.execute("INSERT INTO occupied (role) VALUES (%s) ON CONFLICT DO NOTHING", (r,))
                cur.execute("DELETE FROM roles")
            conn.commit()
        await message.answer("🧹 Сброшено!"); return

    if cmd in ("статистика", "stats"):
        occ = db_get_occupied(); users = db_get_all_users(); banned, temp = db_get_banlist()
        await message.answer(
            f"📊 <b>Статистика</b>\n👥 Пользователей: <b>{len(users)}</b>\n🔒 Занято: <b>{len(occ)}</b>\n"
            f"🚫 Бан: <b>{len(banned)}</b>\n⚙️ Бот: <b>{'вкл' if BOT_ENABLED else 'выкл'}</b>\n"
            f"🧪 Тест: <b>{'вкл' if TEST_MODE else 'выкл'}</b>", parse_mode="HTML"
        ); return

    if cmd == "бан" and arg and is_creator(message.from_user.id):
        if arg.startswith("@"):
            u = db_find_user(arg[1:])
            if not u: await message.answer("❌ Не найден."); return
            uid = u["uid"]
        else:
            try: uid = int(arg)
            except ValueError: await message.answer("❌ Укажи ID или @username."); return
        db_ban(uid); old = db_remove_user_role(uid)
        if old: db_remove_occupied(old)
        await message.answer(f"🚫 <code>{uid}</code> забанен.", parse_mode="HTML")
        try: await bot.send_message(uid, BANNED_TEXT, parse_mode="HTML")
        except Exception: pass
        return

    if cmd == "разбан" and arg and is_creator(message.from_user.id):
        if arg.startswith("@"):
            u = db_find_user(arg[1:])
            if not u: await message.answer("❌ Не найден."); return
            uid = u["uid"]
        else:
            try: uid = int(arg)
            except ValueError: await message.answer("❌ Укажи ID или @username."); return
        db_unban(uid); await message.answer("✅ Разбанен."); return

    if cmd == "выключить бота" and is_creator(message.from_user.id):
        BOT_ENABLED = False; await message.answer("⏸ Бот выключен."); return

    if cmd == "включить бота" and is_creator(message.from_user.id):
        BOT_ENABLED = True; await message.answer("▶️ Бот включён."); return

    if cmd == "тест вкл" and is_creator(message.from_user.id):
        if not TEST_MODE: db_save_snapshot(); TEST_MODE = True; TEST_START_TIME = datetime.now()
        await message.answer("🧪 Тест включён."); return

    if cmd == "тест выкл" and is_creator(message.from_user.id):
        if TEST_MODE: db_restore_snapshot(); TEST_MODE = False; TEST_PAUSED = False; TEST_START_TIME = None
        await message.answer("🧪 Тест выключен."); return

    if cmd == "тест пауза" and is_creator(message.from_user.id):
        TEST_PAUSED = True; await message.answer("⏸ Пауза."); return

    if cmd == "тест продолжить" and is_creator(message.from_user.id):
        TEST_PAUSED = False; await message.answer("▶️ Продолжено."); return

    if cmd == "тест статус" and is_creator(message.from_user.id):
        elapsed = str(datetime.now() - TEST_START_TIME).split(".")[0] if TEST_START_TIME else "—"
        await message.answer(
            f"📊 <b>Тест-режим</b>: {'ВКЛ' if TEST_MODE else 'ВЫКЛ'}\n⏸ Пауза: {'да' if TEST_PAUSED else 'нет'}\n"
            f"⏱ Длительность: {elapsed}\n👥 Пользователей: {len(db_get_all_users())}\n🔒 Занято: {len(db_get_occupied())}",
            parse_mode="HTML"
        ); return

    if cmd == "тест случайная" and is_creator(message.from_user.id):
        r = pick_random_free()
        if not r: await message.answer("Все роли заняты."); return
        key = role_key(r); await state.update_data(chosen_role=r, chosen_key=key)
        await finalize_role(message, state, message.from_user); return

    await message.answer("❓ Неизвестная команда или нет прав.")


# ---------- FLASK ----------
app = Flask(__name__)


@app.route("/")
def index():
    return "Bot is running"


def run_flask():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)


async def main():
    init_db()
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    asyncio.run(main())
