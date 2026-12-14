"""@talabalar_uchun_ish — hh.uz'dan ta'lim/talabalar vakansiyalarini olib, o'zbek tilida
rasm + shablon matn bilan kanalga joylaydi. Har ishga tushganda 1 ta eng yangi vakansiya.

Shartlar: ish beruvchi tasdiqlangan (trusted), e'lon ochiq,
ta'lim sohasiga yoki talabalarga mos (Gemini tekshiradi).
Telefon/Telegram bo'lsa postga qo'shiladi, bo'lmasa hh.uz orqali ariza havolasi qo'yiladi."""
import html, json, os, re, sys, time
from pathlib import Path
import requests
from card import make_card

ROOT = Path(__file__).parent
POSTED = ROOT / "data" / "posted.json"
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
CHANNEL = os.environ.get("CHANNEL", "@talabalar_uchun_ish")
HH_TOKEN = os.environ.get("HH_TOKEN", "")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
DRY_RUN = os.environ.get("DRY_RUN") == "1"
MAX_CHECK = 30  # bir ishga tushishda ko'pi bilan nechta e'lon batafsil tekshiriladi

# Qidiruvlar: (so'zlar, qaysi maydonda, qo'shimcha parametrlar)
SEARCHES = [
    # O'qituvchilar va pedagoglar
    ("учитель OR преподаватель OR педагог OR репетитор OR методист OR воспитатель OR тьютор "
     "OR логопед OR дефектолог OR психолог OR вожатый OR ментор OR o'qituvchi OR ustoz "
     "OR tarbiyachi OR teacher OR tutor OR instructor", "name", {}),
    # Ta'lim muassasalaridagi har qanday lavozim (admin, menejer, sotuv, kurator...)
    ("школа OR лицей OR университет OR институт OR колледж OR \"учебный центр\" OR академия "
     "OR \"детский сад\" OR education OR school OR academy OR \"o'quv markazi\" OR maktab",
     "company_name", {}),
    ("администратор учебного центра OR куратор OR \"менеджер по обучению\" OR \"академический\"",
     "name", {}),
    # Talabalar uchun: tajribasiz, stajirovka, yarim stavka
    ("студент OR стажер OR стажировка OR intern OR internship OR talaba OR \"без опыта\"",
     "name", {}),
    ("", None, {"experience": "noExperience", "employment": "part"}),
]
AREA = 97  # O'zbekiston

EXP = {"noExperience": "Tajriba shart emas", "between1And3": "1–3 yil", "between3And6": "3–6 yil",
       "moreThan6": "6 yildan ortiq"}
SCHED = {"fullDay": "To'liq kun", "shift": "Smenali", "flexible": "Erkin grafik",
         "remote": "Masofaviy", "flyInFlyOut": "Vaxta"}
EMPL = {"full": "to'liq stavka", "part": "yarim stavka", "project": "loyiha asosida",
        "volunteer": "volontyorlik", "probation": "amaliyot"}
CUR = {"UZS": "so'm", "USD": "$", "RUR": "rubl", "EUR": "€"}
CITY = {"Ташкент": "Toshkent", "Самарканд": "Samarqand", "Бухара": "Buxoro", "Наманган": "Namangan",
        "Андижан": "Andijon", "Фергана": "Farg'ona", "Нукус": "Nukus", "Карши": "Qarshi",
        "Навои": "Navoiy", "Джизак": "Jizzax", "Ургенч": "Urganch", "Термез": "Termiz",
        "Гулистан": "Guliston", "Коканд": "Qo'qon", "Чирчик": "Chirchiq", "Маргилан": "Marg'ilon",
        "Узбекистан": "O'zbekiston", "Ташкентская область": "Toshkent viloyati"}

S = requests.Session()
S.headers["User-Agent"] = "talimda-ish-bot/2.0 (t.me/talabalar_uchun_ish)"
if HH_TOKEN:
    S.headers["Authorization"] = f"Bearer {HH_TOKEN}"


# ---------- hh.uz ----------
def search():
    found = {}
    for text, field, extra in SEARCHES:
        p = {"area": AREA, "period": 3, "per_page": 50, "order_by": "publication_time", **extra}
        if text:
            p["text"] = text
        if field:
            p["search_field"] = field
        r = S.get("https://api.hh.ru/vacancies", params=p, timeout=30)
        r.raise_for_status()
        for v in r.json().get("items", []):
            found[v["id"]] = v
        time.sleep(0.5)
    return list(found.values())


