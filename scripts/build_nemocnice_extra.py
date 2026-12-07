#!/usr/bin/env python3
"""Doplnkové otvorené údaje o nemocniciach → data/nemocnice_extra.json (mesačne, workflow nemocnice-extra.yml).

- programy: úroveň nemocnice a medicínske programy z rozhodnutí MZ SR o zaradení do siete (PDF, data/nemocnice.json „siet“),
  vrátane programu urgentnej medicíny (urgentný príjem I. alebo II. úrovne),
- zzs, vzzs: sídla staníc záchrannej zdravotnej služby a leteckej ZZS – vyhláška MZ SR č. 116/2025 Z. z. (prílohy 1 a 2),
  poloha = obec / časť obce (vyhláška adresu neuvádza) cez Nominatim (OpenStreetMap),
- spokojnost: prieskum spokojnosti hospitalizovaných pacientov VšZP (najlepšia / priemerná / najhoršia v skupine nemocníc),
- geo: polohy nemocníc, ku ktorým nemáme pracovisko z e-VÚC (najmä Košický kraj) – Nominatim podľa názvu, inak sídla z rozhodnutia,
- evuc: detail nemocnice v registri e-VÚC (telefón, e-mail, web, prevádzkovateľ, IČO, odborný zástupca, zmienky o lôžkach),
- hist, zmeny: mesačné snímky úrovne a programov zo siete a zistené zmeny (nová úroveň, pridané / odobraté programy),
- okolie: zastávky MHD a parkoviská do 400 – 450 m od nemocnice (OpenStreetMap, výrez Geofabrik); pri chybe ostávajú staré.
Pri chybe zdroja sa ponechajú uložené údaje.
"""
import datetime as dt
import io
import json
import math
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# GitHub runner občas nemá trasu cez IPv6 („Network is unreachable“) – používame len IPv4
import socket  # noqa: E402
_gai = socket.getaddrinfo
socket.getaddrinfo = lambda host, port, family=0, *a, **k: _gai(host, port, socket.AF_INET, *a, **k)
DATA = ROOT / "data"
OUT = DATA / "nemocnice_extra.json"
UA = {"User-Agent": "doplatkyliekov.sk (kontakt@doplatkyliekov.sk)"}
ZZS_URL = "https://static.slov-lex.sk/pdf/SK/ZZ/2025/116/ZZ_2025_116_20250522.pdf"
ZZS_PAGE = "https://www.slov-lex.sk/ezbierky/pravne-predpisy/SK/ZZ/2025/116/"
VSZP_PAGE = "https://www.vszp.sk/poskytovatelia/indikatory-kvality/prieskum-spokojnosti-pacientov-{y}.html"
VSZP_JS = "https://www.vszp.sk/files/js/hodnotenie_sppac_{y}_uf8.js"
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}


def get(url, data=None, t=120):
    req = urllib.request.Request(url, data=data, headers=UA)
    with urllib.request.urlopen(req, timeout=t) as r:
        return r.read()


def pdftext(raw):
    from pypdf import PdfReader
    return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)


def norm(s):
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return "".join(c for c in s if not unicodedata.combining(c))


STOP = {"a", "s", "r", "o", "n", "as", "sro", "no", "spol", "v", "na", "pri", "nemocnica", "nemocnice", "a.s", "s.r.o"}


def toks(s):
    return {w for w in re.findall(r"[a-z0-9]+", norm(s)) if w not in STOP and len(w) > 1}


# --- 1. programy z rozhodnutí ---
class _L:  # malý objekt s .group(1), aby sa dal použiť ako výsledok re.search
    def __init__(self, v):
        self.v = v

    def group(self, _):
        return self.v


def level_from_reason(t):
    """Úroveň z odôvodnenia: „v nemocnici III. úrovne sa vykonávajú…“, pri V. a IV. úrovni odkaz na § 7 ods. 2 / 3 zákona 540/2021."""
    i = t.find("rozhodlo ministerstvo")
    part = t[i:i + 1500] if i >= 0 else t
    m = re.search(r"v\s+nemocnici\s+([IV]+)\.\s*úrovne\s+sa\s+vykonávajú", part)
    if m:
        return m
    m = re.search(r"§\s*7\s+ods\.\s*([2-6])\b", part)
    if m:
        return _L({"2": "V", "3": "IV", "4": "III", "5": "II", "6": "I"}[m.group(1)])
    return None


