#!/usr/bin/env python3
"""Testy pravidiel automatického zlučovania (bez siete, GitHub API je podvrhnuté).

    python3 .github/automatizacia/test_zlucovanie.py
"""
from __future__ import annotations

import copy
import os
import sys
from pathlib import Path

os.environ.setdefault("GITHUB_REPOSITORY", "karolgajdosik/web")
os.environ["POVINNE_KONTROLY"] = "kontrola"
os.environ["MA_PAT"] = "false"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import zlucovanie as z  # noqa: E402

z.time.sleep = lambda _s: None
REPO = z.REPO


def zaklad() -> dict:
    return {
        "pr": {"number": 7, "title": "Oprava", "draft": False, "labels": [], "changed_files": 1,
               "base": {"ref": "main"}, "head": {"sha": "abc", "repo": {"full_name": REPO}},
               "mergeable": True, "mergeable_state": "clean"},
        "reviews": [],
        "files": [{"filename": "src/index.astro"}],
        "checks": [{"id": 1, "name": "kontrola", "status": "completed", "conclusion": "success",
                    "app": {"slug": "github-actions"}}],
        "status": {"total_count": 0, "state": "pending"},
    }


def spusti(stav: dict, ma_pat: bool = False) -> tuple[bool, list]:
    volania: list = []
    zlucene = []

    def gh(*args, vstup=None, ticho=False):
        cesta = args[0]
        volania.append(args)
        if cesta.endswith("/merge"):
            zlucene.append(args)
            return {"merged": True}
        if "/reviews" in cesta:
            return stav["reviews"]
        if "/files" in cesta:
            return stav["files"]
        if "/check-runs" in cesta:
            return {"check_runs": stav["checks"]}
        if cesta.endswith("/status"):
            return stav["status"]
        if cesta == f"repos/{REPO}/pulls/7":
            return stav["pr"]
        return {}

    z.gh = gh
    z.MA_PAT = ma_pat
    z.spracuj(copy.deepcopy(stav["pr"]))
    return bool(zlucene), volania


def zmen(**kw) -> dict:
    s = zaklad()
    for k, v in kw.items():
        if k in s["pr"]:
            s["pr"][k] = v
        else:
            s[k] = v
    return s


def test_pravidla() -> None:
    ok, volania = spusti(zaklad())
    assert ok, "zelený PR sa má zlúčiť"
    merge = next(v for v in volania if v[0].endswith("/merge"))
    assert "merge_method=squash" in merge and "sha=abc" in merge, merge

    pripady = {
        "draft": zmen(draft=True),
        "štítok nezlucovat": zmen(labels=[{"name": "nezlucovat"}]),
        "fork": zmen(head={"sha": "abc", "repo": {"full_name": "cudzi/web"}}),
        "iný cieľ": zmen(base={"ref": "dev"}),
        "žiadosť o zmeny": zmen(reviews=[{"state": "CHANGES_REQUESTED", "user": {"login": "karol"}}]),
        "konflikt": zmen(mergeable=False),
        "neznáma zlúčiteľnosť": zmen(mergeable=None),
        "kontrola beží": zmen(checks=[{"id": 1, "name": "kontrola", "status": "in_progress", "conclusion": None, "app": {}}]),
        "kontrola zlyhala": zmen(checks=[{"id": 1, "name": "kontrola", "status": "completed", "conclusion": "failure", "app": {}}]),
        "chýba povinná": zmen(checks=[{"id": 1, "name": "iná", "status": "completed", "conclusion": "success", "app": {}}]),
        "Cloudflare beží": zmen(checks=zaklad()["checks"] + [{"id": 2, "name": "Cloudflare Pages", "status": "in_progress", "conclusion": None, "app": {"slug": "cloudflare-workers-and-pages"}}]),
        "commit status zlyhal": zmen(status={"total_count": 1, "state": "failure"}),
        "neúplný zoznam súborov": zmen(changed_files=2),
        "zmena workflowu bez PAT": zmen(files=[{"filename": ".github/workflows/x.yml"}]),
        "presun z workflowov bez PAT": zmen(files=[{"filename": "docs/x.yml", "previous_filename": ".github/workflows/x.yml"}]),
    }
    for nazov, stav in pripady.items():
        ok, _ = spusti(stav)
        assert not ok, f"nemalo sa zlúčiť: {nazov}"

    # neskoršie schválenie ruší žiadosť o zmeny
    ok, _ = spusti(zmen(reviews=[{"state": "CHANGES_REQUESTED", "user": {"login": "karol"}},
                                 {"state": "APPROVED", "user": {"login": "karol"}}]))
    assert ok
    # opakovaná kontrola: platí posledný beh
    ok, _ = spusti(zmen(checks=[{"id": 1, "name": "kontrola", "status": "completed", "conclusion": "failure", "app": {}},
                                {"id": 5, "name": "kontrola", "status": "completed", "conclusion": "success", "app": {}}]))
    assert ok
    # s AUTOMERGE_TOKEN sa zlúčia aj zmeny workflowov
    ok, _ = spusti(zmen(files=[{"filename": ".github/workflows/x.yml"}]), ma_pat=True)
    assert ok
    # zmena workflowu bez PAT dostane štítok zlucit-rucne
    _, volania = spusti(zmen(files=[{"filename": ".github/workflows/x.yml"}]))
    assert any("labels[]=zlucit-rucne" in v for v in volania)


def test_filtre_ciest() -> None:
    assert z.sedi("README.md", ["**.md"]) and z.sedi("a/b.md", ["**.md"])
    assert z.sedi("data/a/b.json", ["data/**"]) and not z.sedi("src/a", ["data/**"])
    assert z.sedi("x.py", ["**/x.py"]) and z.sedi("a/b/x.py", ["**/x.py"])
    assert not z.sedi("src/a/b.js", ["src/*.js"])
    assert not z.sedi("data/a.json", ["data/**", "!data/a.json"])


if __name__ == "__main__":
    test_pravidla()
    test_filtre_ciest()
    print("OK: pravidlá automatického zlučovania")
