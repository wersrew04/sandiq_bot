from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder


def main_menu():
    builder = ReplyKeyboardBuilder()
    builder.button(text="📦 Sandiqni ochish")
    builder.button(text="💰 Meni hisobim")
    builder.button(text="🤝 Ko'proq sandiq ochish")
    builder.button(text="👥 Referallar")
    builder.button(text="❓ Yordam")
    builder.adjust(2)
    return builder.as_markup(resize_keyboard=True)


def boxes_keyboard():
    builder = InlineKeyboardBuilder()
    for i in range(1, 7):
        builder.button(text=f"({i}) 📦", callback_data=f"open_box:{i}")
    builder.adjust(3)
    return builder.as_markup()


def after_open_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="📦 Yana birini ochish", callback_data="open_again")
    return builder.as_markup()


def balance_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="💸 Yechib olish", callback_data="withdraw")
    return builder.as_markup()


def referral_keyboard(bot_username: str, user_id: int):
    link = f"https://t.me/{bot_username}?start={user_id}"
    builder = InlineKeyboardBuilder()
    builder.button(text="📤 Taklifnoma yuborish", url=f"https://t.me/share/url?url={link}&text=Sandiq ochib yutuq yutib ol!")
    return builder.as_markup()


def channel_subscribe_kb(channel_username: str):
    builder = InlineKeyboardBuilder()
    if channel_username:
        url = f"https://t.me/{channel_username.lstrip('@')}"
        builder.button(text="So'rov yuborish", url=url)
    builder.button(text="✅ Tekshirish", callback_data="check_sub")
    builder.adjust(1)
    return builder.as_markup()


def mandatory_channels_kb(channels):
    """Hali shart bajarilmagan majburiy kanallar ro'yxati uchun klaviatura.
    Ochiq kanal -> 'Obuna bo'lish' (haqiqiy a'zolik talab qilinadi).
    Yopiq kanal -> 'So'rov yuborish' (faqat qo'shilish so'rovi yuborilsa yetarli,
    kanalga qabul qilinishi shart emas)."""
    builder = InlineKeyboardBuilder()
    for ch in channels:
        title = ch["title"] or (f"@{ch['username']}" if ch["username"] else "Kanal")
        if ch["type"] == "closed":
            url = ch["invite_link"] or (
                f"https://t.me/{ch['username'].lstrip('@')}" if ch["username"] else None
            )
            label = f"🔒 So'rov yuborish: {title}"
        else:
            url = (
                f"https://t.me/{ch['username'].lstrip('@')}" if ch["username"] else ch["invite_link"]
            )
            label = f"📢 Obuna bo'lish: {title}"
        if url:
            builder.button(text=label, url=url)
    builder.button(text="✅ Tekshirish", callback_data="check_sub")
    builder.adjust(1)
    return builder.as_markup()


def extra_channel_subscribe_kb(channel_username: str):
    """Qo'shimcha ochish uchun 'shart kanali' - majburiy obuna kanalidan alohida."""
    builder = InlineKeyboardBuilder()
    if channel_username:
        url = f"https://t.me/{channel_username.lstrip('@')}"
        builder.button(text="So'rov yuborish", url=url)
    builder.button(text="✅ Tekshirish", callback_data="check_extra_sub")
    builder.adjust(1)
    return builder.as_markup()


def admin_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="📊 Statistika", callback_data="admin:stats")
    builder.button(text="👥 Foydalanuvchilar", callback_data="admin:users")
    builder.button(text="🏆 Top ro'yxatlar", callback_data="admin:top")
    builder.button(text="👥 Referal statistikasi", callback_data="admin:ref_stats")
    builder.button(text="📨 Xabar yuborish", callback_data="admin:broadcast")
    builder.button(text="📢 Reklama sozlash", callback_data="admin:ads")
    builder.button(text="⚙️ Sozlamalar", callback_data="admin:settings")
    builder.button(text="📺 Kanal sozlash", callback_data="admin:channel")
    builder.button(text="💸 Yechib olishlar", callback_data="admin:withdraws")
    builder.adjust(2)
    return builder.as_markup()


