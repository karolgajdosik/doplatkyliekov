#!/usr/bin/env python3
"""Pomoc pri vyhľadávaní bez výsledku → site/hladanie.json.

Zdroj: ručne udržiavaný data/hladanie.json (náhrady slov, témy webu) + ochorenia z CONDITIONS v build_pages.py.
Klient (templates/index.html, site/pomocky.js) súbor načíta až vtedy, keď hľadanie nič nenájde:
  s: {začiatok slova: hľadaný kmeň} – „pásiky“ → „prúž…“, „paralen“ → „paracetamol“;
  t: [[názov, adresa, [kľúčové slová]]] – odkazy „Možno hľadáte“ (začiatky slov bez diakritiky).
Rovnaké pravidlá používa scripts/nenajdene.py, aby mesačný e-mail ukázal, ktoré výrazy už web nájde.
"""
import json
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def norm(s):
    s = unicodedata.normalize("NFD", str(s or "").lower())
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).split())


def load(conditions=()):
    src = json.loads((ROOT / "data" / "hladanie.json").read_text(encoding="utf-8"))
    syn = {norm(k): norm(v) for k, v in src["slova"].items()}
    topics = [[t["t"], t["u"], [norm(k) + (" " if k.endswith(" ") else "") for k in t["k"]]] for t in src["temy"]]
    extra = src.get("ochorenia", {})
    for slug, name, title, *_ in conditions:
        kw = {norm(name)} | {norm(k) + (" " if k.endswith(" ") else "") for k in extra.get(slug, [])}
        topics.append([title, f"/choroby/{slug}/", sorted(kw)])
    return {"s": syn, "t": topics}


def build_hladanie(ctx):
    data = load(ctx.get("CONDITIONS", ()))
    (ctx["SITE"] / "hladanie.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(data["t"])


# --- rovnaké pravidlá ako v prehliadači (templates/index.html: hlPrepis, hlTemy) ---
def rewrite(term, syn):
    t = " " + norm(term) + " "
    for k in sorted((k for k in syn if " " in k), key=len, reverse=True):
        t = t.replace(" " + k + " ", " " + syn[k] + " ")
    words = []
    for w in t.split():
        best = max((k for k in syn if " " not in k and w.startswith(k)), key=len, default=None)
        words.append(syn[best] if best else w)
    return " ".join(words)


def dist(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def kw_match(t, k, fuzzy=False):
    """t = normalizovaný výraz, k = kľúčové slovo (začiatok slova, prípadne s medzerou na konci = celé slovo)."""
    kk = k.strip()
    if not fuzzy:
        if " " + k in " " + t + " ":
            return True
        # „pohot“ → pohotovosť (slovo je začiatkom kľúčového slova)
        return " " not in kk and any(len(w) >= 4 and kk.startswith(w) for w in t.split())
    # preklep („pohotovst“), len keď presná zhoda nič nenašla
    return len(kk) >= 5 and " " not in k and any(len(w) >= 5 and dist(w[:len(kk)], kk) <= 1 for w in t.split())


def topics_for(term, topics, limit=3):
    t = norm(term)
    for fuzzy in (False, True):
        hit = [x for x in topics if any(kw_match(t, k, fuzzy) for k in x[2])]
        if hit:
            return hit[:limit]
    return []


if __name__ == "__main__":
    import sys
    d = load()
    for q in sys.argv[1:]:
        print(q, "→", rewrite(q, d["s"]), [x[0] for x in topics_for(q, d["t"])])
