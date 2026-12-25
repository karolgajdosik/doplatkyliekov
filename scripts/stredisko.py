#!/usr/bin/env python3
"""Počty odberateľov a hľadania bez výsledku pre súkromné riadiace stredisko.

Repozitár je verejný, preto sa výsledok ukladá len zašifrovaný (scripts/stredisko.pem je verejná polovica kľúča) a do logu idú
iba počty. Kľúče v KV obsahujú e-mailové adresy; tie sa len spočítajú a nikam sa nezapisujú.
Premenné: CF_ACCOUNT_ID, CF_API_TOKEN, CF_KV_NAMESPACE_ID.

  python3 scripts/stredisko.py stredisko.cms
"""
import collections
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

CERTIFIKAT = os.path.join(os.path.dirname(__file__), "stredisko.pem")
FAKTICKA = "1021f266cc084725846f34ca7716d352"  # KV odberov faktickapoznamka.sk (wrangler.jsonc), rovnaký účet Cloudflare
ODBERY = {"doplatky": {"e-mail": "sub:", "prehliadač": "push:", "pripomienky": "rem:"}, "fakticka": {"e-mail": "e:", "prehliadač": "p:"}}


def kluce(priestor, predpona):
    """Všetky kľúče s predponou (Cloudflare ich vracia po tisíc)."""
    out, kurzor = [], ""
    while True:
        q = urllib.parse.urlencode({"prefix": predpona, "limit": 1000, **({"cursor": kurzor} if kurzor else {})})
        req = urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID'].strip()}/storage/kv/namespaces/{priestor}/keys?{q}",
                                     headers={"Authorization": f"Bearer {os.environ['CF_API_TOKEN'].strip()}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read())
        out += d.get("result") or []
        kurzor = (d.get("result_info") or {}).get("cursor") or ""
        if not kurzor:
            return out


def pocet_potvrdenych(polozky):
    """Nepotvrdený odber má v KV dátum vypršania, potvrdený nie."""
    return sum("expiration" not in k for k in polozky)


def pocet(k):
    return int((k.get("metadata") or {}).get("n") or 1)


def hladania(polozky):
    """nf:RRRR-MM:<kde>:<výraz> → [[výraz, kde, počet]]. Adresa alebo telefón napísaný omylom do hľadania sa vynechá."""
    c = collections.Counter()
    for k in polozky:
        casti = k["name"].split(":", 3)
        if len(casti) == 4 and casti[3]:
            c[(casti[3], casti[2])] += pocet(k)
    ukaz = [[v, kde, n] for (v, kde), n in c.items() if "@" not in v and not re.search(r"\d{6}", re.sub(r"[\s/-]", "", v))]
    return sorted(ukaz, key=lambda r: (-r[2], r[0]))[:30], [len(c), sum(c.values())]


def zbierka(teraz):
    priestor, mesiac = os.environ["CF_KV_NAMESPACE_ID"].strip(), teraz.strftime("%Y-%m")
    out = {"vygenerovane": teraz.strftime("%Y-%m-%dT%H:%M:%SZ"), "mesiac": mesiac, "odberatelia": {}, "hodnotenia": {}}
    for web, druhy in ODBERY.items():
        try:
            out["odberatelia"][web] = {n: pocet_potvrdenych(kluce(priestor if web == "doplatky" else FAKTICKA, p)) for n, p in druhy.items()}
        except urllib.error.HTTPError as e:
            print(f"::warning::Odberatelia {web} sa nedali spočítať: HTTP {e.code}")
    out["nenajdene"], out["nenajdene_spolu"] = hladania(kluce(priestor, f"nf:{mesiac}:"))
    for k in kluce(priestor, f"fb:{mesiac}:"):
        v = k["name"].rsplit(":", 1)[-1]
        out["hodnotenia"][v] = out["hodnotenia"].get(v, 0) + pocet(k)
    return out


def main():
    d = zbierka(dt.datetime.now(dt.timezone.utc))
    r = subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", CERTIFIKAT],
                       input=json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode(), capture_output=True, check=True)
    with open(sys.argv[1], "wb") as f:
        f.write(r.stdout)
    print(f"Weby s odberateľmi: {len(d['odberatelia'])}, výrazov bez výsledku: {d['nenajdene_spolu'][0]}")


if __name__ == "__main__":
    main()
