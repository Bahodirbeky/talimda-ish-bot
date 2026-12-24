"""@talabalar_uchun_ish — "yuboring, bot joylaydi".

Kanal adminlari @talimda_ish_vakansiya_bot ga vakansiya matnini, skrinshotlarini yoki
forward qilingan postni yuboradi. Har ishga tushganda (har soat):
  1) botga kelgan yangi xabarlar navbatga qo'shiladi (faqat kanal adminlaridan);
  2) navbatdagi 1 ta vakansiya Gemini orqali o'zbekchaga o'girilib, shablon + karta bilan
     kanalga joylanadi.
"""
import base64, hashlib, html, json, os, re, sys, time
from pathlib import Path
import requests
from card import make_card

ROOT = Path(__file__).parent
DATA = ROOT / "data"
STATE, QUEUE, AUTO = DATA / "state.json", DATA / "queue.json", DATA / "auto.json"
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
CHANNEL = os.environ.get("CHANNEL", "@talabalar_uchun_ish")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
DRY_RUN = os.environ.get("DRY_RUN") == "1"
GROUP_GAP = 180  # bir odamning 3 daqiqa ichidagi xabarlari = bitta vakansiya
API = f"https://api.telegram.org/bot{BOT_TOKEN}"
CHANNELS_FILE = ROOT / "channels.txt"
MIN_SALARY = 4_000_000  # kanallardan olinganlar uchun eng kam oylik (so'm); 0 = ko'rsatilmagan
MAX_AGE_H = 24  # kanallardan faqat oxirgi 24 soatdagi postlar olinadi
KEYWORDS = [
    "o'qituvchi", "oʻqituvchi", "o‘qituvchi", "oqituvchi", "ustoz", "maktab", "o'quv markaz", "oquv markaz",
    "o‘quv markaz", "bog'cha", "bogcha", "tarbiyachi", "repetitor", "ielts", "cefr", "sat ", "ingliz tili",
    "matematika", "fizika", "kimyo", "biologiya", "ona tili", "rus tili", "arab tili", "koreys tili",
    "nemis tili", "informatika", "mentor", "kurator", "metodist", "psixolog", "logoped", "talaba",
    "student", "stajyor", "stajor", "amaliyot", "universitet", "litsey", "akademiya", "academy", "school",
    "teacher", "tutor", "ta'lim", "taʼlim", "ta’lim", "учител", "преподав", "педагог", "репетитор",
    "воспитат", "школ", "учебн", "студент", "стаж", "методист", "вуз", "колледж", "лицей",
    # onlayn / masofaviy ishlar
    "onlayn", "online", "masofaviy", "masofadan", "remote", "udalen", "удален", "удалён", "дистанцион",
]
# Sotuv menejeri (sales) vakansiyalari kanalga umuman chiqmaydi
SALES = re.compile(
    r"sotuv\s*(bo['‘ʻ`]?yicha\s*)?(menejer|manager|mutaxassis|operator|agent)|savdo\s*(menejer|agent|vakil)|"
    r"menejer\s*(po\s*)?prodaj|менеджер\w*\s*(по\s*)?продаж|продажник|торгов\w*\s*(представител|агент)|"
    r"sales\s*(manager|menejer|representative|agent|specialist)|sotuvchi[- ]?konsultant|продавец[- ]?консультант",
    re.I)


def is_sales(text):
    return bool(SALES.search(text or ""))


# Kredit, qarz, nasiya va karta reklamalari umuman olinmaydi
BLOCK = [
    "kredit", "credit", "qarz ber", "mikroqarz", "mikrokredit", "nasiya", "muddatli to'lov", "ipoteka",
    "karta oching", "karta ochib", "kartaga pul", "foizsiz", "кредит", "займ", "микрозайм", "рассрочк",
    "ипотек", "долг", "без процент", "pul ishlash", "tez pul", "kuniga 100$", "investitsiya kiriting",
    "kuniga 300", "kuniga 500", "faqat telefon kerak", "tajribasiz 1000$", "oson daromad", "без вложений",
    "пассивный доход", "легкий заработок", "лёгкий заработок",
]


