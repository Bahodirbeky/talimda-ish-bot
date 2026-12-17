"""Vakansiya kartasi dizayni (1080x1080) — "Ta'limda ishlar" logosi ranglarida."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent
W = H = 1080
GREEN, GREEN_D, GREEN_L = (14, 94, 69), (9, 74, 54), (22, 112, 84)
YELLOW, WHITE, MINT = (255, 199, 40), (255, 255, 255), (178, 214, 199)


_VAR = ROOT / "fonts" / "Montserrat.ttf"
_SYS = [Path("/usr/share/fonts/truetype/google-fonts/ofl/montserrat/Montserrat[wght].ttf")]


def font(weight, size):
    # 1) Ubuntu'dagi fonts-montserrat (statik), 2) o'zgaruvchan Montserrat, 3) DejaVu
    for p in Path("/usr/share/fonts").rglob(f"Montserrat-{weight}.*"):
        return ImageFont.truetype(str(p), size)
    for p in [_VAR, *_SYS]:
        if p.exists():
            f = ImageFont.truetype(str(p), size)
            f.set_variation_by_name(weight)
            return f
    return ImageFont.truetype("DejaVuSans-Bold.ttf", size)


def draw_logo(img, x, y, s):
    """Ta'limda ishlar logosi: sariq-oq halqa, yashil doira, oq/sariq yozuv."""
    d = ImageDraw.Draw(img)
    d.ellipse((x, y, x + s, y + s), fill=YELLOW)
    d.ellipse((x + 4, y + 4, x + s - 4, y + s - 4), fill=WHITE)
    d.ellipse((x + 10, y + 10, x + s - 10, y + s - 10), fill=GREEN)
    cx, cy = x + s / 2, y + s / 2
    t1, t2 = "TA’LIMDA", "ISHLAR"
    fs = int(s * 0.19)
    f = font("ExtraBold", fs)
    while d.textlength(t1, font=f) > s * 0.78:
        fs -= 1
        f = font("ExtraBold", fs)
    d.text((cx, cy - fs * 0.05), t1, font=f, fill=WHITE, anchor="ms")
    d.text((cx, cy + fs * 0.95), t2, font=f, fill=YELLOW, anchor="ms")


def wrap(draw, text, fnt, width, max_lines):
    lines, cur = [], ""
    for w in text.split():
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=fnt) <= width:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while draw.textlength(lines[-1] + "…", font=fnt) > width and " " in lines[-1]:
            lines[-1] = lines[-1].rsplit(" ", 1)[0]
        lines[-1] += "…"
    return lines


def fit(draw, text, weight, size, width):
    while size > 22 and draw.textlength(text, font=font(weight, size)) > width:
        size -= 2
    return font(weight, size)


def make_card(d, out):
    img = Image.new("RGB", (W, H), GREEN)
    dr = ImageDraw.Draw(img)
    dr.ellipse((640, -300, 1380, 440), fill=GREEN_L)
    dr.ellipse((-220, 820, 240, 1280), fill=GREEN_D)
    M = 80

    # Logo + yorliq
    draw_logo(img, M - 6, 56, 150)
    tag = font("ExtraBold", 30)
    tx = M + 170
    tw = dr.textlength("VAKANSIYA", font=tag)
    dr.rounded_rectangle((tx, 101, tx + tw + 56, 161), radius=30, fill=YELLOW)
    dr.text((tx + 28, 131), "VAKANSIYA", font=tag, fill=GREEN, anchor="lm")
    if d.get("city"):
        dr.text((W - M, 131), d["city"], font=font("Bold", 30), fill=MINT, anchor="rm")

    # Lavozim
    y = 250
    for size, mx in ((72, 3), (62, 3), (52, 4)):
        tf = font("ExtraBold", size)
        lines = wrap(dr, d["title"], tf, W - 2 * M, mx)
        if not lines[-1].endswith("…") or size == 52:
            break
    for ln in lines:
        dr.text((M, y), ln, font=tf, fill=WHITE)
        y += int(size * 1.2)

    # Ish beruvchi
    y += 12
    dr.text((M, y), d["employer"], font=fit(dr, d["employer"], "SemiBold", 36, W - 2 * M), fill=MINT)

    # Maosh
    y = max(y + 90, 630)
    dr.rounded_rectangle((M, y, W - M, y + 150), radius=28, fill=YELLOW)
    dr.text((M + 40, y + 28), "MAOSH", font=font("Bold", 26), fill=GREEN)
    dr.text((M + 40, y + 64), d["salary"], fill=GREEN,
            font=fit(dr, d["salary"], "ExtraBold", 56, W - 2 * M - 80))

    # Grafik va tajriba
    y += 186
    col = (W - 2 * M) // 2
    for i, (lab, val) in enumerate((("GRAFIK", d.get("schedule")), ("TAJRIBA", d.get("experience")))):
        x = M + i * col
        dr.text((x, y), lab, font=font("Bold", 24), fill=MINT)
        dr.text((x, y + 34), val or "—", font=fit(dr, val or "—", "ExtraBold", 34, col - 20), fill=WHITE)

    # Pastki qator
    dr.rectangle((0, H - 90, W, H), fill=YELLOW)
    dr.text((M, H - 45), "@talabalar_uchun_ish", font=font("ExtraBold", 34), fill=GREEN, anchor="lm")
    dr.text((W - M, H - 45), "Ta'limdagi eng sara vakansiyalar", font=font("Bold", 26),
            fill=GREEN, anchor="rm")
    img.save(out)


