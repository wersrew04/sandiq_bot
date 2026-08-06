import asyncio
import logging
from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
import uvicorn

from config import BOT_TOKEN, WEB_HOST, WEB_PORT
from database import init_db
from handlers import user, admin
from bot_instance import bot
from web.app import app as web_app
from services.referral import init_referral_tables

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def run_bot():
    if bot is None:
        logger.error("BOT_TOKEN ni sozlang!")
        return

    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(admin.router)
    dp.include_router(user.router)

    logger.info("Telegram bot ishga tushmoqda...")
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


async def run_web():
    config = uvicorn.Config(
        web_app,
        host=WEB_HOST,
        port=WEB_PORT,
        log_level="info",
        loop="asyncio"
    )
    server = uvicorn.Server(config)
    logger.info(f"Web admin: http://{WEB_HOST}:{WEB_PORT}")
    await server.serve()


async def main():
    await init_db()
    await init_referral_tables()
    logger.info("Database tayyor (referral tables + migration)")

    await asyncio.gather(
        run_bot(),
        run_web(),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("To'xtatildi")
