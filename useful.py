"""Vakansiyalar orasida foydali postlar: ta'lim yangiliklari va amaliy maslahatlar.

Kuniga 3 marta (USEFUL_SLOTS soatlarida) vakansiya o'rniga 1 ta foydali post chiqadi:
  - "yangilik": rasmiy kanallardagi oxirgi ta'lim xabarlaridan eng foydalisi, sodda tilda
    ("Kimga tegishli", "Nima qilish kerak") + asl manba havolasi;
  - "maslahat": o'qituvchi, talaba, ish izlovchi va ota-onalar uchun amaliy maslahat.
Yangilik topilmasa, o'rniga maslahat chiqadi. Rasm - kanal logosi ranglaridagi karta.
"""
import hashlib, html, json, re, time
from datetime import datetime, timedelta, timezone
import requests

TZ = timezone(timedelta(hours=5))
# soat -> post turi (Toshkent vaqti)
USEFUL_SLOTS = {10: "yangilik", 15: "maslahat", 20: "yangilik"}
# Yangilik manbalari: rasmiy, tasdiqlangan kanallar
NEWS_CHANNELS = ["uzedu", "kunuzofficial"]
EDU_ONLY = {"kunuzofficial"}  # umumiy yangiliklar kanali: faqat ta'limga oid xabarlar olinadi
EDU_WORDS = [
    "maktab", "o'qituvchi", "o‘qituvchi", "oʻqituvchi", "ustoz", "talaba", "universitet", "oliy ta",
    "abituriyent", "imtihon", "dtm", "bmba", "baholash agentligi", "grant", "stipendiya", "ta'lim",
    "ta’lim", "taʼlim", "bog'cha", "bog‘cha", "litsey", "kollej", "o'quvchi", "o‘quvchi", "attestatsiya",
    "мактаб", "ўқитувчи", "талаба", "университет", "абитуриент", "имтиҳон", "таълим", "грант",
    "стипендия", "боғча", "лицей", "ўқувчи", "аттестация", "школ", "учител", "студент", "вуз",
    "экзамен", "образован", "педагог",
]
TIP_TOPICS = [
    # --- Ish izlovchilar va talabalar: ishga kirish ---
    "«O'zingiz haqingizda gapirib bering» savoliga 60 soniyalik tayyor javob formulasi (hozir - o'tmish - kelajak)",
    "«Kamchiligingiz nima?» savoliga halol, lekin sizni kuchli ko'rsatadigan javob",
    "Ish suhbatida maosh so'ralganda birinchi raqamni qanday aytish va kam baholanib qolmaslik",
    "Tajribasiz rezyumeda «Tajriba» bo'limini nima bilan to'ldirish: kurs ishi, ko'ngillilik, loyihalar - tayyor misollar",
    "Ish beruvchiga Telegramda birinchi xabar: javobsiz qoladigan va javob oladigan xabar farqi, tayyor shablon",
    "Firibgar vakansiyani 1 daqiqada tanib olish: oldindan to'lov, «trening puli», hujjat so'rash belgilari",
    "Ish suhbati oxirida «Savollaringiz bormi?» deganda beriladigan 3 ta kuchli savol",
    "Ish suhbatidan keyin yuboriladigan minnatdorchilik xabari shabloni va nega u sizni eslab qolishga yordam beradi",
    "Rad javobi kelganda nima deb yozish kerak - keyingi vakansiyada sizni birinchi chaqirishlari uchun",
    "Yangi ishda birinchi 30 kun: rahbar ko'nglidan joy olish rejasi (1-hafta, 2-hafta, 1-oy)",
    "Onlayn ish suhbati (Zoom, Telegram qo'ng'irog'i) oldidan 10 daqiqalik tayyorgarlik cheklisti",
    "Portfoliongiz yo'qmi? 7 kunda o'qituvchi, dizayner yoki SMM uchun boshlang'ich portfolio yig'ish",
    "hh.uz profilini ish beruvchi o'zi topadigan qilib to'ldirish: sarlavha, ko'nikmalar, kalit so'zlar",
    "Talaba uchun birinchi daromad: repetitorlik, tarjima, kontent - nimadan boshlash va birinchi mijozni topish",
    # --- O'qituvchilar: dars ---
    "Darsning birinchi 3 daqiqasi: o'quvchilar diqqatini darhol tortadigan 5 ta tayyor usul",
    "Sinfda tinmay gapiradigan o'quvchini baqirmasdan to'xtatish: 4 bosqichli usul va tayyor iboralar",
    "«Chiqish chiptasi»: dars oxirida 2 daqiqada kim nimani tushunmaganini bilish usuli",
    "Uy vazifasini o'quvchilar haqiqatan bajaradigan qilish: tanlovli va 15 daqiqalik vazifa usuli",
    "Sun'iy intellektdan (ChatGPT, Gemini) dars ishlanmasi va test tuzishda foydalanish uchun 5 ta tayyor so'rov (prompt)",
    "Baholashni adolatli va tushunarli qilish: oddiy baholash mezonlari jadvali (rubrika) namunasi",
    "Takrorlash darsini o'yinga aylantirish: tayyorgarliksiz o'tkaziladigan 5 ta o'yin",
    "Kuchli o'quvchi zerikmasin, zaif o'quvchi orqada qolmasin: bitta darsda ikki darajali topshiriq berish",
    "O'quvchilarning telefonga chalg'ishini taqiqlamasdan kamaytirish usullari",
    "Google Forms'da 10 daqiqada avtomatik baholanadigan test tuzish: qadamma-qadam",
    "Canva'da 15 daqiqada dars uchun chiroyli taqdimot tayyorlash sirlari",
    "Onlayn darsda o'quvchilarni faol qilish: kamerasiz ham qatnashtiradigan usullar",
    "O'qituvchi ovozini asrash: kun bo'yi dars o'tib ham charchamaslik uchun amaliy odatlar",
    # --- O'qituvchilar: ota-onalar va kasb ---
    "Ota-onaga bolasi haqida yoqimsiz xabarni ziddiyatsiz yetkazish: «fakt - ta'sir - reja» formulasi va tayyor matn",
    "Ota-onalar Telegram guruhini tartibli boshqarish: qoidalar va tayyor e'lon matni",
    "O'quv markaz ustozi: sinov darsidan keyin ota-onani kursga yozdiradigan suhbat",
    "Repetitor sifatida narx belgilash va birinchi 10 ta o'quvchini topish",
    "Ochiq darsga tayyorgarlik cheklisti: tekshiruvchilar nimaga qaraydi",
    "O'qituvchilar uchun kasbiy charchoqning erta belgilari va har kuni qilsa bo'ladigan oddiy chora",
    # --- Talabalar: o'qish ---
    "Imtihonga kam vaqtda ko'p eslab qolish: «faol eslash» va «oraliq takrorlash» usuli amalda",
    "Kurs ishi yoki diplom ishini oxirgi kunga qoldirmaslik: oxirgi muddatdan orqaga reja tuzish",
    "Inglizcha so'zlarni yodlab, unutmaslik: kontekst va takrorlash jadvali",
    "IELTS yoki CEFR ga mustaqil tayyorlanish: haftalik reja shabloni",
    "Domlaga xat yoki Telegram xabar yozish odobi: tayyor shablonlar",
    "Kitob yoki ma'ruzani o'qib unutmaslik: Kornell usulida konspekt yozish",
    "Taqdimot va nutqdan qo'rqishni yengish: 3 kunlik tayyorgarlik usuli",
    "Grant va stipendiyalarga oldindan tayyorlanish: qaysi hujjatlarni hozirdan yig'ib qo'yish kerak",
    "O'qish va ishni birga olib borish: haftalik vaqt jadvali shabloni",
    # --- Ota-onalar ---
    "Bola bilan uy vazifasi: yordam berish va o'rniga qilib berish o'rtasidagi chegara",
    "Bolaning bahosi tushganda suhbatni qanday boshlash: aytish kerak va aytmaslik kerak bo'lgan gaplar",
    "Kasb tanlashda bolaga bosim o'tkazmasdan yo'naltirish: 4 ta savol",
    "Bolaning telefondagi vaqtini janjalsiz, kelishuv orqali cheklash",
]
SCAM_WORDS = ["kredit", "кредит", "nasiya", "qarz", "kripto", "stavka"]