if __name__ == "__main__":
    make_card({"title": "Ingliz tili (IELTS) o'qituvchisi", "employer": "Cambridge Learning Centre",
               "salary": "8 000 000 – 12 000 000 so'm", "city": "Toshkent",
               "schedule": "Erkin grafik", "experience": "1–3 yil"}, "/home/claude/namuna-karta.png")


def make_info_card(d, out):
    """Foydali post kartasi: yorliq, sarlavha va 3 ta asosiy band."""
    img = Image.new("RGB", (W, H), GREEN)
    dr = ImageDraw.Draw(img)
    dr.ellipse((640, -300, 1380, 440), fill=GREEN_L)
    dr.ellipse((-220, 820, 240, 1280), fill=GREEN_D)
    M = 80

    draw_logo(img, M - 6, 56, 150)
    label = d.get("label", "FOYDALI")
    tag = font("ExtraBold", 30)
    tx = M + 170
    tw = dr.textlength(label, font=tag)
    dr.rounded_rectangle((tx, 101, tx + tw + 56, 161), radius=30, fill=YELLOW)
    dr.text((tx + 28, 131), label, font=tag, fill=GREEN, anchor="lm")

    # Sarlavha
    y = 250
    for size, mx in ((70, 3), (60, 3), (52, 4)):
        tf = font("ExtraBold", size)
        lines = wrap(dr, d["title"], tf, W - 2 * M, mx)
        if not lines[-1].endswith("…") or size == 52:
            break
    for ln in lines:
        dr.text((M, y), ln, font=tf, fill=WHITE)
        y += int(size * 1.2)

    # Asosiy bandlar
    pts = [p for p in d.get("points") or [] if p][:3]
    if pts:
        y = max(y + 40, 560)
        dr.line((M, y - 20, W - M, y - 20), fill=GREEN_L, width=3)
        pf = font("SemiBold", 36)
        for i, p in enumerate(pts, 1):
            dr.ellipse((M, y, M + 56, y + 56), fill=YELLOW)
            dr.text((M + 28, y + 28), str(i), font=font("ExtraBold", 30), fill=GREEN, anchor="mm")
            pl = wrap(dr, p, pf, W - 2 * M - 80, 2)
            ty = y + 28 - (len(pl) - 1) * 22
            for ln in pl:
                dr.text((M + 80, ty), ln, font=pf, fill=WHITE, anchor="lm")
                ty += 44
            y += 96 if len(pl) == 1 else 120

    dr.rectangle((0, H - 90, W, H), fill=YELLOW)
    dr.text((M, H - 45), "@talabalar_uchun_ish", font=font("ExtraBold", 34), fill=GREEN, anchor="lm")
    dr.text((W - M, H - 45), "Ta'limdagi foydali ma'lumotlar", font=font("Bold", 26),
            fill=GREEN, anchor="rm")
    img.save(out)
