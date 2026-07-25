from typing import Optional

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from config import BOT_TOKEN

# Butun ilova (Telegram bot va web admin panel) uchun yagona Bot obyekti.
# Shunday qilib web panel orqali ham haqiqiy xabar yuborish mumkin bo'ladi.
bot: Optional[Bot] = None
if BOT_TOKEN and BOT_TOKEN != "YOUR_BOT_TOKEN_HERE":
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )
