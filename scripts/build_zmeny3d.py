"""Zmeny doplatkov (/zmeny/) ako 3D kapsuly so zoznamom, hľadaním a filtrom podľa skupiny liečiv (od 30. 12. 2026).

Zoznam je celý v HTML (vyhľadávače, prehliadač bez JavaScriptu); site/zmeny.js z neho postaví scénu a filtruje ho.
"""
import datetime as dt
import html

MAX = 500  # viac riadkov v jednej skupine zmien neukazujeme
SKUPINY = {"C": "Srdce a tlak", "N": "Nervový systém", "L": "Nádory a imunita", "A": "Trávenie a cukrovka", "R": "Dýchanie", "B": "Krv", "J": "Infekcie",
           "M": "Kosti a svaly", "G": "Močové a pohlavné", "H": "Hormóny", "S": "Oči a uši", "V": "Rôzne", "D": "Koža", "P": "Parazity"}
SKRIPTY = '<script src="/scena.js" data-three="/vendor/three-r128.min.js" defer></script><script src="/zmeny.js" defer></script>'


def sekcia(up, down, gone, eur, nadpisy, gone_hint):
    """up/down/gone: [(slug, názov, balenie, látka, doplatok teraz, doplatok nový, písmeno ATC)] zoradené od najväčšej zmeny."""
    esc = html.escape

    def li(x, t):
        sl, nm, pk, s, a, b, atc = x
        if t == "g":
            hod, pod = "vypadne" if nadpisy[2].startswith("Vypadnú") else "vypadol", f"{esc(s)} · {esc(pk)}"
        else:
            hod, pod = f'{"+" if b > a else "−"}{eur(abs(round(b - a, 2)))}', f"{esc(s)} · {esc(pk)} · {eur(a)} → {eur(b)}"
        d = f' data-od="{a}" data-do="{b}"' if t != "g" else ""
        return f'<li data-a="{esc(atc)}"{d}><a href="/liek/{esc(sl)}/">{esc(nm)}</a><b>{hod}</b><small>{pod}</small></li>'

    bloky = ""
    for rows, t, n in ((up, "u", nadpisy[0]), (down, "d", nadpisy[1]), (gone, "g", nadpisy[2])):
        viac = f'<p class="hint">Zobrazených {MAX} najväčších zmien.</p>' if len(rows) > MAX else ""
        bloky += (f'<div class="zm3-b {t}"><h2>{n} <span>({len(rows)})</span></h2>' + (f'<p class="hint">{gone_hint}</p>' if t == "g" else "")
                  + f'<ul>{"".join(li(x, t) for x in rows[:MAX]) or "<li>Žiadne.</li>"}</ul>{viac}</div>')
    if not (up or down or gone):
        return f'<section class="card">{bloky}</section>'
    chips = "".join(f'<option value="{k}">{v}</option>' for k, v in SKUPINY.items() if any(x[6] == k for r in (up, down, gone) for x in r[:MAX]))
    return f"""
  <section class="zm3" id="zm3" aria-label="Zmeny doplatkov">
    <div class="zm3-sc" id="zm3-sc" aria-hidden="true"><div class="zm3-ti"><span class="u"><b>{len(up)}</b> {nadpisy[0].split()[1]}</span><span class="d"><b>{len(down)}</b> {nadpisy[1].split()[1]}</span><span class="g"><b>{len(gone)}</b> {nadpisy[2].split()[0].lower()}</span></div>
      <div class="zm3-bub" id="zm3-bub" hidden></div><p class="zm3-po">Jedna kapsula je jeden liek. Potiahnutím otočíte, ťuknutím vyberiete.</p></div>
    <div class="zm3-l">
      <div class="zm3-f" id="zm3-f" hidden><label class="sr-only" for="zm3-q">Hľadať liek alebo látku</label><input id="zm3-q" type="search" placeholder="Hľadať liek alebo látku" autocomplete="off">
        <label class="sr-only" for="zm3-s">Skupina liečiv</label><select id="zm3-s"><option value="">Všetky skupiny liečiv</option>{chips}</select></div>
      <div class="zm3-li" id="zm3-li" tabindex="0" role="region" aria-label="Zoznam zmien">{bloky}<p id="zm3-nic" role="status" hidden>Medzi zmenami taký liek nie je. Dnešný doplatok nájdete vo <a href="/">vyhľadávači</a>.</p></div>
    </div>
  </section>
  <p class="hint zm3-mi">Výška kapsuly nie je v mierke, veľké zmeny sú stlačené. Presná suma je v zozname.</p>"""



