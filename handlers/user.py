import logging

from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, ChatMemberUpdated, ChatJoinRequest
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.enums import ChatMemberStatus

import database as db
from keyboards import (
    main_menu, boxes_keyboard, after_open_keyboard,
    balance_keyboard, referral_keyboard, cancel_kb,
    mandatory_channels_kb, extra_channel_subscribe_kb,
    referral_menu_kb, referral_back_kb,
)
from utils.prize import get_random_prize
from config import ADMIN_IDS
from services.referral import (
    process_referral,
    get_referral_stats,
    get_weekly_top,
    build_share_text,
    build_referral_link,
)

logger = logging.getLogger(__name__)
router = Router()


class WithdrawStates(StatesGroup):
    waiting_requisites = State()
    waiting_amount = State()


async def _is_channel_member(bot: Bot, chat_id, user_id: int) -> bool:
    try:
        cid = int(chat_id)
    except (TypeError, ValueError):
        cid = chat_id
    try:
        member = await bot.get_chat_member(cid, user_id)
        return member.status in (
            ChatMemberStatus.MEMBER,
            ChatMemberStatus.ADMINISTRATOR,
            ChatMemberStatus.CREATOR,
        )
    except Exception:
        return False


async def is_channel_condition_met(bot: Bot, user_id: int, channel) -> bool:
    """Bitta majburiy kanal uchun shart bajarilganligini tekshiradi.
    Ochiq kanal - foydalanuvchi haqiqatan a'zo bo'lishi kerak.
    Yopiq kanal - a'zo bo'lgani YOKI qo'shilish uchun so'rov yuborgani yetarli
    (kanalga qabul qilinishi shart emas)."""
    is_member = await _is_channel_member(bot, channel["chat_id"], user_id)
    if channel["type"] == "closed":
        if is_member:
            return True
        return await db.has_join_request(channel["chat_id"], user_id)
    return is_member


async def get_unmet_channels(bot: Bot, user_id: int):
    """Hali sharti bajarilmagan barcha faol majburiy kanallar ro'yxatini qaytaradi"""
    channels = await db.get_mandatory_channels(active_only=True)
    unmet = []
    for ch in channels:
        if not await is_channel_condition_met(bot, user_id, ch):
            unmet.append(ch)
    return unmet


async def check_subscription(bot: Bot, user_id: int) -> bool:
    """Barcha faol majburiy kanallar (ochiq va yopiq) shartlari bajarilganligini tekshiradi"""
    unmet = await get_unmet_channels(bot, user_id)
    return len(unmet) == 0


@router.chat_join_request()
async def handle_chat_join_request(update: ChatJoinRequest):
    """Foydalanuvchi yopiq (so'rov bilan qo'shiladigan) kanalga so'rov yuborganda
    buni qayd etamiz - kanalga qabul qilinishini kutish shart emas."""
    await db.record_join_request(update.chat.id, update.from_user.id)


async def check_extra_subscription(bot: Bot, user_id: int) -> bool:
    """Qo'shimcha ochish uchun 'shart kanali'ga obunani tekshirish - bu majburiy
    obuna kanalidan ALOHIDA, o'z sozlamalariga ega kanal."""
    channel_id = await db.get_setting("extra_channel_id", "")
    if not channel_id:
        return False
    try:
        member = await bot.get_chat_member(int(channel_id), user_id)
        return member.status in (
            ChatMemberStatus.MEMBER,
            ChatMemberStatus.ADMINISTRATOR,
            ChatMemberStatus.CREATOR,
        )
    except Exception:
        return False


