#!/usr/bin/env python3
"""Mesačný prehľad vyhľadávaní bez výsledku (KV `nf:RRRR-MM:<kde>:<výraz>`, zapisuje /api/nenajdene).

Pošle e-mail na kontakt@doplatkyliekov.sk (Brevo) s najčastejšími výrazmi za predchádzajúci mesiac (alebo
`--mesiac RRRR-MM`). Do logu GitHubu (verejného) vypíše len počty, nie samotné výrazy.
Premenné: CF_ACCOUNT_ID, CF_API_TOKEN, CF_KV_NAMESPACE_ID, BREVO_API_KEY.

  python3 scripts/nenajdene.py [--mesiac 2026-11]
"""
import collections
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request

ENV = os.environ
TO = ENV.get("MONITOR_TO", "kontakt@doplatkyliekov.sk")
KDE = {"uvod": "vyhľadávanie liekov", "pomocky": "zdravotnícke pomôcky", "dp": "dietetické potraviny", "mapa": "mapa"}


def cf(path):
    url = (f"https://api.cloudflare.com/client/v4/accounts/{ENV['CF_ACCOUNT_ID']}/storage/kv/namespaces/"
           f"{ENV['CF_KV_NAMESPACE_ID']}/{path}")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {ENV['CF_API_TOKEN']}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def main():
    if "--mesiac" in sys.argv:
        month = sys.argv[sys.argv.index("--mesiac") + 1]
        if not re.fullmatch(r"\d{4}-\d{2}", month):
            sys.exit("--mesiac čaká RRRR-MM")
    else:
        first = dt.date.today().replace(day=1)
        month = (first - dt.timedelta(days=1)).strftime("%Y-%m")
    counts, cursor = collections.Counter(), ""
    while True:
        q = f"keys?prefix={urllib.parse.quote(f'nf:{month}:')}&limit=1000" + (f"&cursor={urllib.parse.quote(cursor)}" if cursor else "")
        res = cf(q)
        for k in res.get("result", []):
            _, _, kde, term = k["name"].split(":", 3)
            counts[(kde, term)] += int((k.get("metadata") or {}).get("n") or 1)
        cursor = (res.get("result_info") or {}).get("cursor") or ""
        if not cursor:
            break
    # hodnotenia „Pomohla vám táto stránka?“ (fb:RRRR-MM:<kód>:<ano|nie>)
    fb, cursor = collections.Counter(), ""
    while True:
        q = f"keys?prefix={urllib.parse.quote(f'fb:{month}:')}&limit=1000" + (f"&cursor={urllib.parse.quote(cursor)}" if cursor else "")
        res = cf(q)
        for k in res.get("result", []):
            _, _, kod, v = k["name"].split(":", 3)
            fb[(kod, v)] += int((k.get("metadata") or {}).get("n") or 1)
        cursor = (res.get("result_info") or {}).get("cursor") or ""
        if not cursor:
            break
    names = {}
    full = os.path.join(os.path.dirname(__file__), "..", "data", "full.json")
    if os.path.exists(full):
        names = {x["kod"]: x["name"] for g in json.load(open(full, encoding="utf-8"))["groups"] for x in g["i"]}
    ano, nie = sum(n for (k, v), n in fb.items() if v == "ano"), sum(n for (k, v), n in fb.items() if v == "nie")
    print(f"::notice title=hodnotenie::{month}: pomohlo {ano}×, nepomohlo {nie}×")
    total = sum(counts.values())
    print(f"Hľadania bez výsledku za {month}: {len(counts)} rôznych výrazov, spolu {total}")
    print(f"::notice title=nenajdene::{month}: {len(counts)} výrazov, {total} hľadaní (výrazy idú len e-mailom)")
    key = ENV.get("BREVO_API_KEY")
    if (not counts and not fb) or not key:
        return
    rows = []
    hint = Napoveda()
    for kde in KDE:
        top = [(t, n) for (k, t), n in counts.most_common() if k == kde][:40]
        if top:
            rows.append(f"<h3>{KDE[kde]}</h3><table cellpadding='5' style='border-collapse:collapse;width:100%;color:#f2f5f7'>" + "".join(
                f"<tr><td>{html.escape(t)}</td><td align='right'>{n}×</td><td style='color:#9fb3ad'>{html.escape(hint(t))}</td></tr>"
                for t, n in top) + "</table>")
    body = (f"<p>Čo ľudia na doplatkyliekov.sk hľadali za {month} a nenašli ({len(counts)} rôznych výrazov, spolu {total}×). "
            "Výrazy sú anonymné, bez údajov o tom, kto hľadal. Pomôže doplniť preklepy, chýbajúce lieky alebo témy.</p>"
            "<p>Tretí stĺpec: čo web pre výraz ponúkne dnes (náhrada slova alebo téma z data/hladanie.json, pomôcky, potraviny) "
            "alebo najpodobnejší názov. „Chýba“ znamená kandidáta na doplnenie do data/hladanie.json.</p>" + "".join(rows))
    if fb:
        bad = sorted({k for k, v in fb}, key=lambda k: -fb[(k, "nie")])[:20]
        body += (f"<h3>Pomohla vám táto stránka? (stránky liekov)</h3><p>Áno {ano}×, nie {nie}×.</p>"
                 + ("<table cellpadding='5' style='border-collapse:collapse;width:100%;color:#f2f5f7'><tr><th align='left'>Liek</th><th>áno</th><th>nie</th></tr>" + "".join(
                     f"<tr><td>{html.escape(names.get(k, k))} ({k})</td><td align='right'>{fb[(k, 'ano')]}</td><td align='right'>{fb[(k, 'nie')]}</td></tr>"
                     for k in bad if fb[(k, "nie")]) + "</table>" if nie else ""))
    import mailstyle  # noqa: PLC0415  (scripts/ je v sys.path, skript sa spúšťa z koreňa repozitára cez python3 scripts/…)
    body = mailstyle.layout(f"Čo ľudia hľadali a nenašli ({month})", body.replace("<h3>", '<h3 style="margin:24px 0 8px;font-family:Consolas,monospace;'
                            'font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:#3df5b0">'), "Mesačný prehľad")
    payload = {"sender": {"name": "doplatkyliekov.sk", "email": "upozornenia@doplatkyliekov.sk"}, "to": [{"email": TO}],
               "subject": f"doplatkyliekov.sk: čo ľudia hľadali a nenašli, hodnotenia stránok ({month})", "htmlContent": body}
    req = urllib.request.Request("https://api.brevo.com/v3/smtp/email", data=json.dumps(payload).encode(),
                                 headers={"api-key": key, "Content-Type": "application/json", "Accept": "application/json"})
    urllib.request.urlopen(req, timeout=30)
    print("Prehľad odoslaný e-mailom.")


