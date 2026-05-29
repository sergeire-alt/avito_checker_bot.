import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# ========== НАСТРОЙКИ ==========
BOT_TOKEN = "8824952516:AAHsvMJyAD3DZKATg-tgfbP8bMmQhIYbjaI"
ADMIN_ID = 7608428916
PRICE = 0.2
VIDEO_FILE_ID = "BAACAgIAAxkBAAMEahi9_CV6QNV37VQ3iX5AbRCfxNUAAiKpAAKPEcFIOjUnlji-rWg7BA"
# ===============================

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# ========== ХРАНИЛИЩА ==========
user_balances = {}
used_links = set()
used_phones = set()
user_has_pending = {}

def get_balance(user_id):
    return user_balances.get(user_id, 0)

def update_balance(user_id, amount):
    user_balances[user_id] = user_balances.get(user_id, 0) + amount

def withdraw_balance(user_id, amount):
    user_balances[user_id] = user_balances.get(user_id, 0) - amount

class CheckStates(StatesGroup):
    waiting_for_link = State()
    waiting_for_phone = State()
    waiting_for_photo = State()

# ========== КОМАНДЫ ПОЛЬЗОВАТЕЛЯ ==========
@dp.message(Command("start"))
async def start_cmd(message: types.Message, state: FSMContext):
    balance = get_balance(message.from_user.id)
    await message.answer_video(
        VIDEO_FILE_ID,
        caption=f"📹 ВИДЕО-ИНСТРУКЦИЯ\nСмотри внимательно и делай по шагам\n\n💵 Выплата: ${PRICE} за 1 номер\n💰 Ваш баланс: ${balance}\n\n➡️ Шаг 1: отправь ссылку"
    )
    await state.set_state(CheckStates.waiting_for_link)

@dp.message(Command("balance"))
async def show_balance(message: types.Message):
    await message.answer(f"💰 Ваш баланс: ${get_balance(message.from_user.id)}")

@dp.message(Command("withdraw"))
async def withdraw_request(message: types.Message):
    balance = get_balance(message.from_user.id)
    if balance <= 0:
        await message.answer("❌ На вашем балансе нет средств для вывода")
        return
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Выплатить", callback_data=f"pay_{message.from_user.id}_{balance}"),
        InlineKeyboardButton(text="❌ Отказать", callback_data=f"pay_reject_{message.from_user.id}")
    ]])
    
    await bot.send_message(
        ADMIN_ID,
        f"💰 ЗАПРОС НА ВЫВОД\n\n👤 @{message.from_user.username or 'нет'} (ID: {message.from_user.id})\n💵 Сумма: ${balance}",
        reply_markup=keyboard
    )
    await message.answer("✅ Запрос на вывод отправлен администратору. Ожидайте.")

# ========== ШАГ 1: ССЫЛКА ==========
@dp.message(CheckStates.waiting_for_link)
async def get_link(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    
    if not message.text or not message.text.startswith("http"):
        await message.answer("❌ Отправьте ссылку, которая начинается с http:// или https://")
        return
    
    link = message.text.strip()
    
    if link in used_links:
        await message.answer("❌ Эта ссылка уже была принята ранее. Отправьте новое объявление.")
        return
    
    if user_has_pending.get(user_id, False):
        await message.answer("⏳ У вас уже есть заявка на проверке. Дождитесь ответа.")
        return
    
    await state.update_data(link=link)
    await message.answer("🔹 Шаг 2: отправьте НОМЕР телефона")
    await state.set_state(CheckStates.waiting_for_phone)

# ========== ШАГ 2: НОМЕР ==========
@dp.message(CheckStates.waiting_for_phone)
async def get_phone(message: types.Message, state: FSMContext):
    if not message.text or not any(c.isdigit() for c in message.text):
        await message.answer("❌ Отправьте номер телефона цифрами")
        return
    
    phone = message.text.strip()
    
    if phone in used_phones:
        await message.answer("❌ Этот номер телефона уже был принят ранее. Отправьте другой номер.")
        return
    
    await state.update_data(phone=phone)
    await message.answer("🔹 Шаг 3: отправьте ФОТО")
    await state.set_state(CheckStates.waiting_for_photo)

# ========== ШАГ 3: ФОТО ==========
@dp.message(CheckStates.waiting_for_photo, F.photo)
async def get_photo(message: types.Message, state: FSMContext):
    data = await state.get_data()
    user = message.from_user
    link = data.get('link')
    phone = data.get('phone')
    
    user_has_pending[user.id] = True
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Принять (+0.2$)", callback_data=f"approve_{user.id}_{link}_{phone}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject_{user.id}")
    ]])
    
    await bot.send_photo(
        ADMIN_ID,
        message.photo[-1].file_id,
        caption=f"📝 НОВАЯ ЗАЯВКА\n\n👤 @{user.username or 'нет'} (ID: {user.id})\n🔗 {link}\n📞 {phone}",
        reply_markup=keyboard
    )
    
    await message.answer("✅ Заявка отправлена на проверку. Ожидайте ответа.")
    await state.clear()

