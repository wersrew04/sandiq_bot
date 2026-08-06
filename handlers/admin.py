import asyncio
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder

import database as db
from keyboards import (
    admin_menu, broadcast_type_kb, ads_menu_kb,
    user_manage_kb, cancel_kb, main_menu,
    settings_menu_kb, extra_cond_kb, top_menu_kb
)
from config import ADMIN_IDS, DB_PATH
from services.referral import get_admin_referral_stats

router = Router()


class AdminStates(StatesGroup):
    waiting_broadcast_text = State()
    waiting_broadcast_forward = State()
    waiting_ad_content = State()
    waiting_user_search = State()
    waiting_balance_change = State()
    waiting_free_opens = State()
    waiting_setting_value = State()
    waiting_extra_channel_id = State()
    waiting_extra_channel_username = State()
    waiting_channel_condition_opens = State()
    waiting_new_channel = State()
    waiting_manual_invite_link = State()


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


@router.message(Command("admin"))
async def admin_panel(message: Message):
    if not is_admin(message.from_user.id):
        return
    await message.answer(
        "🔐 <b>Admin Panel</b>\n\nKerakli bo'limni tanlang:",
        parse_mode="HTML",
        reply_markup=admin_menu()
    )


@router.callback_query(F.data == "admin:back")
async def admin_back(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.clear()
    await callback.message.edit_text(
        "🔐 <b>Admin Panel</b>\n\nKerakli bo'limni tanlang:",
        parse_mode="HTML",
        reply_markup=admin_menu()
    )
    await callback.answer()


@router.callback_query(F.data == "admin:stats")
async def admin_stats(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    stats = await db.get_stats()
    text = (
        "📊 <b>To'liq Statistika</b>\n\n"
        f"👥 Jami foydalanuvchilar: <b>{stats['total_users']}</b>\n"
        f"✅ Aktiv: <b>{stats['active_users']}</b>\n"
        f"🚫 Bloklangan: <b>{stats['blocked_users']}</b>\n"
        f"🤝 Jami referral: <b>{stats['total_referrals']}</b>\n"
        f"💰 Jami balanslar: <b>{stats['total_balance']:,}</b> so'm\n"
        f"🏆 Jami yutuqlar: <b>{stats['total_won']:,}</b> so'm\n"
        f"📦 Jami ochilgan sandiqlar: <b>{stats['total_opens']}</b>\n"
        f"⏳ Kutilayotgan yechib olishlar: <b>{stats['pending_withdraws']}</b>\n"
        f"✅ To'langan summa: <b>{stats['paid_amount']:,}</b> so'm"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=admin_menu())
    await callback.answer()


@router.callback_query(F.data == "admin:ref_stats")
async def admin_ref_stats(callback: CallbackQuery):
    """Yangi referal statistikasi (admin)."""
    if not is_admin(callback.from_user.id):
        return
    s = await get_admin_referral_stats()
    text = (
        f"👥 <b>Referal statistikasi</b>\n\n"
        f"Jami referallar: <b>{s['total_referrals']}</b>\n"
        f"Bugungi: <b>{s['today_referrals']}</b>\n"
        f"Haftalik: <b>{s['weekly_referrals']}</b>\n"
        f"Mukofotlar olingan: <b>{s['milestones_claimed']}</b>\n"
        f"Jami bonus qutilar (milestone): <b>{s['total_bonus_opens']}</b>\n\n"
        f"<b>TOP referallar:</b>\n"
    )
    for i, u in enumerate(s["top_referrers"][:10], 1):
        name = u.get("full_name") or u.get("username") or str(u["user_id"])
        text += f"{i}. {name} — {u['referral_count']}\n"

    if s["most_active"]:
        text += "\n<b>Eng faol (7 kun):</b>\n"
        for i, u in enumerate(s["most_active"][:5], 1):
            name = u.get("full_name") or u.get("username") or str(u["user_id"])
            text += f"{i}. {name} — {u['cnt']}\n"

    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=admin_menu())
    await callback.answer()


# ========== TOP RO'YXATLAR ==========
@router.callback_query(F.data == "admin:top")
async def top_menu(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.edit_text(
        "🏆 <b>Top ro'yxatlar</b>\n\nQaysi reytingni ko'rmoqchisiz?",
        parse_mode="HTML",
        reply_markup=top_menu_kb()
    )
    await callback.answer()


@router.callback_query(F.data == "top:referral")
async def top_referral(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    top = await db.get_top_by_referral(10)
    if not top:
        text = "🤝 <b>Top referral</b>\n\nHozircha foydalanuvchilar yo'q."
    else:
        medals = ["🥇", "🥈", "🥉"]
        lines = ["🤝 <b>Top-10 referral bo'yicha</b>\n"]
        for i, u in enumerate(top):
            place = medals[i] if i < 3 else f"{i + 1}."
            name = u["full_name"] or (f"@{u['username']}" if u["username"] else str(u["user_id"]))
            lines.append(
                f"{place} {name} — <b>{u['referral_count']}</b> ta do'st "
                f"(<code>{u['user_id']}</code>)"
            )
        text = "\n".join(lines)
    kb = InlineKeyboardBuilder()
    kb.button(text="◀️ Orqaga", callback_data="admin:top")
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb.as_markup())
    await callback.answer()


@router.callback_query(F.data == "top:balance")
async def top_balance(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    top = await db.get_top_by_balance(10)
    if not top:
        text = "💰 <b>Top balans</b>\n\nHozircha foydalanuvchilar yo'q."
    else:
        medals = ["🥇", "🥈", "🥉"]
        lines = ["💰 <b>Top-10 balans bo'yicha</b>\n"]
        for i, u in enumerate(top):
            place = medals[i] if i < 3 else f"{i + 1}."
            name = u["full_name"] or (f"@{u['username']}" if u["username"] else str(u["user_id"]))
            lines.append(
                f"{place} {name} — <b>{u['balance']:,}</b> so'm "
                f"(<code>{u['user_id']}</code>)"
            )
        text = "\n".join(lines)
    kb = InlineKeyboardBuilder()
    kb.button(text="◀️ Orqaga", callback_data="admin:top")
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb.as_markup())
    await callback.answer()


# ========== USERS ==========
@router.callback_query(F.data == "admin:users")
async def admin_users(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_user_search)
    await callback.message.answer(
        "🔍 Foydalanuvchini qidirish uchun ID yoki username yuboring:\n"
        "(yoki 'all' deb yozib so'nggi 20 tasini ko'ring)",
        reply_markup=cancel_kb()
    )
    await callback.answer()


@router.message(AdminStates.waiting_user_search)
async def process_user_search(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor qilindi", reply_markup=main_menu())
        return

    if message.text.lower() == "all":
        users = await db.get_all_users(limit=20)
    else:
        users = await db.search_user(message.text)

    if not users:
        await message.answer("Foydalanuvchi topilmadi.")
        return

    for u in users[:10]:
        text = (
            f"👤 <b>{u['full_name']}</b> (@{u['username'] or 'yoq'})\n"
            f"ID: <code>{u['user_id']}</code>\n"
            f"Balans: {u['balance']:,} so'm\n"
            f"Ochishlar: {u['opens_count']} | Free: {u['free_opens']}\n"
            f"Referral: {u['referral_count']}\n"
            f"Blok: {'Ha' if u['is_blocked'] else 'Yoq'}\n"
            f"Ro'yxat: {u['created_at'][:10]}"
        )
        await message.answer(text, parse_mode="HTML", reply_markup=user_manage_kb(u['user_id']))
    await state.clear()


@router.callback_query(F.data.startswith("user_bal:"))
async def change_balance_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    user_id = int(callback.data.split(":")[1])
    await state.update_data(target_user=user_id)
    await state.set_state(AdminStates.waiting_balance_change)
    await callback.message.answer("Yangi balans miqdorini kiriting (son):", reply_markup=cancel_kb())
    await callback.answer()


@router.message(AdminStates.waiting_balance_change)
async def process_balance_change(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor", reply_markup=main_menu())
        return
    try:
        amount = int(message.text)
    except ValueError:
        await message.answer("Faqat son!")
        return
    data = await state.get_data()
    await db.set_balance(data["target_user"], amount)
    await message.answer(f"✅ Balans {amount:,} so'mga o'zgartirildi.", reply_markup=main_menu())
    await state.clear()


@router.callback_query(F.data.startswith("user_open:"))
async def add_free_opens_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    user_id = int(callback.data.split(":")[1])
    await state.update_data(target_user=user_id)
    await state.set_state(AdminStates.waiting_free_opens)
    await callback.message.answer("Nechta free open qo'shmoqchisiz?", reply_markup=cancel_kb())
    await callback.answer()


@router.message(AdminStates.waiting_free_opens)
async def process_free_opens(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor", reply_markup=main_menu())
        return
    try:
        count = int(message.text)
    except ValueError:
        await message.answer("Faqat son!")
        return
    data = await state.get_data()
    await db.add_free_opens(data["target_user"], count)
    await message.answer(f"✅ {count} ta free open qo'shildi.", reply_markup=main_menu())
    await state.clear()


@router.callback_query(F.data.startswith("user_block:"))
async def block_user_cb(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    user_id = int(callback.data.split(":")[1])
    await db.block_user(user_id, True)
    await callback.answer("🚫 Bloklandi", show_alert=True)


@router.callback_query(F.data.startswith("user_unblock:"))
async def unblock_user_cb(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    user_id = int(callback.data.split(":")[1])
    await db.block_user(user_id, False)
    await callback.answer("✅ Blokdan chiqarildi", show_alert=True)


# ========== BROADCAST ==========
@router.callback_query(F.data == "admin:broadcast")
async def broadcast_menu(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.edit_text("📨 Xabar yuborish turini tanlang:", reply_markup=broadcast_type_kb())
    await callback.answer()


@router.callback_query(F.data == "broadcast:text")
async def broadcast_text_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_broadcast_text)
    await callback.message.answer("📝 Yubormoqchi bo'lgan matnni yuboring:", reply_markup=cancel_kb())
    await callback.answer()


@router.message(AdminStates.waiting_broadcast_text)
async def process_broadcast_text(message: Message, state: FSMContext, bot: Bot):
    if not is_admin(message.from_user.id):
        return
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor", reply_markup=main_menu())
        return

    users = await db.get_all_user_ids()
    success = 0
    fail = 0
    status_msg = await message.answer(f"⏳ Yuborilmoqda... 0/{len(users)}")

    for i, uid in enumerate(users):
        try:
            await bot.send_message(uid, message.text, parse_mode="HTML")
            success += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)  # Telegram flood-limitiga tushmaslik uchun
        if i % 25 == 0:
            try:
                await status_msg.edit_text(f"⏳ Yuborilmoqda... {i}/{len(users)}")
            except Exception:
                pass

    await status_msg.edit_text(f"✅ Tugadi!\nMuvaffaqiyatli: {success}\nXato: {fail}")
    await state.clear()
    await message.answer("Admin panel:", reply_markup=admin_menu())


@router.callback_query(F.data == "broadcast:forward")
async def broadcast_forward_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_broadcast_forward)
    await callback.message.answer(
        "↪️ Forward qilmoqchi bo'lgan xabarni shu yerga forward qiling:",
        reply_markup=cancel_kb()
    )
    await callback.answer()


@router.message(AdminStates.waiting_broadcast_forward)
async def process_broadcast_forward(message: Message, state: FSMContext, bot: Bot):
    if not is_admin(message.from_user.id):
        return
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor", reply_markup=main_menu())
        return

    users = await db.get_all_user_ids()
    success = 0
    fail = 0
    status_msg = await message.answer(f"⏳ Forward qilinmoqda... 0/{len(users)}")

    for i, uid in enumerate(users):
        try:
            await bot.forward_message(uid, message.chat.id, message.message_id)
            success += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)  # Telegram flood-limitiga tushmaslik uchun
        if i % 25 == 0:
            try:
                await status_msg.edit_text(f"⏳ Forward... {i}/{len(users)}")
            except Exception:
                pass

    await status_msg.edit_text(f"✅ Tugadi!\nMuvaffaqiyatli: {success}\nXato: {fail}")
    await state.clear()
    await message.answer("Admin panel:", reply_markup=admin_menu())


# ========== ADS ==========
@router.callback_query(F.data == "admin:ads")
async def ads_menu(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.edit_text(
        "📢 <b>Reklama sozlash</b>\n\n"
        "Har bir tugma bosilganda yuboriladigan reklamani tanlang.\n\n"
        "Qo'llab-quvvatlanadi:\n"
        "• Oddiy matn\n"
        "• Rasm / Video / GIF\n"
        "• <b>Forward</b> xabar\n"
        "• Oddiy xabar nusxasi (copy)",
        parse_mode="HTML",
        reply_markup=ads_menu_kb()
    )
    await callback.answer()


@router.callback_query(F.data.startswith("ad_set:"))
async def ad_set_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    key = callback.data.split(":")[1]
    await state.update_data(ad_key=key)
    await state.set_state(AdminStates.waiting_ad_content)
    await callback.message.answer(
        f"📢 <b>'{key}'</b> uchun reklama yuboring:\n\n"
        "• Oddiy matn yozing\n"
        "• Rasm/Video/GIF yuboring (caption bilan)\n"
        "• <b>Forward</b> qiling (boshqa chatdan)\n"
        "• Oddiy xabar yuboring (nusxa sifatida saqlanadi)\n\n"
        "O'chirish uchun: <code>delete</code>",
        parse_mode="HTML",
        reply_markup=cancel_kb()
    )
    await callback.answer()


@router.message(AdminStates.waiting_ad_content)
async def process_ad_content(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor", reply_markup=main_menu())
        return

    data = await state.get_data()
    key = data["ad_key"]

    if message.text and message.text.lower().strip() == "delete":
        await db.delete_ad(key)
        await message.answer(f"✅ '{key}' reklama o'chirildi.", reply_markup=main_menu())
        await state.clear()
        return

    # Forward
    if message.forward_from_chat or message.forward_from or message.forward_sender_name:
        # Forward sifatida saqlash
        await db.set_ad(
            key, "forward",
            content=None,
            file_id=None,
            from_chat_id=message.chat.id,
            message_id=message.message_id
        )
        await message.answer(f"✅ '{key}' uchun <b>forward</b> reklama saqlandi!", parse_mode="HTML", reply_markup=main_menu())
    elif message.photo:
        file_id = message.photo[-1].file_id
        caption = message.caption or ""
        await db.set_ad(key, "photo", caption, file_id)
        await message.answer(f"✅ '{key}' uchun rasm reklama saqlandi!", reply_markup=main_menu())
    elif message.video:
        file_id = message.video.file_id
        caption = message.caption or ""
        await db.set_ad(key, "video", caption, file_id)
        await message.answer(f"✅ '{key}' uchun video reklama saqlandi!", reply_markup=main_menu())
    elif message.animation:
        file_id = message.animation.file_id
        caption = message.caption or ""
        await db.set_ad(key, "animation", caption, file_id)
        await message.answer(f"✅ '{key}' uchun GIF reklama saqlandi!", reply_markup=main_menu())
    elif message.text:
        await db.set_ad(key, "text", message.text, None)
        await message.answer(f"✅ '{key}' uchun matn reklama saqlandi!", reply_markup=main_menu())
    else:
        # Boshqa media - copy sifatida
        await db.set_ad(
            key, "copy",
            from_chat_id=message.chat.id,
            message_id=message.message_id
        )
        await message.answer(f"✅ '{key}' uchun xabar nusxasi saqlandi!", reply_markup=main_menu())

    await state.clear()


@router.callback_query(F.data == "ad_list")
async def list_ads(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    ads = await db.get_all_ads()
    if not ads:
        await callback.answer("Reklamalar yo'q", show_alert=True)
        return
    text = "📋 <b>Mavjud reklamalar:</b>\n\n"
    for ad in ads:
        status = "✅" if ad["is_active"] else "❌"
        text += f"{status} <code>{ad['button_key']}</code> — {ad['ad_type']}\n"
    await callback.message.answer(text, parse_mode="HTML")
    await callback.answer()


# ========== SETTINGS ==========
@router.callback_query(F.data == "admin:settings")
async def settings_menu(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    min_w = await db.get_setting("min_withdraw", "10000")
    min_refs = await db.get_setting("min_referrals_withdraw", "10")
    free = await db.get_setting("default_free_opens", "3")
    bonus = await db.get_setting("referral_bonus", "500")
    extra = await db.get_setting("referral_extra_opens", "2")
    cond = await db.get_setting("extra_open_condition", "referral")
    cond_map = {"referral": "Faqat referral", "channel": "Faqat kanal", "none": "Shart yo'q"}

    text = (
        "⚙️ <b>Sozlamalar</b>\n\n"
        f"💰 Min. yechib olish: <b>{int(min_w):,}</b> so'm\n"
        f"👥 Min. do'st (yechish): <b>{min_refs}</b>\n"
        f"📦 Boshlang'ich free open: <b>{free}</b>\n"
        f"🎁 Referral bonus: <b>{bonus}</b> so'm\n"
        f"➕ Referral extra open: <b>{extra}</b>\n"
        f"🔓 Qo'shimcha ochish sharti: <b>{cond_map.get(cond, cond)}</b>\n\n"
        "O'zgartirish uchun tugmani bosing:"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=settings_menu_kb())
    await callback.answer()


@router.callback_query(F.data.startswith("set:"))
async def setting_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    key = callback.data.split(":")[1]
    mapping = {
        "min_withdraw": ("min_withdraw", "Minimal yechib olish summasini kiriting (so'm):"),
        "min_refs": ("min_referrals_withdraw", "Pul yechish uchun minimal do'stlar sonini kiriting:"),
        "free_opens": ("default_free_opens", "Yangi user uchun bepul ochishlar sonini kiriting:"),
        "ref_bonus": ("referral_bonus", "Referral bonus summasini kiriting (so'm):"),
        "ref_extra": ("referral_extra_opens", "Har bir do'st uchun qo'shimcha open sonini kiriting:"),
        "extra_cond": None,
    }
    if key == "extra_cond":
        await callback.message.edit_text(
            "🔓 Qo'shimcha sandiq ochish shartini tanlang:",
            reply_markup=extra_cond_kb()
        )
        await callback.answer()
        return

    db_key, prompt = mapping[key]
    await state.update_data(setting_key=db_key)
    await state.set_state(AdminStates.waiting_setting_value)
    await callback.message.answer(prompt, reply_markup=cancel_kb())
    await callback.answer()


@router.callback_query(F.data.startswith("cond:"))
async def set_extra_cond(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    val = callback.data.split(":")[1]
    await db.set_setting("extra_open_condition", val)
    await callback.answer(f"✅ Shart o'zgartirildi: {val}", show_alert=True)
    # Refresh settings
    await settings_menu(callback)


@router.message(AdminStates.waiting_setting_value)
async def process_setting_value(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor", reply_markup=main_menu())
        return
    try:
        val = int(message.text)
    except ValueError:
        await message.answer("Faqat butun son kiriting!")
        return
    data = await state.get_data()
    await db.set_setting(data["setting_key"], str(val))
    await message.answer(f"✅ Saqlandi: {data['setting_key']} = {val}", reply_markup=main_menu())
    await state.clear()


# ========== CHANNEL ==========
@router.callback_query(F.data == "admin:channel")
async def channel_menu(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    channels = await db.get_mandatory_channels()
    active_count = sum(1 for c in channels if c["is_active"])
    open_count = sum(1 for c in channels if c["type"] == "open")
    closed_count = sum(1 for c in channels if c["type"] == "closed")

    extra_ch_id = await db.get_setting("extra_channel_id", "")
    extra_ch_user = await db.get_setting("extra_channel_username", "")
    extra_open_condition = await db.get_setting("extra_open_condition", "referral")
    extra_active_text = (
        "✅ Ha (Sozlamalar → Qo'shimcha ochish sharti = kanal)"
        if extra_open_condition == "channel" else "❌ Yo'q"
    )

    text = (
        "📺 <b>Kanal sozlamalari</b>\n\n"
        "<b>1) Majburiy kanallar</b> — botdan foydalanish uchun shart, "
        "istagancha kanal qo'shishingiz mumkin:\n"
        "   🔓 Ochiq — foydalanuvchi haqiqatan a'zo bo'lishi kerak\n"
        "   🔒 Yopiq — qo'shilish uchun so'rov yuborishi yetarli (a'zo bo'lishi shart emas)\n\n"
        f"   Jami: <b>{len(channels)}</b> ta (🔓 {open_count} ta, 🔒 {closed_count} ta), "
        f"faol: <b>{active_count}</b> ta\n\n"
        "<b>2) Shart kanali</b> — bepul ochishlar tugaganda qo'shimcha ochish uchun (birinchisidan ALOHIDA):\n"
        f"   Kanal ID: <code>{extra_ch_id or 'kiritilmagan'}</code>\n"
        f"   Username: @{extra_ch_user or 'yoq'}\n"
        f"   Faol: <b>{extra_active_text}</b>\n\n"
        "Bot majburiy kanallarda <b>admin</b> bo'lishi shart (yopiq kanallarda "
        "so'rov havolasini avtomatik yaratish uchun \"Foydalanuvchilarni taklif qilish\" huquqi ham kerak)."
    )
    kb = InlineKeyboardBuilder()
    kb.button(text="📢 Majburiy kanallarni boshqarish", callback_data="mc:list")
    kb.button(text="🔓 Shart kanali (qo'shimcha ochish)", callback_data="ch:extra")
    kb.button(text="◀️ Orqaga", callback_data="admin:back")
    kb.adjust(1)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb.as_markup())
    await callback.answer()


@router.callback_query(F.data == "mc:list")
async def mc_list(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    channels = await db.get_mandatory_channels()
    if not channels:
        text = "📢 <b>Majburiy kanallar</b>\n\nHozircha birorta kanal qo'shilmagan."
    else:
        text = "📢 <b>Majburiy kanallar</b>\n\nBatafsil ko'rish uchun kanalni tanlang:"
    kb = InlineKeyboardBuilder()
    for ch in channels:
        icon = "🔒" if ch["type"] == "closed" else "🔓"
        status = "✅" if ch["is_active"] else "⛔"
        label = f"{status} {icon} {ch['title'] or ch['username'] or ch['chat_id']}"
        kb.button(text=label[:64], callback_data=f"mc:view:{ch['id']}")
    kb.button(text="➕ Kanal qo'shish", callback_data="mc:add")
    kb.button(text="◀️ Orqaga", callback_data="admin:channel")
    kb.adjust(1)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb.as_markup())
    await callback.answer()


@router.callback_query(F.data.startswith("mc:view:"))
async def mc_view(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    cid = int(callback.data.split(":")[2])
    ch = await db.get_mandatory_channel(cid)
    if not ch:
        await callback.answer("Kanal topilmadi", show_alert=True)
        return

    icon = "🔒 Yopiq (faqat so'rov yetarli)" if ch["type"] == "closed" else "🔓 Ochiq (a'zolik shart)"
    status = "✅ Faol" if ch["is_active"] else "⛔ O'chirilgan"
    uname_line = f"@{ch['username']}" if ch["username"] else "yo'q"
    text = (
        f"📢 <b>Kanal #{ch['id']}</b>\n\n"
        f"Turi: <b>{icon}</b>\n"
        f"Holati: <b>{status}</b>\n"
        f"Nomi: {ch['title'] or '-'}\n"
        f"Chat ID: <code>{ch['chat_id']}</code>\n"
        f"Username: {uname_line}\n"
    )
    if ch["type"] == "closed":
        text += f"So'rov havolasi: {ch['invite_link'] or '⚠️ o' + chr(39) + 'rnatilmagan'}\n"

    kb = InlineKeyboardBuilder()
    if ch["is_active"]:
        kb.button(text="⛔ O'chirish (vaqtincha)", callback_data=f"mc:toggle:{cid}")
    else:
        kb.button(text="✅ Yoqish", callback_data=f"mc:toggle:{cid}")
    if ch["type"] == "closed":
        kb.button(text="🔗 Havolani avtomatik yaratish", callback_data=f"mc:relink:{cid}")
        kb.button(text="✏️ Havolani qo'lda kiritish", callback_data=f"mc:setlink:{cid}")
    kb.button(text="🗑 O'chirib tashlash", callback_data=f"mc:del:{cid}")
    kb.button(text="◀️ Orqaga", callback_data="mc:list")
    kb.adjust(1)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb.as_markup())
    await callback.answer()


@router.callback_query(F.data.startswith("mc:toggle:"))
async def mc_toggle(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    cid = int(callback.data.split(":")[2])
    new_val = await db.toggle_mandatory_channel(cid)
    if new_val is None:
        await callback.answer("Kanal topilmadi", show_alert=True)
        return
    await callback.answer("✅ Yoqildi" if new_val else "⛔ O'chirildi", show_alert=True)
    await mc_view(callback)


@router.callback_query(F.data.startswith("mc:del:"))
async def mc_delete_confirm(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    cid = int(callback.data.split(":")[2])
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Ha, o'chirish", callback_data=f"mc:delyes:{cid}")
    kb.button(text="❌ Bekor qilish", callback_data=f"mc:view:{cid}")
    kb.adjust(1)
    await callback.message.edit_text(
        "🗑 Rostdan ham bu kanalni ro'yxatdan o'chirib tashlaysizmi?",
        reply_markup=kb.as_markup()
    )
    await callback.answer()


@router.callback_query(F.data.startswith("mc:delyes:"))
async def mc_delete(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    cid = int(callback.data.split(":")[2])
    await db.delete_mandatory_channel(cid)
    await callback.answer("🗑 O'chirildi", show_alert=True)
    await mc_list(callback)


@router.callback_query(F.data.startswith("mc:relink:"))
async def mc_relink(callback: CallbackQuery, bot: Bot):
    if not is_admin(callback.from_user.id):
        return
    cid = int(callback.data.split(":")[2])
    ch = await db.get_mandatory_channel(cid)
    if not ch:
        await callback.answer("Kanal topilmadi", show_alert=True)
        return
    try:
        link = await bot.create_chat_invite_link(
            chat_id=int(ch["chat_id"]),
            name="Bot - so'rov havolasi",
            creates_join_request=True
        )
        await db.set_channel_invite_link(cid, link.invite_link)
        await callback.answer("✅ So'rov havolasi yaratildi", show_alert=True)
    except Exception:
        await callback.answer(
            "❌ Havola yaratib bo'lmadi. Bot kanalda admin ekanini va "
            "'Foydalanuvchilarni taklif qilish' huquqi borligini tekshiring, "
            "yoki havolani qo'lda kiriting.",
            show_alert=True
        )
    await mc_view(callback)


@router.callback_query(F.data.startswith("mc:setlink:"))
async def mc_setlink_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    cid = int(callback.data.split(":")[2])
    await state.update_data(mc_link_target=cid)
    await state.set_state(AdminStates.waiting_manual_invite_link)
    await callback.message.answer(
        "🔗 Qo'shilish uchun so'rov yuboriladigan havolani yuboring\n"
        "(masalan: https://t.me/+xxxxxxxx). Bu havola kanalda "
        "\"So'rovlarni tasdiqlash\" rejimida yaratilgan bo'lishi kerak.",
        reply_markup=cancel_kb()
    )
    await callback.answer()


@router.message(AdminStates.waiting_manual_invite_link)
async def mc_setlink_process(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor qilindi", reply_markup=main_menu())
        return
    link = message.text.strip()
    data = await state.get_data()
    cid = data.get("mc_link_target")
    if cid:
        await db.set_channel_invite_link(cid, link)
        await message.answer("✅ Havola saqlandi.", reply_markup=main_menu())
    else:
        await message.answer("❌ Xatolik yuz berdi, qaytadan urinib ko'ring.", reply_markup=main_menu())
    await state.clear()


@router.callback_query(F.data == "mc:add")
async def mc_add_start(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    kb = InlineKeyboardBuilder()
    kb.button(text="🔓 Ochiq kanal (a'zolik shart)", callback_data="mc:addtype:open")
    kb.button(text="🔒 Yopiq kanal (so'rov yetarli)", callback_data="mc:addtype:closed")
    kb.button(text="◀️ Bekor qilish", callback_data="mc:list")
    kb.adjust(1)
    await callback.message.edit_text(
        "➕ <b>Yangi majburiy kanal qo'shish</b>\n\n"
        "🔓 <b>Ochiq kanal</b> — foydalanuvchi botdan foydalanishi uchun kanalga "
        "haqiqatan a'zo bo'lishi shart.\n\n"
        "🔒 <b>Yopiq kanal</b> — kanal \"so'rovlarni tasdiqlash\" rejimida bo'ladi. "
        "Foydalanuvchi shunchaki qo'shilish so'rovini yuborsa yetarli — "
        "so'rov qabul qilinishini kutish shart emas, bot ishlayveradi.\n\n"
        "Kanal turini tanlang:",
        parse_mode="HTML",
        reply_markup=kb.as_markup()
    )
    await callback.answer()


@router.callback_query(F.data.startswith("mc:addtype:"))
async def mc_add_type(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    ch_type = callback.data.split(":")[2]
    await state.update_data(mc_new_type=ch_type)
    await state.set_state(AdminStates.waiting_new_channel)
    hint = (
        "Kanaldan istalgan bir xabarni shu yerga <b>forward</b> qiling "
        "(eng ishonchli usul), yoki kanal ID sini yuboring (masalan: -1001234567890)."
    )
    if ch_type == "closed":
        hint += (
            "\n\n⚠️ Yopiq kanal uchun bot kanalda <b>admin</b> bo'lishi va "
            "\"Foydalanuvchilarni taklif qilish\" huquqiga ega bo'lishi kerak — "
            "shunda bot so'rov havolasini avtomatik yaratadi. Bo'lmasa, keyinroq "
            "havolani qo'lda kiritishingiz mumkin."
        )
    await callback.message.answer(hint, parse_mode="HTML", reply_markup=cancel_kb())
    await callback.answer()


@router.message(AdminStates.waiting_new_channel)
async def mc_add_process(message: Message, state: FSMContext, bot: Bot):
    if not is_admin(message.from_user.id):
        return
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor qilindi", reply_markup=main_menu())
        return

    ch_id = None
    username = ""
    title = ""
    if message.forward_from_chat:
        ch_id = message.forward_from_chat.id
        username = message.forward_from_chat.username or ""
        title = message.forward_from_chat.title or ""
    elif message.text:
        try:
            ch_id = int(message.text.strip())
        except ValueError:
            await message.answer("Noto'g'ri format. Kanal ID (raqam) yuboring yoki xabarni forward qiling.")
            return

    if ch_id is None:
        await message.answer("Kanal aniqlanmadi, qaytadan urinib ko'ring.")
        return

    # Bot orqali kanal haqida qo'shimcha ma'lumot (nomi, username) olishga urinish
    try:
        chat = await bot.get_chat(ch_id)
        username = chat.username or username
        title = chat.title or title
    except Exception:
        pass

    data = await state.get_data()
    ch_type = data.get("mc_new_type", "open")

    invite_link = None
    if ch_type == "closed":
        try:
            link = await bot.create_chat_invite_link(
                chat_id=ch_id,
                name="Bot - so'rov havolasi",
                creates_join_request=True
            )
            invite_link = link.invite_link
        except Exception:
            invite_link = None

    new_id = await db.add_mandatory_channel(ch_id, username, title, ch_type, invite_link)
    await state.clear()

    warn = ""
    if ch_type == "closed" and not invite_link:
        warn = (
            "\n\n⚠️ So'rov havolasini avtomatik yarata olmadim. Bot kanalda admin "
            "ekanini (\"Foydalanuvchilarni taklif qilish\" huquqi bilan) tekshiring, "
            "so'ng kanal sahifasida havolani qayta yaratish yoki qo'lda kiritishingiz mumkin."
        )
    await message.answer(
        f"✅ Kanal qo'shildi! (#{new_id})\n"
        f"Turi: {'🔒 Yopiq' if ch_type == 'closed' else '🔓 Ochiq'}\n"
        f"Nomi: {title or '-'}" + warn,
        reply_markup=main_menu()
    )


@router.callback_query(F.data == "ch:extra")
async def extra_channel_menu(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    ch_id = await db.get_setting("extra_channel_id", "")
    ch_user = await db.get_setting("extra_channel_username", "")
    opens_reward = await db.get_setting("channel_condition_opens", "2")
    condition = await db.get_setting("extra_open_condition", "referral")

    text = (
        "🔓 <b>Shart kanali</b> (majburiy obuna kanalidan ALOHIDA)\n\n"
        "Bepul ochishlar tugagach, foydalanuvchi shu kanalga obuna bo'lsa, "
        "bir martalik bonus sifatida qo'shimcha ochishlar oladi.\n\n"
        f"Kanal ID: <code>{ch_id or 'kiritilmagan'}</code>\n"
        f"Kanal username: @{ch_user or 'yoq'}\n"
        f"Bonus (necha ta ochish): <b>{opens_reward}</b>\n\n"
        f"⚠️ Bu shart faol bo'lishi uchun Sozlamalar → \"Qo'shimcha ochish sharti\"ni "
        f"<b>\"Faqat kanal\"</b>ga o'rnating. Hozirgi tanlov: <b>{condition}</b>"
    )
    kb = InlineKeyboardBuilder()
    kb.button(text="📝 Kanal ID kiritish", callback_data="chx:set_id")
    kb.button(text="🔗 Username kiritish", callback_data="chx:set_user")
    kb.button(text="🎁 Bonus miqdorini o'zgartirish", callback_data="chx:set_opens")
    kb.button(text="◀️ Orqaga", callback_data="admin:channel")
    kb.adjust(1)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb.as_markup())
    await callback.answer()


# ========== EXTRA (SHART) CHANNEL ==========
@router.callback_query(F.data == "chx:set_id")
async def chx_set_id(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_extra_channel_id)
    await callback.message.answer(
        "Shart kanali ID sini yuboring (masalan: -1001234567890):\n"
        "Yoki kanaldan biror xabarni forward qiling.",
        reply_markup=cancel_kb()
    )
    await callback.answer()


@router.message(AdminStates.waiting_extra_channel_id)
async def process_extra_channel_id(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor", reply_markup=main_menu())
        return

    ch_id = None
    if message.forward_from_chat:
        ch_id = message.forward_from_chat.id
    elif message.text:
        try:
            ch_id = int(message.text.strip())
        except ValueError:
            await message.answer("Noto'g'ri format. Raqam yoki forward yuboring.")
            return

    await db.set_setting("extra_channel_id", str(ch_id))
    await message.answer(f"✅ Shart kanali ID saqlandi: <code>{ch_id}</code>", parse_mode="HTML", reply_markup=main_menu())
    await state.clear()


@router.callback_query(F.data == "chx:set_user")
async def chx_set_user(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_extra_channel_username)
    await callback.message.answer(
        "Shart kanali username ni yuboring (masalan: mychannel yoki @mychannel):",
        reply_markup=cancel_kb()
    )
    await callback.answer()


@router.message(AdminStates.waiting_extra_channel_username)
async def process_extra_channel_username(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor", reply_markup=main_menu())
        return
    username = message.text.strip().lstrip("@")
    await db.set_setting("extra_channel_username", username)
    await message.answer(f"✅ Shart kanali username saqlandi: @{username}", reply_markup=main_menu())
    await state.clear()


@router.callback_query(F.data == "chx:set_opens")
async def chx_set_opens(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_channel_condition_opens)
    await callback.message.answer(
        "Shart kanaliga obuna bo'lgan foydalanuvchiga necha ta qo'shimcha sandiq ochish berilsin? (son kiriting):",
        reply_markup=cancel_kb()
    )
    await callback.answer()


@router.message(AdminStates.waiting_channel_condition_opens)
async def process_channel_condition_opens(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor", reply_markup=main_menu())
        return
    try:
        count = int(message.text.strip())
    except ValueError:
        await message.answer("Faqat son kiriting!")
        return
    await db.set_setting("channel_condition_opens", str(count))
    await message.answer(f"✅ Bonus miqdori saqlandi: {count} ta ochish", reply_markup=main_menu())
    await state.clear()


# ========== WITHDRAWS ==========
@router.callback_query(F.data == "admin:withdraws")
async def list_withdraws(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    withdraws = await db.get_pending_withdraws()
    if not withdraws:
        await callback.answer("Kutilayotgan so'rovlar yo'q", show_alert=True)
        return

    for w in withdraws[:15]:
        text = (
            f"🆔 #{w['id']}\n"
            f"User: <code>{w['user_id']}</code>\n"
            f"Summa: <b>{w['amount']:,}</b> so'm\n"
            f"Rekvizit: {w['requisites']}\n"
            f"Vaqt: {w['created_at'][:16]}"
        )
        kb = InlineKeyboardBuilder()
        kb.button(text="✅ To'landi", callback_data=f"wd_paid:{w['id']}")
        kb.button(text="❌ Rad etish", callback_data=f"wd_reject:{w['id']}")
        kb.adjust(2)
        await callback.message.answer(text, parse_mode="HTML", reply_markup=kb.as_markup())
    await callback.answer()


@router.callback_query(F.data.startswith("wd_paid:"))
async def wd_paid(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    wid = int(callback.data.split(":")[1])
    claimed = await db.claim_withdraw(wid, "paid")
    if not claimed:
        await callback.answer("Bu so'rov allaqachon ko'rib chiqilgan!", show_alert=True)
        return
    await callback.message.edit_text(callback.message.text + "\n\n✅ <b>TO'LANDI</b>", parse_mode="HTML")
    await callback.answer("To'landi deb belgilandi")


@router.callback_query(F.data.startswith("wd_reject:"))
async def wd_reject(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    wid = int(callback.data.split(":")[1])
    claimed = await db.claim_withdraw(wid, "rejected")
    if not claimed:
        await callback.answer("Bu so'rov allaqachon ko'rib chiqilgan!", show_alert=True)
        return
    withdraw = await db.get_withdraw(wid)
    if withdraw:
        await db.refund_balance(withdraw["user_id"], withdraw["amount"])
    await callback.message.edit_text(
        callback.message.text + "\n\n❌ <b>RAD ETILDI</b> (pul qaytarildi)",
        parse_mode="HTML"
    )
    await callback.answer("Rad etildi, pul qaytarildi")
