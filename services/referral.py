"""
Referal tizimi — production-grade modul.
Mavjud logikani o'zgartirmaydi, faqat yangi imkoniyatlarni qo'shadi.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import aiosqlite

from config import DB_PATH

logger = logging.getLogger(__name__)

# Bosqichli mukofotlar (referal_count → free_opens miqdori + nom)
MILESTONES: Dict[int, Tuple[int, str]] = {
    3: (1, "O'rta quti"),
    5: (2, "Katta quti"),
    10: (3, "Premium quti"),
    25: (5, "Mega sovrin"),
    50: (10, "Super sovrin"),
}

SORTED_THRESHOLDS = sorted(MILESTONES.keys())


async def _ensure_referral_tables(db: aiosqlite.Connection) -> None:
    """Yangi jadvallarni yaratish (migration). Idempotent."""
    await db.execute("""
        CREATE TABLE IF NOT EXISTS referrals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            referrer_id INTEGER NOT NULL,
            referred_id INTEGER NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            is_valid INTEGER DEFAULT 1,
            FOREIGN KEY (referrer_id) REFERENCES users(user_id),
            FOREIGN KEY (referred_id) REFERENCES users(user_id)
        )
    """)
    await db.execute("""
        CREATE TABLE IF NOT EXISTS referral_milestones (
            user_id INTEGER NOT NULL,
            threshold INTEGER NOT NULL,
            reward_opens INTEGER NOT NULL,
            reward_name TEXT NOT NULL,
            claimed_at TEXT NOT NULL,
            PRIMARY KEY (user_id, threshold),
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    """)
    await db.execute(
        "CREATE INDEX IF NOT EXISTS idx_referrals_referrer ON referrals(referrer_id)"
    )
    await db.execute(
        "CREATE INDEX IF NOT EXISTS idx_referrals_created ON referrals(created_at)"
    )
    await db.execute(
        "CREATE INDEX IF NOT EXISTS idx_referrals_valid ON referrals(is_valid)"
    )
    await db.execute(
        "CREATE INDEX IF NOT EXISTS idx_milestones_user ON referral_milestones(user_id)"
    )


async def migrate_existing_referrals() -> int:
    """
    Eski users.referred_by ma'lumotlarini yangi referrals jadvaliga ko'chiradi.
    Bu tufayli bot qayta ishga tushganda statistika 0 bo'lib qolmaydi.
    Returns: ko'chirilgan yozuvlar soni.
    """
    migrated = 0
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            await _ensure_referral_tables(db)

            # Allaqachon migratsiya qilinganmi?
            async with db.execute(
                "SELECT value FROM settings WHERE key = '_migrated_referrals_v1'"
            ) as cur:
                if await cur.fetchone():
                    logger.info("Referrals already migrated")
                    return 0

            async with db.execute(
                """
                SELECT user_id, referred_by, created_at
                FROM users
                WHERE referred_by IS NOT NULL AND referred_by != 0
                """
            ) as cur:
                rows = await cur.fetchall()

            for row in rows:
                referred_id = row["user_id"]
                referrer_id = row["referred_by"]
                created = row["created_at"] or datetime.now().isoformat()

                if referrer_id == referred_id:
                    continue

                try:
                    await db.execute(
                        """
                        INSERT OR IGNORE INTO referrals
                            (referrer_id, referred_id, created_at, is_valid)
                        VALUES (?, ?, ?, 1)
                        """,
                        (referrer_id, referred_id, created),
                    )
                    if db.total_changes:
                        migrated += 1
                except Exception as e:
                    logger.warning(
                        "Skip migrate ref %s→%s: %s", referrer_id, referred_id, e
                    )

            await db.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('_migrated_referrals_v1', '1')"
            )
            await db.commit()
            logger.info("Migrated %d existing referrals", migrated)
    except Exception as e:
        logger.exception("migrate_existing_referrals failed: %s", e)
    return migrated


async def init_referral_tables() -> None:
    """Migration: yangi jadvallar + eski ma'lumotlarni ko'chirish."""
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            await _ensure_referral_tables(db)
            await db.commit()
        count = await migrate_existing_referrals()
        logger.info(
            "Referral tables initialized (migrated %d historical records)", count
        )
    except Exception as e:
        logger.exception("Failed to init referral tables: %s", e)
        raise


def _week_start(dt: Optional[datetime] = None) -> datetime:
    """Joriy haftaning dushanba 00:00."""
    now = dt or datetime.now()
    start = now - timedelta(days=now.weekday())
    return start.replace(hour=0, minute=0, second=0, microsecond=0)


async def process_referral(
    referrer_id: int,
    referred_id: int,
) -> Dict[str, Any]:
    """
    Yangi referalni qayta ishlash (anti-fraud bilan).

    Mavjud create_user logikasi o'zgarmaydi.
    Bu funksiya qo'shimcha: detailed log + bonus quti + milestones.

    Returns:
        {
            "success": bool,
            "reason": str | None,
            "referrer_bonus_opens": int,
            "referred_bonus_opens": int,
            "milestones_granted": list
        }
    """
    result: Dict[str, Any] = {
        "success": False,
        "reason": None,
        "referrer_bonus_opens": 0,
        "referred_bonus_opens": 0,
        "milestones_granted": [],
    }

    try:
        # Anti-fraud 1: self-referral
        if referrer_id == referred_id:
            result["reason"] = "self_referral"
            logger.warning("Self-referral blocked: %s", referred_id)
            return result

        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            await _ensure_referral_tables(db)

            # Anti-fraud 2: duplicate / qayta start
            async with db.execute(
                "SELECT 1 FROM referrals WHERE referred_id = ?", (referred_id,)
            ) as cur:
                if await cur.fetchone():
                    result["reason"] = "duplicate_referral"
                    logger.info("Duplicate referral blocked: %s", referred_id)
                    return result

            # Anti-fraud 3: referrer mavjudligi
            async with db.execute(
                "SELECT user_id FROM users WHERE user_id = ?", (referrer_id,)
            ) as cur:
                if not await cur.fetchone():
                    result["reason"] = "fake_referrer"
                    logger.warning("Fake referrer: %s", referrer_id)
                    return result

            now = datetime.now().isoformat()

            # Referal yozuvi
            await db.execute(
                """
                INSERT INTO referrals (referrer_id, referred_id, created_at, is_valid)
                VALUES (?, ?, ?, 1)
                """,
                (referrer_id, referred_id, now),
            )

            # Ikki tomonlama bonus quti (+1 free_opens) — mavjud bonuslarga QO'SHIMCHA
            await db.execute(
                "UPDATE users SET free_opens = free_opens + 1 WHERE user_id = ?",
                (referrer_id,),
            )
            await db.execute(
                "UPDATE users SET free_opens = free_opens + 1 WHERE user_id = ?",
                (referred_id,),
            )

            result["referrer_bonus_opens"] = 1
            result["referred_bonus_opens"] = 1
            result["success"] = True

            # Bosqichli mukofotlar
            milestones = await _check_and_grant_milestones(db, referrer_id)
            result["milestones_granted"] = milestones

            await db.commit()
            logger.info(
                "Referral success: %s → %s | milestones=%s",
                referrer_id,
                referred_id,
                milestones,
            )

    except aiosqlite.IntegrityError:
        result["reason"] = "duplicate_referral"
        logger.warning("IntegrityError (duplicate) for referred=%s", referred_id)
    except Exception as e:
        result["reason"] = "internal_error"
        logger.exception("process_referral failed: %s", e)

    return result


async def _check_and_grant_milestones(
    db: aiosqlite.Connection,
    user_id: int,
) -> List[Dict[str, Any]]:
    """Bosqichli mukofotlarni tekshirib, hali olinmaganlarini beradi."""
    granted: List[Dict[str, Any]] = []

    # Jami: users.referral_count (mavjud manba) va referrals jadvali o'rtasida max
    async with db.execute(
        "SELECT referral_count FROM users WHERE user_id = ?", (user_id,)
    ) as cur:
        row = await cur.fetchone()
        user_count = row["referral_count"] if row else 0

    async with db.execute(
        "SELECT COUNT(*) as c FROM referrals WHERE referrer_id = ? AND is_valid = 1",
        (user_id,),
    ) as cur:
        table_count = (await cur.fetchone())["c"]

    total = max(user_count, table_count)

    for threshold in SORTED_THRESHOLDS:
        if total < threshold:
            break

        async with db.execute(
            "SELECT 1 FROM referral_milestones WHERE user_id = ? AND threshold = ?",
            (user_id, threshold),
        ) as cur:
            if await cur.fetchone():
                continue

        opens, name = MILESTONES[threshold]
        now = datetime.now().isoformat()

        await db.execute(
            """
            INSERT INTO referral_milestones
                (user_id, threshold, reward_opens, reward_name, claimed_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, threshold, opens, name, now),
        )
        await db.execute(
            "UPDATE users SET free_opens = free_opens + ? WHERE user_id = ?",
            (opens, user_id),
        )
        granted.append({"threshold": threshold, "opens": opens, "name": name})
        logger.info(
            "Milestone granted: user=%s threshold=%s opens=%s",
            user_id,
            threshold,
            opens,
        )

    return granted