def phon(word):
    """Rovnaká zjednodušená výslovnosť ako phon() v site/hladaj.js."""
    import re  # noqa: PLC0415
    import unicodedata  # noqa: PLC0415
    w = "".join(c for c in unicodedata.normalize("NFD", word.lower()) if not unicodedata.combining(c))
    w = re.sub(r"[^a-z0-9]", "", w)
    if not w or w.isdigit():
        return w
    w = w.replace("ph", "f").replace("th", "t").replace("qu", "kv").replace("ch", "#")
    w = re.sub(r"[cq]", "k", w).replace("#", "ch").replace("x", "ks").replace("w", "v").replace("y", "i")
    w = re.sub(r"(.)\1+", r"\1", w)
    return re.sub(r"e$", "", w) if len(w) > 4 else w


class Napoveda:
    """Čo web pre výraz ponúkne dnes (rovnaké pravidlá ako prehliadač, scripts/build_hladanie.py) alebo najbližší názov."""

    def __init__(self):
        import difflib  # noqa: PLC0415
        import build_hladanie as bh  # noqa: PLC0415
        self.bh, self.difflib = bh, difflib
        root = os.path.join(os.path.dirname(__file__), "..", "data")

        def rd(name):
            path = os.path.join(root, name)
            return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None
        try:
            sys.path.insert(0, os.path.dirname(__file__))
            from build_pages import CONDITIONS  # noqa: PLC0415
        except Exception:  # noqa: BLE001
            CONDITIONS = ()
        self.h = bh.load(CONDITIONS)
        full, reg, zp, dp = rd("full.json"), rd("register.json"), rd("zp.json"), rd("dp.json")
        self.lieky = sorted({x["name"] for g in (full or {}).get("groups", []) for x in g["i"]})
        self.neh = sorted({x[0] + " " + x[2] for x in (reg or {}).get("neh", [])})
        self.ine = {"pomôcky": [g["name"] + " " + " ".join(x.get("n", "") for x in g["i"]) for g in (zp or {}).get("groups", [])],
                    "potraviny": [g["name"] + " " + " ".join(x.get("n", "") for x in g["i"]) for g in (dp or {}).get("groups", [])]}
        self.ph = {}  # zjednodušená výslovnosť slov názvov hradených liekov (ako hladaj.js) → názov
        for n in self.lieky:
            for w in self.bh.norm(n).split():
                p = phon(w)
                if len(p) >= 3 and p.isalpha():
                    self.ph.setdefault(p, n)
        self.slova = {}
        for n in self.lieky + self.neh:
            for w in self.bh.norm(n).split():
                if len(w) >= 4 and w.isalpha():
                    self.slova.setdefault(w, n)

    def _liek(self, words, names):
        bh = self.bh
        m = [n for n in names if all(w in bh.norm(n) for w in words)]
        return min(m, key=lambda n: (not bh.norm(n).startswith(words[0]), n)) if m else None

    def _preklep(self, t):
        """Približne ako fuzzy časť hladaj.js: prvé slovo hľadania v zjednodušenej výslovnosti, 1–2 preklepy."""
        w = phon(max(t.split(), key=len))
        if len(w) < 4:
            return None
        lim = 1 if len(w) <= 7 else 2
        for p, n in self.ph.items():
            if p.startswith(w):
                return n
        for p in self.difflib.get_close_matches(w, list(self.ph), n=5, cutoff=0.6):
            if min(self.bh.dist(w, p[:len(w)]), self.bh.dist(w, p)) <= lim:
                return self.ph[p]
        return None

    def __call__(self, term):
        bh, t = self.bh, self.bh.norm(term)
        if not t:
            return ""
        hit = self._liek(t.split(), self.lieky)
        if hit:
            return f"nájde liek: {hit}"
        if self._liek(t.split(), self.neh):
            return "nájde v nehradených liekoch"
        t2 = bh.rewrite(t, self.h["s"])
        hit = t2 != t and self._liek(t2.split(), self.lieky)
        if hit:
            return f"nájde liek: {hit} (cez „{t2}“)"
        hit = self._preklep(t)
        if hit:
            return f"nájde ako preklep: {hit}"
        for kde, texts in self.ine.items():
            words = [w for w in t2.split() if any(w in bh.norm(x) for x in texts)]
            if words and any(all(w in bh.norm(x) for w in words) for x in texts):
                return f"odkáže na {kde}"
        tem = bh.topics_for(t, self.h["t"], 1)
        if tem:
            return f"téma: {tem[0][0]}"
        w = max(t.split(), key=len)
        near = self.difflib.get_close_matches(w, list(self.slova), n=1, cutoff=0.7)
        return f"chýba – podobné: {self.slova[near[0]]}" if near else "chýba"


if __name__ == "__main__":
    main()
