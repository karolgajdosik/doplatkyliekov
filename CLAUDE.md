# doplatkyliekov.sk – pokyny pre Claude (aj pre automatických agentov)

Vyhľadávač lacnejších liekov a doplatkov podľa úradného zoznamu MZ SR. Odpovedaj a píš po slovensky.

**Zlučovanie, nasadenie a opravy chýb:** riaď sa jednotným štandardom v [`.github/AUTOMATIZACIA.md`](.github/AUTOMATIZACIA.md) (PR so zelenými kontrolami sa zlučujú a nasadzujú automaticky). Pri rozpore má prednosť.

## Technika
- Dáta: `scripts/build_*.py` → `data/`; stránky: `python3 scripts/build_pages.py` → `site/` (rovnaký príkaz spúšťa Cloudflare Pages po každom pushe do `main`).
- Zbery dát bežia v GitHub Actions (`.github/workflows/`) a komitujú priamo do `main`.
- Workery Cloudflare: `workers/` (nasadzujú `worker.yml` a `email-worker.yml`).
- Nočný test živého webu: `tests/e2e.mjs` a `tests/lighthouse.mjs` (`testy.yml`), strážca webu `monitor.yml`.

## Pred PR
```bash
python -m compileall -q scripts
python3 scripts/build_pages.py
```

## Pravidlá
- Údaje o liekoch a cenách len z úradných zdrojov (MZ SR, ŠÚKL, poisťovne); neúplné dáta nezverejňuj, nahlás to.
- Žiadne osobné údaje používateľov v repozitári ani v logoch; kľúče len v secrets.
- Testy nikdy nevypínaj ani neobchádzaj.
