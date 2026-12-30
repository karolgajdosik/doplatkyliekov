"""Stránka lieku (od 30. 12. 2026): doplatok ako stĺpce mincí na prvej obrazovke, zvyšok v záložkách.

Stĺpce sú hotové v HTML a CSS; site/liek.js ich po načítaní nahradí 3D verziou (site/scena.js, three.js).
Bez JavaScriptu sú stĺpce aj všetky časti stránky viditeľné pod sebou. Poradie určuje len výška doplatku.
"""
import html

STLPCOV = 5
# najmenší dielik, pri ktorom najvyšší stĺpec nemá viac ako MAX_KS kusov: mince do 2 €, potom bankovky
MAX_KS = 26
DIELIKY = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500]

SK = {
    "aria": "Doplatky ako stĺpce mincí. Vyberte liek.", "aria1": "Cena lieku ako stĺpce mincí",
    "minca": "1 minca = {}", "banka": "1 bankovka = {}", "cent": "{} centov", "eur": "{} €",
    "najviac": "doplatíte najviac", "min": "Najnižší doplatok", "rovnaka": "rovnaká látka a balenie", "poist": "Zaplatí poisťovňa", "zceny": "z ceny {}",
    "vy": "Vy", "p": "Poisťovňa", "open": "Otvoriť stránku lieku", "z": "Zobrazených {a} z {b} liekov, všetky sú v porovnaní.",
    "rozdiel": "Rozdiel <b>{}</b> na jednom balení. O zámene rozhoduje lekár alebo lekárnik.", "naj": "Tento liek má v skupine najnižší doplatok.",
    "jeden": "V zozname nie je iný liek s rovnakou látkou, silou a balením.", "nic": "Všetky lieky v tejto skupine sú bez doplatku.", "rovnako": "Všetky lieky v tejto skupine majú rovnaký doplatok.",
}


def _dielik(m):
    return next((d for d in DIELIKY if m / d <= MAX_KS), DIELIKY[-1])


def _vyber(items, p):
    """Najviac STLPCOV liekov: najlacnejší, otvorený, najdrahší a rovnomerne medzi nimi (poradie podľa doplatku)."""
    n = len(items)
    if n <= STLPCOV:
        return list(items)
    me = next(i for i, x in enumerate(items) if x is p)
    keep = {0, me, n - 1}
    for k in range(1, STLPCOV - 1):
        if len(keep) < STLPCOV:
            keep.add(round(k * (n - 1) / (STLPCOV - 1)))
    k = 1
    while len(keep) < STLPCOV:
        keep.add(k)
        k += 1
    return [items[i] for i in sorted(keep)]


def hlava(p, items, cheapest, eur, tlacidla, upo="", T=SK, base="/liek/"):
    """Stĺpce mincí + karta s doplatkom. upo = HTML s krátkymi upozorneniami (výpadok, zmena od nového mesiaca)."""
    esc = html.escape
    top = max([x["dop"] or 0 for x in items] + [0])
    ine = len(items) > 1 and top > 0
    if ine:
        vyb = _vyber(items, p)
        d = _dielik(top)
        low = cheapest["dop"]
        cols = "".join(
            f'<button type="button" class="mn-b{" min" if x["dop"] == low else ""}{" me" if x is p else ""}" aria-pressed="{"true" if x is p else "false"}" '
            f'style="--n:{(k := _kusov(x["dop"], d))}" data-n="{k}" data-name="{esc(x["name"])}" data-dop="{esc(eur(x["dop"]))}" data-roz="{esc(eur(x["dop"] - low))}"'
            + ("" if x is p else f' data-href="{base}{esc(x["slug"])}/"')
            + f'><b>{eur(x["dop"])}</b><i class="mn-box"></i><i class="mn-k"></i><span class="sr-only">{esc(x["name"])}</span></button>' for x in vyb)
        zvysok = f' {T["z"].format(a=len(vyb), b=len(items))}' if len(vyb) < len(items) else ""
    else:
        d = _dielik(max(p["uzp"] or 0, p["dop"] or 0))
        cols = "".join(f'<span class="mn-b{c}" style="--n:{(k := _kusov(v, d))}" data-n="{k}"><b><small>{esc(t)}</small> {eur(v)}</b><i class="mn-k"></i></span>'
                       for t, v, c in ((T["p"], p["uzp"] or 0, ""), (T["vy"], p["dop"] or 0, " me")))
        zvysok = ""
    cele = f"{d:g}" if d >= 1 else str(round(d * 100))
    leg = (T["banka"] if d >= 5 else T["minca"]).format((T["eur"] if d >= 1 else T["cent"]).format(cele))
    saving = (p["dop"] - cheapest["dop"]) if cheapest and p["dop"] is not None else 0
    if ine:
        vpravo = f'<div><span>{T["min"]}</span><b class="min">{eur(cheapest["dop"])}</b><small>{T["rovnaka"]}</small></div>'
        veta = T["rozdiel"].replace("<b>", "<b data-lk-r>").format(eur(saving)) if saving > 0.005 else T["naj"] if items[-1]["dop"] - cheapest["dop"] > 0.005 else T["rovnako"]
    else:
        vpravo = f'<div><span>{T["poist"]}</span><b class="ine">{eur(p["uzp"])}</b><small>{T["zceny"].format(eur(p["konc"]))}</small></div>'
        veta = T["nic"] if len(items) > 1 else T["jeden"]
    return f"""
  <section class="lk">
    <figure class="mn{" bank" if d >= 5 else ""}" data-j="{d:g}">
      <div class="mn-st" role="group" aria-label="{esc(T["aria"] if ine else T["aria1"])}">{cols}</div>
      <figcaption>{leg}.{zvysok}</figcaption>
    </figure>
    <div class="lk-karta">
      <div aria-live="polite"><span data-lk-n>{esc(p["name"]).replace("/", "/<wbr>")}</span><b data-lk-d{' class="min"' if ine and saving <= 0.005 else ''}>{eur(p["dop"])}</b><small>{T["najviac"]}</small> <a data-lk-a href="#" hidden>{T["open"]}</a></div>
      {vpravo}
      <p data-lk-p>{veta}</p>
      {upo}
    </div>
    <div class="lk-tl">{tlacidla}</div>
  </section>"""