def tg(method, **kw):
    files = kw.pop("files", None)
    r = requests.post(f"{API}/{method}", data=kw, files=files, timeout=60)
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(f"Telegram {method}: {j}")
    return j["result"]


def load(p, default):
    return json.loads(p.read_text()) if p.exists() else default


def save(p, obj):
    DATA.mkdir(exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1))


# ---------- 1. Yangi xabarlarni navbatga olish ----------
def intake(state, queue):
    fast = os.environ.get("FAST") == "1"
    ups = tg("getUpdates", offset=state.get("offset", 0), timeout=0, allowed_updates='["message"]')
    if fast and not ups:
        return  # tezkor tekshiruv: yangi xabar yo'q
    if fast and time.time() - max(u.get("message", {}).get("date", 0) for u in ups) < 60:
        print("Xabarlar hali kelyapti, 1 daqiqa kutamiz")  # matn + skrinshotlar bitta post bo'lishi uchun
        return
    admins = {a["user"]["id"] for a in tg("getChatAdministrators", chat_id=CHANNEL)
              if not a["user"].get("is_bot")}
    print(f"Adminlar: {len(admins)} ta, botga yangi xabarlar: {len(ups)} ta")
    groups = []  # [{user, chat, last_date, text:[], photos:[], media_group}]
    for u in ups:
        state["offset"] = u["update_id"] + 1
        m = u.get("message")
        if not m:
            continue
        uid, chat = m["from"]["id"], m["chat"]["id"]
        print("Xabar:", uid, "admin" if uid in admins else "admin emas", (m.get("text") or m.get("caption") or "[rasm]")[:40])
        if uid not in admins:
            tg("sendMessage", chat_id=chat, text="Bu bot faqat kanal adminlari uchun.")
            continue
        text = m.get("text") or m.get("caption") or ""
        urls = [e["url"] for e in (m.get("entities") or []) + (m.get("caption_entities") or [])
                if e.get("type") == "text_link" and e.get("url")]
        if urls:  # "Anketani to'ldiring" kabi yashirin havolalarni ham olish
            text += "\n\nHavolalar: " + " ".join(urls)
        if text.startswith("/start"):
            tg("sendMessage", chat_id=chat, text="Vakansiya matnini, skrinshotini yoki postni yuboring — "
               "navbatga qo'shib, har soatda kanalga joylayman.\n/navbat — navbatni ko'rish")
            continue
        if text.startswith("/navbat"):
            tg("sendMessage", chat_id=chat, text=f"Siz yuborganlar: {len(queue)} ta. Kanallardan yig'ilganlar: {len(load(AUTO, []))} ta.")
            continue
        photo = None
        if m.get("photo"):
            photo = m["photo"][-1]["file_id"]
        elif (m.get("document") or {}).get("mime_type", "").startswith("image/"):
            photo = m["document"]["file_id"]
        if not (text or photo):
            continue
        g = groups[-1] if groups else None
        same = g and g["user"] == uid and (
            (m.get("media_group_id") and m.get("media_group_id") == g["media_group"])
            or m["date"] - g["last_date"] <= GROUP_GAP)
        if not same:
            g = {"user": uid, "chat": chat, "last_date": m["date"], "text": [], "photos": [],
                 "media_group": m.get("media_group_id")}
            groups.append(g)
        g["last_date"] = m["date"]
        if text:
            g["text"].append(text)
        if photo:
            g["photos"].append(photo)

    seen = set(state.get("hashes", []))
    for g in groups:
        body = "\n\n".join(g["text"])
        h = hashlib.md5((re.sub(r"\W", "", body.lower()) + "|".join(g["photos"])).encode()).hexdigest()
        if h in seen:
            tg("sendMessage", chat_id=g["chat"], text="⚠️ Bu vakansiya avval yuborilgan, o'tkazib yubordim.")
            continue
        seen.add(h)
        queue.append({"text": body, "photos": g["photos"][:4], "chat": g["chat"], "hash": h})
        tg("sendMessage", chat_id=g["chat"], text="✅ Qabul qilindi. 1–2 daqiqada kanalga chiqadi.")
    state["hashes"] = list(seen)[-3000:]