async def send_ad_if_exists(bot: Bot, user_id: int, button_key: str):
    """Tugma bosilganda reklama yuborish (matn / media / forward)"""
    ad = await db.get_ad(button_key)
    if not ad:
        ad = await db.get_ad("global")
    if not ad or not ad["is_active"]:
        return
    try:
        ad_type = ad["ad_type"]
        if ad_type == "forward" and ad["from_chat_id"] and ad["message_id"]:
            await bot.forward_message(user_id, ad["from_chat_id"], ad["message_id"])
        elif ad_type == "text" and ad["content"]:
            await bot.send_message(user_id, ad["content"])
        elif ad_type == "photo" and ad["file_id"]:
            await bot.send_photo(user_id, ad["file_id"], caption=ad["content"] or None)
        elif ad_type == "video" and ad["file_id"]:
            await bot.send_video(user_id, ad["file_id"], caption=ad["content"] or None)
        elif ad_type == "animation" and ad["file_id"]:
            await bot.send_animation(user_id, ad["file_id"], caption=ad["content"] or None)
        elif ad_type == "copy" and ad["from_chat_id"] and ad["message_id"]:
            # Oddiy xabar nusxasi (forward emas)
            await bot.copy_message(user_id, ad["from_chat_id"], ad["message_id"])
    except Exception:
        pass


async def require_channel(message_or_cb, bot: Bot) -> bool:
    """Agar bajarilmagan majburiy kanal(lar) bo'lsa, xabar yuboradi"""
    user_id = message_or_cb.from_user.id
    unmet = await get_unmet_channels(bot, user_id)
    if not unmet:
        return True
    text = (
        "❌ Kechirasiz botimizdan foydalanishdan oldin ushbu kanallarga a'zo bo'lishingiz kerak."
    )
    kb = mandatory_channels_kb(unmet)
    if isinstance(message_or_cb, Message):
        await message_or_cb.answer(text, reply_markup=kb)
    else:
        await message_or_cb.message.answer(text, reply_markup=kb)
        await message_or_cb.answer()
    return False


@router.message(CommandStart())
async def cmd_start(message: Message, bot: Bot, state: FSMContext):
    await state.clear()
    user = message.from_user
    args = message.text.split()
    referred_by = None
    if len(args) > 1:
        try:
            referred_by = int(args[1])
            if referred_by == user.id:
                referred_by = None
        except ValueError:
            pass

    existing = await db.get_user(user.id)
    if not existing:
        await db.create_user(user.id, user.username or "", user.full_name or "", referred_by)
        if referred_by:
            bonus = await db.get_setting("referral_bonus", "500")
            extra = await db.get_setting("referral_extra_opens", "2")
            try:
                await bot.send_message(
                    referred_by,
                    f"🎉 Yangi do'stingiz qo'shildi!\n"
                    f"+{bonus} so'm bonus va +{extra} ta free sandiq ochish huquqi berildi."
                )
            except Exception:
                pass
            # Yangi referal tizimi (mavjud logikaga QO'SHIMCHA)
            try:
                ref_result = await process_referral(referred_by, user.id)
                if ref_result.get("success"):
                    extra_msg = ""
                    if ref_result.get("milestones_granted"):
                        names = ", ".join(
                            m["name"] for m in ref_result["milestones_granted"]
                        )
                        extra_msg = f"\n🎁 Mukofotlar: {names}"
                    try:
                        await bot.send_message(
                            referred_by,
                            f"✅ Qo'shimcha +1 bonus quti berildi!{extra_msg}",
                        )
                    except Exception:
                        pass
            except Exception as e:
                logger.exception("process_referral error: %s", e)
    else:
        await db.update_last_active(user.id)

    user_data = await db.get_user(user.id)
    if user_data and user_data["is_blocked"]:
        await message.answer("🚫 Siz botdan bloklangansiz.")
        return

    if not await require_channel(message, bot):
        return

    await send_ad_if_exists(bot, user.id, "start")

    free = user_data["free_opens"] if user_data else 3
    text = (
        f"Assalomu alaykum, {user.first_name}! 👋\n\n"
        f"🎁 Sandiqlardan birini tanlab, ustiga bosing:\n"
        f"Ehtimollik yutuqlar 1,000 so'mdan 1,000,000 so'mgacha.\n\n"
        f"📦 Bepul ochishlaringiz: <b>{free}</b>"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=main_menu())
    await message.answer("Sandiqlardan birini tanlang:", reply_markup=boxes_keyboard())


