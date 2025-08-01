import logging
from aiogram import Bot, Dispatcher, types
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils import executor
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.filters.state import State, StatesGroup
from aiogram.contrib.fsm_storage.memory import MemoryStorage
import aiomysql
import asyncio

BOT_TOKEN = '8080455479:AAF9gQqZKQCKVMVQURrWICRZ-gpvEAxCXfQ'

DB_CONFIG = {
    'host': '127.0.0.1',
    'port': 3306,
    'user': 'root',
    'password': '',
    'db': 'bot',
}

SUPER_ADMIN_IDS = [5008167286]

channel_map = {
    "Toshkent -> Sirdaryo": {"channel_id": -1002405824996, "join_url": "https://t.me/+j2l73U88QuNkYmMy"},
    "Sirdaryo -> Toshkent": {"channel_id": -1002405824996, "join_url": "https://t.me/+j2l73U88QuNkYmMy"},

    # "Toshkent -> Sirdaryo": {"channel_id": -1002405824996, "join_url": "https://t.me/+j2l73U88QuNkYmMy"},
    # "Sirdaryo -> Toshkent": {"channel_id": -1002405824996, "join_url": "https://t.me/+j2l73U88QuNkYmMy"},
    #
    # "Toshkent -> Sirdaryo": {"channel_id": -1002405824996, "join_url": "https://t.me/+j2l73U88QuNkYmMy"},
    # "Sirdaryo -> Toshkent": {"channel_id": -1002405824996, "join_url": "https://t.me/+j2l73U88QuNkYmMy"},

    # "Toshkent -> Buxoro": {"channel_id": -1002685601318, "join_url": "https://t.me/+j2l73U88QuNkYmMy"},
    # "Buxoro -> Toshkent": {"channel_id": -1002685601318, "join_url": "https://t.me/+EhWhZ4xQgPg4MDEy"},
}

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(bot, storage=MemoryStorage())
BOT_ACTIVE = True

class OrderTaxi(StatesGroup):
    choosing_role = State()
    waiting_for_phone = State()
    selecting_channels = State()
    waiting_for_direction = State()
    waiting_for_passengers = State()
    confirming_order = State()

async def get_db():
    return await aiomysql.connect(**DB_CONFIG)

