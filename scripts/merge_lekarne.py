"""Spojenie lekární z OpenStreetMap (data/lekarne.json) s registrami krajov (data/lekarne_reg.json, build_lekarne_reg.py).

- k lekárni z OSM sa priradí záznam registra do 70 m, s rovnakým slovom v názve do 250 m (pri viacerých ten s podobnejším názvom),
- prevádzkový čas z registra má prednosť (je úradný), telefón a ulica sa doplnia, ak v OSM chýbajú,
- lekárne z registra, ktoré v OSM nie sú, sa pridajú,
- riadok: [lat, lon, názov, ulica, obec, hodiny (formát OSM), telefón, druh, web, id registra, zatvorené dni [[od, do]] alebo 0].
Do /lekarne_reg.json idú podrobnosti pre kartu lekárne: {id: [názov, druh, telefón, e-mail, web, prevádzkovateľ, IČO,
odborný zástupca, platnosť času od, identifikátor, kraj, adresa]}.
"""
import math
import re
import unicodedata

DAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
STOP = {"lekaren", "lekarne", "s", "r", "o", "a", "spol", "pobocka", "verejna", "verejnej", "v", "na", "pri", "u", "sro"}


def toks(s):
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return {w for w in re.findall(r"[a-z0-9]+", "".join(c for c in s if not unicodedata.combining(c))) if w not in STOP and len(w) > 1}


def dist_m(a, b):
    dy = (a[0] - b[0]) * 111320
    dx = (a[1] - b[1]) * 111320 * math.cos(math.radians(a[0]))
    return math.hypot(dx, dy)


def osm_hours(hod):
    """['7:00-15:00', …, 'zatvorené'] (Po–Ne) → 'Mo-Fr 07:00-15:00; Sa,Su off'."""
    if not hod or len(hod) != 7:
        return ""
    vals = []
    for v in hod:
        v = (v or "").strip().lower()
        v = re.match(r"^(zatvoren\S*|[\d:\s,\-–]+)", v).group(1) if re.match(r"^(zatvoren\S*|[\d:\s,\-–]+)", v) else v
        if not v:
            vals.append(None)
        elif "zatvor" in v:
            vals.append("off")
        else:
            sp = re.findall(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})", v)
            vals.append(",".join(f"{int(a):02d}:{b}-{int(c):02d}:{d}" for a, b, c, d in sp) or None)
    if all(v is None for v in vals):
        return ""
    parts, i = [], 0
    while i < 7:
        j = i
        while j + 1 < 7 and vals[j + 1] == vals[i]:
            j += 1
        if vals[i] is not None:
            parts.append(f"{DAYS[i]}{'-' + DAYS[j] if j > i else ''} {vals[i]}")
        i = j + 1
    return "; ".join(parts)


def split_addr(a):
    a = (a or "").strip()
    m = re.search(r"^(.*?),?\s*(\d{3}\s?\d{2})\s+(.+)$", a)
    if not m:
        return a, ""
    street = re.sub(r"\s*/\s*", "/", m.group(1)).strip(" ,")
    return street, m.group(3).strip()


def is_pharmacy(d):
    return "lekáre" in (d or "").lower() or "lekarne" in (d or "").lower()


def merge(osm_rows, reg):
    rows = [list(r) + [""] * (9 - len(r)) for r in osm_rows]
    items = {p: v for p, v in (reg or {}).items() if v.get("g") and is_pharmacy(v.get("d"))}
    grid = {}
    for i, r in enumerate(rows):
        grid.setdefault((round(r[0], 2), round(r[1], 2)), []).append(i)
    used, site = set(), {}
    for p, v in items.items():
        g = v["g"]
        cand = []
        for dy in (-0.01, 0, 0.01):
            for dx in (-0.01, 0, 0.01):
                for i in grid.get((round(g[0] + dy, 2), round(g[1] + dx, 2)), []):
                    if i in used:
                        continue
                    d = dist_m(g, rows[i])
                    sim = len(toks(rows[i][2]) & toks(v.get("n")))
                    if d <= 70 or (d <= 250 and sim):
                        cand.append((-sim, d, i))
        street, city = split_addr(v.get("a"))
        oh = osm_hours(v.get("hod"))
        abs_ = v.get("abs") or 0
        if cand:
            i = min(cand)[2]
            used.add(i)
            r = rows[i]
            if oh:
                r[5] = oh
            if not r[6] and v.get("tel"):
                r[6] = v["tel"]
            if not r[3] and street:
                r[3] = street
            if not r[4] and city:
                r[4] = city
            r += [p, abs_]
        else:
            rows.append([g[0], g[1], v.get("n") or "Lekáreň", street, city, oh, v.get("tel", ""), "", "", p, abs_])
        site[p] = [v.get("n", ""), v.get("d", ""), v.get("tel", ""), v.get("mail", ""), v.get("web", ""), v.get("op", ""), v.get("ico", ""),
                   v.get("oz", ""), v.get("od", ""), v.get("id", ""), v.get("k", ""), v.get("a", "")]
    for r in rows:
        while len(r) < 9:
            r.append("")
        if len(r) == 9:
            r += ["", 0]
    return rows, site, len(used), len(items) - len(used)
