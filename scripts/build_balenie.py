"""Výhodnejšie balenie: porovnanie malého a veľkého balenia tej istej látky a sily.

- karta na stránke lieku (karta_balenia) a stránka /vyhodnejsie-balenie/ so všetkými porovnaniami.
- Porovnáva sa najnižší doplatok na jednu tabletu v malom (20 – 60 ks) a veľkom balení (80 a viac ks), len pri liekoch
  na dlhodobé užívanie ústami, ktoré sa dajú kúpiť a majú rovnaké podmienky úhrady.
- Vynechané: protinádorové a transplantačné lieky (ATC L), alergénové vakcíny (V01), biologické lieky, lieky s osobitným receptom a skupiny, pri ktorých
  sa výrobca nemá zbytočne striedať (štítna žľaza H03, epilepsia N03, riedenie krvi B01) – tam by malé a veľké balenie
  mohlo byť od iného výrobcu.
"""
import json
import re
from collections import defaultdict

MIN_ROK = 3.0  # menší ročný rozdiel neukazujeme
FORMA = re.compile(r"(p\.o\..*?)\s*\((\d+)(?:\s*-\s*(\d+))?\s*ks\s*\)$")
VYNECHAT = re.compile(r"^(L|H03|N03|B01|V01)")


def _kusov(g, p):
    m = FORMA.match(g["f"])
    if not m:
        return None
    lo, hi = int(m[2]), int(m[3] or m[2])
    n = [int(x) for x in re.findall(r"\d+", p["pack"]) if lo <= int(x) <= hi]
    return n[0] if n else (lo if lo == hi else None)


def porovnania(groups, vyp, is_chronic):
    """[{s, f, a: malé, b: veľké, rok, kody}] – rok > 0 znamená, že výhodnejšie je veľké balenie."""
    d = defaultdict(list)
    for g in groups:
        m = FORMA.match(g["f"])
        if not m or not is_chronic(g) or VYNECHAT.match(g["a"] or ""):
            continue
        for p in g["i"]:
            n = _kusov(g, p)
            if n and p["dop"] is not None and "B" not in (p.get("typ") or "") and not p.get("olpl"):
                d[(g["a"], g["s"], m[1])].append((p, n))
    out = []
    for (a, s, f), v in d.items():
        ok = [(p, n) for p, n in v if vyp.get(p["kod"], {}).get("stav") not in ("R", "Z", "PR", "PZ")]
        male, velke = [x for x in ok if 20 <= x[1] <= 60], [x for x in ok if x[1] >= 80]
        if not male or not velke:
            continue
        key = lambda x: (x[0]["dop"] / x[1], x[0]["name"])
        x, y = min(male, key=key), min(velke, key=key)
        if (x[0].get("io") or "") != (y[0].get("io") or ""):
            continue
        rok = round((x[0]["dop"] / x[1] - y[0]["dop"] / y[1]) * 365, 2)
        if abs(rok) < MIN_ROK:
            continue
        out.append({"s": s, "f": f.replace("p.o. ", ""), "a": x, "b": y, "rok": rok, "kody": {p["kod"] for p, n in v if n >= 20}})
    out.sort(key=lambda r: -abs(r["rok"]))
    return out


def karta_balenia(p, r, esc, eur, unit):
    """Karta na stránku lieku."""
    lepsie, horsie = (r["b"], r["a"]) if r["rok"] > 0 else (r["a"], r["b"])

    def box(x, win):
        q, n = x
        mark = "" if q is p else f'<a href="/liek/{esc(q["slug"])}/">'
        return (f'<li class="{"win" if win else ""}"><b>{n} ks</b><span>{mark}{esc(q["name"])}{"</a>" if mark else ""}</span>'
                f'<span class="mono">{eur(q["dop"])}</span><small>{eur(q["dop"] / n * 30)} na 30 kusov</small></li>')
    velke = r["rok"] > 0
    return f"""
  <section class="card vb-card">
    <h2>{"Väčšie" if velke else "Menšie"} balenie vyjde lacnejšie</h2>
    <p>Pri jednej {unit} denne ušetríte približne <strong>{eur(abs(r["rok"]))} ročne</strong>. Porovnávame najnižší doplatok v malom a vo veľkom balení tej istej látky a sily.</p>
    <ul class="vb-two">{box(horsie, False)}{box(lepsie, True)}</ul>
    <p class="hint">Veľkosť balenia určuje lekár na recepte. Opýtajte sa ho: „Môžete mi predpísať balenie po {lepsie[1]} kusov?“ <a href="/vyhodnejsie-balenie/">Všetky porovnania balení</a></p>
  </section>"""


