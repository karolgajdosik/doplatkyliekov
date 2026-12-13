# Automatizácia: zlučovanie, nasadenie a opravy chýb

Jednotný štandard pre všetky weby vlastníka (mestovcislach, tipovacky, doplatkyliekov,
faktickapoznamka, vsetko-sk). Súbor je vo všetkých piatich repozitároch rovnaký – pri zmene
ho uprav všade. Platí pre ľudí, Claude vo vláknach projektu aj pre automatických agentov.

## Zásada

Vlastník nechce čakať ani schvaľovať. Každá zmena ide cez pull request do `main` a **zlúči sa
sama, keď prejdú kontroly**. Zlúčenie = nasadenie na produkciu.

## Ako to funguje

| Krok | Kto | Súbor |
| --- | --- | --- |
| Kontrola každého PR (build, testy) | GitHub Actions | `kontrola-pr.yml` (vsetko-sk: `validate.yml`) |
| Zlúčenie PR so zelenými kontrolami (squash) | GitHub Actions | `auto-merge.yml` + `.github/automatizacia/zlucovanie.py` |
| Nasadenie po zlúčení | Cloudflare Pages / deploy workflow | po zlúčení robotom ho `zlucovanie.py` spustí sám |
| Zlyhaný plánovaný zber alebo kontrola → issue + oprava cez Claude + PR | GitHub Actions | `oprava-chyb.yml` |
| Aktualizácie závislostí (mesačne, zoskupené) | Dependabot | `dependabot.yml` |
| Dátové commity zberov | GitHub Actions | idú priamo do `main` (bez PR), tak ako doteraz |

PR sa zlúči automaticky, keď:
- nie je draft a nemá štítok `nezlucovat`,
- je z vetvy tohto repozitára (nie z forku),
- nemá nevyriešenú žiadosť o zmeny,
- nemá konflikty s `main`,
- všetky kontroly na poslednom commite skončili zelene a je medzi nimi povinná kontrola
  (`kontrola`, vo vsetko-sk `verify`).

**vsetko-sk zatiaľ ostáva pri svojom prísnejšom zlučovaní** (`auto-merge.yml` s GitHub Script):
PR, ktoré menia `.github/`, `scripts/`, `tests/`, `functions/`, `package.json`, `astro.config.mjs`,
`public/_redirects`, `public/_headers` alebo wrangler konfiguráciu, sa nezlučujú automaticky a hlava PR
musí obsahovať aktuálny `main`. Zjednotenie s ostatnými webmi čaká na rozhodnutie vlastníka.

Výnimka: PR, ktorý mení `.github/workflows/`, robot tokenom GITHUB_TOKEN zlúčiť nesmie
(obmedzenie GitHubu). Dostane štítok `zlucit-rucne` a zlúči ho Claude vo vlákne. Ak je nastavený
secret `AUTOMERGE_TOKEN`, zlúčia sa automaticky aj tieto PR.

## Pravidlá pre Claude a agentov

1. Nikdy nepushuj priamo do `main` (okrem automatických dátových commitov zo zberových workflowov).
2. Otvor PR ako **ready for review** (nie draft) – po zelených kontrolách sa zlúči a nasadí sám.
   Neschvaľuj ho a nečakaj na vlastníka. Ak máš právo zlúčiť sám, môžeš (squash), výsledok je rovnaký.
3. **Na súhlas vlastníka čaká len:** mazanie dát alebo prepisovanie histórie, zmeny týkajúce sa
   GDPR a osobných údajov a nové, nezadané veľké zmeny vzhľadu. Takýto PR otvor ako draft alebo
   so štítkom `nezlucovat` a napíš vlastníkovi.
4. Opravy chýb (padajúci zber, chyby z kontrol, chyby webu) a zmeny, ktoré vlastník zadal,
   zlučuj bez pýtania.
5. Testy ani kontroly nikdy nevypínaj ani neobchádzaj, aby PR prešiel.
6. Po zlúčení over nasadenie (kontrola „Cloudflare Pages“ alebo deploy workflow na zlučovacom
   commite v `main` skončí `success`) a že zmena je naozaj vidieť na webe. Až potom ohlás hotovo.
7. Keď kontrola PR zlyhá, oprav príčinu v tom istom PR a pushni znova.

## Automatická oprava chýb

Keď zlyhá plánovaný workflow na `main`, `oprava-chyb.yml`:
- založí alebo doplní issue „Automatická oprava: <workflow>“ (štítok `automaticka-oprava`),
- ak je v repozitári secret `CLAUDE_CODE_OAUTH_TOKEN` (alebo `ANTHROPIC_API_KEY`), spustí Claude,
  ktorý nájde príčinu, opraví ju a otvorí PR – ten sa po zelených kontrolách zlúči sám,
- pri dočasnom výpadku zdroja nič nemení, len to napíše do issue,
- pokus o opravu toho istého workflowu najviac raz za 20 hodín,
- keď workflow znova prejde, issue zavrie.

## Ochrana `main` na GitHube

- vsetko-sk: ruleset „Ochrana main“ vyžaduje PR a kontrolu `verify`, zakazuje zmazanie vetvy a force-push.
- mestovcislach, doplatkyliekov, faktickapoznamka: zbery dát komitujú priamo do `main`, preto sa PR
  nevyžaduje rulesetom, ale týmto pravidlom. Odporúčaný ruleset zakazuje len zmazanie vetvy a force-push
  (nastavuje ho vlastník v Settings → Rules, agent cez API nemôže).
- tipovacky je súkromný repozitár na bezplatnom pláne, GitHub v ňom pravidlá vetiev neponúka.
