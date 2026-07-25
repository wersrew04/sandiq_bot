import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "123456789").split(",") if x.strip()]

# Web admin
WEB_HOST = os.getenv("WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.getenv("WEB_PORT", "8080"))
WEB_PASSWORD = os.getenv("WEB_PASSWORD", "admin123")
WEB_SECRET = os.getenv("WEB_SECRET", "sandiq-secret-key-change-me")

# Default sozlamalar
DEFAULT_FREE_OPENS = 3
MIN_WITHDRAW = 10000
MIN_REFERRALS_FOR_WITHDRAW = 10
REFERRAL_BONUS = 500
REFERRAL_EXTRA_OPENS = 2

PROBABILITIES = {
    "low": 98.09,
    "medium": 1.5,
    "high": 0.4,
    "jackpot": 0.01,
}

PRIZE_RANGES = {
    "low": (1000, 5000),
    "medium": (5000, 100000),
    "high": (100000, 500000),
    "jackpot": (500000, 1000000),
}

DB_PATH = "sandiq_bot.db"
