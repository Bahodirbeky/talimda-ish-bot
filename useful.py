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
    "o'qituvchilar uchun: darsning birinchi 5 daqiqasida o'quvchilar diqqatini qanday jalb qilish",
    "talabalar uchun: tajribasiz birinchi rezyume (CV) ni qanday yozish",
    "ish izlovchilar uchun: firibgar vakansiyani qanday tanib olish",
    "o'qituvchilar uchun: ota-onalar bilan ziddiyatsiz muloqot qilish",
    "talabalar uchun: o'qish va ishni birga olib borishda vaqtni rejalash",
    "ish suhbatida eng ko'p beriladigan savollarga tayyorlanish",
    "o'qituvchilar uchun: sun'iy intellektdan darsga tayyorlanishda to'g'ri foydalanish",
    "ota-onalar uchun: bolaning uy vazifasiga qanday yordam berish (o'rniga qilib bermasdan)",
    "talabalar uchun: ingliz tilini har kuni 20 daqiqada mustaqil o'rganish",
    "o'qituvchilar uchun: sinfdagi tartib-intizomni baqirmasdan saqlash",
    "ish izlovchilar uchun: ish suhbatida maosh haqida qanday gaplashish",
    "talabalar uchun: imtihonga oxirgi hafta qanday tayyorlanish",
    "o'qituvchilar uchun: kasbiy charchoqning oldini olish",
    "talabalar uchun: amaliyot (stajirovka) ni qanday topish va undan maksimal foyda olish",
    "o'quv markazlari ustozlari uchun: yangi o'quvchini birinchi darsdayoq saqlab qolish",
    "o'qituvchilar uchun: uy vazifasini o'quvchilar bajaradigan qilib berish",
    "ish izlovchilar uchun: Telegram orqali ish beruvchiga to'g'ri yozish",
    "talabalar uchun: konspektni samarali yozish usullari",
    "o'qituvchilar uchun: zaif o'quvchini qo'llab-quvvatlash",
    "ota-onalar uchun: bolada o'qishga qiziqish uyg'otish",
    "talabalar uchun: birinchi ish suhbatida hayajonni yengish",
    "o'qituvchilar uchun: o'quvchilarni baholashda adolatli va tushunarli bo'lish",
    "ish izlovchilar uchun: onlayn ish taklifi ishonchli ekanini tekshirish",
    "talabalar uchun: guruh loyihasida ishlash va mas'uliyatni bo'lishish",
    "o'qituvchilar uchun: dars rejasini tez va sifatli tuzish",
    "repetitorlar uchun: birinchi o'quvchilarni qanday topish",
    "talabalar uchun: o'qishda motivatsiyani yo'qotmaslik",
    "o'qituvchilar uchun: interaktiv o'yinlar bilan takrorlash darsini o'tish",
    "ish izlovchilar uchun: ishga qabul qilingandan keyingi birinchi hafta",
    "talabalar uchun: telefon va ijtimoiy tarmoqlarga sarflanadigan vaqtni kamaytirish",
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
def gemini_json(prompt, key, model):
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
TIP_PROMPT = """Sen "Ta'limda ishlar" Telegram kanali uchun foydali post yozyapsan.
Mavzu: {topic}
{style}
Qoidalar: umumiy, isbotlangan, hamma qo'llay oladigan maslahatlar. O'ylab topilgan statistika, foiz,
tadqiqot, qonun, sana yoki narx keltirma. Har bir band: nima qilish kerak + qisqa misol yoki tayyor ibora.

Faqat JSON qaytar:
{{"title": "qiziqtiruvchi sarlavha: aniq foyda yoki savol, masalan «Tajribasiz ham ishga olinadigan rezyume» (55 belgigacha)",
 "intro": "1-2 gaplik kirish: muammoni o'quvchiga tanish qilib ko'rsat",
 "steps": [{{"head": "qisqa band nomi (40 belgigacha)", "text": "1-2 gap tushuntirish va misol"}}],
 "action": "bugunoq qilsa bo'ladigan 1 ta kichik qadam",
 "points": ["kartaga 3 ta juda qisqa band, har biri 40 belgigacha"],
 "tags": ["1-2 ta heshteg, masalan #o'qituvchilar_uchun"]}}
steps soni: 4 ta."""


def make_tip(state, key, model):
    i = state.get("tip_idx", 0) % len(TIP_TOPICS)
    state["tip_idx"] = i + 1
    d = gemini_json(TIP_PROMPT.format(topic=TIP_TOPICS[i], style=STYLE), key, model)
    if not d.get("title") or not d.get("steps"):
        return None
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
            body += ["", f"{n} <b>{esc(s.get('head'))}</b>", esc(s.get("text"))]
        if d.get("action"):
            body += ["", f"👉 <b>Bugun sinab ko'ring:</b> {esc(d['action'])}"]
    foot = ["", "#foydali " + tags if tags else "#foydali", "", tail]
    cap = "\n".join(head + body + foot)
    if d["kind"] == "yangilik" and _plain_len(cap) > 1024:  # uzun yangilik: mazmunni qisqartirish
        over = _plain_len(cap) - 1020
        head[2] = esc(str(d.get("summary") or "")[: max(80, len(str(d.get("summary") or "")) - over)]) + "…"
        cap = "\n".join(head + body + foot)
    while _plain_len(cap) > 1024 and len(body) > 3:  # sig'masa oxirgi bandlarni qisqartirish
        body = body[:-3] if not body[-1].startswith("👉") else body[:-2]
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