@dp.message(CheckStates.waiting_for_photo)
async def wrong_photo(message: types.Message):
    await message.answer("❌ Отправьте именно ФОТО")

# ========== КНОПКИ АДМИНА ==========
@dp.callback_query(lambda c: c.data.startswith("approve_"))
async def approve_request(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    user_id = int(parts[1])
    link = parts[2]
    phone = parts[3]
    
    used_links.add(link)
    used_phones.add(phone)
    update_balance(user_id, PRICE)
    new_balance = get_balance(user_id)
    user_has_pending[user_id] = False
    
    await bot.send_message(
        user_id,
        f"✅ ЗАЯВКА ОДОБРЕНА!\n\n💵 Начислено: ${PRICE}\n💰 Ваш баланс: ${new_balance}\n\n/balance - баланс\n/withdraw - вывод"
    )
    
    await callback.answer("✅ Начислено")
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.edit_caption(caption=callback.message.caption + "\n\n✅ ОДОБРЕНО")

@dp.callback_query(lambda c: c.data.startswith("reject_"))
async def reject_request(callback: types.CallbackQuery):
    user_id = int(callback.data.split("_")[1])
    user_has_pending[user_id] = False
    
    await bot.send_message(
        user_id,
        "❌ ЗАЯВКА ОТКЛОНЕНА\n\nПосмотрите видео-инструкцию и отправьте заново."
    )
    
    await callback.answer("❌ Отклонено")
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.edit_caption(caption=callback.message.caption + "\n\n❌ ОТКЛОНЕНО")

# ========== ВЫПЛАТЫ ==========
@dp.callback_query(lambda c: c.data.startswith("pay_") and not c.data.startswith("pay_reject_"))
async def process_payout(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    user_id = int(parts[1])
    amount = float(parts[2])
    
    withdraw_balance(user_id, amount)
    
    await bot.send_message(
        user_id,
        f"💰 ВЫПЛАТА ВЫПОЛНЕНА!\n\n💵 Сумма: ${amount}"
    )
    
    await callback.answer("✅ Выплачено")
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.edit_caption(caption=callback.message.caption + "\n\n✅ ВЫПЛАЧЕНО")

@dp.callback_query(lambda c: c.data.startswith("pay_reject_"))
async def reject_payout(callback: types.CallbackQuery):
    user_id = int(callback.data.split("_")[2])
    
    await bot.send_message(
        user_id,
        "❌ ЗАПРОС НА ВЫВОД ОТКЛОНЕН\n\nОбратитесь к администратору."
    )
    
    await callback.answer("❌ Отказано")
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.edit_caption(caption=callback.message.caption + "\n\n❌ ОТКАЗАНО")

# ========== ВСЁ ОСТАЛЬНОЕ ==========
@dp.message()
async def unknown(message: types.Message):
    await message.answer("❓ Доступные команды:\n/start - начать\n/balance - баланс\n/withdraw - вывод")

# ========== ЗАПУСК ==========
async def main():
    print("✅ Бот успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())