# ---------- 1b. Ochiq kanallardan olish (t.me/s/...) ----------
def channels():
    if not CHANNELS_FILE.exists():
        return []
    return [l.strip().lstrip("@").split("/")[-1] for l in CHANNELS_FILE.read_text().splitlines()
            if l.strip() and not l.strip().startswith("#")]


def scrape(state, auto):
    from bs4 import BeautifulSoup
    from datetime import datetime, timezone, timedelta
    last = state.setdefault("last_ids", {})
    seen = set(state.get("hashes", []))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=MAX_AGE_H)
    for ch in channels():
        try:
            r = requests.get(f"https://t.me/s/{ch}", timeout=30,
                             headers={"User-Agent": "Mozilla/5.0 (compatible; TalimdaIshBot/1.0)"})
            soup = BeautifulSoup(r.text, "html.parser")
        except Exception as e:
            print("Kanal o'qilmadi:", ch, e)
            continue
        for msg in soup.select("div.tgme_widget_message[data-post]"):
            pid = int(msg["data-post"].split("/")[-1])
            if pid <= last.get(ch, 0):
                continue
            last[ch] = max(last.get(ch, 0), pid)
            t = msg.select_one("time[datetime]")
            if t and datetime.fromisoformat(t["datetime"]) < cutoff:
                continue
            box = msg.select_one("div.tgme_widget_message_text")
            text = box.get_text("\n", strip=True) if box else ""
            hrefs = [a.get("href") for a in (box.select("a[href]") if box else [])
                     if a.get("href", "").startswith(("http", "tg:", "tel:"))]
            if hrefs:
                text += "\n\nHavolalar: " + " ".join(dict.fromkeys(hrefs))
            low = text.lower()
            if len(text) < 60 or not any(k in low for k in KEYWORDS) or any(b in low for b in BLOCK) or is_sales(text[:400]):
                continue
            h = hashlib.md5(re.sub(r"\W", "", low)[:400].encode()).hexdigest()
            if h in seen:
                continue
            seen.add(h)
            photos = []
            for a in msg.select("a.tgme_widget_message_photo_wrap")[:2]:
                m = re.search(r"url\('([^']+)'\)", a.get("style", ""))
                if m:
                    photos.append(m.group(1))
            auto.append({"text": text, "photo_urls": photos, "source": ch, "hash": h,
                         "date": t["datetime"] if t else ""})
        time.sleep(1)
    auto.sort(key=lambda x: x.get("date", ""), reverse=True)  # eng yangisi birinchi
    del auto[60:]
    print(f"Kanallardan navbatda: {len(auto)} ta")
    state["hashes"] = list(seen)[-5000:]


# ---------- 1c. OLX.uz: onlayn/masofaviy ishlar ----------
OLX_QUERIES = ["onlayn ish", "masofaviy ish", "удаленная работа", "online ish", "o'qituvchi onlayn"]