CSS = """
.vb-two{list-style:none;margin:14px 0;padding:0;display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr))}
.vb-two li{display:grid;gap:2px;padding:14px 16px;border:1px solid var(--line-strong);border-radius:16px}
.vb-two li b{font-size:22px}.vb-two .mono{font-size:22px;font-weight:600}.vb-two small{color:var(--muted)}
.vb-two .win{border:2px solid var(--accent);background:var(--accent-soft)}
.vb-stage{display:grid;grid-template-columns:1fr 1fr;gap:12px;align-items:end;perspective:900px;min-height:300px;padding:24px 0 8px}
.vb-kr{display:grid;justify-items:center;gap:24px;text-align:center}
.vb-box{position:relative;transform-style:preserve-3d;transform:rotateX(-14deg) rotateY(-32deg);width:var(--w);height:var(--h);transition:width .5s,height .5s;animation:vb-k 7s ease-in-out infinite alternate}
@keyframes vb-k{to{transform:rotateX(-11deg) rotateY(-50deg)}}
.vb-box i{position:absolute;display:block;border:1px solid rgba(0,0,0,.18);border-radius:3px;font-style:normal}
.vb-f{inset:0;transform:translateZ(calc(var(--d)/2));background:linear-gradient(#f5fbf8 0 58%,var(--c) 58%);color:#05140e;padding:9px;text-align:left;font-weight:700;font-size:15px;line-height:1.1;overflow:hidden}
.vb-f b{position:absolute;left:9px;bottom:8px;font-size:19px}
.vb-s{width:var(--d);height:100%;left:calc(50% - var(--d)/2);transform:rotateY(90deg) translateZ(calc(var(--w)/2));background:linear-gradient(#b9c9c1 0 58%,color-mix(in srgb,var(--c),#000 35%) 58%)}
.vb-t{width:100%;height:var(--d);top:calc(50% - var(--d)/2);transform:rotateX(90deg) translateZ(calc(var(--h)/2));background:#fff}
.vb-kr .dop{display:block;font-size:clamp(24px,7vw,32px);font-weight:700}.vb-kr a,.vb-kr small{display:block;overflow-wrap:anywhere}.vb-kr small{color:var(--muted)}
.vb-res{background:#3df5b0;color:#04150e;border-radius:18px;padding:16px 20px;display:flex;flex-wrap:wrap;gap:4px 16px;align-items:baseline}.vb-res b{font-size:clamp(30px,9vw,42px);line-height:1.1}
.nv-sel{width:100%;min-height:52px;font:inherit;color:var(--ink);background:var(--raise);border:1px solid var(--line-strong);border-radius:14px;padding:0 14px;margin-top:6px}
.nv-lab{display:block;font-weight:600}
.vb-list{list-style:none;margin:0;padding:0}.vb-list li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 14px;padding:12px 0;border-top:1px solid var(--line)}
.vb-list small{grid-column:1/-1;color:var(--muted)}.vb-list .mono{color:var(--accent);font-weight:600}
[data-motion=off] .vb-box{animation:none}
@media (prefers-reduced-motion:reduce){.vb-box{animation:none;transition:none}}
"""

JS = r"""<script>(function(){
var X=JSON.parse(document.getElementById('vb-data').textContent),$=function(i){return document.getElementById(i)},sel=$('vb-sel');
function e(n){return n.toFixed(2).replace('.',',')+' €'}
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return '&#'+c.charCodeAt(0)+';'})}
function kr(x,win){var k=Math.cbrt(Math.min(x[1],120)/30);return '<div class="vb-kr"><div class="vb-box" aria-hidden="true" style="--w:'+Math.round(80*k)+'px;--h:'+Math.round(94*k)+'px;--d:'+Math.round(33*k)+'px;--c:'+(win?'#3df5b0':'#8e99a8')+'"><i class="vb-s"></i><i class="vb-t"></i><i class="vb-f">'+esc(x[0].split(' ')[0])+'<b>'+x[1]+' ks</b></i></div><div><span class="dop">'+e(x[2])+'</span><a href="/liek/'+esc(x[3])+'/">'+esc(x[0])+'</a><small>'+x[1]+' ks, '+e(x[2]/x[1]*30)+' na 30 kusov</small></div></div>'}
function go(){var a=X[sel.value],v=a[2]>0;$('vb-stage').innerHTML=kr(a[0],!v)+kr(a[1],v);$('vb-res').innerHTML='<b>'+e(Math.abs(a[2]))+'</b><span>ročne ušetrí '+(v?'veľké':'malé')+' balenie pri jednom kuse denne</span>'}
sel.onchange=go;go();
})();</script>"""