def latka(skupiny, eur, T=SK):
    """Stránka látky: rovnaké stĺpce ako pri lieku, s výberom sily a balenia. Ostatné skupiny zloží site/liek.js zo zoznamu pod nimi."""
    esc = html.escape
    sk = [(f, its) for f, its in skupiny if its]
    if not sk:
        return ""
    # na úvod skupina s najväčším výberom, pri zhode s väčším rozdielom
    vi = max(range(len(sk)), key=lambda i: (len(sk[i][1]), sk[i][1][-1]["dop"] - sk[i][1][0]["dop"]))
    its = sk[vi][1]
    lo, hi = its[0], its[-1]
    vyb, d, low = _vyber(its, hi), _dielik(hi["dop"]), lo["dop"]
    cols = "".join(
        f'<button type="button" class="mn-b{" min" if x["dop"] == low else ""}{" me" if x is hi else ""}" aria-pressed="{"true" if x is hi else "false"}" '
        f'style="--n:{(k := _kusov(x["dop"], d))}" data-n="{k}" data-name="{esc(x["name"])}" data-dop="{esc(eur(x["dop"]))}" data-roz="{esc(eur(x["dop"] - low))}" '
        f'data-href="/liek/{esc(x["slug"])}/"><b>{eur(x["dop"])}</b><i class="mn-box"></i><i class="mn-k"></i><span class="sr-only">{esc(x["name"])}</span></button>' for x in vyb)
    leg = (T["banka"] if d >= 5 else T["minca"]).format((T["eur"] if d >= 1 else T["cent"]).format(f"{d:g}" if d >= 1 else str(round(d * 100)))) + "."
    if hi["dop"] <= 0:
        leg = "Všetky lieky v tejto skupine sú bez doplatku."
    if len(vyb) < len(its):
        leg += " " + f"Zobrazených {len(vyb)} z {len(its)} liekov, všetky sú v zozname nižšie."
    volby = "".join(f'<option value="{i}"{" selected" if i == vi else ""}>{esc(f)}</option>' for i, (f, _) in enumerate(sk))
    sel = f'<label class="lat-s" hidden><span>Sila a balenie</span><select id="lat-s">{volby}</select></label>' if len(sk) > 1 else f'<p class="lat-s"><span>Sila a balenie</span> {esc(sk[0][0])}</p>'
    return f"""
  <section class="lk lat">
    <figure class="mn{" bank" if d >= 5 else ""}" data-j="{d:g}">
      <div class="mn-st" role="group" aria-label="{esc(T["aria"])}">{cols}</div>
      <figcaption>{leg}</figcaption>
    </figure>
    <div class="lk-karta">
      {sel}
      <div aria-live="polite"><span data-lk-n>{esc(hi["name"]).replace("/", "/<wbr>")}</span><b data-lk-d{' class="min"' if hi["dop"] == low else ""}>{eur(hi["dop"])}</b><small>{T["najviac"]}</small> <a data-lk-a href="/liek/{esc(hi["slug"])}/">{T["open"]}</a></div>
      <div><span>{T["min"]}</span><b class="min" data-lk-min>{eur(low)}</b><small>{T["rovnaka"]}</small></div>
      <p data-lk-p{" hidden" if hi["dop"] - low < 0.005 else ""}>{T["rozdiel"].replace("<b>", "<b data-lk-r>").format(eur(hi["dop"] - low))}</p>
      <p data-lk-0{"" if hi["dop"] - low < 0.005 else " hidden"}>Toto je najnižší doplatok v skupine. O zámene rozhoduje lekár alebo lekárnik.</p>
    </div>
  </section>"""


