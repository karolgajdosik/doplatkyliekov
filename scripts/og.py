"""Náhľadové obrázky (Open Graph, 1200 × 630) pre zdieľanie na sociálnych sieťach a v aplikáciách na správy.

Dizajn „Nočný pulz“ (od 4. 12. 2026): tmavé pozadie s mätovou a fialovou žiarou a jemnou mriežkou, nadpis Space Grotesk,
text Inter, čísla JetBrains Mono. Veľké číslo vpravo je v karte so svietiacim okrajom (mätová = bez doplatku, jantárová = doplatok).
Písma: statické výrezy (SIL OFL) v assets-src/fonts.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONTS = Path(__file__).resolve().parent.parent / "assets-src" / "fonts"
W, H = 1200, 630
BG = (5, 7, 10)
INK = (242, 245, 247)
MUTED = (174, 183, 196)
FAINT = (142, 153, 168)
MINT = (61, 245, 176)
AMBER = (255, 181, 71)
VIOLET = (139, 124, 255)
LINE = (38, 44, 52)
SAVE = AMBER  # spätná kompatibilita (build_pages volá render(..., big_color=SAVE))
ACC = MINT
DISP = "SpaceGrotesk-Bold.ttf"
TEXT = "Inter-Medium.ttf"
MONO = "JetBrainsMono-SemiBold.ttf"

_cache = {}


def font(name, size):
    key = (name, size)
    if key not in _cache:
        _cache[key] = ImageFont.truetype(str(FONTS / name), size)
    return _cache[key]


def _glow(size, color, alpha):
    """Rozmazaný kruh (žiara) ako RGBA vrstva."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x, y, r = size
    d.ellipse([x - r, y - r, x + r, y + r], fill=color + (alpha,))
    return layer.filter(ImageFilter.GaussianBlur(r * 0.55))


def _background():
    if "bg" in _cache:
        return _cache["bg"]
    im = Image.new("RGBA", (W, H), BG + (255,))
    im = Image.alpha_composite(im, _glow((150, 40, 330), MINT, 70))
    im = Image.alpha_composite(im, _glow((1080, 420, 380), VIOLET, 64))
    # mriežka, slabne smerom dole
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = ImageDraw.Draw(grid)
    for x in range(0, W, 60):
        g.line([x, 0, x, H], fill=(255, 255, 255, 12))
    for y in range(0, H, 60):
        g.line([0, y, W, y], fill=(255, 255, 255, 12))
    mask = Image.linear_gradient("L").resize((W, H)).point(lambda v: 255 - v)
    grid.putalpha(Image.composite(grid.getchannel("A"), Image.new("L", (W, H), 0), mask))
    im = Image.alpha_composite(im, grid)
    d = ImageDraw.Draw(im)
    # logo: svietiaca kapsula + názov
    x0, y0 = 64, 56
    halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(halo).rounded_rectangle([x0 - 6, y0 - 6, x0 + 70, y0 + 40], radius=24, fill=MINT + (90,))
    im = Image.alpha_composite(im, halo.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([x0, y0, x0 + 64, y0 + 34], radius=17, outline=MINT, width=4)
    d.rounded_rectangle([x0, y0, x0 + 34, y0 + 34], radius=17, fill=MINT)
    d.rectangle([x0 + 17, y0, x0 + 31, y0 + 34], fill=MINT)
    f = font(DISP, 34)
    d.text((x0 + 84, y0 - 3), "doplatky", font=f, fill=INK)
    wx = x0 + 84 + d.textlength("doplatky", font=f)
    d.text((wx, y0 - 3), "liekov", font=f, fill=MINT)
    d.text((wx + d.textlength("liekov", font=f), y0 - 3), ".sk", font=f, fill=INK)
    # pätička
    d.line([64, H - 88, W - 64, H - 88], fill=LINE, width=2)
    d.ellipse([64, H - 60, 78, H - 46], fill=MINT)
    d.text((92, H - 66), "POROVNANIE DOPLATKOV · ÚDAJE MZ SR A ŠÚKL", font=font(MONO, 22), fill=FAINT)
    _cache["bg"] = im
    return im


def _wrap(d, text, f, width, max_lines):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while d.textlength(lines[-1] + "…", font=f) > width and " " in lines[-1]:
            lines[-1] = lines[-1].rsplit(" ", 1)[0]
        lines[-1] += "…"
    return lines


def _card(im, box, color):
    """Karta so svietiacim okrajom (mätová → fialová) a žiarou farby čísla."""
    x1, y1, x2, y2 = box
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle([x1 - 4, y1 - 4, x2 + 4, y2 + 4], radius=30, fill=color + (70,))
    im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(26)))
    border = Image.new("RGBA", (x2 - x1, y2 - y1), (0, 0, 0, 0))
    grad = Image.linear_gradient("L").rotate(-35, expand=True).resize((x2 - x1, y2 - y1))
    col = Image.composite(Image.new("RGBA", grad.size, MINT + (255,)), Image.new("RGBA", grad.size, VIOLET + (255,)), grad)
    m = Image.new("L", grad.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, x2 - x1 - 1, y2 - y1 - 1], radius=26, fill=255)
    border.paste(col, (0, 0), m)
    im.alpha_composite(border, (x1, y1))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([x1 + 3, y1 + 3, x2 - 3, y2 - 3], radius=24, fill=(11, 16, 22, 255))
    return im


def render(out, eyebrow, title, sub="", big="", big_label="", big_color=AMBER):
    if big_color in ((69, 240, 192), MINT):
        big_color = MINT
    elif big_color in ((255, 178, 107), (179, 71, 0), AMBER):
        big_color = AMBER
    im = _background().copy()
    right = 740 if big else W - 64
    if big:
        im = _card(im, (790, 156, W - 64, 452), big_color)
    d = ImageDraw.Draw(im)
    # štítok
    d.ellipse([64, 163, 76, 175], fill=MINT)
    d.text((90, 154), eyebrow.upper(), font=font(MONO, 24), fill=MINT)
    size = 70
    while True:
        f = font(DISP, size)
        lines = _wrap(d, title, f, right - 64, 3)
        if size <= 42 or (len(lines) <= 2 and all(d.textlength(x, font=f) <= right - 64 for x in lines)):
            break
        size -= 6
    y = 200
    for ln in lines:
        d.text((64, y), ln, font=f, fill=INK)
        y += int(size * 1.1)
    if sub:
        for ln in _wrap(d, sub, font(TEXT, 30), right - 64, 2):
            d.text((64, y + 16), ln, font=font(TEXT, 30), fill=MUTED)
            y += 40
    if big:
        bx = 790
        fb = font(MONO, 70)
        while d.textlength(big, font=fb) > W - 64 - bx - 64 and fb.size > 30:
            fb = font(MONO, fb.size - 4)
        # žiara čísla
        gl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(gl).text((bx + 36, 236), big, font=fb, fill=big_color + (160,))
        im = Image.alpha_composite(im, gl.filter(ImageFilter.GaussianBlur(14)))
        d = ImageDraw.Draw(im)
        d.text((bx + 36, 236), big, font=fb, fill=big_color)
        if big_label:
            for i, ln in enumerate(_wrap(d, big_label, font(TEXT, 26), W - 64 - bx - 72, 2)):
                d.text((bx + 36, 346 + i * 34), ln, font=font(TEXT, 26), fill=MUTED)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out.with_suffix(".jpg"), quality=86, optimize=True, progressive=True)