def scrape_olx(state, auto):
    from datetime import datetime, timezone, timedelta
    seen_ids = set(state.get("olx_ids", []))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=48)
    added = 0
    for q in OLX_QUERIES:
        try:
            r = requests.get("https://www.olx.uz/api/v1/offers/", timeout=30, params={
                "query": q, "sort_by": "created_at:desc", "limit": 25},
                headers={"User-Agent": "Mozilla/5.0 (compatible; TalimdaIshBot/1.0)"})
            offers = r.json().get("data", [])
        except Exception as e:
            print("OLX o'qilmadi:", q, e)
            continue
        for o in offers:
            oid, url = str(o.get("id")), o.get("url", "")
            if oid in seen_ids or "/rabota/" not in url:
                continue
            seen_ids.add(oid)
            try:
                if datetime.fromisoformat(o.get("created_time")) < cutoff:
                    continue
            except Exception:
                pass
            desc = plain(o.get("description"))
            sal = next((p.get("value", {}).get("label", "") for p in o.get("params", [])
                        if p.get("key") == "salary"), "")
            text = f"{o.get('title','')}\n\n{desc}\n\nMaosh: {sal}\nManzil: {(o.get('location') or {}).get('city', {}).get('name', '')}"
            if any(b in text.lower() for b in BLOCK) or is_sales(text):
                continue
            auto.append({"text": text[:3000], "photo_urls": [], "source": "olx", "link": url,
                         "hash": "olx" + oid, "date": o.get("created_time", "")})
            added += 1
            if added >= 6:
                break
        time.sleep(1)
    state["olx_ids"] = list(seen_ids)[-3000:]
    print(f"OLX'dan qo'shildi: {added} ta")


def plain(t):
    return html.unescape(re.sub(r"<[^>]+>", " ", t or "")).strip()


# ---------- 2. Gemini: o'qish va o'zbekchaga o'girish ----------
PROMPT = """Sen @talabalar_uchun_ish Telegram kanali muharririsan. Quyida vakansiya matni va/yoki
skrinshotlari berilgan (rus, ingliz yoki o'zbek tilida bo'lishi mumkin). Ularni o'qib, FAQAT JSON qaytar.
Qoidalar:
- Hamma matn o'zbek tilida, lotin yozuvida, sodda va samimiy. Berilgan ma'lumotdan tashqari hech narsa qo'shma.
- "is_vacancy": bu haqiqatan ish e'loni bo'lsa true (reklama, kurs sotuvi va h.k. bo'lsa false).
- "title": lavozim nomi (70 belgigacha). "employer": tashkilot nomi (bo'lmasa "").
- "salary": maosh matni, masalan "4 000 000 – 5 000 000 so'm" yoki "$800 dan"; ko'rsatilmagan bo'lsa "Kelishiladi".
- "city": shahar/tuman (masalan "Toshkent, Olmazor tumani"), bo'lmasa "".
- "schedule": ish vaqti/grafik (masalan "5/2, 09:00–18:00"), "format": "Oflayn"/"Onlayn"/"Gibrid" yoki "".
- "experience": talab qilinadigan tajriba (masalan "1–3 yil" yoki "Tajriba shart emas"), bo'lmasa "".
- "requirements": 2–4 ta asosiy talab; "duties": 1–3 ta vazifa; "conditions": 0–3 ta qulaylik (har biri 70 belgigacha).
- "phones": telefon raqamlari ro'yxati (+998 XX XXX XX XX ko'rinishida), "telegram": @username lar ro'yxati,
  "link": ariza havolasi (Google forma, sayt, hh.uz, t.me bot) bo'lsa — "Havolalar:" qatoridagi
  ariza/anketa/bog'lanishga oid havolani ol. Faqat matn/rasmda aniq yozilganlarini ol.
- "for_students": talabalar uchun mos bo'lsa true.
- "relevant": o'qituvchi/pedagog, ta'lim muassasasi (maktab, o'quv markazi, OTM, bog'cha) dagi istalgan
  lavozim, talabalar uchun ish YOKI ishonchli tashkilotning onlayn/masofaviy ishi bo'lsa true.
  Repetitorning o'z kursini reklama qilishi vakansiya EMAS.
- "is_sales": sotuv menejeri, savdo agenti, sotuv operatori, sotuvchi-konsultant, "менеджер по продажам",
  sales manager yoki asosiy vazifasi sotuv qilish bo'lgan har qanday lavozim bo'lsa true (o'quv markazidagi
  sotuv menejeri ham) — bunday e'lon umuman chiqmaydi.
- "is_credit": kredit, qarz, mikroqarz, nasiya, bo'lib to'lash, bank kartasi ochish yoki shunga oid
  reklama/sotuv ishi bo'lsa true (bunday e'lon umuman chiqmaydi).
- "trust": 1-10 ishonchlilik bahosi. Past baho: ish beruvchi nomi yo'q, oldindan to'lov/depozit/kurs puli
  so'raladi, "uydan kuniga 100$", tarmoq marketingi, aniq vazifa yo'q, faqat noma'lum @username.
  Yuqori baho: tashkilot nomi, manzil yoki rasmiy sayt, aniq vazifa va talablar bor.
- "salary_uzs": oylik maoshning so'mdagi taxminiy qiymati (diapazon bo'lsa yuqorisi; $ bo'lsa 1$=12 700 so'm);
  ko'rsatilmagan bo'lsa 0.
- "is_online": ish onlayn/masofaviy bo'lsa true. "one_time": bir martalik/loyiha ishi bo'lsa true.
- "kpi_only": belgilangan oylik yo'q, faqat foiz/KPI/bonus/sotuvdan ulush to'lansa true.
- "overpromise": haddan tashqari katta va'da ("tajribasiz oyiga 1000$", "kuniga 300 ming",
  "uydan oson pul", aniq vazifasiz katta daromad) bo'lsa true.
- Boshqa kanallarning reklama/obuna qatorlarini (masalan "kanalimizga obuna bo'ling") e'tiborsiz qoldir.
Format: {"is_vacancy":bool,"relevant":bool,"is_credit":bool,"is_sales":bool,"kpi_only":bool,"overpromise":bool,"one_time":bool,"trust":int,"salary_uzs":int,"is_online":bool,"title":str,"employer":str,"salary":str,"city":str,"schedule":str,"format":str,
"experience":str,"requirements":[str],"duties":[str],"conditions":[str],"phones":[str],"telegram":[str],
"link":str,"for_students":bool}

Matn:
"""


