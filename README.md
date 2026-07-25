# 🎁 Sandiq Bot + Web Admin Panel

## Yangiliklar
- ✅ Web admin panel (dashboard, users, settings, withdraws, ads)
- ✅ Bepul sandiq: 3 ta
- ✅ Pul yechish: min 10 ta do'st
- ✅ Reklama: matn / media / forward
- ✅ Kanal majburiy obuna
- ✅ Kengaytirilgan sozlamalar

## O'rnatish

```bash
cd sandiq_bot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

`.env` yarating:
```
BOT_TOKEN=...
ADMIN_IDS=123456789
WEB_PASSWORD=sizin_parolingiz
WEB_PORT=8080
```

## Ishga tushirish

```bash
python main.py
```

- **Telegram bot** — ishlay boshlaydi
- **Web admin** — http://localhost:8080 (yoki server IP:8080)

Default parol: `admin123` (o'zgartiring!)

## Web panel imkoniyatlari
| Bo'lim | Vazifa |
|--------|--------|
| Dashboard | To'liq statistika |
| Foydalanuvchilar | Qidirish, balans, free open, blok |
| Yechib olishlar | To'lash / rad etish |
| Sozlamalar | Barcha parametrlar + kanal |
| Reklamalar | Ko'rish / o'chirish |
| Rassilka | Telegram /admin orqali |

## Telegram Admin
`/admin` — to'liq funksiyalar (rassilka, reklama qo'shish, kanal va h.k.)

## Muhim
1. Port 8080 ochiq bo'lsin (firewall)
2. Kanal ulash uchun bot kanalda admin
3. Production da WEB_PASSWORD ni albatta o'zgartiring