def is_trusted(v):
    emp = v.get("employer") or {}
    return bool(emp.get("trusted")) and not v.get("archived") \
        and (v.get("type") or {}).get("id", "open") == "open"


def details(vid):
    r = S.get(f"https://api.hh.ru/vacancies/{vid}", timeout=30)
    r.raise_for_status()
    return r.json()


# ---------- kontaktlar ----------
PHONE_RE = re.compile(r"(?:\+?998[\s\-()]*)?\(?\b(\d{2})\)?[\s\-]*(\d{3})[\s\-]*(\d{2})[\s\-]*(\d{2})\b")
TG_RE = re.compile(r"(?:t(?:elegram)?\.me/|(?<![\w.])@)([A-Za-z][A-Za-z0-9_]{4,31})")
UZ_CODES = {"33", "50", "55", "61", "62", "65", "66", "67", "69", "71", "72", "73", "74", "75",
            "76", "77", "78", "79", "88", "90", "91", "93", "94", "95", "97", "98", "99", "20"}


def plain(t):
    return html.unescape(re.sub(r"<[^>]+>", " ", t or ""))


def contacts(d):
    phones, tgs = [], []
    c = d.get("contacts") or {}
    for p in c.get("phones") or []:
        num = re.sub(r"\D", "", f"{p.get('country','')}{p.get('city','')}{p.get('number','')}")
        if num:
            phones.append(num)
    text = plain(d.get("description")) + " " + (c.get("name") or "")
    for m in PHONE_RE.finditer(text):
        if m.group(1) in UZ_CODES:
            phones.append("998" + "".join(m.groups()))
    for m in TG_RE.finditer(text):
        tgs.append("@" + m.group(1))
    fmt = lambda n: f"+{n[:3]} {n[3:5]} {n[5:8]} {n[8:10]} {n[10:12]}" if len(n) == 12 else "+" + n
    uniq = lambda xs: list(dict.fromkeys(xs))
    return uniq(fmt(p) for p in phones if len(p) >= 9)[:2], uniq(tgs)[:2]


# ---------- tarjima (Gemini) ----------
PROMPT = """Sen @talabalar_uchun_ish Telegram kanali muharririsan. Quyidagi vakansiyani o'qi va FAQAT JSON qaytar.
Qoidalar:
- Hamma matn o'zbek tilida, lotin yozuvida, sodda va samimiy bo'lsin. O'zingdan hech narsa qo'shma.
- "relevant": vakansiya o'qituvchi/pedagoglar, ta'lim muassasalari (maktab, o'quv markazi, OTM, bog'cha)
  dagi istalgan lavozim yoki talabalar (tajribasiz, stajirovka, yarim stavka) uchun mos bo'lsa true.
- "title": lavozim nomi o'zbekcha (qisqa, 70 belgidan oshmasin).
- "requirements": 2–3 ta eng muhim talab (har biri 60 belgigacha).
- "duties": 1–2 ta asosiy vazifa (har biri 60 belgigacha).
- "conditions": 1–3 ta qulaylik/shart (maosh tashqari), bo'lmasa bo'sh ro'yxat.
- "for_students": talabalar uchun mos bo'lsa true.
Format: {"relevant":bool,"title":str,"requirements":[str],"duties":[str],"conditions":[str],"for_students":bool}

Lavozim: %s
Ish beruvchi: %s
Matn: %s"""


def to_uzbek(d):
    body = plain(d.get("description"))[:3500]
    prompt = PROMPT % (d.get("name"), (d.get("employer") or {}).get("name"), body)
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}"
           f":generateContent?key={GEMINI_KEY}")
    for attempt in range(3):
        r = requests.post(url, json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
        }, timeout=60)
        if r.status_code in (429, 500, 503):
            time.sleep(10 * (attempt + 1))
            continue
        r.raise_for_status()
        txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(txt)
    raise RuntimeError("Gemini javob bermadi")


# ---------- post ----------
def city(v):
    n = (v.get("area") or {}).get("name", "")
    return CITY.get(n, n)


def fmt_salary(s):
    if not s:
        return "Kelishiladi"
    cur = CUR.get(s.get("currency"), s.get("currency", ""))
    n = lambda x: f"{x:,}".replace(",", " ")
    f, t = s.get("from"), s.get("to")
    txt = f"{n(f)} – {n(t)}" if f and t else (f"{n(f)} dan" if f else f"{n(t)} gacha")
    return f"$ {txt}" if cur == "$" else f"{txt} {cur}"


def esc(t):
    return html.escape(t or "", quote=False)