@router.callback_query(F.data == "check_sub")
async def check_sub_cb(callback: CallbackQuery, bot: Bot):
    unmet = await get_unmet_channels(bot, callback.from_user.id)
    if not unmet:
        await callback.message.answer(
            "✅ Barcha shartlar bajarildi! Endi botdan foydalanishingiz mumkin.",
            reply_markup=main_menu()
        )
        await callback.message.answer("Sandiqlardan birini tanlang:", reply_markup=boxes_keyboard())
        await callback.answer("Tekshirildi!")
    else:
        names = ", ".join(
            (f"@{c['username']}" if c["username"] else (c["title"] or str(c["chat_id"])))
            for c in unmet
        )
        await callback.answer(
            f"❌ Hali quyidagi shart(lar) bajarilmagan: {names}",
            show_alert=True
        )


@router.callback_query(F.data == "check_extra_sub")
async def check_extra_sub_cb(callback: CallbackQuery, bot: Bot):
    """Shart kanaliga obuna tekshiruvi - qo'shimcha ochish bonusi uchun.
    Bu majburiy obuna tekshiruvidan (check_sub) ALOHIDA ishlaydi."""
    user_id = callback.from_user.id
    if not await check_extra_subscription(bot, user_id):
        await callback.answer("❌ Hali kanalga obuna bo'lmadingiz!", show_alert=True)
        return

    claimed = await db.claim_channel_bonus(user_id)
    if not claimed:
        await callback.answer("Siz bu bonusni allaqachon olgansiz.", show_alert=True)
        return

    opens_reward = int(await db.get_setting("channel_condition_opens", "2"))
    await db.add_free_opens(user_id, opens_reward)
    await callback.message.answer(
        f"✅ Obuna tasdiqlandi! Sizga <b>{opens_reward}</b> ta qo'shimcha sandiq ochish huquqi berildi.",
        parse_mode="HTML",
        reply_markup=boxes_keyboard()
    )
    await callback.answer("Bonus berildi! 🎁")


@router.message(F.text == "📦 Sandiqni ochish")
async def open_box_menu(message: Message, bot: Bot):
    user = await db.get_user(message.from_user.id)
    if not user:
        await message.answer("Avval /start bosing")
        return
    if user["is_blocked"]:
        await message.answer("🚫 Siz bloklangansiz.")
        return
    if not await require_channel(message, bot):
        return
    await db.update_last_active(message.from_user.id)
    await send_ad_if_exists(bot, message.from_user.id, "open")

    text = (
        "🎁 Sandiqlardan birini tanlab, ustiga bosing:\n"
        "Ehtimollik yutuqlar 1,000 so'mdan 1,000,000 so'mgacha.\n\n"
        f"📦 Bepul ochishlaringiz: <b>{user['free_opens']}</b>"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=boxes_keyboard())


@router.callback_query(F.data.startswith("open_box:"))
async def process_open_box(callback: CallbackQuery, bot: Bot):
    user_id = callback.from_user.id
    user = await db.get_user(user_id)
    if not user:
        await callback.answer("Avval /start bosing", show_alert=True)
        return
    if user["is_blocked"]:
        await callback.answer("Bloklangansiz", show_alert=True)
        return
    unmet = await get_unmet_channels(bot, user_id)
    if unmet:
        await callback.message.answer(
            "📢 Avval quyidagi kanal(lar) bo'yicha shartni bajaring!",
            reply_markup=mandatory_channels_kb(unmet)
        )
        await callback.answer()
        return

    if user["free_opens"] <= 0:
        await callback.answer("❌ Bepul ochishlaringiz tugagan!", show_alert=True)
        await show_extra_open_options(callback.message, bot, user)
        return

    success = await db.use_free_open(user_id)
    if not success:
        await callback.answer("❌ Ochish imkoni yo'q", show_alert=True)
        return

    prize = get_random_prize()
    await db.add_balance(user_id, prize)
    await db.record_win(user_id, prize)
    user = await db.get_user(user_id)

    text = (
        f"🎉 Sandiqdan chiqqan yutuq miqdori: <b>{prize:,}</b> so'm\n"
        f"💰 Sizni hisobingiz: <b>{user['balance']:,}</b> so'm\n"
        f"📦 Qolgan bepul ochishlar: <b>{user['free_opens']}</b>"
    )
    await callback.message.answer(text, parse_mode="HTML", reply_markup=after_open_keyboard())
    await callback.answer()


