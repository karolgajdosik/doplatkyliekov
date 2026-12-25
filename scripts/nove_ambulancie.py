"""Nové ambulancie v registroch krajov → data/nove_ambulancie.json (rozdiel dvoch týždenných zoznamov lekari.json).

Za novú sa považuje ambulancia, ktorej identifikátor je vyšší než všetky v minulom zozname kraja (register ich
prideľuje postupne) a na rovnakej adrese predtým nebola ambulancia s rovnakou odbornosťou (inak ide len o nový zápis tej istej).
Kraj, ktorý v minulom zozname chýbal, sa vynechá. Mená lekárov sa zámerne neukladajú, len odbornosť a adresa.
Riadok: [dátum zistenia, odbornosť, okres, mesto, adresa, lat, lon, page_id, kraj]
"""
import datetime as dt
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
OUT = DATA / "nove_ambulancie.json"
DNI = 365


def mesto(adresa):
    m = re.search(r"\d{3}\s?\d{2}\s+(.+)$", adresa or "")
    return re.sub(r"\s+\d+$", "", m.group(1).strip()) if m else ""


def okres(kraj, obec, lat, lon, mapa):
    m = mapa.get(kraj) or {}
    obec = re.sub(r"\s*[-–]\s*", "-", obec)
    v = m.get(obec) or m.get(re.split(r"\s*[-–,]\s*", obec)[0])
    if isinstance(v, list):  # viac obcí s rovnakým názvom v kraji → najbližšia
        v = min(v, key=lambda x: (x[1] - lat) ** 2 + (x[2] - lon) ** 2)[0]
    return v or ""


def porovnaj(old, new, mapa):
    if not old.get("lekari"):
        return []
    top = {}  # najvyšší identifikátor v každom kraji minulého zoznamu
    for r in old["lekari"]:
        top[r[6]] = max(top.get(r[6], 0), r[7])
    odb = lambda d, r: d["odbory"][r[4]] if 0 <= r[4] < len(d["odbory"]) else ""
    known = {(r[3], odb(old, r)) for r in old["lekari"]}
    out = []
    for r in new["lekari"]:
        o = odb(new, r)
        if r[6] not in top or r[7] <= top[r[6]] or not o or (r[3], o) in known:
            continue
        m = mesto(r[3])
        out.append([new["datum"], o, okres(r[6], m, r[0], r[1], mapa), m, r[3], round(r[0], 4), round(r[1], 4), r[7], r[6]])
    return out


def aktualizuj(old, new, out=OUT):
    mapa = json.loads((DATA / "obec_okres.json").read_text(encoding="utf-8"))["kraje"]
    prev = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"od": old.get("datum", ""), "zaznamy": []}
    zive = {r[7] for r in new["lekari"]}
    cut = (dt.date.fromisoformat(new["datum"]) - dt.timedelta(days=DNI)).isoformat()
    z = [r for r in prev["zaznamy"] if r[7] in zive and r[0] >= cut]
    have = {r[7] for r in z}
    pribudlo = [r for r in porovnaj(old, new, mapa) if r[7] not in have]
    z = sorted(z + pribudlo, key=lambda r: (r[0], r[7]), reverse=True)
    out.write_text(json.dumps({"od": max(prev["od"], cut), "datum": new["datum"], "zaznamy": z}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"nové ambulancie: {len(pribudlo)} pribudlo, spolu {len(z)}")
    return pribudlo
