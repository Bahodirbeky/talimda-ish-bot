# @talabalar_uchun_ish — vakansiya boti

**Qanday ishlaydi:** kanal adminlari @talimda_ish_vakansiya_bot ga vakansiya matnini, skrinshotlarini
yoki forward qilingan postni yuboradi. Bot har 30 daqiqada yangi xabarlarni navbatga oladi va
har soatda (07:00–22:00) navbatdagi 1 ta vakansiyani o'zbek tilida, logo ranglaridagi karta bilan
kanalga joylaydi.

- Bir vakansiyaga tegishli matn va rasmlarni 3 daqiqa ichida ketma-ket yuboring — bitta post bo'ladi.
- `/navbat` — navbatda nechta vakansiya borligini ko'rsatadi.
- Faqat kanal adminlarining xabarlari qabul qilinadi.

**Kanallardan avtomatik:** `channels.txt` dagi ochiq kanallarning oxirgi 24 soatdagi postlari o'qiladi,
ta'limga oidlari kalit so'zlar va Gemini bilan saralanadi. Adminlar yuborgan vakansiyalar birinchi navbatda chiqadi.
Kanal qo'shish/olib tashlash — `channels.txt` ni tahrirlang.

**Sozlash:** post matni uslubi — `bot.py` → `PROMPT`; jadval — `.github/workflows/post.yml` → `cron`.