def _now():
    return datetime.now(TZ)


def due(state):
    """Hozir foydali post vaqtimi? (post turi yoki None)"""
    now = _now()
    kind = USEFUL_SLOTS.get(now.hour)
    key = now.strftime("%Y-%m-%d %H")
    if not kind or key in state.get("useful_done", []):
        return None
    return kind


def mark_done(state):
    done = state.setdefault("useful_done", [])
    done.append(_now().strftime("%Y-%m-%d %H"))
    del done[:-60]


# ---------- Gemini ----------
STRONG_MODEL = "gemini-3.5-flash"  # foydali postlar kuniga 3 ta: sifatli model, band bo'lsa yengiliga o'tadi


def gemini_json(prompt, key, model):
    for m in dict.fromkeys([STRONG_MODEL, model]):
        try:
            return _gemini(prompt, key, m)
        except Exception as e:
            print(f"Gemini ({m}) ishlamadi: {e}")
    raise RuntimeError("Gemini javob bermadi")


def _gemini(prompt, key, model):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6}}
    for attempt in range(3):
        r = requests.post(url, json=body, timeout=120)
        if r.status_code in (429, 500, 503):
            time.sleep(15 * (attempt + 1))
            continue
        if not r.ok:
            raise RuntimeError(f"Gemini {r.status_code}: {r.text[:300]}")
        out = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
        return out[0] if isinstance(out, list) else out
    raise RuntimeError("Gemini javob bermadi")