def top_menu_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="🤝 Top referral", callback_data="top:referral")
    builder.button(text="💰 Top balans", callback_data="top:balance")
    builder.button(text="◀️ Orqaga", callback_data="admin:back")
    builder.adjust(1)
    return builder.as_markup()


def settings_menu_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="💰 Min. yechib olish", callback_data="set:min_withdraw")
    builder.button(text="👥 Min. do'st (yechish)", callback_data="set:min_refs")
    builder.button(text="📦 Boshlang'ich free open", callback_data="set:free_opens")
    builder.button(text="🎁 Referral bonus", callback_data="set:ref_bonus")
    builder.button(text="➕ Referral extra open", callback_data="set:ref_extra")
    builder.button(text="🔓 Qo'shimcha ochish sharti", callback_data="set:extra_cond")
    builder.button(text="◀️ Orqaga", callback_data="admin:back")
    builder.adjust(1)
    return builder.as_markup()


def extra_cond_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="🤝 Faqat referral", callback_data="cond:referral")
    builder.button(text="📺 Faqat kanal", callback_data="cond:channel")
    builder.button(text="🔓 Hech qanday shart yo'q", callback_data="cond:none")
    builder.button(text="◀️ Orqaga", callback_data="admin:settings")
    builder.adjust(1)
    return builder.as_markup()


def broadcast_type_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="📝 Oddiy matn", callback_data="broadcast:text")
    builder.button(text="↪️ Forward", callback_data="broadcast:forward")
    builder.button(text="◀️ Orqaga", callback_data="admin:back")
    builder.adjust(1)
    return builder.as_markup()


def ads_menu_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="📦 Sandiq ochish", callback_data="ad_set:open")
    builder.button(text="💰 Hisobim", callback_data="ad_set:balance")
    builder.button(text="🤝 Referral", callback_data="ad_set:referral")
    builder.button(text="❓ Yordam", callback_data="ad_set:help")
    builder.button(text="🌐 Global (hamma joyda)", callback_data="ad_set:global")
    builder.button(text="📋 Mavjud reklamalar", callback_data="ad_list")
    builder.button(text="◀️ Orqaga", callback_data="admin:back")
    builder.adjust(1)
    return builder.as_markup()


def confirm_kb(action: str):
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Ha", callback_data=f"confirm:{action}")
    builder.button(text="❌ Yo'q", callback_data="admin:back")
    return builder.as_markup()


def user_manage_kb(user_id: int):
    builder = InlineKeyboardBuilder()
    builder.button(text="💰 Balans o'zgartirish", callback_data=f"user_bal:{user_id}")
    builder.button(text="📦 Free open qo'shish", callback_data=f"user_open:{user_id}")
    builder.button(text="🚫 Bloklash", callback_data=f"user_block:{user_id}")
    builder.button(text="✅ Blokdan chiqarish", callback_data=f"user_unblock:{user_id}")
    builder.button(text="◀️ Orqaga", callback_data="admin:users")
    builder.adjust(1)
    return builder.as_markup()


def cancel_kb():
    builder = ReplyKeyboardBuilder()
    builder.button(text="❌ Bekor qilish")
    return builder.as_markup(resize_keyboard=True)


def referral_menu_kb(bot_username: str, user_id: int) -> InlineKeyboardMarkup:
    """Yangi referal menyusi klaviaturasi."""
    link = f"https://t.me/{bot_username}?start={user_id}"
    share_url = (
        f"https://t.me/share/url?url={link}"
        f"&text=%F0%9F%8E%81%20Men%20bu%20bot%20orqali%20sovrin%20olyapman!"
        f"%20Siz%20ham%20qo%27shiling."
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="🔗 Mening referal havolam", callback_data="ref:link")
    builder.button(text="📊 Statistikam", callback_data="ref:stats")
    builder.button(text="📈 Progress", callback_data="ref:progress")
    builder.button(text="🏆 Haftalik TOP-10", callback_data="ref:top")
    builder.button(text="🎁 Mukofotlarim", callback_data="ref:rewards")
    builder.button(text="📤 Ulashish", url=share_url)
    builder.adjust(1)
    return builder.as_markup()


def referral_back_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="◀️ Orqaga", callback_data="ref:menu")
    return builder.as_markup()