def file_bytes(file_id):
    path = tg("getFile", file_id=file_id)["file_path"]
    return requests.get(f"https://api.telegram.org/file/bot{BOT_TOKEN}/{path}", timeout=60).content


def gemini(item):
    parts = [{"text": PROMPT + (item["text"] or "(faqat rasm)")}]
    imgs = [file_bytes(f) for f in item.get("photos", [])]
    imgs += [requests.get(u, timeout=60).content for u in item.get("photo_urls", [])]
    for b in imgs:
        mt = "image/png" if b[:4] == b"\x89PNG" else "image/webp" if b[8:12] == b"WEBP" else "image/jpeg"
        parts.append({"inline_data": {"mime_type": mt, "data": base64.b64encode(b).decode()}})
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}"
           f":generateContent?key={GEMINI_KEY}")
    for attempt in range(3):
        r = requests.post(url, json={"contents": [{"parts": parts}], "generationConfig": {
            "responseMimeType": "application/json", "temperature": 0.2}}, timeout=120)
        if r.status_code in (429, 500, 503):
            time.sleep(15 * (attempt + 1))
            continue
        if not r.ok:
            raise RuntimeError(f"Gemini {r.status_code}: {r.text[:300]}")
        out = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
        return out[0] if isinstance(out, list) else out
    raise RuntimeError("Gemini javob bermadi")


# ---------- 3. Post ----------
def esc(t):
    return html.escape(t or "", quote=False)


