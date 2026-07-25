import aiosqlite
from datetime import datetime
from config import (
    DB_PATH, REFERRAL_BONUS, REFERRAL_EXTRA_OPENS,
    DEFAULT_FREE_OPENS, MIN_WITHDRAW, MIN_REFERRALS_FOR_WITHDRAW
)


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                balance INTEGER DEFAULT 0,
                total_won INTEGER DEFAULT 0,
                opens_count INTEGER DEFAULT 0,
                free_opens INTEGER DEFAULT 3,
                referral_count INTEGER DEFAULT 0,
                referred_by INTEGER DEFAULT NULL,
                is_blocked INTEGER DEFAULT 0,
                is_active INTEGER DEFAULT 1,
                channel_bonus_claimed INTEGER DEFAULT 0,
                created_at TEXT,
                last_active TEXT
            )
        """)
        # Eski bazalarda bu ustun bo'lmasligi mumkin - xavfsiz migratsiya
        try:
            await db.execute("ALTER TABLE users ADD COLUMN channel_bonus_claimed INTEGER DEFAULT 0")
        except Exception:
            pass
        await db.execute("""
            CREATE TABLE IF NOT EXISTS withdrawals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                amount INTEGER,
                requisites TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                button_key TEXT UNIQUE,
                ad_type TEXT DEFAULT 'text',
                content TEXT,
                file_id TEXT,
                from_chat_id INTEGER,
                message_id INTEGER,
                is_active INTEGER DEFAULT 1
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS win_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                amount INTEGER,
                created_at TEXT
            )
        """)

        defaults = {
            "min_withdraw": str(MIN_WITHDRAW),
            "min_referrals_withdraw": str(MIN_REFERRALS_FOR_WITHDRAW),
            "default_free_opens": str(DEFAULT_FREE_OPENS),
            "referral_bonus": str(REFERRAL_BONUS),
            "referral_extra_opens": str(REFERRAL_EXTRA_OPENS),
            "channel_id": "",
            "channel_username": "",
            "channel_required": "0",
            "extra_open_condition": "referral",
            # Qo'shimcha ochish uchun "shart kanali" - majburiy obuna kanalidan ALOHIDA
            "extra_channel_id": "",
            "extra_channel_username": "",
            "channel_condition_opens": str(REFERRAL_EXTRA_OPENS),
        }
        for k, v in defaults.items():
            await db.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
        await db.commit()


async def get_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            return await cursor.fetchone()


async def create_user(user_id: int, username: str, full_name: str, referred_by: int = None):
    now = datetime.now().isoformat()
    free = int(await get_setting("default_free_opens", str(DEFAULT_FREE_OPENS)))
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT OR IGNORE INTO users (user_id, username, full_name, free_opens, created_at, last_active, referred_by)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (user_id, username, full_name, free, now, now, referred_by))
        await db.commit()

        if referred_by:
            bonus = int(await get_setting("referral_bonus", str(REFERRAL_BONUS)))
            extra = int(await get_setting("referral_extra_opens", str(REFERRAL_EXTRA_OPENS)))
            ref_user = await get_user(referred_by)
            if ref_user:
                await db.execute("""
                    UPDATE users SET 
                        balance = balance + ?,
                        referral_count = referral_count + 1,
                        free_opens = free_opens + ?
                    WHERE user_id = ?
                """, (bonus, extra, referred_by))
                await db.commit()


async def update_last_active(user_id: int):
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET last_active = ?, is_active = 1 WHERE user_id = ?", (now, user_id))
        await db.commit()


async def add_balance(user_id: int, amount: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            UPDATE users SET balance = balance + ?, total_won = total_won + ? WHERE user_id = ?
        """, (amount, amount if amount > 0 else 0, user_id))
        await db.commit()


async def set_balance(user_id: int, amount: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET balance = ? WHERE user_id = ?", (amount, user_id))
        await db.commit()


async def refund_balance(user_id: int, amount: int):
    """Balansni qaytarish (masalan, rad etilgan yechib olish uchun).
    add_balance dan farqli ravishda total_won ni oshirmaydi, chunki bu yutuq emas."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
        await db.commit()


async def use_free_open(user_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT free_opens FROM users WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            if row and row["free_opens"] > 0:
                await db.execute(
                    "UPDATE users SET free_opens = free_opens - 1, opens_count = opens_count + 1 WHERE user_id = ?",
                    (user_id,)
                )
                await db.commit()
                return True
            return False


async def add_free_opens(user_id: int, count: int = 1):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET free_opens = free_opens + ? WHERE user_id = ?", (count, user_id))
        await db.commit()


async def claim_channel_bonus(user_id: int) -> bool:
    """Shart kanaliga obuna bonusini faqat BIR MARTA berish uchun atomik yozuv.
    True qaytarsa - bonus hozir birinchi marta berildi. False - foydalanuvchi buni
    avval ham olgan (qayta bosib bonusni "ferma" qilishning oldini oladi)."""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "UPDATE users SET channel_bonus_claimed = 1 WHERE user_id = ? AND channel_bonus_claimed = 0",
            (user_id,)
        )
        await db.commit()
        return cursor.rowcount > 0


async def record_win(user_id: int, amount: int):
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO win_history (user_id, amount, created_at) VALUES (?, ?, ?)", (user_id, amount, now))
        await db.commit()


async def create_withdraw(user_id: int, amount: int, requisites: str):
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO withdrawals (user_id, amount, requisites, created_at) VALUES (?, ?, ?, ?)
        """, (user_id, amount, requisites, now))
        await db.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, user_id))
        await db.commit()