def _kusov(v, d):
    return max(1, round(v / d)) if v and v > 0 else 0


def skratka(titulok, text):
    """Upozornenie do karty: nadpis hneď, podrobnosti po ťuknutí."""
    return f'<details class="lk-upo"><summary>{titulok}</summary><p>{text}</p></details>'


def zalozky(casti, aria="Časti stránky"):
    """casti: [(id, názov, HTML)]; prázdne vynechá. Všetko ostáva v HTML, skryje sa až s JavaScriptom."""
    casti = [c for c in casti if c[2].strip()]
    tabs = "".join(f'<button type="button" role="tab" id="t-{i}" aria-controls="p-{i}" aria-selected="{"true" if n == 0 else "false"}"{"" if n == 0 else " tabindex=-1"}>{html.escape(t)}</button>'
                   for n, (i, t, _) in enumerate(casti))
    panely = "".join(f'\n  <div class="lk-panel{" on" if n == 0 else ""}" id="p-{i}" role="tabpanel" aria-labelledby="t-{i}">{b}\n  </div>' for n, (i, _, b) in enumerate(casti))
    return f"""
  <div class="lk-tabs" role="tablist" aria-label="{html.escape(aria)}">{tabs}</div>
  <script>document.documentElement.classList.add('lk-js')</script>{panely}"""


SKRIPTY = '<script src="/scena.js" data-three="/vendor/three-r128.min.js" defer></script><script src="/liek.js" defer></script>'

