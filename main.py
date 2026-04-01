import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
import aiosqlite

logging.basicConfig(level=logging.INFO)

# ================== НАСТРОЙКИ ==================
BOT_TOKEN = "8681205915:AAHmuN1lEdvaDRjNvvO5AFD3ZpCyfBinrgY"   # ←←← Замени на реальный токен
OWNER_ID = 8054771641                     # ←←← Замени на свой Telegram ID

# Правильная инициализация для aiogram 3.7+
bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)
dp = Dispatcher()

DB_NAME = "bot_data.db"

# ================== БАЗА ДАННЫХ ==================
async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute('''
            CREATE TABLE IF NOT EXISTS channels (
                id INTEGER PRIMARY KEY,
                channel_id TEXT UNIQUE
            )
        ''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS codes (
                code TEXT PRIMARY KEY,
                film_link TEXT,
                description TEXT
            )
        ''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS subscribed_users (
                user_id INTEGER PRIMARY KEY
            )
        ''')
        await db.commit()

# ================== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ==================
async def is_owner(user_id: int) -> bool:
    return user_id == OWNER_ID

async def get_channels():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT channel_id FROM channels") as cursor:
            return [row[0] async for row in cursor]

async def add_channel(channel: str):
    channel = channel.strip()
    if channel.startswith("https://t.me/"):
        channel = "@" + channel.split("/")[-1].split("+")[0]
    async with aiosqlite.connect(DB_NAME) as db:
        try:
            await db.execute("INSERT INTO channels (channel_id) VALUES (?)", (channel,))
            await db.commit()
            return True
        except:
            return False

async def add_code(code: str, film_link: str, description: str = ""):
    async with aiosqlite.connect(DB_NAME) as db:
        try:
            await db.execute(
                "INSERT INTO codes (code, film_link, description) VALUES (?, ?, ?)",
                (code.upper(), film_link, description)
            )
            await db.commit()
            return True
        except:
            return False

async def get_film_by_code(code: str):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT film_link, description FROM codes WHERE code = ?", (code.upper(),)) as cursor:
            return await cursor.fetchone()

async def is_user_subscribed(user_id: int) -> bool:
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT 1 FROM subscribed_users WHERE user_id = ?", (user_id,)) as cursor:
            return await cursor.fetchone() is not None

async def mark_user_as_subscribed(user_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("INSERT OR IGNORE INTO subscribed_users (user_id) VALUES (?)", (user_id,))
        await db.commit()

async def check_subscription(user_id: int) -> bool:
    channels = await get_channels()
    if not channels:
        return True
    for channel in channels:
        try:
            member = await bot.get_chat_member(channel, user_id)
            if member.status not in ["member", "administrator", "creator"]:
                return False
        except:
            return False
    return True

# ================== КЛАВИАТУРА ==================
def get_subscribe_keyboard(channels):
    buttons = []
    for ch in channels:
        name = ch if ch.startswith('@') else ch
        url = f"https://t.me/{ch.lstrip('@')}"
        buttons.append([InlineKeyboardButton(text=f"Подписаться → {name}", url=url)])
    buttons.append([InlineKeyboardButton(text="✅ Я подписался(ась)", callback_data="check_sub")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# ================== ХЕНДЛЕРЫ ==================
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user_id = message.from_user.id
    if await is_user_subscribed(user_id):
        await message.answer("✅ Проверка пройдена.\n\nВведите код фильма:")
        return

    channels = await get_channels()
    if not channels:
        await message.answer("Бот работает без подписки.\n\nВведите код фильма:")
        return

    await message.answer("<b>Для использования бота подпишись на каналы:</b>", 
                         reply_markup=get_subscribe_keyboard(channels))

@dp.callback_query(F.data == "check_sub")
async def callback_check_sub(callback: types.CallbackQuery):
    if await check_subscription(callback.from_user.id):
        await mark_user_as_subscribed(callback.from_user.id)
        await callback.message.edit_text("✅ <b>Вы успешно прошли проверку!</b>\n\nВведите код фильма:")
    else:
        await callback.answer("❌ Вы ещё не подписались на все каналы!", show_alert=True)

@dp.message(Command("add_channel"))
async def cmd_add_channel(message: types.Message):
    if not await is_owner(message.from_user.id):
        return await message.answer("❌ Только владелец бота.")
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        return await message.answer("Пример: /add_channel @channel")
    if await add_channel(args[1]):
        await message.answer(f"✅ Канал добавлен: <code>{args[1]}</code>")
    else:
        await message.answer("❌ Канал уже добавлен.")

@dp.message(Command("add_code"))
async def cmd_add_code(message: types.Message):
    if not await is_owner(message.from_user.id):
        return await message.answer("❌ Только владелец.")
    parts = message.text.split(maxsplit=3)
    if len(parts) < 3:
        return await message.answer("Пример:\n/add_code КОД https://ссылка Описание фильма")
    code = parts[1].upper()
    link = parts[2]
    desc = parts[3] if len(parts) > 3 else ""
    if await add_code(code, link, desc):
        await message.answer(f"✅ Код <b>{code}</b> добавлен!")
    else:
        await message.answer("❌ Код уже существует.")

@dp.message()
async def handle_code(message: types.Message):
    user_id = message.from_user.id
    code = message.text.strip().upper()

    if not await is_user_subscribed(user_id):
        if await check_subscription(user_id):
            await mark_user_as_subscribed(user_id)
        else:
            channels = await get_channels()
            await message.answer("❗ Сначала подпишитесь:", reply_markup=get_subscribe_keyboard(channels))
            return

    film = await get_film_by_code(code)
    if film:
        link, desc = film
        text = f"<b>🎬 Код {code} найден</b>\n\n"
        if desc:
            text += f"{desc}\n\n"
        text += f"🔗 <a href='{link}'>Смотреть фильм</a>"
        await message.answer(text, disable_web_page_preview=False)
    else:
        await message.answer("❌ Код не найден.")

# ================== ЗАПУСК ==================
async def main():
    await init_db()
    print("Бот успешно запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())