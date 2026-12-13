#!/usr/bin/env python3
"""Indikátory kvality ústavnej starostlivosti VšZP (časť B) → data/kvalita.json (ročne, workflow nemocnice-extra.yml).

Zdroj: https://www.vszp.sk/poskytovatelia/indikatory-kvality/indikatory-kvality.html – ZIP „B - indikátory PZS ústavná
zdravotná starostlivosť RRRR“ s tabuľkou XLSX: indikátor, kraj, typ nemocnice (UFN = univerzitné a fakultné, OST = ostatné),
IČO, názov a obec pracoviska, oddelenie (kód, odbornosť), stredná hodnota za typ nemocnice a úroveň 0 – 4.

Úrovne podľa nariadenia vlády č. 752/2004 Z. z. (pri úmrtnosti a ostatných ukazovateľoch, kde je nižšia hodnota lepšia):
0 = hodnota oddelenia nad strednou hodnotou + 2 štandardné odchýlky, 1 = medzi +1 a +2 odchýlkami, 2 = v pásme ± 1 odchýlka,
3 = medzi −1 a −2 odchýlkami, 4 = pod −2 odchýlkami. Vyššia úroveň = lepší výsledok.

Výstup (kompaktne): {"rok", "zdroj", "subor", "datum", "ind": {kód: názov}, "sh": {kód: {typ: stredná hodnota}},
                     "pzs": [{"ico", "n", "obec", "kraj", "typ", "o": [[odbornosť, kód oddelenia, {kód: úroveň}]]}]}
Pri chybe sa ponechá uložený súbor.

  python3 scripts/build_kvalita.py [--zip cesta.zip]
"""
import datetime as dt
import io
import json
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "kvalita.json"
PAGE = "https://www.vszp.sk/poskytovatelia/indikatory-kvality/indikatory-kvality.html"
ZIP = "https://www.vszp.sk/files/indikatory/{y}/b-indikatory-pzs-{y}.zip"
UA = {"User-Agent": "doplatkyliekov.sk (kontakt@doplatkyliekov.sk)"}
# kód indikátora bez ročníkovej predpony (2024: B101, 2025: B01) → jednotný kód a čitateľný názov
NAZVY = {
    "1.1": "Úmrtnosť celková", "1.2": "Úmrtnosť po perkutánnej koronárnej intervencii",
    "1.3": "Úmrtnosť po zlomenine stehennej kosti (nad 65 rokov)", "1.4": "Úmrtie na infarkt myokardu po neodkladnom prijatí (35 – 74 rokov)",
    "1.5": "Úmrtie na akútnu cievnu mozgovú príhodu", "1.6": "Úmrtie po náhrade bedrového kĺbu",
    "1.7": "Úmrtnosť po intervenčných výkonoch", "1.8": "Úmrtie po operačných výkonoch", "1.9": "Materská úmrtnosť",
    "1.10": "Úmrtnosť na jednotke intenzívnej starostlivosti", "1.11": "Podiel prekladov na JIS",
    "1.12": "Úmrtnosť na lôžkovom oddelení po preklade z JIS", "1.13": "Rehospitalizácia do 30 dní",
    "1.14": "Rehospitalizácia do 90 dní", "1.15": "Reoperácie", "1.16": "Rehospitalizácia pre zápal pľúc",
    "1.17": "Preležaniny (dekubity)", "1.18": "Nemocničné nákazy", "2.1": "Operovanosť",
}


# ukazovatele, pri ktorých vyššia ani nižšia hodnota sama osebe neznamená lepšiu starostlivosť – nezobrazujeme
SMER_NEJASNY = {"1.11", "2.1"}


def fetch(url, binary=True):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        b = r.read()
    return b if binary else b.decode("utf-8", "replace")


def latest():
    """Najnovší ročník B-indikátorov: odkazy zo stránky VšZP, inak odhad adresy podľa roka."""
    try:
        h = fetch(PAGE, binary=False)
        ys = sorted({int(y) for y in re.findall(r"/files/indikatory/(\d{4})/b-indikatory-pzs-\1\.zip", h)}, reverse=True)
    except Exception as e:  # noqa: BLE001
        print(f"stránka VšZP: {e}")
        ys = []
    if not ys:
        y0 = dt.date.today().year
        ys = [y0, y0 - 1, y0 - 2]
    for y in ys:
        try:
            b = fetch(ZIP.format(y=y))
        except Exception as e:  # noqa: BLE001
            print(f"{y}: {e}")
            continue
        if b[:2] == b"PK":
            return y, ZIP.format(y=y), b
    return None, None, None


