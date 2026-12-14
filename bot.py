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
STATE, QUEUE = DATA / "state.json", DATA / "queue.json"
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
CHANNEL = os.environ.get("CHANNEL", "@talabalar_uchun_ish")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
DRY_RUN = os.environ.get("DRY_RUN") == "1"
GROUP_GAP = 180  # bir odamning 3 daqiqa ichidagi xabarlari = bitta vakansiya
API = f"https://api.telegram.org/bot{BOT_TOKEN}"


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
    admins = {a["user"]["id"] for a in tg("getChatAdministrators", chat_id=CHANNEL)
              if not a["user"].get("is_bot")}
    ups = tg("getUpdates", offset=state.get("offset", 0), timeout=0, allowed_updates='["message"]')
    groups = []  # [{user, chat, last_date, text:[], photos:[], media_group}]
    for u in ups:
        state["offset"] = u["update_id"] + 1
        m = u.get("message")
        if not m:
            continue
        uid, chat = m["from"]["id"], m["chat"]["id"]
        if uid not in admins:
            tg("sendMessage", chat_id=chat, text="Bu bot faqat kanal adminlari uchun.")
            continue
        text = m.get("text") or m.get("caption") or ""
        if text.startswith("/start"):
            tg("sendMessage", chat_id=chat, text="Vakansiya matnini, skrinshotini yoki postni yuboring — "
               "navbatga qo'shib, har soatda kanalga joylayman.\n/navbat — navbatni ko'rish")
            continue
        if text.startswith("/navbat"):
            tg("sendMessage", chat_id=chat, text=f"Navbatda {len(queue)} ta vakansiya bor.")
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
        tg("sendMessage", chat_id=g["chat"], text=f"✅ Navbatga qo'shildi. Navbatda: {len(queue)} ta.")
    state["hashes"] = list(seen)[-3000:]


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
  "link": ariza havolasi (hh.uz yoki forma) bo'lsa. Faqat matn/rasmda aniq yozilganlarini ol.
- "for_students": talabalar uchun mos bo'lsa true.
Format: {"is_vacancy":bool,"title":str,"employer":str,"salary":str,"city":str,"schedule":str,"format":str,
"experience":str,"requirements":[str],"duties":[str],"conditions":[str],"phones":[str],"telegram":[str],
"link":str,"for_students":bool}

Matn:
"""


def file_bytes(file_id):
    path = tg("getFile", file_id=file_id)["file_path"]
    return requests.get(f"https://api.telegram.org/file/bot{BOT_TOKEN}/{path}", timeout=60).content


def gemini(item):
    parts = [{"text": PROMPT + (item["text"] or "(faqat rasm)")}]
    for fid in item["photos"]:
        parts.append({"inline_data": {"mime_type": "image/jpeg",
                                      "data": base64.b64encode(file_bytes(fid)).decode()}})
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}"
           f":generateContent?key={GEMINI_KEY}")
    for attempt in range(3):
        r = requests.post(url, json={"contents": [{"parts": parts}], "generationConfig": {
            "responseMimeType": "application/json", "temperature": 0.2}}, timeout=120)
        if r.status_code in (429, 500, 503):
            time.sleep(15 * (attempt + 1))
            continue
        r.raise_for_status()
        return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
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
    tags = ["#vakansiya"] + (["#talabalar_uchun"] if v.get("for_students") else [])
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


def publish(queue):
    while queue:
        item = queue.pop(0)
        try:
            v = gemini(item)
        except Exception as e:
            tg("sendMessage", chat_id=item["chat"], text=f"❌ Vakansiyani o'qib bo'lmadi: {e}")
            continue
        if not v.get("is_vacancy") or not v.get("title"):
            tg("sendMessage", chat_id=item["chat"], text="⚠️ Bu xabarda vakansiya topilmadi, o'tkazib yubordim.")
            continue
        img = ROOT / "card.png"
        make_card(card_data(v), img)
        cap = build_caption(v)
        if DRY_RUN:
            print(cap)
        else:
            with open(img, "rb") as f:
                msg = tg("sendPhoto", chat_id=CHANNEL, caption=cap, parse_mode="HTML", files={"photo": f})
            link = f"https://t.me/{CHANNEL.lstrip('@')}/{msg['message_id']}"
            tg("sendMessage", chat_id=item["chat"],
               text=f"📢 Joylandi: {link}\nNavbatda qoldi: {len(queue)} ta.")
        print("Joylandi:", v["title"])
        return
    print("Navbat bo'sh.")


def main():
    if not (BOT_TOKEN and GEMINI_KEY):
        sys.exit("BOT_TOKEN yoki GEMINI_API_KEY yo'q.")
    state, queue = load(STATE, {}), load(QUEUE, [])
    try:
        intake(state, queue)
    finally:
        save(STATE, state)
        save(QUEUE, queue)
    if os.environ.get("INTAKE_ONLY") != "1":
        publish(queue)
        save(QUEUE, queue)


if __name__ == "__main__":
    main()
