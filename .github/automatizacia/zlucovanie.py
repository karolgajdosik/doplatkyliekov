#!/usr/bin/env python3
"""Automatické zlučovanie PR – jednotný štandard pre všetky Karolove weby.

Zlúči (squash) každý otvorený PR do `main`, ktorý:
  * nie je draft, nemá štítok `nezlucovat` a jeho vetva je v tomto repozitári,
  * nemá nevyriešenú žiadosť o zmeny (changes requested),
  * nemá konflikty (GitHub potvrdil mergeable = true),
  * má všetky kontroly dokončené a zelené (success / skipped / neutral)
    a medzi nimi aj povinné kontroly z premennej POVINNE_KONTROLY.

Zlučuje sa tokenom GITHUB_TOKEN, ak nie je nastavený secret AUTOMERGE_TOKEN.
GITHUB_TOKEN nesmie meniť workflowy, takže PR so zmenou v .github/workflows/
dostane štítok `zlucit-rucne` (zlúči ho Claude vo vlákne alebo Karol).
Push tokenom GITHUB_TOKEN nespúšťa workflowy „on: push“, preto skript po zlúčení
sám spustí (workflow_dispatch) tie push-workflowy, ktorých filter ciest zmena spĺňa.

Používa len štandardnú knižnicu Pythonu, PyYAML (je na runneroch GitHubu) a príkaz `gh`.
"""
from __future__ import annotations

import fnmatch
import glob
import json
import os
import re
import subprocess
import sys
import time

REPO = os.environ["GITHUB_REPOSITORY"]
BASE = os.environ.get("ZAKLADNA_VETVA", "main")
POVINNE = [k.strip() for k in os.environ.get("POVINNE_KONTROLY", "").split(",") if k.strip()]
VLASTNY_JOB = os.environ.get("VLASTNY_JOB", "zlucenie")
MA_PAT = os.environ.get("MA_PAT") == "true"
STOP_STITKY = {"nezlucovat", "do-not-merge", "wip"}
ZELENE = {"success", "skipped", "neutral"}