async def get_referral_stats(user_id: int) -> Dict[str, Any]:
    """Foydalanuvchi uchun to'liq referal statistikasi."""
    stats: Dict[str, Any] = {
        "total": 0,
        "weekly": 0,
        "active": 0,
        "milestones": [],
        "bonus_opens_from_ref": 0,
        "next_threshold": None,
        "remaining": None,
        "progress_bar": "",
        "progress_pct": 0,
    }

    try:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            await _ensure_referral_tables(db)

            # Jami — users.referral_count asosiy manba (mavjud logika saqlanadi)
            async with db.execute(
                "SELECT referral_count FROM users WHERE user_id = ?", (user_id,)
            ) as cur:
                row = await cur.fetchone()
                user_total = row["referral_count"] if row else 0

            async with db.execute(
                "SELECT COUNT(*) as c FROM referrals WHERE referrer_id = ? AND is_valid = 1",
                (user_id,),
            ) as cur:
                table_total = (await cur.fetchone())["c"]

            stats["total"] = max(user_total, table_total)

            # Haftalik
            week_start = _week_start().isoformat()
            async with db.execute(
                """
                SELECT COUNT(*) as c FROM referrals
                WHERE referrer_id = ? AND is_valid = 1 AND created_at >= ?
                """,
                (user_id, week_start),
            ) as cur:
                stats["weekly"] = (await cur.fetchone())["c"]

            # Faol (oxirgi 30 kun)
            thirty_days = (datetime.now() - timedelta(days=30)).isoformat()
            async with db.execute(
                """
                SELECT COUNT(*) as c
                FROM referrals r
                JOIN users u ON u.user_id = r.referred_id
                WHERE r.referrer_id = ? AND r.is_valid = 1
                  AND u.last_active >= ?
                """,
                (user_id, thirty_days),
            ) as cur:
                stats["active"] = (await cur.fetchone())["c"]

            # Olingan mukofotlar
            async with db.execute(
                """
                SELECT threshold, reward_opens, reward_name, claimed_at
                FROM referral_milestones
                WHERE user_id = ?
                ORDER BY threshold
                """,
                (user_id,),
            ) as cur:
                rows = await cur.fetchall()
                stats["milestones"] = [dict(r) for r in rows]
                milestone_opens = sum(r["reward_opens"] for r in rows)
                # +1 har bir referal uchun (bonus quti)
                stats["bonus_opens_from_ref"] = milestone_opens + stats["total"]

            # Progress
            total = stats["total"]
            next_th = None
            for th in SORTED_THRESHOLDS:
                if total < th:
                    next_th = th
                    break

            if next_th is None:
                stats["next_threshold"] = None
                stats["remaining"] = 0
                stats["progress_bar"] = "██████████"
                stats["progress_pct"] = 100
            else:
                prev = 0
                for th in SORTED_THRESHOLDS:
                    if th < next_th:
                        prev = th
                span = next_th - prev
                done = total - prev
                pct = min(100, int((done / span) * 100)) if span else 100
                filled = max(0, min(10, int(pct / 10)))
                stats["next_threshold"] = next_th
                stats["remaining"] = next_th - total
                stats["progress_bar"] = "█" * filled + "░" * (10 - filled)
                stats["progress_pct"] = pct

    except Exception as e:
        logger.exception("get_referral_stats failed for %s: %s", user_id, e)

    return stats