async def init_db():
    conn = await get_db()
    async with conn.cursor() as cur:
        await cur.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id BIGINT PRIMARY KEY,
                name TEXT,
                phone TEXT,
                role TEXT
            )
        ''')
        await cur.execute('''
            CREATE TABLE IF NOT EXISTS orders (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id BIGINT,
                direction TEXT,
                passenger_count TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        await cur.execute('''
            CREATE TABLE IF NOT EXISTS driver_channels (
                id INT AUTO_INCREMENT PRIMARY KEY,
                driver_id BIGINT,
                channel_name TEXT,
                joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
    await conn.commit()
    conn.close()

@dp.message_handler(commands='start')
async def start(message: types.Message):
    global BOT_ACTIVE
    if not BOT_ACTIVE and message.from_user.id not in SUPER_ADMIN_IDS:
        await message.answer("🚧 Bot vaqtincha o'chirilgan.")
        return

    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("🚖 Men taxi haydovchisiman", "🧍 Men yo‘lovchiman")
    await message.answer("Siz kimsiz?", reply_markup=kb)
    await OrderTaxi.choosing_role.set()

@dp.message_handler(state=OrderTaxi.choosing_role)
async def choose_role(message: types.Message, state: FSMContext):
    if message.text == "🚖 Men taxi haydovchisiman":
        role = "taxi"
    elif message.text == "🧍 Men yo‘lovchiman":
        role = "passenger"
    else:
        await message.answer("Iltimos, tugmalardan birini tanlang.")
        return

    await state.update_data(role=role, name=message.from_user.full_name)
    contact_btn = KeyboardButton("📱 Telefon raqamni yuborish", request_contact=True)
    kb = ReplyKeyboardMarkup(resize_keyboard=True).add(contact_btn)
    await message.answer("Telefon raqamingizni yuboring.", reply_markup=kb)
    await OrderTaxi.waiting_for_phone.set()

@dp.message_handler(content_types=types.ContentType.CONTACT, state=OrderTaxi.waiting_for_phone)
async def process_contact(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    phone = message.contact.phone_number
    data = await state.get_data()
    name = data['name']
    role = data['role']

    conn = await get_db()
    async with conn.cursor() as cur:
        await cur.execute(
            "INSERT INTO users (id, name, phone, role) VALUES (%s, %s, %s, %s) ON DUPLICATE KEY UPDATE name=%s, phone=%s, role=%s",
            (user_id, name, phone, role, name, phone, role))
    await conn.commit()
    conn.close()

    if role == "passenger":
        direction_kb = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
        for route in channel_map:
            direction_kb.insert(KeyboardButton(route))
        await message.answer("Yo‘nalishni tanlang:", reply_markup=direction_kb)
        await OrderTaxi.waiting_for_direction.set()
    else:
        channels_kb = InlineKeyboardMarkup(row_width=1)
        for route, info in channel_map.items():
            confirm_btn = InlineKeyboardButton(f"✅ {route} kanalga qo'shlish", callback_data=f"confirm_join_{route}",url=info['join_url'])
            # channels_kb.add(InlineKeyboardButton(f"{route} kanaliga qo‘shilish", url=info['join_url']))
            channels_kb.add(confirm_btn)
        await message.answer("Kerakli kanallarga qo‘shiling va tasdiqlang:", reply_markup=channels_kb)
        await OrderTaxi.selecting_channels.set()

@dp.message_handler(state=OrderTaxi.waiting_for_direction)
async def process_direction(message: types.Message, state: FSMContext):
    if message.text not in channel_map:
        await message.answer("Iltimos, tugmalardan birini tanlang.")
        return
    await state.update_data(direction=message.text)

    passenger_kb = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    passenger_kb.add("1 kishi", "2 kishi", "3 kishi", "4 kishi")
    passenger_kb.add("📦 Pochta", "❌ Bekor qilish")
    await message.answer("Yo‘lovchilar sonini tanlang:", reply_markup=passenger_kb)
    await OrderTaxi.waiting_for_passengers.set()

@dp.message_handler(state=OrderTaxi.waiting_for_passengers)
async def process_passenger_count(message: types.Message, state: FSMContext):
    if message.text == "❌ Bekor qilish":
        await message.answer("❌ Buyurtma bekor qilindi.", reply_markup=ReplyKeyboardRemove())
        await state.finish()
        return

    await state.update_data(passenger_count=message.text)
    confirm_kb = ReplyKeyboardMarkup(resize_keyboard=True)
    confirm_kb.add("✅ Tasdiqlash", "❌ Bekor qilish")
    await message.answer("Tasdiqlaysizmi?", reply_markup=confirm_kb)
    await OrderTaxi.confirming_order.set()

@dp.message_handler(state=OrderTaxi.confirming_order)
async def confirm_order(message: types.Message, state: FSMContext):
    if message.text == "❌ Bekor qilish":
        await message.answer("❌ Buyurtma bekor qilindi.", reply_markup=ReplyKeyboardRemove())
        await state.finish()
        return

    if message.text != "✅ Tasdiqlash":
        await message.answer("Iltimos, tugmalardan birini tanlang.")
        return

    data = await state.get_data()
    conn = await get_db()
    async with conn.cursor(aiomysql.DictCursor) as cur:
        await cur.execute("SELECT phone FROM users WHERE id = %s", (message.from_user.id,))
        result = await cur.fetchone()
    conn.close()
    phone_number = result['phone'] if result else "Noma'lum"

    text = (
        f"🚗 Yangi zayavka:\n"
        f"👤 Foydalanuvchi: {message.from_user.full_name}\n"
        f"Username: @{message.from_user.username if message.from_user.username else 'yo‘q'}\n"
        f"📞 Telefon: +{phone_number}\n"
        f"📍 Yo‘nalish: {data['direction']}\n"
        f"👥 Yo‘lovchilar soni: {data['passenger_count']}"
    )

    direction = data['direction']
    channel_id = channel_map[direction]["channel_id"]
    await bot.send_message(chat_id=channel_id, text=text)

    conn = await get_db()
    async with conn.cursor() as cur:
        await cur.execute(
            "INSERT INTO orders (user_id, direction, passenger_count) VALUES (%s, %s, %s)",
            (message.from_user.id, direction, data['passenger_count'])
        )
    await conn.commit()
    conn.close()

    await message.answer("✅ Buyurtmangiz qabul qilindi! Haydovchi siz bilan tez orada bog‘lanadi.", reply_markup=ReplyKeyboardRemove())
    await state.finish()

@dp.callback_query_handler(lambda c: c.data.startswith("confirm_join_"), state=OrderTaxi.selecting_channels)
async def confirm_join_callback(callback_query: types.CallbackQuery, state: FSMContext):
    route = callback_query.data.replace("confirm_join_", "")
    driver_id = callback_query.from_user.id

    conn = await get_db()
    async with conn.cursor() as cur:
        await cur.execute(
            "INSERT INTO driver_channels (driver_id, channel_name) VALUES (%s, %s)",
            (driver_id, route)
        )
    await conn.commit()
    conn.close()

    await callback_query.answer("✅ Kanalga qo‘shilganingiz qayd etildi!")
    await callback_query.message.edit_reply_markup()
    await callback_query.message.answer("Siz kanalga muvaffaqiyatli qo‘shildingiz!")
    await state.finish()

if __name__ == '__main__':
    loop = asyncio.get_event_loop()
    loop.run_until_complete(init_db())
    executor.start_polling(dp, skip_updates=True)