def bullets(items):
    return "\n".join(f"• {esc(i)}" for i in items if i)


def build_caption(d, uz, phones, tgs):
    sched = SCHED.get((d.get("schedule") or {}).get("id"), "")
    empl = EMPL.get((d.get("employment") or {}).get("id"), "")
    L = [f"🏫 <b>{esc(uz['title'])}</b>", "",
         f"🏢 <b>Ish beruvchi:</b> {esc((d.get('employer') or {}).get('name'))}",
         f"💰 <b>Maosh:</b> {esc(fmt_salary(d.get('salary')))}",
         f"📍 <b>Manzil:</b> {esc(city(d))}",
         f"🕒 <b>Grafik:</b> {', '.join(x for x in (sched, empl) if x) or '—'}",
         f"💼 <b>Tajriba:</b> {EXP.get((d.get('experience') or {}).get('id'), '—')}"]
    blocks = [("📌 <b>Talablar:</b>", uz.get("requirements")),
              ("📝 <b>Vazifalar:</b>", uz.get("duties")),
              ("🎁 <b>Qulayliklar:</b>", uz.get("conditions"))]
    if phones or tgs:
        contact = ["", "📞 <b>Bog'lanish:</b>"]
        contact += [f"☎️ {p}" for p in phones] + [f"✈️ {t}" for t in tgs]
    else:
        contact = ["", f"📩 <b>Ariza topshirish:</b> <a href=\"{d['alternate_url']}\">hh.uz orqali</a>"]
    tags = ["#vakansiya"]
    if city(d):
        tags.append("#" + re.sub(r"\W", "", city(d).lower()))
    if uz.get("for_students"):
        tags.append("#talabalar_uchun")
    if (d.get("schedule") or {}).get("id") == "remote":
        tags.append("#masofaviy")
    src = [f"🔗 <a href=\"{d['alternate_url']}\">E'lon manbasi (hh.uz)</a>"] if (phones or tgs) else []
    tail = [""] + src + [" ".join(tags),
            "➖➖➖➖➖➖", "✅ @talabalar_uchun_ish — ta'lim va boshqa sohalardagi eng sara vakansiyalar bizning kanalda!"]
    # Telegram rasm izohi 1024 belgigacha: sig'masa avval qulayliklar, keyin vazifalar tushadi
    for n in (3, 2, 1, 0):
        mid = []
        for head, items in blocks[:n]:
            if items:
                mid += ["", head, bullets(items)]
        cap = "\n".join(L + mid + contact + tail)
        if len(re.sub(r"<[^>]+>", "", cap)) <= 1024:
            return cap
    return cap


def card_data(d, uz):
    return {"title": uz["title"], "employer": (d.get("employer") or {}).get("name", ""),
            "salary": fmt_salary(d.get("salary")), "city": city(d),
            "schedule": SCHED.get((d.get("schedule") or {}).get("id"), ""),
            "experience": EXP.get((d.get("experience") or {}).get("id"), "")}


def send(photo_path, caption):
    with open(photo_path, "rb") as f:
        r = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto",
                          data={"chat_id": CHANNEL, "caption": caption, "parse_mode": "HTML"},
                          files={"photo": f}, timeout=60)
    if not r.ok:
        sys.exit(f"Telegram xatosi: {r.status_code} {r.text}")


def main():
    if not GEMINI_KEY:
        sys.exit("GEMINI_API_KEY yo'q — o'zbekcha tarjimasiz post joylanmaydi.")
    posted = json.loads(POSTED.read_text()) if POSTED.exists() else []
    seen = set(map(str, posted))
    items = [v for v in search() if is_trusted(v) and str(v["id"]) not in seen]
    items.sort(key=lambda v: v.get("published_at", ""), reverse=True)  # eng yangisi birinchi

    for v in items[:MAX_CHECK]:
        d = details(v["id"])
        phones, tgs = contacts(d)
        uz = to_uzbek(d)
        posted.append(str(v["id"]))
        if not uz.get("relevant"):
            print("Mos emas:", v["name"])
            continue
        img = ROOT / "card.png"
        make_card(card_data(d, uz), img)
        cap = build_caption(d, uz, phones, tgs)
        if DRY_RUN:
            print(cap)
        else:
            send(img, cap)
        print("Joylandi:", v["id"], uz["title"])
        break
    else:
        print("Shartlarga mos yangi vakansiya topilmadi.")
    POSTED.parent.mkdir(exist_ok=True)
    POSTED.write_text(json.dumps(posted[-3000:]))


if __name__ == "__main__":
    main()