STYLE = """Uslub: o'zbek tilida, lotin yozuvida (o', g' bilan), tabiiy va samimiy, xuddi tajribali hamkasb
gapirgandek. Qisqa gaplar. Rasmiy-quruq iboralar, "aziz obunachilar", ortiqcha undov va emojilar yo'q.
Har bir fikr amalda qo'llash mumkin bo'lsin: aniq harakat, misol yoki tayyor ibora."""


# ---------- Yangilik ----------
def fetch_news(state):
    from bs4 import BeautifulSoup
    used = set(state.get("useful_hashes", []))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=36)
    items = []
    for ch in NEWS_CHANNELS:
        try:
            r = requests.get(f"https://t.me/s/{ch}", timeout=30,
                             headers={"User-Agent": "Mozilla/5.0 (compatible; TalimdaIshBot/1.0)"})
            soup = BeautifulSoup(r.text, "html.parser")
        except Exception as e:
            print("Yangilik kanali o'qilmadi:", ch, e)
            continue
        for msg in soup.select("div.tgme_widget_message[data-post]"):
            t = msg.select_one("time[datetime]")
            if t and datetime.fromisoformat(t["datetime"]) < cutoff:
                continue
            box = msg.select_one("div.tgme_widget_message_text")
            text = box.get_text("\n", strip=True) if box else ""
            low = text.lower()
            if len(text) < 150 or any(w in low for w in SCAM_WORDS):
                continue
            if ch in EDU_ONLY and not any(w in low for w in EDU_WORDS):
                continue
            h = hashlib.md5(re.sub(r"\W", "", low)[:300].encode()).hexdigest()
            if h in used:
                continue
            items.append({"text": text[:1500], "url": f"https://t.me/{msg['data-post']}",
                          "source": ch, "hash": h})
        time.sleep(1)
    return items[-12:]  # eng yangilari


NEWS_PROMPT = """Sen "Ta'limda ishlar" Telegram kanali muharririsan. Auditoriya: o'qituvchilar, talabalar,
abituriyentlar, o'quv markazlari xodimlari va ota-onalar.
Quyida rasmiy kanallardagi oxirgi xabarlar raqamlangan. Shulardan auditoriya uchun AMALIY foydasi eng
katta bittasini tanla: muddatlar, qabul, imtihonlar, grant/stipendiya, maosh, yangi tartib-qoidalar,
tanlovlar, bepul imkoniyatlar. Shunchaki tadbir, tabrik, uchrashuv, kimnidir maqtash xabarlari mos EMAS.
Mos xabar bo'lmasa "pick": -1 qaytar.

Qat'iy qoida: faqat tanlangan xabardagi faktlardan foydalan. Hech qanday sana, raqam, summa, havola yoki
shartni o'zingdan qo'shma va o'zgartirma. Xabarda yo'q narsani yozma.
{style}

Faqat JSON qaytar:
{{"pick": int, "title": "qisqa va aniq sarlavha (60 belgigacha)",
 "summary": "2-3 gapda asosiy mazmun",
 "who": "kimga tegishli (1 gap)",
 "todo": "o'quvchi nima qilishi kerak - muddat va qadamlar (xabarda bo'lsa), bo'lmasa bo'sh",
 "points": ["kartaga 3 ta qisqa fakt, har biri 45 belgigacha"],
 "tags": ["#talabalar" yoki "#o'qituvchilar" yoki "#abituriyent" kabi 1-2 ta heshteg]}}

Xabarlar:
{items}"""