def parse_programs(t):
    cut = re.search(r"O\s*d\s*ô\s*v\s*o\s*d\s*n\s*e\s*n\s*i\s*e", t)
    vyrok = t[:cut.start()] if cut else t
    lvl = (re.search(r"Úroveň nemocnice\s*:?\s*([IV]+)\.?", vyrok) or re.search(r"nemocnic\w*\s+([IV]+)\.\s*úrovne", vyrok)
           or re.search(r"\b([IV]{1,3})\.\s*úroveň\b", vyrok) or level_from_reason(t))
    sidlo = re.search(r"so\s+sídlom:?\s+(.+?),\s*(?:IČO|IČ\b)", vyrok, re.S)
    progs, sec = {}, "p"
    for line in vyrok.splitlines():
        if re.search(r"povinných programov", line):
            sec = "p"
        elif re.search(r"doplnkových programov|nepovinných programov", line):
            sec = "d"
        m = re.match(r"\s*(.+?)\s+program\s+([IV]+)\.\s*úrovne", line)
        if m:
            name = re.sub(r"\s+", " ", m.group(1)).strip()
            if name.lower().startswith("medicínsky program"):
                continue
            v = ROMAN.get(m.group(2), 0)
            if v > progs.get(name, (0, ""))[0]:
                progs[name] = (v, sec)
    return {"uroven": ROMAN.get(lvl.group(1)) if lvl else None,
            "sidlo": re.sub(r"\s+", " ", sidlo.group(1)).strip() if sidlo else "",
            "prog": sorted([[k, v, s] for k, (v, s) in progs.items()], key=lambda x: (-x[1], x[0]))}


def programy(old):
    siet = (json.loads((DATA / "nemocnice.json").read_text(encoding="utf-8")).get("siet") or {}).get("nemocnice") or []
    out = dict(old)
    ok = 0
    for m in siet:
        try:
            txt = pdftext(get(m["pdf"]))
            r = parse_programs(txt)
            if not r["uroven"] and m.get("kat") in ("I", "II-V"):
                i = txt.find("rozhodlo")
                r["dbg"] = re.sub(r"\s+", " ", txt[max(0, i):i + 700])
            if r["prog"] or r["uroven"]:
                out[m["n"]] = r
                ok += 1
        except Exception as e:  # noqa: BLE001
            print("  PDF zlyhalo:", m["n"], e)
        time.sleep(0.5)
    print(f"programy: {ok}/{len(siet)} rozhodnutí")
    return out


# --- 2. stanice ZZS ---
TYP = {"AŠP": "ambulancia špecializovanej prepravy", "RLP": "rýchla lekárska pomoc", "RLP/MIJ": "rýchla lekárska pomoc / mobilná intenzívna jednotka",
       "RV": "rýchla lekárska pomoc v stretávacom režime", "RLZP": "rýchla lekárska a zdravotná pomoc", "RZP": "rýchla zdravotná pomoc",
       "RZP „S“": "rýchla zdravotná pomoc „S“", "VZZS": "letecká záchranná zdravotná služba"}