async def show_extra_open_options(message: Message, bot: Bot, user):
    """Qo'shimcha ochish shartlariga qarab xabar"""
    condition = await db.get_setting("extra_open_condition", "referral")
    me = await bot.get_me()

    if condition == "none":
        text = (
            "📦 Bepul ochishlaringiz tugadi.\n"
            "Yangi ochishlar hozircha faqat administratsiya tomonidan beriladi. "
            "Kuzatib boring, tez orada yangi imkoniyatlar paydo bo'lishi mumkin!"
        )
        await message.answer(text)
    elif condition == "channel":
        extra_channel_username = await db.get_setting("extra_channel_username", "")
        if not extra_channel_username:
            text = (
                "📦 Bepul ochishlaringiz tugadi.\n"
                "Shart kanali hozircha sozlanmagan. Administrator bilan bog'laning."
            )
            await message.answer(text)
            return
        opens_reward = await db.get_setting("channel_condition_opens", "2")
        text = (
            "📦 Bepul ochishlaringiz tugadi.\n"
            f"Quyidagi kanalga obuna bo'lib, <b>{opens_reward}</b> ta qo'shimcha sandiq ochish imkoniga ega bo'ling!\n\n"
            "Obuna bo'lgach ✅ Tekshirish tugmasini bosing."
        )
        await message.answer(text, parse_mode="HTML", reply_markup=extra_channel_subscribe_kb(extra_channel_username))
    else:  # referral (default)
        text = (
            "🤝 Do'stlaringizni taklif qiling va har biri uchun "
            f"<b>{await db.get_setting('referral_extra_opens', '2')}</b> ta dan "
            "sandiq ochish imkoniga ega bo'ling!\n\n"
            f"Siz <b>{user['referral_count']}</b> ta do'stingizni taklif qilib "
            f"<b>{user['opens_count']}</b> ta sandiqni ochdingiz."
        )
        await message.answer(text, parse_mode="HTML", reply_markup=referral_keyboard(me.username, user["user_id"]))


@router.callback_query(F.data == "open_again")
async def open_again(callback: CallbackQuery, bot: Bot):
    user = await db.get_user(callback.from_user.id)
    if not user:
        await callback.answer("Xato", show_alert=True)
        return
    if user["free_opens"] <= 0:
        await callback.answer("❌ Bepul ochishlaringiz tugagan!", show_alert=True)
        await show_extra_open_options(callback.message, bot, user)
        return

    text = (
        "🎁 Sandiqlardan birini tanlab, ustiga bosing:\n"
        f"📦 Bepul ochishlaringiz: <b>{user['free_opens']}</b>"
    )
    await callback.message.answer(text, parse_mode="HTML", reply_markup=boxes_keyboard())
    await callback.answer()