def make_news(state, key, model):
    items = fetch_news(state)
    print(f"Yangilik nomzodlari: {len(items)} ta")
    if not items:
        return None
    listing = "\n\n".join(f"[{i}] (@{it['source']})\n{it['text']}" for i, it in enumerate(items))
    d = gemini_json(NEWS_PROMPT.format(style=STYLE, items=listing), key, model)
    i = int(d.get("pick", -1))
    if not (0 <= i < len(items)) or not d.get("title"):
        print("Mos yangilik tanlanmadi.")
        return None
    it = items[i]
    state.setdefault("useful_hashes", []).append(it["hash"])
    state["useful_hashes"] = state["useful_hashes"][-500:]
    d.update(kind="yangilik", url=it["url"], source=it["source"])
    return d


# ---------- Maslahat ----------
TIP_PROMPT = """Sen "Ta'limda ishlar" Telegram kanali uchun foydali post yozyapsan. Bu post saqlab qo'yiladigan,
do'stiga yuboriladigan darajada qimmatli bo'lishi kerak.
Mavzu: {topic}
{style}
Sifat talablari:
- Hamma biladigan umumiy gaplar TAQIQLANADI: "vaqtni to'g'ri rejalang", "o'zingizga ishoning", "ko'p o'qing",
  "ijobiy bo'ling" kabi. Har bir band o'quvchi avval bilmagan aniq usul, ketma-ketlik yoki ibora bersin.
- Har bandda tayyor misol bo'lsin: aytiladigan gap, yoziladigan xabar, shablon yoki aniq harakat.
  Tayyor iboralarni «...» qo'shtirnoq ichida yoz.
- Mavzuni O'zbekiston sharoitiga moslab yoz (maktab, o'quv markaz, OTM, Telegram orqali ish izlash).
- O'ylab topilgan statistika, foiz, tadqiqot, qonun moddasi, sana yoki narx keltirma.

Faqat JSON qaytar:
{{"title": "qiziqtiruvchi sarlavha: aniq foyda yoki savol, masalan «Tajribasiz ham ishga olinadigan rezyume» (55 belgigacha)",
 "intro": "1-2 gap: o'quvchiga tanish og'riqli vaziyatni tasvirla, umumiy gap bilan boshlama",
 "steps": [{{"head": "qisqa band nomi (40 belgigacha)", "text": "1-2 gap: nima qilish + tayyor misol yoki ibora"}}],
 "mistake": "ko'pchilik qiladigan 1 ta xato va nega u zarar (1 gap)",
 "action": "bugunoq 10 daqiqada qilsa bo'ladigan 1 ta aniq qadam",
 "points": ["kartaga 3 ta qisqa band (har biri 40 belgigacha) - har biri steps dagi 1 ta bandning qisqa nomi, shu tartibda"],
 "tags": ["1-2 ta heshteg, masalan #o'qituvchilar_uchun"]}}
steps soni: aniq 3 ta. head oldiga raqam qo'yma. Butun matn (intro + steps + mistake + action) 750 belgidan oshmasin."""


EDIT_PROMPT = """Sen tajribali o'qituvchi va qattiqqo'l muharrirsan. Quyida "Ta'limda ishlar" kanali uchun foydali
post qoralamasi (JSON). Uni har bir gapma-gap tekshir va tuzat:
- Ilmiy asossiz, shubhali yoki «miya zerikadi» kabi pseudo-ilmiy gaplarni olib tashla yoki to'g'risiga almashtir.
- O'zbekistondagi maktab, o'quv markaz yoki OTMda amalda qo'llab bo'lmaydigan, qoidaga zid yoki
  obro'ga putur yetkazadigan maslahatni (masalan dars o'rtasida telefonda xabar ko'rishga ruxsat) almashtir.
- G'alati, tarjimadek yoki noto'g'ri o'zbekcha so'z va iboralarni tabiiy o'zbekchaga to'g'rila; imloni tekshir.
- Umumiy, suv gaplarni aniq harakat va tayyor iboraga aylantir.
- "points" aynan steps dagi 3 band bilan mos bo'lsin.
- Butun matn 750 belgidan oshmasin. Tuzilma va maydonlar o'zgarmasin.
Faqat tuzatilgan JSON ni qaytar.

Qoralama:
{draft}"""