CSS = """
.wrap:has(.lk){max-width:1000px}
.wrap:has(.lk) main{gap:16px}.lk-h{padding:4px 0 0!important}.lk-panel{margin-bottom:12px}.lk-h .page-h1{font-size:clamp(32px,5.4vw,54px);line-height:1.08}.lk-h .page-sub{margin-top:6px}.lk-h .page-sub small{color:var(--muted);font-size:16px}
.lk{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);grid-template-rows:auto 1fr;gap:14px 28px;align-items:start;margin:0 0 12px}
.mn{margin:0;grid-row:1/3;position:relative}
.mn canvas{position:absolute;inset:0 0 auto 0;width:100%;height:360px;pointer-events:none;-webkit-mask:linear-gradient(90deg,transparent,#000 9%,#000 91%,transparent);mask:linear-gradient(90deg,transparent,#000 9%,#000 91%,transparent)}
.mn-st{position:relative;height:360px;display:flex;justify-content:center;align-items:flex-end;gap:10px;border-bottom:1px solid var(--line)}
.mn.d3 .mn-st{display:block;border-color:transparent}
.mn figcaption{color:var(--muted);font-size:15px;line-height:1.4;text-align:center;padding-top:10px}
.mn-b{position:relative;flex:1 1 0;max-width:92px;min-width:0;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;font:inherit;color:var(--ink);background:none;border:0;padding:0;border-radius:12px}
button.mn-b{cursor:pointer}.mn-b:focus-visible{outline:3px solid var(--violet);outline-offset:2px}
.mn-b b{font-family:var(--font-display);font-weight:600;font-size:17px;line-height:1.25;white-space:nowrap;margin-bottom:8px}.mn-b b small{display:block;font:500 14px/1.2 var(--font-body);color:var(--muted);text-align:center}
.mn-b.me b{color:var(--save)}.mn-b.min b{color:var(--accent)}.mn-b[aria-pressed=true] b{text-decoration:underline;text-decoration-thickness:2px;text-underline-offset:5px}
.mn-k{display:block;width:84%;height:calc(var(--n)*9px);border-radius:7px;background:repeating-linear-gradient(0deg,#8a5f18 0 1.5px,#e2b04d 1.5px 7px,#c8923a 7px 9px)}
.bank .mn-k{border-radius:2px;background:repeating-linear-gradient(0deg,#5d6a61 0 1.5px,#dfe6e1 1.5px 7px,#a9b3ab 7px 9px)}
.mn-box{display:block;width:78%;height:42px;border-radius:4px;border-top:12px solid var(--violet);background:#eef2f6;box-shadow:inset 0 0 0 1px rgba(10,15,28,.14)}.mn-b.me .mn-box{border-color:#ffb547}.mn-b.min .mn-box{border-color:#1fc88b}
.mn.d3 .mn-b{position:absolute;top:0;translate:-50% 0;max-width:none;justify-content:flex-start}.mn.d3 .mn-b i{display:none}
.mn.d3 .mn-b b{padding:2px 8px;margin:0;border-radius:8px;background:color-mix(in srgb,var(--bg) 74%,transparent)}
.lk-karta{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px 18px;padding:20px 22px;border-radius:22px;background:var(--surface);border:1px solid var(--line);font-size:16px;color:var(--muted)}
.lk-karta>div{display:grid;align-content:start;grid-template-rows:auto auto auto}
.lk-karta span{line-height:1.35;align-self:end;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.lk-karta div>b{font:600 clamp(30px,4.4vw,42px)/1.12 var(--font-display);letter-spacing:-.03em;color:var(--save);white-space:nowrap}.lk-karta div>b.min{color:var(--accent)}.lk-karta div>b.ine{color:var(--ink)}
.lk-karta small{font-size:15px;line-height:1.35}.lk-karta div>a{font-size:16px;font-weight:600;min-height:32px;display:inline-flex;align-items:center}
.lk-karta>p{grid-column:1/-1;margin:6px 0 0;padding-top:12px;border-top:1px solid var(--line);color:var(--ink);line-height:1.45}
.lk-upo{grid-column:1/-1;color:var(--ink);border-radius:12px;background:color-mix(in srgb,var(--save) 12%,transparent)}.lk-upo summary{cursor:pointer;padding:10px 14px;font-weight:600;line-height:1.35}.lk-upo p{margin:0;padding:0 14px 12px;line-height:1.5}
.lk-tl{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:10px}.lk-tl>*{justify-content:center;min-height:52px;border-radius:14px!important;text-align:center;font-size:17px!important;line-height:1.2;padding:8px 12px!important}
.lk-tabs{display:none;border-bottom:1px solid var(--line-strong);margin-bottom:20px}.lk-js .lk-tabs{display:flex}
.lk-tabs button{flex:1 1 auto;min-height:52px;padding:0 6px;font:inherit;font-size:17px;font-weight:600;color:var(--muted);background:none;border:0;border-bottom:3px solid transparent;margin-bottom:-1px;cursor:pointer}
.lk-tabs button:hover{color:var(--ink)}.lk-tabs [aria-selected=true]{color:var(--ink);border-color:var(--accent)}
.lk-js .lk-panel:not(.on){display:none}.lk-panel>*+*{margin-top:22px}.lk-panel>:first-child{margin-top:0}
.lk-panel .drug3d{max-width:320px}
.lat{margin-bottom:0}@media(min-width:760px){.lat .lk-karta{grid-row:1/3}}.lat-s{grid-column:1/-1;display:grid;gap:6px;margin:0!important;padding:0 0 12px!important;border:0!important;border-bottom:1px solid var(--line)!important;font-size:18px;font-weight:600;color:var(--ink)}.lat-s[hidden]{display:none}.lat-s span{font-size:15px;font-weight:400;color:var(--muted)}
.lat-s select{width:100%;min-height:48px;border-radius:13px;border:1px solid var(--line-strong);background:var(--raise);color:var(--ink);padding:0 14px;font:inherit;font-size:17px}
.lat-h{font-size:26px;margin:14px 0 0}.lat-p{margin:-8px 0 0}.lat-g{align-items:start}@media(min-width:760px){.lat-g{grid-template-columns:repeat(2,minmax(0,1fr))!important}.lat-g li:only-child{grid-column:1/-1}}
@media print{.lk-js .lk-panel:not(.on){display:block}.lk-tabs,.mn,.lk-tl{display:none!important}}
@media(max-width:759px){
 .lk{grid-template-columns:minmax(0,1fr);grid-template-rows:none;gap:12px;margin:0 0 8px}.mn{grid-row:auto}
 .mn canvas,.mn-st{height:232px}.mn-k{height:calc(var(--n)*5.6px);background-size:100% 5.6px;background:repeating-linear-gradient(0deg,#8a5f18 0 1.2px,#e2b04d 1.2px 4.4px,#c8923a 4.4px 5.6px)}.bank .mn-k{background:repeating-linear-gradient(0deg,#5d6a61 0 1.2px,#dfe6e1 1.2px 4.4px,#a9b3ab 4.4px 5.6px)}
 .mn-b b{font-size:15px}.mn figcaption{padding-top:4px}
 .lk-h .page-h1{font-size:30px}.lk-h .page-sub{font-size:17px;line-height:1.4;margin-top:2px}.mn-box{height:34px;border-top-width:10px}
 .lk-karta{padding:14px 16px 14px;gap:6px 14px}.lk-karta>p{padding-top:10px;margin-top:4px}
 .lk-tl>*{font-size:15.5px!important;padding:8px 6px!important;gap:7px!important}
 .lk-tabs button{font-size:15.5px;padding:0 3px}
}
"""
