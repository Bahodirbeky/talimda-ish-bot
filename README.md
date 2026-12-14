# @talabalar_uchun_ish — avtomatik vakansiya boti

hh.uz'dan o'qituvchilar, talabalar va ta'lim muassasalaridagi istalgan lavozim bo'yicha vakansiyalarni topib,
har soatda (07:00–22:00) eng yangisini **o'zbek tilida** rasm + shablon matn bilan kanalga joylaydi.

Faqat: tasdiqlangan ish beruvchi · ochiq e'lon · ta'limga/talabalarga mos. Telefon/Telegram bo'lsa postda ko'rsatiladi, bo'lmasa hh.uz orqali ariza havolasi qo'yiladi.
Bir vakansiya ikki marta chiqmaydi.

## Sozlash

- **Qidiruv so'zlari:** `bot.py` → `SEARCHES` ro'yxati.
- **Post matni (tarjima uslubi):** `bot.py` → `PROMPT`.
- **Vaqt oralig'i:** `.github/workflows/post.yml` → `cron` (UTC vaqtda; Toshkent = UTC+5).
- **Boshqa kanal:** Settings → Variables → `CHANNEL` = `@kanal_nomi`.

## Muammo bo'lsa

- Actions'da `403` (hh.ru) xatosi chiqsa: dev.hh.ru'da ilova ro'yxatdan o'tkazib, tokenni `HH_TOKEN` secret sifatida qo'shing.
- `Telegram xatosi: 400 chat not found` — bot kanalga admin qilinmagan yoki `CHANNEL` noto'g'ri.
- `GEMINI_API_KEY yo'q` — Secrets'ga kalit qo'shilmagan.