def parse(blob):
    import openpyxl
    z = zipfile.ZipFile(io.BytesIO(blob))
    name = next(n for n in z.namelist() if n.lower().endswith(".xlsx"))
    wb = openpyxl.load_workbook(io.BytesIO(z.read(name)), read_only=True)
    rows = list(wb.worksheets[0].iter_rows(values_only=True))
    head = [str(c or "").strip().upper() for c in rows[0]]

    def col(*keys):
        return next(i for i, h in enumerate(head) if any(k in h for k in keys))
    ci = {"kod": col("KÓD INDIK"), "popis": col("POPIS"), "kraj": col("KRAJ"), "typ": col("TYP"), "ico": col("IČO"),
          "n": col("NÁZOV"), "obec": col("OBEC"), "odd": col("KÓD ODD"), "odb": col("ODBORNOS"), "sh": col("STREDN"), "lvl": col("ÚROVE")}
    ind, sh, pzs = {}, {}, {}
    for r in rows[1:]:
        if not r or not r[ci["kod"]] or not r[ci["ico"]]:  # časť riadkov (podiel prekladov na JIS) je bez pracoviska
            continue
        m = re.match(r"B\.(\d+\.\d+)\.", str(r[ci["popis"]] or ""))
        lv = re.search(r"(\d)", str(r[ci["lvl"]] or ""))
        if not m or not lv:
            continue
        k = m.group(1)
        if k in SMER_NEJASNY:
            continue
        ind[k] = NAZVY.get(k, str(r[ci["popis"]]).split(". ", 1)[-1].capitalize())
        typ = str(r[ci["typ"]] or "").strip()
        try:
            sh.setdefault(k, {})[typ] = round(float(r[ci["sh"]]), 5)
        except (TypeError, ValueError):
            pass
        ico = str(r[ci["ico"]] or "").strip().zfill(8)
        obec = re.sub(r"\s+", " ", str(r[ci["obec"]] or "")).strip()
        key = (ico, obec)
        p = pzs.setdefault(key, {"ico": ico, "n": re.sub(r"\s+", " ", str(r[ci["n"]] or "")).strip(), "obec": obec,
                                 "kraj": str(r[ci["kraj"]] or "").strip(), "typ": typ, "_o": {}})
        od = str(r[ci["odd"]] or "").strip()
        o = p["_o"].setdefault(od, [re.sub(r"\s+", " ", str(r[ci["odb"]] or "")).strip(), od, {}])
        o[2][k] = int(lv.group(1))
    out = []
    for p in pzs.values():
        p["o"] = sorted(p.pop("_o").values(), key=lambda x: (x[0], x[1]))
        out.append(p)
    out.sort(key=lambda p: (p["kraj"], p["n"], p["obec"]))
    return ind, sh, out, name


def main():
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    if "--zip" in sys.argv:
        f = Path(sys.argv[sys.argv.index("--zip") + 1])
        m = re.search(r"(20\d\d)", f.name)
        y, url, blob = (int(m.group(1)) if m else None), ZIP.format(y=m.group(1) if m else ""), f.read_bytes()
    else:
        y, url, blob = latest()
    if not blob:
        print("indikátory kvality: nestiahnuté, ponechávam uložené")
        return
    if old.get("zdroj") == url and "--zip" not in sys.argv and "--force" not in sys.argv:
        print(f"indikátory kvality {y}: bez zmeny")
        return
    try:
        ind, sh, pzs, name = parse(blob)
    except Exception as e:  # noqa: BLE001
        print(f"indikátory kvality: chyba {e}, ponechávam uložené")
        return
    if len(pzs) < 40:
        print(f"indikátory kvality: podozrivo málo pracovísk ({len(pzs)}), ponechávam uložené")
        return
    res = {"rok": y, "zdroj": url, "stranka": PAGE, "subor": name, "datum": dt.date.today().isoformat(),
           "ind": dict(sorted(ind.items(), key=lambda kv: [int(x) for x in kv[0].split(".")])), "sh": sh, "pzs": pzs}
    OUT.write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"indikátory kvality {y}: {len(pzs)} pracovísk, {sum(len(p['o']) for p in pzs)} oddelení, {len(ind)} indikátorov")


if __name__ == "__main__":
    main()