def make_tip(state, key, model):
    import random
    order = list(range(len(TIP_TOPICS)))
    random.Random(7).shuffle(order)  # auditoriyalar aralash chiqishi uchun doimiy tartib
    i = state.get("tip_idx", 0) % len(TIP_TOPICS)
    state["tip_idx"] = i + 1
    d = gemini_json(TIP_PROMPT.format(topic=TIP_TOPICS[order[i]], style=STYLE), key, model)
    if not d.get("title") or not d.get("steps"):
        return None
    try:  # muharrir bosqichi: qoralamani tekshirib, tuzatadi
        e = gemini_json(EDIT_PROMPT.format(draft=json.dumps(d, ensure_ascii=False)), key, model)
        if e.get("title") and e.get("steps"):
            d = e
    except Exception as ex:
        print("Muharrir bosqichi o'tkazib yuborildi:", ex)
    d["kind"] = "maslahat"
    return d


# ---------- Matn ----------
def esc(t):
    return html.escape(str(t or ""), quote=False)


def _plain_len(s):
    return len(html.unescape(re.sub(r"<[^>]+>", "", s)))


def caption(d, tail):
    tags = " ".join(t if t.startswith("#") else "#" + t for t in (d.get("tags") or [])[:2])
    if d["kind"] == "yangilik":
        L = [f"📰 <b>{esc(d['title'])}</b>", "", esc(d.get("summary"))]
        if d.get("who"):
            L += ["", f"👥 <b>Kimga tegishli:</b> {esc(d['who'])}"]
        if d.get("todo"):
            L += ["", f"✅ <b>Nima qilish kerak:</b> {esc(d['todo'])}"]
        L += ["", f"🔗 Manba: <a href=\"{html.escape(d['url'])}\">@{esc(d['source'])}</a>"]
        head = L
        body = []
    else:
        head = [f"💡 <b>{esc(d['title'])}</b>", "", esc(d.get("intro"))]
        nums = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣"]
        body = []
        for n, s in zip(nums, d.get("steps") or []):
            head_txt = re.sub(r"^\s*\d+\s*[.)]\s*", "", str(s.get("head") or ""))
            body += ["", f"{n} <b>{esc(head_txt)}</b>", esc(s.get("text"))]
        if d.get("mistake"):
            body += ["", f"⚠️ <b>Ko'p uchraydigan xato:</b> {esc(d['mistake'])}"]
        if d.get("action"):
            body += ["", f"👉 <b>Bugun sinab ko'ring:</b> {esc(d['action'])}"]
    foot = ["", "#foydali " + tags if tags else "#foydali", "", tail]
    cap = "\n".join(head + body + foot)
    if d["kind"] == "yangilik" and _plain_len(cap) > 1024:  # uzun yangilik: mazmunni qisqartirish
        over = _plain_len(cap) - 1020
        head[2] = esc(str(d.get("summary") or "")[: max(80, len(str(d.get("summary") or "")) - over)]) + "…"
        cap = "\n".join(head + body + foot)
    extra = [x for x in body if x.startswith(("⚠️", "👉"))]
    steps = [x for x in body if not x.startswith(("⚠️", "👉"))]
    while steps and steps[-1] == "":
        steps.pop()
    while _plain_len(cap) > 1024 and (len(steps) > 6 or extra):  # sig'masa: avval xato, keyin oxirgi band
        if len(extra) > 1 or (extra and len(steps) <= 6):
            extra = extra[1:]
        else:
            steps = steps[:-3]
        body = steps + sum((["", x] for x in extra), [])
        cap = "\n".join(head + body + foot)
    return cap


# ---------- Asosiy ----------
def run(state, kind, tg, channel, key, model, dry_run, tail):
    """Foydali postni joylaydi. Muvaffaqiyatli bo'lsa True."""
    from card import make_info_card
    from pathlib import Path
    mark_done(state)
    d = None
    try:
        if kind == "yangilik":
            d = make_news(state, key, model)
        if not d:
            d = make_tip(state, key, model)
    except Exception as e:
        print("Foydali post tayyorlanmadi:", e)
        return False
    if not d:
        return False
    cap = caption(d, tail)
    img = Path(__file__).parent / "card.png"
    make_info_card({"label": "TA'LIM YANGILIGI" if d["kind"] == "yangilik" else "FOYDALI MASLAHAT",
                    "title": d["title"], "points": (d.get("points") or [])[:3]}, img)
    if dry_run:
        print(cap)
    else:
        with open(img, "rb") as f:
            tg("sendPhoto", chat_id=channel, caption=cap, parse_mode="HTML", files={"photo": f})
    print(f"Foydali post joylandi ({d['kind']}):", d["title"])
    return True