def build_caption(v):
    L = [f"🏫 <b>{esc(v['title'])}</b>", ""]
    if v.get("employer"):
        L.append(f"🏢 <b>Ish beruvchi:</b> {esc(v['employer'])}")
    L.append(f"💰 <b>Maosh:</b> {esc(v.get('salary') or 'Kelishiladi')}")
    if v.get("city"):
        L.append(f"📍 <b>Manzil:</b> {esc(v['city'])}")
    sched = ", ".join(x for x in (v.get("schedule"), v.get("format")) if x)
    if sched:
        L.append(f"🕒 <b>Ish vaqti:</b> {esc(sched)}")
    if v.get("experience"):
        L.append(f"💼 <b>Tajriba:</b> {esc(v['experience'])}")
    blocks = [("📌 <b>Sizdan kutamiz:</b>", v.get("requirements")),
              ("📝 <b>Vazifalar:</b>", v.get("duties")),
              ("🎁 <b>Qulayliklar:</b>", v.get("conditions"))]
    contact = ["", "📞 <b>Murojaat uchun:</b>"]
    contact += [f"☎️ {esc(p)}" for p in (v.get("phones") or [])[:2]]
    contact += [f"✈️ {esc(t)}" for t in (v.get("telegram") or [])[:2]]
    if v.get("link"):
        contact.append(f"🔗 <a href=\"{html.escape(v['link'])}\">Ariza topshirish</a>")
    if len(contact) == 2:
        contact = []
    tags = ["#vakansiya"] + (["#talabalar_uchun"] if v.get("for_students") else []) \
        + (["#onlayn_ish"] if v.get("is_online") else []) + (["#bir_martalik"] if v.get("one_time") else [])
    tail = ["", " ".join(tags), "",
            "✅ @talabalar_uchun_ish — ta'lim va boshqa sohalardagi eng sara vakansiyalar bizning kanalda!"]
    for n in (3, 2, 1, 0):  # 1024 belgiga sig'dirish
        mid = []
        for head, items in blocks[:n]:
            if items:
                mid += ["", head] + [f"• {esc(i)}" for i in items if i]
        cap = "\n".join(L + mid + contact + tail)
        if len(re.sub(r"<[^>]+>", "", cap)) <= 1024:
            return cap
    return cap


def card_data(v):
    return {"title": v["title"], "employer": v.get("employer", ""),
            "salary": v.get("salary") or "Kelishiladi", "city": (v.get("city") or "").split(",")[0],
            "schedule": v.get("format") or v.get("schedule") or "",
            "experience": v.get("experience") or ""}


def post_link(mid):
    """Post havolasi: yopiq kanal (-100...) uchun t.me/c/..., ochiq kanal uchun t.me/username/..."""
    ch = str(CHANNEL)
    if ch.startswith("-100"):
        return f"https://t.me/c/{ch[4:]}/{mid}"
    return f"https://t.me/{ch.lstrip('@')}/{mid}"


def notify(item, text):
    if item.get("chat"):
        tg("sendMessage", chat_id=item["chat"], text=text)


def reject_reason(v, item):
    """Kanalga chiqmaydigan e'lon sababini qaytaradi (bo'lmasa None)."""
    trust, sal = int(v.get("trust") or 0), int(v.get("salary_uzs") or 0)
    if v.get("is_credit"):
        return "kredit"
    if v.get("is_sales") or is_sales(v.get("title")) or is_sales(item.get("text")):
        return "sotuv menejeri"
    if not v.get("is_vacancy") or not v.get("title"):
        return "vakansiya emas"
    src = (item.get("source") or "").lower()
    tgs = [t for t in v.get("telegram") or [] if t.lstrip("@").lower() != src]
    if not (v.get("phones") or tgs or v.get("link") or item.get("link")):
        return "bog'lanish ma'lumoti (telefon, Telegram yoki havola) yo'q"
    if not item.get("source"):  # admin yuborgan: faqat kredit va vakansiya emasligi tekshiriladi
        return None
    if v.get("kpi_only"):
        return "faqat KPI/foiz"
    if v.get("overpromise"):
        return "katta va'da"
    if not v.get("relevant"):
        return "mavzuga mos emas"
    if trust < 7:
        return f"ishonch past ({trust})"
    if 0 < sal < MIN_SALARY:
        return f"oylik past ({sal})"
    if sal == 0 and trust < 8:
        return "oylik yozilmagan"
    return None


def score(v):
    return int(v.get("trust") or 0) * 2 + min(int(v.get("salary_uzs") or 0), 20_000_000) / 2_000_000


def evaluate(item):
    if "v" not in item:
        item["v"] = gemini(item)
    return item["v"]