def build_balenie(c, rows):
    esc, eur, page, write, crumbs, ld, urls = c["esc"], c["eur"], c["page"], c["write"], c["crumbs"], c["breadcrumb_ld"], c["urls"]
    if not rows:
        return 0
    v, m = [r for r in rows if r["rok"] > 0], [r for r in rows if r["rok"] < 0]
    pack = lambda x: [x[0]["name"], x[1], x[0]["dop"], x[0]["slug"]]
    data = json.dumps([[pack(r["a"]), pack(r["b"]), r["rok"]] for r in rows], ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    opts = "".join(f'<option value="{i}">{esc(r["s"])} {esc(r["f"])}</option>'
                   for i, r in sorted(enumerate(rows), key=lambda t: c["norm"](t[1]["s"] + t[1]["f"])))
    prvy = next((i for i, r in enumerate(rows) if r["rok"] > 0), 0)
    opts = opts.replace(f'value="{prvy}"', f'value="{prvy}" selected', 1)

    def li(r):
        x, y = (r["b"], r["a"]) if r["rok"] > 0 else (r["a"], r["b"])
        return (f'<li><a href="/liek/{esc(x[0]["slug"])}/">{esc(r["s"])}, {esc(r["f"])}</a><span class="mono">{eur(abs(r["rok"]))}</span>'
                f'<small>{esc(x[0]["name"])} {x[1]} ks za {eur(x[0]["dop"])} namiesto {esc(y[0]["name"])} {y[1]} ks za {eur(y[0]["dop"])}</small></li>')
    items = [("Domov", "/"), ("Výhodnejšie balenie", None)]
    body = f"""{crumbs(items)}
  <section class="intro">
    <p class="eyebrow">Doplatky</p>
    <h1 class="page-h1">Výhodnejšie balenie</h1>
    <p class="page-sub">Tá istá látka a sila môže vo väčšej krabičke vyjsť oveľa lacnejšie, niekedy naopak. Vyberte látku a uvidíte rozdiel za rok.</p>
    <!--art--><div class="kp-hero"><div class="kp-big"><b>{len(v)}</b><span>látok a síl je lacnejších vo veľkom balení</span></div><div class="kp-big s"><b>{len(m)}</b><span>v malom balení</span></div><div class="kp-big s"><b>{round(v[0]["rok"]) if v else 0} €</b><span>najväčší rozdiel za rok</span></div></div><!--/art-->
  </section>
  <section class="card">
    <label class="nv-lab" for="vb-sel">Účinná látka a sila<select class="nv-sel" id="vb-sel">{opts}</select></label>
    <div class="vb-stage" id="vb-stage"></div>
    <div class="vb-res" id="vb-res" aria-live="polite"></div>
    <p class="hint">Najnižší doplatok v malom (20 – 60 kusov) a veľkom balení (od 80 kusov) podľa zoznamu MZ SR platného od {esc(c["platnost"])}. Lieky s hláseným výpadkom vynechávame.</p>
  </section>
  <section class="card">
    <h2>Ako na to u lekára</h2>
    <p>Veľkosť balenia určuje lekár na recepte. Ak liek užívate dlhodobo a znášate ho dobre, opýtajte sa: <strong>„Môžete mi predpísať väčšie balenie?“</strong> Pri novej liečbe býva rozumnejšie začať malým balením, lebo sa dávka alebo liek ešte môže zmeniť.</p>
    <p class="hint">Porovnanie nerobíme pri liekoch na štítnu žľazu, epilepsiu, riedenie krvi, pri protinádorových, transplantačných a biologických liekoch. Tam sa výrobca nemá meniť bez lekára.</p>
  </section>
  <section class="card"><h2>Veľké balenie je lacnejšie ({len(v)})</h2><ul class="vb-list">{"".join(li(r) for r in v)}</ul></section>
  {f'<section class="card"><h2>Malé balenie je lacnejšie ({len(m)})</h2><ul class="vb-list">{"".join(li(r) for r in m)}</ul></section>' if m else ""}
  <p class="hint">Suma je ročný rozdiel v doplatku pri jednej tablete alebo kapsule denne.</p>
  <script type="application/json" id="vb-data">{data}</script>"""
    write("/vyhodnejsie-balenie/", page("Výhodnejšie balenie lieku: malé alebo veľké?",
          f"Porovnanie doplatku za malé a veľké balenie tej istej látky a sily. Pri {len(v)} látkach a silách vyjde veľké balenie lacnejšie, pri {len(m)} malé.",
          "/vyhodnejsie-balenie/", body, ld(items), script=JS))
    urls.append(("/vyhodnejsie-balenie/", "0.7"))
    return len(rows)