async def get_pending_withdraws():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM withdrawals WHERE status = 'pending' ORDER BY id DESC") as cursor:
            return await cursor.fetchall()


async def update_withdraw_status(wid: int, status: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE withdrawals SET status = ? WHERE id = ?", (status, wid))
        await db.commit()


async def get_withdraw(wid: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM withdrawals WHERE id = ?", (wid,)) as cursor:
            return await cursor.fetchone()


async def claim_withdraw(wid: int, new_status: str) -> bool:
    """So'rovni faqat u hali 'pending' bo'lsa yangi statusga o'tkazadi.
    Ikki marta bosish (masalan tarmoq kechikishi) tufayli pul ikki marta
    qaytarilishi yoki ikki marta to'langan deb belgilanishining oldini oladi."""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "UPDATE withdrawals SET status = ? WHERE id = ? AND status = 'pending'",
            (new_status, wid)
        )
        await db.commit()
        return cursor.rowcount > 0


async def get_stats():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        stats = {}
        async with db.execute("SELECT COUNT(*) as c FROM users") as c:
            stats["total_users"] = (await c.fetchone())["c"]
        async with db.execute("SELECT COUNT(*) as c FROM users WHERE is_active = 1") as c:
            stats["active_users"] = (await c.fetchone())["c"]
        async with db.execute("SELECT COUNT(*) as c FROM users WHERE is_blocked = 1") as c:
            stats["blocked_users"] = (await c.fetchone())["c"]
        async with db.execute("SELECT SUM(balance) as s FROM users") as c:
            row = await c.fetchone()
            stats["total_balance"] = row["s"] or 0
        async with db.execute("SELECT SUM(total_won) as s FROM users") as c:
            row = await c.fetchone()
            stats["total_won"] = row["s"] or 0
        async with db.execute("SELECT SUM(opens_count) as s FROM users") as c:
            row = await c.fetchone()
            stats["total_opens"] = row["s"] or 0
        async with db.execute("SELECT SUM(referral_count) as s FROM users") as c:
            row = await c.fetchone()
            stats["total_referrals"] = row["s"] or 0
        async with db.execute("SELECT COUNT(*) as c FROM withdrawals WHERE status = 'pending'") as c:
            stats["pending_withdraws"] = (await c.fetchone())["c"]
        async with db.execute("SELECT SUM(amount) as s FROM withdrawals WHERE status = 'paid'") as c:
            row = await c.fetchone()
            stats["paid_amount"] = row["s"] or 0
        return stats


async def get_all_users(limit: int = 50, offset: int = 0):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users ORDER BY created_at DESC LIMIT ? OFFSET ?", (limit, offset)) as cursor:
            return await cursor.fetchall()


async def search_user(query: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        try:
            uid = int(query)
            async with db.execute("SELECT * FROM users WHERE user_id = ?", (uid,)) as cursor:
                return await cursor.fetchall()
        except ValueError:
            async with db.execute(
                "SELECT * FROM users WHERE username LIKE ? OR full_name LIKE ?",
                (f"%{query}%", f"%{query}%")
            ) as cursor:
                return await cursor.fetchall()


async def block_user(user_id: int, block: bool = True):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET is_blocked = ? WHERE user_id = ?", (1 if block else 0, user_id))
        await db.commit()


async def get_setting(key: str, default: str = ""):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT value FROM settings WHERE key = ?", (key,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else default


async def set_setting(key: str, value: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
        await db.commit()


async def set_ad(button_key: str, ad_type: str, content: str = None, file_id: str = None,
                 from_chat_id: int = None, message_id: int = None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT OR REPLACE INTO ads (button_key, ad_type, content, file_id, from_chat_id, message_id, is_active)
            VALUES (?, ?, ?, ?, ?, ?, 1)
        """, (button_key, ad_type, content, file_id, from_chat_id, message_id))
        await db.commit()


async def get_ad(button_key: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM ads WHERE button_key = ? AND is_active = 1", (button_key,)) as cursor:
            return await cursor.fetchone()


async def get_all_ads():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM ads") as cursor:
            return await cursor.fetchall()


async def delete_ad(button_key: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM ads WHERE button_key = ?", (button_key,))
        await db.commit()


async def get_all_user_ids():
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users WHERE is_blocked = 0") as cursor:
            rows = await cursor.fetchall()
            return [r[0] for r in rows]
