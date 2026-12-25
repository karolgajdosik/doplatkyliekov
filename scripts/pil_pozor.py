"""Doslovné vety z príbalových letákov: šoférovanie, alkohol, laktóza a chladnička → data/pil_pozor.json.

Nič sa neprepisuje ani nehodnotí: vyberú sa celé vety tak, ako sú v letáku. Keď sa časť v letáku nenájde,
kľúč chýba a stránka napíše, že treba pozrieť celý leták (nie, že je to bezpečné).
Volá sa z build_pil.py; samostatne sa dá spustiť nad uloženými textami (artefakt „pil-texty“ workflowu mesacne.yml):
  python3 scripts/pil_pozor.py pil_texty.json.gz
"""
import gzip
import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "pil_pozor.json"
MAX = 420  # najviac znakov citátu (celé vety)
VETA = re.compile(r"(?<=[.!?])\s+(?=[A-ZÁČĎÉÍĽĹŇÓŔŠŤÚÝŽ•●–-])")
STOP = re.compile(r"\bobsahuj[eú]\b|^\s*3\.\s|^\s*(?:Ak máte (?:akékoľvek )?ďalšie otázky|Deti a dospievajúci)", re.I)


def riadky(t):
    return [re.sub(r"\s+", " ", x).strip() for x in t.split("\n")]


def vety(t):
    return [v.strip() for v in VETA.split(re.sub(r"\s+", " ", t)) if v.strip()]


def skrat(vs):
    out = ""
    for v in vs:
        if out and len(out) + len(v) + 1 > MAX:
            break
        out = f"{out} {v}".strip()
    return out


def pod_nadpisom(r, nadpis, koniec):
    """Text pod nadpisom (samostatný riadok) po ďalší nadpis."""
    for i, x in enumerate(r):
        if len(x) < 140 and re.search(nadpis, x, re.I):
            out = []
            for y in r[i + 1:]:
                if y and re.search(koniec, y, re.I) and len(y) < 140:
                    break
                out.append(y)
                if sum(map(len, out)) > 1500:
                    break
            return " ".join(out).strip()
    return ""


def vyber(casti):
    s2, s3, s5 = casti
    return {}


def uloz(cele):
    d = {k: v for k, v in ((k, vyber(c)) for k, c in cele.items()) if v}
    OUT.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    print("Pozor z letáka:", len(cele), "letákov,", {k: sum(1 for v in d.values() if k in v) for k in "salc"})


if __name__ == "__main__":
    uloz(json.load(gzip.open(sys.argv[1])))