@router.message(F.text == "💰 Meni hisobim")
async def my_balance(message: Message, bot: Bot):
    user = await db.get_user(message.from_user.id)
    if not user:
        await message.answer("Avval /start bosing")
        return
    if user["is_blocked"]:
        await message.answer("🚫 Bloklangansiz")
        return
    if not await require_channel(message, bot):
        return

    await db.update_last_active(message.from_user.id)
    await send_ad_if_exists(bot, message.from_user.id, "balance")

    min_refs = await db.get_setting("min_referrals_withdraw", "10")
    text = (
        f"💰 Sizni hisobingiz: <b>{user['balance']:,}</b> so'm\n"
        f"📦 Ochilgan sandiqlar soni: <b>{user['opens_count']}</b>\n"
        f"🎁 Bepul ochishlar: <b>{user['free_opens']}</b>\n"
        f"🤝 Taklif qilingan do'stlar: <b>{user['referral_count']}</b> / {min_refs}\n"
        f"🏆 Jami yutganingiz: <b>{user['total_won']:,}</b> so'm\n\n"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=balance_keyboard())


@router.callback_query(F.data == "withdraw")
async def start_withdraw(callback: CallbackQuery, state: FSMContext):
    user = await db.get_user(callback.from_user.id)
    if not user:
        await callback.answer("Xato", show_alert=True)
        return

    min_refs = int(await db.get_setting("min_referrals_withdraw", "10"))
    if user["referral_count"] < min_refs:
        await callback.answer(
            f"❌ Pul yechish uchun kamida {min_refs} ta do'st taklif qilishingiz kerak!\n"
            f"Hozir: {user['referral_count']} ta",
            show_alert=True
        )
        return

    min_w = int(await db.get_setting("min_withdraw", "10000"))
    if user["balance"] < min_w:
        await callback.answer(f"Minimal yechib olish: {min_w:,} so'm", show_alert=True)
        return

    await state.set_state(WithdrawStates.waiting_amount)
    await callback.message.answer(
        f"💸 Yechib olish summasini kiriting (min {min_w:,} so'm):\n"
        f"Hozirgi balansingiz: {user['balance']:,} so'm",
        reply_markup=cancel_kb()
    )
    await callback.answer()


@router.message(WithdrawStates.waiting_amount)
async def process_withdraw_amount(message: Message, state: FSMContext):
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor qilindi", reply_markup=main_menu())
        return

    try:
        amount = int(message.text.replace(" ", "").replace(",", ""))
    except ValueError:
        await message.answer("Faqat son kiriting!")
        return

    user = await db.get_user(message.from_user.id)
    min_w = int(await db.get_setting("min_withdraw", "10000"))

    if amount < min_w:
        await message.answer(f"Minimal summa: {min_w:,} so'm")
        return
    if amount > user["balance"]:
        await message.answer("Balansingizda yetarli mablag' yo'q!")
        return

    await state.update_data(amount=amount)
    await state.set_state(WithdrawStates.waiting_requisites)
    await message.answer(
        "📱 To'lov uchun rekvizitlaringizni yuboring:\n"
        "(Telefon raqam, karta raqami yoki boshqa to'lov usuli)"
    )


@router.message(WithdrawStates.waiting_requisites)
async def process_withdraw_req(message: Message, state: FSMContext, bot: Bot):
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor qilindi", reply_markup=main_menu())
        return

    data = await state.get_data()
    amount = data["amount"]
    requisites = message.text

    await db.create_withdraw(message.from_user.id, amount, requisites)
    await state.clear()

    await message.answer(
        f"✅ Yechib olish so'rovi qabul qilindi!\n"
        f"Summa: {amount:,} so'm\n"
        f"Tez orada ko'rib chiqiladi.",
        reply_markup=main_menu()
    )

    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(
                admin_id,
                f"🆕 Yangi yechib olish so'rovi!\n"
                f"User: {message.from_user.id} (@{message.from_user.username})\n"
                f"Summa: {amount:,} so'm\n"
                f"Rekvizit: {requisites}"
            )
        except Exception:
            pass