def post(item, v):
    if item.get("link") and not v.get("link"):
        v["link"] = item["link"]  # OLX e'loni: ariza OLX sahifasi orqali
    if item.get("source"):  # manba kanal username'ini kontaktlardan olib tashlash
        v["telegram"] = [t for t in v.get("telegram") or [] if t.lstrip("@").lower() != item["source"].lower()]
    img = ROOT / "card.png"
    make_card(card_data(v), img)
    cap = build_caption(v)
    if DRY_RUN:
        print(cap)
    else:
        with open(img, "rb") as f:
            msg = tg("sendPhoto", chat_id=CHANNEL, caption=cap, parse_mode="HTML", files={"photo": f})
        notify(item, f"📢 Joylandi: {post_link(msg['message_id'])}")
    print("Joylandi:", v["title"], "| ball:", score(v))


def publish(queue, auto):
    # 1) Admin yuborganlar birinchi
    while queue:
        item = queue[0]
        try:
            v = evaluate(item)
        except Exception as e:
            item["fails"] = item.get("fails", 0) + 1
            print(f"[admin] Gemini xatosi ({item['fails']}): {e}")
            if item["fails"] >= 3:
                queue.pop(0)
                notify(item, f"❌ Vakansiyani 3 marta o'qib bo'lmadi: {e}")
            return  # navbatda qoladi, keyingi safar qayta uriniladi
        queue.pop(0)
        why = reject_reason(v, item)
        if why:
            print(f"[admin] rad etildi: {why}")
            notify(item, f"⚠️ Joylanmadi: {why}.")
            continue
        post(item, v)
        return
    # 2) Kanallar va OLX'dan: 6 tagacha nomzodni ko'rib, eng yaxshisini tanlash
    good, checked = [], 0
    while auto and checked < 6:
        item = auto.pop(0)
        checked += 1
        try:
            v = evaluate(item)
        except Exception as e:
            print(f"[{item.get('source')}] Gemini xatosi: {e}")
            continue
        why = reject_reason(v, item)
        if why:
            print(f"[{item.get('source')}] rad etildi: {why} | {v.get('title')!r}")
            continue
        good.append(item)
    if not good:
        print("Joylanadigan vakansiya topilmadi.")
        return
    good.sort(key=lambda it: score(it["v"]), reverse=True)
    best = good.pop(0)
    auto[:0] = good  # qolgan yaxshilari keyingi soatga (qayta baholanmaydi)
    post(best, best["v"])


def main():
    if not (BOT_TOKEN and GEMINI_KEY):
        sys.exit("BOT_TOKEN yoki GEMINI_API_KEY yo'q.")
    state, queue, auto = load(STATE, {}), load(QUEUE, []), load(AUTO, [])
    if os.environ.get("FAST") == "1":
        # Tezkor rejim (har daqiqa): adminlar botga yuborgan vakansiyani darhol joylash
        try:
            intake(state, queue)
        finally:
            save(STATE, state)
            save(QUEUE, queue)
        if queue:
            try:
                publish(queue, [])
            finally:
                save(QUEUE, queue)
        return
    try:
        intake(state, queue)
        scrape_olx(state, auto)
        scrape(state, auto)
    finally:
        save(STATE, state)
        save(QUEUE, queue)
        save(AUTO, auto)
    if os.environ.get("INTAKE_ONLY") != "1":
        # Kuniga 3 marta (10:00, 15:00, 20:00) vakansiya o'rniga foydali post (useful.py)
        try:
            import useful
            kind = useful.due(state)
            if kind and not queue:
                ok = useful.run(state, kind, tg, CHANNEL, GEMINI_KEY, GEMINI_MODEL, DRY_RUN,
                                "✅ @talabalar_uchun_ish — ta'lim va boshqa sohalardagi eng sara vakansiyalar bizning kanalda!")
                save(STATE, state)
                if ok:
                    return
        except Exception as e:
            print("Foydali post xatosi, vakansiya joylanadi:", e)
        try:
            publish(queue, auto)
        finally:
            save(QUEUE, queue)
            save(AUTO, auto)


if __name__ == "__main__":
    main()
