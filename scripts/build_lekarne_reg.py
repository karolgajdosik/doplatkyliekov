#!/usr/bin/env python3
"""Lekárne a výdajne zdravotníckych pomôcok z registrov samosprávnych krajov (e-VÚC) → data/lekarne_reg.json.

Zoznam (kraj → okres → zariadenia) dáva názov, druh, identifikátor, adresu a zatvorené dni.
Detail dáva súradnice, telefón, e-mail, prevádzkovateľa s IČO a prevádzkový čas na celý týždeň;
detaily sa sťahujú postupne (nové a staršie ako 45 dní), uložené ostávajú v data/lekarne_reg.json.
Košický kraj e-VÚC nepoužíva, preto chýba.

  python3 scripts/build_lekarne_reg.py [--budget 100] [--kraj zsk]
"""
import datetime as dt
import json
import re
import time

import build_ambulancie as b

REG = b.DATA / "lekarne_reg.json"
DNI = ["Pondelok", "Utorok", "Streda", "Štvrtok", "Piatok", "Sobota", "Nedeľa"]
LABELS = ["Druh:", "Identifikátor:", "Miesto prevádzkovania:", "Telefón:", "Mobil:", "Fax:", "Email:", "E-mail:", "Web:", "Webová stránka:",
          "Prevádzkovateľ:", "IČO:", "Odborný zástupca:", "Prevádzkový čas", "Lekárenská pohotovosť", "Cenník", "Mapa", "Podobné"] + [d + ":" for d in DNI]
REFRESH_DAYS = 45


def parse_detail(h):
    if not h:
        return None
    g = re.search(r"maps\.google\.com/\?q=(4[789]\.\d+),(1[6-9]\.\d+|2[0-2]\.\d+)", h)
    t = b.txt(re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S))
    i0 = t.find("Druh:")
    t = t[i0:] if i0 >= 0 else t
    pos = sorted((m.start(), lab) for lab in LABELS for m in re.finditer(re.escape(lab), t))

    def val(lab):
        for k, (p, l) in enumerate(pos):
            if l == lab:
                end = pos[k + 1][0] if k + 1 < len(pos) else len(t)
                return t[p + len(lab):end].strip(" ,;")
        return ""
    hod = [re.sub(r"\s*-\s*", "-", val(d + ":")) for d in DNI]
    return {
        "g": [round(float(g.group(1)), 5), round(float(g.group(2)), 5)] if g else 0,
        "tel": val("Telefón:") or val("Mobil:"), "mail": val("Email:") or val("E-mail:"), "web": val("Web:") or val("Webová stránka:"),
        "op": val("Prevádzkovateľ:"), "ico": re.sub(r"\D", "", val("IČO:"))[:8], "oz": val("Odborný zástupca:"),
        "hod": hod if any(hod) else [],
        "od": (re.search(r"platnosť od:\s*(\d{1,2}\.\d{1,2}\.\d{4})", t) or [None, ""])[1],
    }


def main():
    old = json.loads(REG.read_text(encoding="utf-8")) if REG.exists() else {}
    cache = old.get("lekarne", {})
    today = dt.date.today()
    rows, done = [], []
    for kraj, (amb_id, _) in b.KRAJE.items():
        if b.ONLY and kraj not in b.ONLY:
            continue
        _, h = b.okresy_url(f"{b.H}/{kraj}/zdravotnictvo/ambulantne-zdravotnicke-zariadenia.html?page_id={amb_id}")
        u = next((v for k, v in b.menu(h, kraj).items() if k.startswith("lekarne-a-vydajne")), None)
        if not u:
            print(f"{kraj}: v menu nie sú lekárne")
            continue
        kr = []
        for ou, _ in b.okresy_url(u)[0]:
            kr += b.rows(ou)
        for x in kr:
            x["k"] = kraj
        print(f"{kraj}: {len(kr)} lekární a výdajní")
        if len(kr) < 50:
            print(f"  {kraj}: podozrivo málo, ponechávam uložené")
            continue
        rows += kr
        done.append(kraj)
    seen, R = set(), []
    for x in rows:
        x["p"] = b.pid(x["u"])
        if x["p"] not in seen:
            seen.add(x["p"])
            R.append(x)
    stale = (today - dt.timedelta(days=REFRESH_DAYS)).isoformat()
    todo = sorted([x for x in R if cache.get(x["p"], {}).get("t", "") < stale], key=lambda x: cache.get(x["p"], {}).get("t", ""))
    print(f"zariadení {len(R)}, detailov na stiahnutie {len(todo)}")
    t0 = time.time()
    for k, x in enumerate(todo):
        if b.BUDGET and time.time() - b.T_START > b.BUDGET:
            print(f"  časový limit: {k} detailov, zvyšok v ďalšom behu")
            break
        d = parse_detail(b.get(x["u"]))
        if d:
            cache[x["p"]] = {**cache.get(x["p"], {}), **d, "t": today.isoformat()}
        if k % 200 == 199:
            print(f"  {k + 1} detailov, {time.time() - t0:.0f} s")
    out = {}
    for x in R:
        c = cache.get(x["p"], {})
        out[x["p"]] = {**c, "n": x["n"], "a": x["a"], "d": x["druh"] or x["o"], "id": x["id"], "k": x["k"], "u": x["u"],
                       "abs": [[b.iso(o), b.iso(d)] for o, d in x["abs"] if b.iso(d) >= today.isoformat()]}
    for p, v in cache.items():  # kraje, ktoré sa nepodarilo stiahnuť, ponecháme z minula
        if p not in out and v.get("k") not in done and "n" in v:
            out[p] = v
    res = {"datum": today.isoformat(), "zdroj": "registre zdravotníckych zariadení samosprávnych krajov (e-VÚC)", "chyba": "Košický kraj",
           "lekarne": dict(sorted(out.items()))}
    REG.write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    sg = sum(1 for v in out.values() if v.get("g"))
    print(f"lekarne_reg.json: {len(out)} zariadení, so súradnicami {sg}, s týždenným časom {sum(1 for v in out.values() if v.get('hod'))}, "
          f"{b.n_req} požiadaviek")


if __name__ == "__main__":
    main()