@router.message(F.text == "🤝 Ko'proq sandiq ochish")
async def referral_menu(message: Message, bot: Bot):
    user = await db.get_user(message.from_user.id)
    if not user:
        await message.answer("Avval /start bosing")
        return
    if not await require_channel(message, bot):
        return
    await db.update_last_active(message.from_user.id)
    await send_ad_if_exists(bot, message.from_user.id, "referral")

    me = await bot.get_me()
    extra = await db.get_setting("referral_extra_opens", "2")
    text = (
        "🤝 Do'stlaringizni taklif qiling va har biri uchun "
        f"<b>{extra}</b> ta dan sandiq ochish imkoniga ega bo'ling!\n\n"
        f"Siz <b>{user['referral_count']}</b> ta do'stingizni taklif qilib "
        f"<b>{user['opens_count']}</b> ta sandiqni ochdingiz.\n\n"
        "P.S. Ko'pchilik syurprizlarni yaxshi ko'rishadi 😊"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=referral_keyboard(me.username, message.from_user.id))


@router.message(F.text == "❓ Yordam")
async def help_menu(message: Message, bot: Bot):
    await db.update_last_active(message.from_user.id)
    await send_ad_if_exists(bot, message.from_user.id, "help")

    min_refs = await db.get_setting("min_referrals_withdraw", "10")
    text = (
        "❓ <b>Pullar qayerdan to'lanadi?</b>\n"
        "Loyiha reklama asosida moliyalashtiriladi. Ba'zan sizga bot orqali xabar kelib turadi. "
        "Reklamalardan tushgan 90% mablag'lar yutuqlar jamg'armasiga yo'naltirilgan.\n\n"
        "🏛 <b>Yutish ehtimollari:</b>\n"
        "• 1000 dan 5000 so'm — 98%\n"
        "• 5000 dan 100,000 so'm — 1.5%\n"
        "• 100,000 dan 500,000 so'm — 0.4%\n"
        "• 1 million so'mgacha — 0.01%\n\n"
        f"💸 <b>Pul yechish sharti:</b> kamida {min_refs} ta do'st taklif qilish kerak.\n\n"
        "Bot ishlamay qolsa /start bosing."
    )
    await message.answer(text, parse_mode="HTML")


@router.message(F.text == "❌ Bekor qilish")
async def cancel_any(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Bekor qilindi", reply_markup=main_menu())


# ========== YANGI REFERAL TIZIMI ==========

@router.message(F.text == "👥 Referallar")
async def referral_system_menu(message: Message, bot: Bot):
    """Yangi referal menyusi."""
    user = await db.get_user(message.from_user.id)
    if not user:
        await message.answer("Avval /start bosing")
        return
    if user["is_blocked"]:
        await message.answer("🚫 Bloklangansiz")
        return
    if not await require_channel(message, bot):
        return

    await db.update_last_active(message.from_user.id)
    me = await bot.get_me()
    stats = await get_referral_stats(message.from_user.id)

    text = (
        f"👥 <b>Referal tizimi</b>\n\n"
        f"🔗 Sizning linkingiz:\n"
        f"<code>{build_referral_link(me.username, message.from_user.id)}</code>\n\n"
        f"📊 Jami referallar: <b>{stats['total']}</b>\n"
        f"📅 Haftalik: <b>{stats['weekly']}</b>\n"
        f"🟢 Faol: <b>{stats['active']}</b>\n\n"
        f"Progress:\n"
        f"{stats['progress_bar']} {stats['progress_pct']}%\n"
    )
    if stats["next_threshold"]:
        text += (
            f"Keyingi mukofot: <b>{stats['next_threshold']}</b> referal\n"
            f"Qoldi: <b>{stats['remaining']}</b> ta"
        )
    else:
        text += "🎉 Barcha mukofotlar olingan!"

    await message.answer(
        text,
        parse_mode="HTML",
        reply_markup=referral_menu_kb(me.username, message.from_user.id),
    )


@router.callback_query(F.data == "ref:menu")
async def ref_menu_cb(callback: CallbackQuery, bot: Bot):
    me = await bot.get_me()
    stats = await get_referral_stats(callback.from_user.id)
    text = (
        f"👥 <b>Referal tizimi</b>\n\n"
        f"📊 Jami: <b>{stats['total']}</b> | Haftalik: <b>{stats['weekly']}</b>\n"
        f"{stats['progress_bar']} {stats['progress_pct']}%"
    )
    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=referral_menu_kb(me.username, callback.from_user.id),
    )
    await callback.answer()


