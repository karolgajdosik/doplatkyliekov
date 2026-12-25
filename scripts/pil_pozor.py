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


# nadpis bez bodky, ktorý sa pri skladaní riadkov prilepil pred prvú vetu
NADPIS = re.compile(r"^[^.]{2,90}? a (?:jedlo|nápoje|alkohol)(?:(?:,| a) (?:jedlo|nápoje|alkohol))* (?=[A-ZÁČĎÉÍĽĹŇÓŔŠŤÚÝŽ])")
LAKT_NADPIS = re.compile(r"^([^.]{2,90}?\bobsahuj[eú] [^.]{0,60}?lakt[óo]z\w*(?: [^.A-ZÁČĎÉÍĽĹŇÓŔŠŤÚÝŽ]{0,60}?)?) (?=(?:Ak|Tento|Pacienti)\b)")


def vety(t):
    vs = [v.strip() for v in VETA.split(re.sub(r"\s+", " ", t)) if v.strip()]
    return [LAKT_NADPIS.sub(r"\1. ", NADPIS.sub("", v)) for v in vs]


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


# nadpisy, ktorými sa končí podkapitola časti 2
DALSI = (r"^(?:Vedenie|Tehotenstvo|Dojčenie|Plodnosť|Deti a dospievajúci|Iné lieky|Upozornenia a opatrenia|3\.\s|\d\.\s)|\bobsahuj[eú]\b"
         r"|^[^.]{2,90} a (?:jedlo|nápoje|alkohol)\b")
POMOCNA = re.compile(r"etanol|benzylalkohol|cetyl|stearyl|polyvinyl|\bmg\b|množstvo alkoholu|lanolín|závisl|zneužív|alkoholizm", re.I)
PITIE = re.compile(r"\bpi(?:ť|te|tie|tia|jete|júc)|nápoj|konzum|požív|požit|vypi|súčasn|spolu|účin|interag|vplyv|vyhýb|vyhnite|obmedz|nemá|opatrn|ovplyv|zvyš|zosil", re.I)


def soferovanie(s2):
    t = pod_nadpisom(riadky(s2), r"^\W*Vedenie (?:vozid|motor|dopravn|a obsluh)", DALSI)
    vs = [v for v in vety(t) if len(v) > 12]
    if not vs:
        return ""
    # kapitola niekedy pokračuje bez nadpisu pomocnými látkami
    out = []
    for v in vs:
        if re.search(r"\bobsahuje\b", v) and not re.search(r"vozid|stroj|závrat|únav", v):
            break
        out.append(v)
    return skrat(out)


def alkohol(s2, s3):
    t = pod_nadpisom(riadky(s2), r"\balkohol(?:om|u)?\s*$", DALSI)
    vs = [v for v in vety(t) if re.search(r"alkohol", v, re.I) and not POMOCNA.search(v)]
    if not vs:
        vs = [v for v in vety(s2) + vety(s3) if re.search(r"alkohol", v, re.I) and PITIE.search(v) and not POMOCNA.search(v)
              and 25 < len(v) < 300 and not re.search(r"\ba (?:jedlo|nápoje) ", v)]
    return skrat(vs[:3])


def jedna(vs, rx, zakaz=None):
    return next((v for v in vs if re.search(rx, v, re.I) and 15 < len(v) < 300 and not (zakaz and re.search(zakaz, v, re.I))), "")


def vyber(casti):
    s2, s3, s5 = casti
    out = {"s": soferovanie(s2), "a": alkohol(s2, s3),
           "l": jedna(vety(s2), r"lakt[óo]z", r"neobsahuje lakt|bez lakt"),
           "c": jedna(vety(s5), r"chladničk")}
    return {k: v for k, v in out.items() if v}


def uloz(cele):
    d = {k: v for k, v in ((k, vyber(c)) for k, c in cele.items()) if v}
    OUT.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    print("Pozor z letáka:", len(cele), "letákov,", {k: sum(1 for v in d.values() if k in v) for k in "salc"})


if __name__ == "__main__":
    uloz(json.load(gzip.open(sys.argv[1])))