def parse_zzs(t):
    # riadky sú zalomené – spojíme text a rozdelíme podľa poradového čísla „N. TYP TYP …“
    flat = re.sub(r"(\w)- (\w)", r"\1-\2", re.sub(r"\s+", " ", t))
    a = flat.find("1. RZP RZP")
    ends = [i for i in (flat.find("Príloha č. 2", a), flat.find(" 1. AŠP – ", a)) if i > 0]
    body = flat[a:min(ends) if ends else None]
    typs = r"(RLP/MIJ|RZP „S“|RLZP|RLP|RZP|AŠP|RV)"
    rows = []
    for m in re.finditer(rf"(\d+)\. {typs} {typs} (.+?)(?= \d+\. {typs} {typs} |$)", body):
        n, typ, rest = int(m.group(1)), m.group(2), m.group(4).strip()
        cas = re.search(r"(nepretržite|\d{1,2}:\d{2}\s*[–-].*)$", rest)
        cas_s = cas.group(1).strip() if cas else ""
        rest = rest[:cas.start()].strip() if cas else rest
        rows.append({"n": n, "typ": typ, "txt": rest, "cas": cas_s})
    vz = []
    c = flat.find("Príloha č. 2")
    for m in re.finditer(r"VZZS (?:VZZS )?(.+?) (Banskobystrický|Bratislavský|Košický|Nitriansky|Prešovský|Trenčiansky|Trnavský|Žilinský)(?: kraj)? (.+?) nepretržite", flat[c:] if c > 0 else flat):
        vz.append({"typ": "VZZS", "txt": m.group(1) + " " + m.group(3), "nazov": "VZZS " + m.group(1), "obec": m.group(1), "cas": "nepretržite"})
    return rows, vz


def split_place(txt):
    """„Banská Bystrica 4 Banská Bystrica Banská Bystrica Banská Bystrica-Sásová“ → (názov, mesto, dotaz pre geokódovanie)."""
    m = re.match(r"(.+?) (\d+) (.+)$", txt)
    if not m:
        return txt, txt, f"{txt}, Slovensko"
    name, rest = m.group(1), m.group(3)
    city = name.split("-")[0]
    i = rest.rfind(city + "-")
    if i >= 0:
        sub = rest[i + len(city) + 1:].split("/")[0].strip()
        return f"{name} {m.group(2)}", city, f"{sub}, {city}"
    if "-" in name:
        return f"{name} {m.group(2)}", city, f"{name.split('-', 1)[1]}, {city}"
    return f"{name} {m.group(2)}", city, f"{city}, Slovensko"