@router.callback_query(F.data == "ref:link")
async def ref_link_cb(callback: CallbackQuery, bot: Bot):
    me = await bot.get_me()
    link = build_referral_link(me.username, callback.from_user.id)
    share = build_share_text(me.username, callback.from_user.id)
    text = (
        f"🔗 <b>Sizning referal havolangiz:</b>\n\n"
        f"<code>{link}</code>\n\n"
        f"Ulashish matni:\n{share}"
    )
    await callback.message.edit_text(
        text, parse_mode="HTML", reply_markup=referral_back_kb()
    )
    await callback.answer()


@router.callback_query(F.data == "ref:stats")
async def ref_stats_cb(callback: CallbackQuery):
    stats = await get_referral_stats(callback.from_user.id)
    text = (
        f"📊 <b>Sizning statistikangiz</b>\n\n"
        f"👥 Jami referallar: <b>{stats['total']}</b>\n"
        f"📅 Haftalik referallar: <b>{stats['weekly']}</b>\n"
        f"🟢 Faol referallar (30 kun): <b>{stats['active']}</b>\n"
        f"🎁 Bonus qutilar (referaldan): <b>{stats['bonus_opens_from_ref']}</b>\n"
        f"🏆 Olingan mukofotlar: <b>{len(stats['milestones'])}</b>"
    )
    await callback.message.edit_text(
        text, parse_mode="HTML", reply_markup=referral_back_kb()
    )
    await callback.answer()


@router.callback_query(F.data == "ref:progress")
async def ref_progress_cb(callback: CallbackQuery):
    stats = await get_referral_stats(callback.from_user.id)
    text = (
        f"📈 <b>Progress</b>\n\n"
        f"👥 Referallar: <b>{stats['total']}</b>\n"
        f"{stats['progress_bar']}\n\n"
    )
    if stats["next_threshold"]:
        text += (
            f"Keyingi mukofot: <b>{stats['next_threshold']}</b> referal\n"
            f"Qoldi: <b>{stats['remaining']}</b> ta"
        )
    else:
        text += "🎉 Barcha bosqichlar yakunlandi!"
    await callback.message.edit_text(
        text, parse_mode="HTML", reply_markup=referral_back_kb()
    )
    await callback.answer()


@router.callback_query(F.data == "ref:top")
async def ref_top_cb(callback: CallbackQuery):
    top = await get_weekly_top(10)
    if not top:
        text = "🏆 <b>Haftalik TOP-10</b>\n\nHali bu hafta referal yo'q."
    else:
        lines = ["🏆 <b>Haftalik TOP-10</b>\n"]
        for i, row in enumerate(top, 1):
            name = row.get("full_name") or row.get("username") or str(row["user_id"])
            lines.append(f"{i}. {name} — <b>{row['weekly_count']}</b> ta")
        text = "\n".join(lines)
    await callback.message.edit_text(
        text, parse_mode="HTML", reply_markup=referral_back_kb()
    )
    await callback.answer()


@router.callback_query(F.data == "ref:rewards")
async def ref_rewards_cb(callback: CallbackQuery):
    stats = await get_referral_stats(callback.from_user.id)
    if not stats["milestones"]:
        text = "🎁 <b>Mukofotlar</b>\n\nHali hech qanday bosqichli mukofot olinmagan."
    else:
        lines = ["🎁 <b>Olingan mukofotlar</b>\n"]
        for m in stats["milestones"]:
            lines.append(
                f"✅ {m['threshold']} referal → {m['reward_name']} (+{m['reward_opens']} quti)"
            )
        text = "\n".join(lines)
    await callback.message.edit_text(
        text, parse_mode="HTML", reply_markup=referral_back_kb()
    )
    await callback.answer()