async def get_weekly_top(limit: int = 10) -> List[Dict[str, Any]]:
    """Haftalik TOP referallar."""
    try:
        week_start = _week_start().isoformat()
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            await _ensure_referral_tables(db)
            async with db.execute(
                """
                SELECT r.referrer_id as user_id,
                       u.username, u.full_name,
                       COUNT(*) as weekly_count
                FROM referrals r
                JOIN users u ON u.user_id = r.referrer_id
                WHERE r.is_valid = 1 AND r.created_at >= ?
                GROUP BY r.referrer_id
                ORDER BY weekly_count DESC, r.referrer_id ASC
                LIMIT ?
                """,
                (week_start, limit),
            ) as cur:
                return [dict(row) for row in await cur.fetchall()]
    except Exception as e:
        logger.exception("get_weekly_top failed: %s", e)
        return []


async def get_admin_referral_stats() -> Dict[str, Any]:
    """Admin panel uchun umumiy referal statistikasi."""
    result: Dict[str, Any] = {
        "total_referrals": 0,
        "today_referrals": 0,
        "weekly_referrals": 0,
        "top_referrers": [],
        "most_active": [],
        "milestones_claimed": 0,
        "total_bonus_opens": 0,
    }
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            await _ensure_referral_tables(db)

            # Jami — users jadvalidan (mavjud manba)
            async with db.execute(
                "SELECT COALESCE(SUM(referral_count), 0) as s FROM users"
            ) as cur:
                result["total_referrals"] = (await cur.fetchone())["s"]

            today = (
                datetime.now()
                .replace(hour=0, minute=0, second=0, microsecond=0)
                .isoformat()
            )
            async with db.execute(
                "SELECT COUNT(*) as c FROM referrals WHERE is_valid = 1 AND created_at >= ?",
                (today,),
            ) as cur:
                result["today_referrals"] = (await cur.fetchone())["c"]

            week_start = _week_start().isoformat()
            async with db.execute(
                "SELECT COUNT(*) as c FROM referrals WHERE is_valid = 1 AND created_at >= ?",
                (week_start,),
            ) as cur:
                result["weekly_referrals"] = (await cur.fetchone())["c"]

            async with db.execute(
                """
                SELECT user_id, username, full_name, referral_count
                FROM users
                WHERE referral_count > 0
                ORDER BY referral_count DESC
                LIMIT 10
                """
            ) as cur:
                result["top_referrers"] = [dict(r) for r in await cur.fetchall()]

            week_ago = (datetime.now() - timedelta(days=7)).isoformat()
            async with db.execute(
                """
                SELECT u.user_id, u.username, u.full_name, COUNT(r.id) as cnt
                FROM referrals r
                JOIN users u ON u.user_id = r.referrer_id
                WHERE r.created_at >= ? AND r.is_valid = 1
                GROUP BY r.referrer_id
                ORDER BY cnt DESC
                LIMIT 10
                """,
                (week_ago,),
            ) as cur:
                result["most_active"] = [dict(r) for r in await cur.fetchall()]

            async with db.execute(
                "SELECT COUNT(*) as c, COALESCE(SUM(reward_opens), 0) as s FROM referral_milestones"
            ) as cur:
                row = await cur.fetchone()
                result["milestones_claimed"] = row["c"]
                result["total_bonus_opens"] = row["s"]

    except Exception as e:
        logger.exception("get_admin_referral_stats failed: %s", e)

    return result


def build_share_text(bot_username: str, user_id: int) -> str:
    """Ulashish matnini tayyorlash."""
    link = f"https://t.me/{bot_username}?start={user_id}"
    return (
        "🎁 Men bu bot orqali sovrin olyapman!\n"
        "Siz ham qo'shiling.\n"
        "Mening havolam orqali kirsangiz ikkalamiz ham bonus olamiz.\n"
        "👇\n"
        f"{link}"
    )


def build_referral_link(bot_username: str, user_id: int) -> str:
    """Referal link."""
    return f"https://t.me/{bot_username}?start={user_id}"
