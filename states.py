from aiogram.fsm.state import State, StatesGroup

class CheckStates(StatesGroup):
    waiting_for_link = State()
    waiting_for_phone = State()
    waiting_for_photo = State()