def gh(*args: str, vstup: str | None = None, ticho: bool = False) -> object:
    r = subprocess.run(["gh", "api", *args], input=vstup, capture_output=True, text=True)
    if r.returncode != 0:
        if ticho:
            return None
        raise RuntimeError(f"gh api {' '.join(args)}: {r.stderr.strip() or r.stdout.strip()}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def strankuj(cesta: str, kluc: str | None = None) -> list:
    out, page = [], 1
    while True:
        sep = "&" if "?" in cesta else "?"
        data = gh(f"{cesta}{sep}per_page=100&page={page}")
        polozky = data[kluc] if kluc else data
        out.extend(polozky)
        if len(polozky) < 100:
            return out
        page += 1


def info(msg: str) -> None:
    print(msg, flush=True)


def varovanie(msg: str) -> None:
    print(f"::warning::{msg}", flush=True)


# ---------- filtre ciest ako v GitHub Actions ----------
def glob_na_regex(vzor: str) -> re.Pattern:
    i, out = 0, ""
    while i < len(vzor):
        c = vzor[i]
        if vzor.startswith("**", i):
            out += ".*"
            i += 2
            if i < len(vzor) and vzor[i] == "/":
                out = out[:-2] + "(?:.*/)?"
                i += 1
            continue
        out += {"*": "[^/]*", "?": "[^/]"}.get(c, re.escape(c))
        i += 1
    return re.compile(out + r"\Z")


def sedi(subor: str, vzory: list[str]) -> bool:
    vysledok = False
    for v in vzory:
        neg = v.startswith("!")
        if glob_na_regex(v[1:] if neg else v).match(subor):
            vysledok = not neg
    return vysledok


def push_workflowy_na_spustenie(zmenene: list[str]) -> list[str]:
    import yaml  # PyYAML je predinštalovaný na runneroch GitHubu

    vybrane = []
    for f in sorted(glob.glob(".github/workflows/*.y*ml")):
        try:
            d = yaml.safe_load(open(f, encoding="utf-8")) or {}
        except Exception as e:  # noqa: BLE001
            varovanie(f"{f}: nedá sa prečítať ({e})")
            continue
        on = d.get("on", d.get(True))
        if isinstance(on, str):
            on = {on: None}
        if isinstance(on, list):
            on = {k: None for k in on}
        if not isinstance(on, dict) or "push" not in on or "workflow_dispatch" not in on:
            continue
        wd = on.get("workflow_dispatch") or {}
        if any((v or {}).get("required") and "default" not in (v or {}) for v in (wd.get("inputs") or {}).values()):
            continue
        push = on.get("push") or {}
        vetvy = push.get("branches")
        if vetvy and not any(fnmatch.fnmatch(BASE, b) for b in vetvy):
            continue
        if push.get("branches-ignore") and any(fnmatch.fnmatch(BASE, b) for b in push["branches-ignore"]):
            continue
        if "paths" in push:
            if not any(sedi(s, push["paths"]) for s in zmenene):
                continue
        elif "paths-ignore" in push:
            if all(sedi(s, push["paths-ignore"]) for s in zmenene):
                continue
        vybrane.append(os.path.basename(f))
    return vybrane


# ---------- kontrola PR ----------
def kontroly_zelene(sha: str) -> tuple[bool, str]:
    behy = strankuj(f"repos/{REPO}/commits/{sha}/check-runs", "check_runs")
    posledne: dict[tuple, dict] = {}
    for b in behy:
        if b["name"] == VLASTNY_JOB:
            continue
        k = (b["name"], (b.get("app") or {}).get("slug"))
        if k not in posledne or b["id"] > posledne[k]["id"]:
            posledne[k] = b
    for (meno, app), b in posledne.items():
        if b["status"] != "completed":
            return False, f"kontrola „{meno}“ ešte beží"
        if b["conclusion"] not in ZELENE:
            return False, f"kontrola „{meno}“ skončila {b['conclusion']}"
    stav = gh(f"repos/{REPO}/commits/{sha}/status")
    if stav and stav.get("total_count", 0) > 0 and stav.get("state") != "success":
        return False, f"commit status je {stav.get('state')}"
    hotove = {m for (m, _), b in posledne.items() if b["conclusion"] == "success"}
    chybaju = [p for p in POVINNE if p not in hotove]
    if chybaju:
        return False, "chýba úspešná povinná kontrola: " + ", ".join(chybaju)
    if not posledne:
        return False, "PR nemá žiadne kontroly"
    return True, "ok"


def ziadost_o_zmeny(cislo: int) -> bool:
    rozhodnutia = {}
    for r in strankuj(f"repos/{REPO}/pulls/{cislo}/reviews"):
        login = (r.get("user") or {}).get("login")
        if r["state"] == "CHANGES_REQUESTED" and not login:
            return True
        if login and r["state"] in ("CHANGES_REQUESTED", "APPROVED", "DISMISSED"):
            rozhodnutia[login] = r["state"]
    return "CHANGES_REQUESTED" in rozhodnutia.values()


def oznac_rucne(pr: dict) -> None:
    stitky = {s["name"] for s in pr["labels"]}
    if "zlucit-rucne" in stitky:
        return
    gh(f"repos/{REPO}/labels", "-f", "name=zlucit-rucne", "-f", "color=d93f0b",
       "-f", "description=Automatické zlučovanie nemôže meniť workflowy", ticho=True)
    gh(f"repos/{REPO}/issues/{pr['number']}/labels", "-f", "labels[]=zlucit-rucne", ticho=True)
    gh(f"repos/{REPO}/issues/{pr['number']}/comments", "-f",
       "body=Kontroly sú zelené, ale PR mení `.github/workflows/` a token GITHUB_TOKEN také zmeny zlúčiť nesmie. "
       "Zlúči ho Claude vo vlákne alebo vlastník. (Po nastavení secretu `AUTOMERGE_TOKEN` sa zlúčia aj tieto PR.)",
       ticho=True)


def spracuj(pr: dict) -> list[str] | None:
    n = pr["number"]
    if pr["draft"]:
        return info(f"#{n}: draft – preskakujem")
    if pr["base"]["ref"] != BASE:
        return info(f"#{n}: cieľ nie je {BASE}")
    if (pr["head"].get("repo") or {}).get("full_name") != REPO:
        return info(f"#{n}: vetva z forku – nezlučujem")
    stitky = {s["name"].lower() for s in pr["labels"]}
    if stitky & STOP_STITKY:
        return info(f"#{n}: štítok {stitky & STOP_STITKY} – nezlučujem")
    if ziadost_o_zmeny(n):
        return info(f"#{n}: žiadosť o zmeny – nezlučujem")

    detail = pr
    for _ in range(6):
        detail = gh(f"repos/{REPO}/pulls/{n}")
        if detail.get("mergeable") is not None:
            break
        time.sleep(5)
    if detail.get("mergeable") is not True:
        return info(f"#{n}: GitHub nepotvrdil zlúčenie bez konfliktov ({detail.get('mergeable_state')})")

    sha = detail["head"]["sha"]
    ok, dovod = kontroly_zelene(sha)
    if not ok:
        return info(f"#{n}: {dovod}")

    subory = strankuj(f"repos/{REPO}/pulls/{n}/files")
    if len(subory) != detail["changed_files"]:
        return varovanie(f"#{n}: nedá sa overiť celý zoznam zmenených súborov")
    zmenene = sorted({s["filename"] for s in subory} | {s.get("previous_filename") for s in subory if s.get("previous_filename")})
    if not MA_PAT and any(s.startswith(".github/workflows/") for s in zmenene):
        info(f"#{n}: mení workflowy – treba zlúčiť ručne")
        oznac_rucne(detail)
        return None

    try:
        gh(f"repos/{REPO}/pulls/{n}/merge", "-X", "PUT", "-f", "merge_method=squash", "-f", f"sha={sha}",
           "-f", f"commit_title={detail['title']} (#{n})")
    except RuntimeError as e:
        return varovanie(f"#{n}: nezlúčené – {e}")
    info(f"#{n}: zlúčené ✔ ({detail['title']})")
    return zmenene


def main() -> int:
    prs = strankuj(f"repos/{REPO}/pulls?state=open&base={BASE}")
    if not prs:
        info("Žiadne otvorené PR.")
    zmenene_spolu: set[str] = set()
    for pr in sorted(prs, key=lambda p: p["number"]):
        try:
            z = spracuj(pr)
        except Exception as e:  # noqa: BLE001 – jeden PR nesmie zastaviť ostatné
            varovanie(f"#{pr['number']}: chyba – {e}")
            continue
        if z:
            zmenene_spolu.update(z)
    if zmenene_spolu and not MA_PAT:
        for wf in push_workflowy_na_spustenie(sorted(zmenene_spolu)):
            r = subprocess.run(["gh", "api", "-X", "POST", f"repos/{REPO}/actions/workflows/{wf}/dispatches",
                                "-f", f"ref={BASE}"], capture_output=True, text=True)
            if r.returncode == 0:
                info(f"spustený workflow {wf} (náhrada za push do {BASE})")
            else:
                varovanie(f"{wf}: spustenie zlyhalo – {r.stderr.strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
