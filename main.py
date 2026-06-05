import asyncio
import os
import random
import aiosqlite

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, ChatPermissions
from aiogram.utils.keyboard import InlineKeyboardBuilder

TOKEN = os.getenv("BOT_TOKEN")

bot = Bot(token=TOKEN)
dp = Dispatcher()

DB = "bot.db"

ADMIN_IDS = [123456789]  # <-- сюда свой Telegram ID

# ---------------- DB ----------------
async def init_db():
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER,
            chat_id INTEGER,
            verified INTEGER DEFAULT 0,
            PRIMARY KEY(user_id, chat_id)
        )
        """)
        await db.commit()

async def set_user(user_id, chat_id, verified=0):
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
        INSERT OR REPLACE INTO users (user_id, chat_id, verified)
        VALUES (?, ?, ?)
        """, (user_id, chat_id, verified))
        await db.commit()

async def is_verified(user_id, chat_id):
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute(
            "SELECT verified FROM users WHERE user_id=? AND chat_id=?",
            (user_id, chat_id)
        )
        row = await cur.fetchone()
        return row and row[0] == 1

# ---------------- CAPTCHA ----------------
captcha_store = {}

def captcha_kb(user_id):
    a = random.randint(1, 10)
    b = random.randint(1, 10)
    correct = a + b

    captcha_store[user_id] = correct

    kb = InlineKeyboardBuilder()
    options = [correct, correct + 1, correct - 1]

    random.shuffle(options)

    for opt in options:
        kb.button(text=str(opt), callback_data=f"cap:{user_id}:{opt}")

    kb.adjust(3)

    return kb.as_markup(), f"🤖 Реши капчу: {a} + {b} = ?"

# ---------------- NEW USER ----------------
@dp.message(F.new_chat_members)
async def new_user(message: Message):
    for user in message.new_chat_members:

        await set_user(user.id, message.chat.id, 0)

        await bot.restrict_chat_member(
            message.chat.id,
            user.id,
            permissions=ChatPermissions(can_send_messages=False)
        )

        kb, text = captcha_kb(user.id)

        await message.answer(
            f"👋 {user.full_name}\n\n{ text }",
            reply_markup=kb
        )

# ---------------- CAPTCHA CHECK ----------------
@dp.callback_query(F.data.startswith("cap:"))
async def check_captcha(call: CallbackQuery):
    _, uid, answer = call.data.split(":")
    uid = int(uid)
    answer = int(answer)

    if call.from_user.id != uid:
        return await call.answer("Это не твоя капча", show_alert=True)

    if captcha_store.get(uid) != answer:
        return await call.answer("❌ Неверно", show_alert=True)

    chat_id = call.message.chat.id

    await set_user(uid, chat_id, 1)

    await bot.restrict_chat_member(
        chat_id,
        uid,
        permissions=ChatPermissions(
            can_send_messages=True,
            can_send_media_messages=True,
            can_send_other_messages=True
        )
    )

    await call.message.edit_text("✅ Капча пройдена! Добро пожаловать 🎉")

# ---------------- BLOCK MESSAGES ----------------
@dp.message()
async def block_all(message: Message):
    if message.chat.type == "private":
        return

    ok = await is_verified(message.from_user.id, message.chat.id)

    if not ok:
        try:
            await message.delete()
        except:
            pass

# ---------------- SIMPLE ANTI-SPAM ----------------
bad_words = ["spam", "лох", "скам"]

@dp.message()
async def anti_spam(message: Message):
    if message.text:
        if any(w in message.text.lower() for w in bad_words):
            try:
                await message.delete()
            except:
                pass

# ---------------- ADMIN ----------------
def is_admin(uid):
    return uid in ADMIN_IDS

@dp.message(F.text.startswith("/ban"))
async def ban(message: Message):
    if not is_admin(message.from_user.id):
        return

    if not message.reply_to_message:
        return

    uid = message.reply_to_message.from_user.id

    await bot.ban_chat_member(message.chat.id, uid)
    await message.answer("🚫 Забанен")

@dp.message(F.text.startswith("/mute"))
async def mute(message: Message):
    if not is_admin(message.from_user.id):
        return

    if not message.reply_to_message:
        return

    uid = message.reply_to_message.from_user.id

    await bot.restrict_chat_member(
        message.chat.id,
        uid,
        permissions=ChatPermissions(can_send_messages=False)
    )

    await message.answer("🔇 Замьючен")

# ---------------- START ----------------
async def main():
    await init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())