def vypadky(teraz, neskor, sk_date):
    """Výpadky (/vypadky/) v rovnakom paneli: hore bez náhrady, dole s náhradou, sivé sú ohlásené do budúcna. Výška = ako dlho výpadok trvá.
    teraz/neskor: [(od ISO, slug, názov, balenie, látka, (slug, názov, doplatok) náhrady alebo None, písmeno ATC)]"""
    esc = html.escape
    dnes = dt.date.today()

    def li(x, t):
        od, sl, nm, pk, s, alt, atc = x
        dni = max(1, (dnes - dt.date.fromisoformat(od[:10])).days)
        h = "" if t == "g" else f' data-od="0" data-do="{dni if t == "u" else -dni}"'
        nahr = f'Náhrada: <a href="/liek/{esc(alt[0])}/">{esc(alt[1])}</a> ({alt[2]})' if alt else "Bez dostupnej náhrady s rovnakou silou a balením"
        return (f'<li data-a="{esc(atc)}"{h} data-p="{"od" if t != "g" else "ohlásené od"} {sk_date(od)}"><a href="/liek/{esc(sl)}/">{esc(nm)}</a><b>od {sk_date(od)}</b>'
                f'<small>{esc(s)} · {esc(pk)}</small><small>{nahr}</small></li>')

    bez, s_n = [x for x in teraz if not x[5]], [x for x in teraz if x[5]]
    if not (teraz or neskor):
        return '<section class="card"><p>ŠÚKL teraz neeviduje žiadne prerušené dodávky.</p></section>'
    bloky = "".join(f'<div class="zm3-b {t}"><h2>{n} <span>({len(rows)})</span></h2><ul>{"".join(li(x, t) for x in rows) or "<li>Žiadne.</li>"}</ul></div>'
                    for rows, t, n in ((bez, "u", "Bez náhrady"), (s_n, "d", "S náhradou"), (neskor, "g", "Ohlásené do budúcna")))
    chips = "".join(f'<option value="{k}">{v}</option>' for k, v in SKUPINY.items() if any(x[6] == k for x in teraz + neskor))
    return f"""
  <section class="zm3" id="zm3" aria-label="Výpadky liekov">
    <div class="zm3-sc" id="zm3-sc" aria-hidden="true"><div class="zm3-ti"><span class="u"><b>{len(bez)}</b> bez náhrady</span><span class="d"><b>{len(s_n)}</b> s náhradou</span><span class="g"><b>{len(neskor)}</b> do budúcna</span></div>
      <div class="zm3-bub" id="zm3-bub" hidden></div><p class="zm3-po">Jedna kapsula je jeden liek, čím ďalej od kruhu, tým dlhší výpadok. Ťuknutím vyberiete.</p></div>
    <div class="zm3-l">
      <div class="zm3-f" id="zm3-f" hidden><label class="sr-only" for="zm3-q">Hľadať liek alebo látku</label><input id="zm3-q" type="search" placeholder="Hľadať liek alebo látku" autocomplete="off">
        <label class="sr-only" for="zm3-s">Skupina liečiv</label><select id="zm3-s"><option value="">Všetky skupiny liečiv</option>{chips}</select></div>
      <div class="zm3-li" id="zm3-li" tabindex="0" role="region" aria-label="Zoznam výpadkov">{bloky}<p id="zm3-nic" role="status" hidden>Medzi výpadkami taký liek nie je.</p></div>
    </div>
  </section>
  <p class="hint">Náhrada má rovnakú látku, silu a balenie. O zámene rozhoduje lekár alebo lekárnik.</p>"""