def geocode(q, cache, kind=""):
    if q in cache:
        return cache[q]
    p = {"q": q, "format": "json", "limit": 1, "countrycodes": "sk"}
    try:
        j = json.loads(get("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(p), t=40))
        g = [round(float(j[0]["lat"]), 5), round(float(j[0]["lon"]), 5)] if j else None
    except Exception as e:  # noqa: BLE001
        print("  Nominatim:", q, e)
        g = None
    time.sleep(1.1)
    if g:
        cache[q] = g
    return g


def zzs(old, cache):
    try:
        rows, vz = parse_zzs(pdftext(get(ZZS_URL)))
    except Exception as e:  # noqa: BLE001
        print("ZZS: vyhlášku sa nepodarilo stiahnuť:", e)
        return old.get("zzs", []), old.get("vzzs", [])
    if len(rows) < 250:
        print(f"ZZS: podozrivo málo staníc ({len(rows)}), ponechávam uložené")
        return old.get("zzs", []), old.get("vzzs", [])
    out = []
    for r in rows:
        nazov, obec, q = split_place(r["txt"])
        g = geocode(q, cache) or geocode(f"{obec}, Slovensko", cache)
        out.append({"typ": r["typ"], "nazov": f"{r['typ']} {nazov}", "obec": obec, "q": q, "cas": r["cas"], "g": g})
    for v in vz:
        v["g"] = geocode(f"{v['obec'].split('-')[-1] if '-' in v['obec'] else v['obec']}, {v['obec'].split('-')[0]}", cache) or geocode(f"{v['obec'].split('-')[0]}, Slovensko", cache)
    print(f"ZZS: {len(out)} staníc, s polohou {sum(1 for x in out if x['g'])}; letecké {len(vz)}")
    return out, vz


# --- 3. spokojnosť VšZP ---
def spokojnost(old):
    y0 = dt.date.today().year
    for y in (y0, y0 - 1, y0 - 2):
        try:
            js = get(VSZP_JS.format(y=y)).decode("utf-8-sig", "replace")
        except Exception:  # noqa: BLE001
            continue
        tnem = re.findall(r'"([^"]*)"', re.search(r"var tnem\s*=\s*\[(.*?)\];", js, re.S).group(1))
        blocks = re.search(r"var nemocnice\s*=\s*\[(.*)\];\s*\n", js, re.S).group(1)
        groups = re.findall(r"\[(.*?)\]", blocks, re.S)
        rows = []
        for gi, g in enumerate(groups):
            for item in re.findall(r'"([^"]+)"', g):
                p = item.split(";")
                if len(p) >= 2 and p[1].strip() in ("1", "2", "3"):
                    rows.append([re.sub(r"\s+", " ", p[0]).strip(), tnem[gi] if gi < len(tnem) else "", int(p[1])])
        if len(rows) > 30:
            print(f"spokojnosť VšZP {y}: {len(rows)} nemocníc")
            return {"rok": y, "zdroj": VSZP_PAGE.format(y=y), "n": rows}
    print("spokojnosť VšZP: nenájdené, ponechávam uložené")
    return old


# --- 4. polohy nemocníc bez pracoviska z e-VÚC ---
def geo_rest(old_geo, prog, cache):
    siet = (json.loads((DATA / "nemocnice.json").read_text(encoding="utf-8")).get("siet") or {}).get("nemocnice") or []
    L = json.loads((DATA / "lekari.json").read_text(encoding="utf-8"))
    evuc_t = [toks(r[2].split(",")[-1] + " " + r[2]) for r in L.get("nemocnice", [])]
    out = dict(old_geo)
    for m in siet:
        if m["n"] in out:
            continue
        mt = toks(m["n"])
        if any(mt and len(mt & et) / len(mt) >= 0.75 for et in evuc_t):
            continue  # pracovisko z e-VÚC existuje (presné priradenie robí build_nemocnice_pages.py)
        name = re.sub(r",?\s*\b(a\.\s?s\.|s\.\s?r\.\s?o\.|n\.\s?o\.)", "", m["n"], flags=re.I).strip(" ,")
        g = geocode(f"{name}", cache)
        sid = (prog.get(m["n"]) or {}).get("sidlo", "")
        if not g and sid:
            g = geocode(sid.replace(",", " ").strip(), cache)
        if g:
            out[m["n"]] = {"g": g, "sidlo": sid}
    print(f"polohy nemocníc mimo e-VÚC: {len(out)}")
    return out


# --- 5. okolie: MHD a parkovanie (výrez OpenStreetMap z Geofabriku; Overpass býva preťažený) ---
PBF = "https://download.geofabrik.de/europe/slovakia-latest.osm.pbf"


def dist(a, b):
    dy = (a[0] - b[0]) * 111320
    dx = (a[1] - b[1]) * 111320 * math.cos(math.radians(a[0]))
    return math.hypot(dx, dy)


def osm_objects():
    import osmium
    import tempfile
    tmp = Path(tempfile.gettempdir()) / "sk.osm.pbf"
    for attempt in range(3):
        if tmp.exists():
            break
        try:
            req = urllib.request.Request(PBF, headers=UA)
            with urllib.request.urlopen(req, timeout=600) as r, open(str(tmp) + ".part", "wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
            Path(str(tmp) + ".part").rename(tmp)
        except Exception as e:  # noqa: BLE001
            print("  Geofabrik:", e)
            time.sleep(30)
    objs = []

    class H(osmium.SimpleHandler):
        def node(self, n):
            t = n.tags
            hw, rw, am = t.get("highway"), t.get("railway"), t.get("amenity")
            if hw == "bus_stop" or rw in ("tram_stop", "station", "halt") or am in ("parking", "hospital") or t.get("emergency") == "emergency_ward_entrance":
                objs.append((n.location.lat, n.location.lon, dict(t)))

        def way(self, w):
            if w.tags.get("amenity") not in ("parking", "hospital"):
                return
            try:
                ls = [(nd.location.lat, nd.location.lon) for nd in w.nodes if nd.location.valid()]
            except Exception:  # noqa: BLE001
                return
            if ls:
                objs.append((sum(x[0] for x in ls) / len(ls), sum(x[1] for x in ls) / len(ls), dict(w.tags)))

    H().apply_file(str(tmp), locations=True, idx="flex_mem")
    print(f"OSM: {len(objs)} zastávok, parkovísk a nemocníc")
    return objs


def okolie(old, pts):
    try:
        objs = osm_objects()
    except Exception as e:  # noqa: BLE001
        print("okolie: OSM výrez zlyhal, ostávajú uložené údaje:", e)
        return old
    grid = {}
    for o in objs:
        grid.setdefault((round(o[0], 2), round(o[1], 2)), []).append(o)
    out = {}
    for a, b in pts:
        near = [o for dy in (-0.01, 0, 0.01) for dx in (-0.01, 0, 0.01) for o in grid.get((round(a + dy, 2), round(b + dx, 2)), [])]
        stops, park = {}, []
        hosp, ent = None, None
        for la, lo, t in near:
            d = dist((a, b), (la, lo))
            if t.get("amenity") == "hospital":
                if d <= 350 and (hosp is None or d < hosp[0]):
                    hosp = (d, t)
                continue
            if t.get("emergency") == "emergency_ward_entrance":
                if d <= 600 and (ent is None or d < ent[0]):
                    ent = (d, la, lo)
                continue
            if t.get("amenity") == "parking":
                if d <= 400 and t.get("access") not in ("private", "no", "customers"):
                    park.append([round(d), t.get("fee", ""), t.get("access", ""), (t.get("name") or "")[:60]])
            elif d <= 450 and t.get("name"):
                kind = "vlak" if t.get("railway") in ("station", "halt") else ("električka" if t.get("railway") == "tram_stop" else "autobus")
                k = (t["name"], kind)
                if k not in stops or d < stops[k]:
                    stops[k] = d
        rec = {"mhd": sorted([[n, kd, round(d)] for (n, kd), d in stops.items()], key=lambda x: x[2])[:6],
               "park": sorted(park, key=lambda x: x[0])[:5]}
        if hosp:
            t = hosp[1]
            rec["osm"] = {k: v for k, v in {
                "tel": t.get("phone") or t.get("contact:phone") or "", "web": t.get("website") or t.get("contact:website") or "",
                "mail": t.get("email") or t.get("contact:email") or "", "wc": t.get("wheelchair", ""), "em": t.get("emergency", ""),
                "beds": t.get("beds", ""), "name": t.get("name", "")}.items() if v}
        if ent:
            rec["urg"] = [round(ent[1], 5), round(ent[2], 5)]
        out[f"{a:.4f},{b:.4f}"] = rec
    print(f"okolie: {len(out)} nemocníc, so zastávkou {sum(1 for v in out.values() if v['mhd'])}")
    return out


# --- 6. detail nemocnice v registri e-VÚC (kontakty, prevádzkovateľ, odborný zástupca, lôžka) ---
def evuc_details(old):
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_ambulancie as b
    from build_lekarne_reg import parse_detail
    L = json.loads((DATA / "lekari.json").read_text(encoding="utf-8"))
    out, n = dict(old), 0
    for r in L.get("nemocnice", []):
        if r[4] not in ("všeobecná nemocnica", "špecializovaná nemocnica"):
            continue
        pid = str(r[7])
        try:
            h = b.get(f"{b.H}/index.html?page_id={pid}")
        except Exception as e:  # noqa: BLE001
            print("  e-VÚC:", pid, e)
            continue
        d = parse_detail(h) if h else None
        if not d:
            continue
        t = b.txt(re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S))
        beds = re.findall(r"(\d{1,4})\s*(?:lôžok|lôžka|lôžko|postelí)", t)
        rec = {k: re.split(r"\s*Cenník", d.get(k))[0].strip() for k in ("tel", "mail", "web", "op", "ico", "oz") if d.get(k)}
        # formát detailu nemocnice: „Poisťovne: … Poskytovateľ: … IČO: … www… Telefón: …“
        i0 = t.find("Druh")
        body = t[i0:t.find("Podobné zariadenia", i0) if t.find("Podobné zariadenia", i0) > 0 else None]
        mp = re.search(r"Poisťovne:\s*(.+?)\s+(?:Poskytovateľ|Prevádzkovateľ)", body)
        if mp:
            rec["poist"] = [x.strip() for x in mp.group(1).split(",") if x.strip()][:5]
        mo = re.search(r"(?:Poskytovateľ|Prevádzkovateľ):\s*(.+?)\s+IČO", body)
        if mo:
            rec["op"] = mo.group(1).strip()
        tels = re.findall(r"(?:Telefón|Mobil):\s*(\+?[\d][\d /]{6,}\d)", body)
        if tels:
            rec["tel"] = ", ".join(dict.fromkeys(x.strip() for x in tels))[:80]
        mw = re.search(r"\b((?:https?://)?www\.[a-z0-9.-]+\.[a-z]{2,}[^\s]*)", body, re.I)
        if mw and not rec.get("web"):
            rec["web"] = mw.group(1)
        mm = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", body)
        if mm and not rec.get("mail"):
            rec["mail"] = mm.group(0).rstrip(".")
        mc = re.search(r'href="([^"]+)"[^>]*>[^<]*Cenník na prevzatie', h) or re.search(r'href="([^"]*cenn?ik[^"]*)"', h, re.I)
        if mc:
            rec["cennik"] = urllib.parse.urljoin(b.H + "/", mc.group(1).replace("&amp;", "&"))
        if beds:
            rec["beds_txt"] = beds[:40]
        if n == 0:
            rec["dbg"] = t[max(0, t.find("Druh")):][:2500]
        out[pid] = rec
        n += 1
    print(f"e-VÚC detaily nemocníc: {n}")
    return out


# --- 7. história rozhodnutí o sieti (zmeny úrovne a programov) ---
def history(old_hist, old_zm, prog):
    today = dt.date.today().isoformat()
    snap = {k: [v.get("uroven"), sorted(f"{p[0]}|{p[1]}" for p in v.get("prog", []))] for k, v in prog.items()}
    zm = list(old_zm)
    if old_hist:
        last = old_hist[max(old_hist)]
        for k, (u, ps) in snap.items():
            if k not in last:
                zm.append({"d": today, "n": k, "typ": "nová v sieti"})
                continue
            u0, ps0 = last[k]
            if u != u0 and u and u0:
                zm.append({"d": today, "n": k, "typ": "úroveň", "z": u0, "na": u})
            add = sorted(set(ps) - set(ps0))
            rem = sorted(set(ps0) - set(ps))
            if add or rem:
                zm.append({"d": today, "n": k, "typ": "programy", "plus": add[:20], "minus": rem[:20]})
        for k in last:
            if k not in snap:
                zm.append({"d": today, "n": k, "typ": "mimo siete"})
    hist = dict(old_hist)
    if not hist or hist[max(hist)] != snap:
        hist[today] = snap
    hist = dict(sorted(hist.items())[-24:])
    print(f"história siete: {len(hist)} stavov, zmien {len(zm)}")
    return hist, zm[-300:]


def main():
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    cache = old.get("cache", {})
    res = {"datum": dt.date.today().isoformat()}
    res["programy"] = programy(old.get("programy", {}))
    res["zzs"], res["vzzs"] = zzs(old, cache)
    res["zzs_zdroj"] = ZZS_PAGE
    res["spokojnost"] = spokojnost(old.get("spokojnost", {}))
    res["geo"] = geo_rest(old.get("geo", {}), res["programy"], cache)
    L = json.loads((DATA / "lekari.json").read_text(encoding="utf-8"))
    pts = [(r[0], r[1]) for r in L.get("nemocnice", []) if r[4] in ("všeobecná nemocnica", "špecializovaná nemocnica")]
    pts += [tuple(v["g"]) for v in res["geo"].values()]
    res["okolie"] = okolie(old.get("okolie", {}), pts)
    res["evuc"] = evuc_details(old.get("evuc", {}))
    res["hist"], res["zmeny"] = history(old.get("hist", {}), old.get("zmeny", []), res["programy"])
    res["cache"] = cache
    OUT.write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