CSS = """
.zm3{--u:#ffb547;--d:#3df5b0;--g:#b9c2cc;display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);border:1px solid var(--line);border-radius:26px;overflow:hidden;margin:18px 0 10px;background:var(--surface-solid)}
:root[data-eff=dark] .zm3{background:#070b10}:root[data-eff=light] .zm3,:root[data-contrast] .zm3{--u:var(--save);--d:var(--accent);--g:var(--muted)}
.zm3-sc{position:relative;height:620px}.zm3-sc canvas{position:absolute;inset:0;width:100%;height:100%;cursor:grab;touch-action:pan-y}
.zm3-ti{position:absolute;z-index:1;left:22px;top:18px;right:22px;display:flex;gap:28px;pointer-events:none;color:var(--muted);font-size:15px;line-height:1.3}.zm3-ti b{display:block;font:600 38px/1.05 var(--font-display)}
.zm3 .u b{color:var(--u)}.zm3 .d b{color:var(--d)}.zm3 .g b{color:var(--g)}
.zm3-po{position:absolute;left:22px;right:22px;bottom:14px;margin:0;font-size:14px;line-height:1.4;color:var(--muted);pointer-events:none}
.zm3-bub{position:absolute;z-index:2;transform:translate(-50%,-100%);background:#f2f5f7;color:#05070a;border-radius:12px;padding:9px 13px;font-size:14px;line-height:1.35;width:max-content;max-width:240px}.zm3-bub b{display:block}.zm3-bub a{color:#065f46!important;font-weight:600}
.zm3.bez+.zm3-mi{display:none}.zm3.bez{grid-template-columns:minmax(0,1fr)}.zm3.bez .zm3-sc{height:96px}.zm3.bez .zm3-po,.zm3.bez .zm3-bub{display:none}.zm3.bez .zm3-l{border-left:0;border-top:1px solid var(--line)}
.zm3-l{border-left:1px solid var(--line);display:flex;flex-direction:column;height:620px;min-width:0}
.zm3-f{display:grid;gap:8px;padding:18px 18px 10px}.zm3-f input,.zm3-f select{width:100%;min-height:48px;border-radius:13px;border:1px solid var(--line-strong);background:var(--raise);color:var(--ink);padding:0 14px;font:inherit;font-size:17px}
.zm3-li{overflow-y:auto;flex:1;padding:6px 18px 18px}.zm3-li:focus-visible{outline:3px solid var(--violet);outline-offset:-3px}
.zm3-li h2{font-size:18px;line-height:1.3;margin:14px 0 4px}.zm3-li h2 span{color:var(--muted);font-weight:500}.zm3-li ul{list-style:none;margin:0;padding:0}.zm3-li .hint{margin:0 0 4px}
.zm3-li li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:0 12px;padding:9px 8px;margin:0 -8px;border-bottom:1px solid var(--line);font-size:16px;line-height:1.35;border-radius:8px}.zm3-li li.on{background:var(--accent-soft)}.zm3.d3 .zm3-li li{cursor:pointer}
.zm3-li li a{color:var(--ink);text-decoration:none;overflow-wrap:anywhere}.zm3-li li a:hover{text-decoration:underline}.zm3-li li b{font-family:var(--font-display);font-weight:600;white-space:nowrap}.zm3-li li small a{color:var(--accent)}.zm3-li li small{grid-column:1/-1;color:var(--muted);font-size:14px}
@media(max-width:900px){.zm3{grid-template-columns:minmax(0,1fr)}.zm3-sc{height:430px}.zm3-ti{gap:20px;left:16px;font-size:14px}.zm3-ti b{font-size:32px}.zm3-po{left:16px;right:16px;bottom:10px}.zm3-l{border-left:0;border-top:1px solid var(--line);height:560px}}
"""
