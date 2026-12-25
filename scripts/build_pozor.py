"""Pozor z letáka: doslovné vety o šoférovaní, alkohole, laktóze a chladničke (data/pil_pozor.json, scripts/pil_pozor.py).

- karta na stránke lieku a stránka /pozor-z-letaka/ s porovnaním až troch liekov (údaje v jednom súbore /pozor.json).
- Nikdy nehodnotíme ani neodvodzujeme: ak veta v letáku chýba, píšeme, že sme ju nenašli.
"""
import json

NAZVY = [("s", "Za volantom"), ("a", "Alkohol"), ("l", "Laktóza a cukry"), ("c", "Chladnička")]
CSS = """
.pz-q{margin:0;display:grid;gap:4px}.pz-q div{border-top:1px solid var(--line);padding:14px 0}.pz-q dt{font-weight:600;color:var(--save)}.pz-q dd{margin:4px 0 0}
.pz-f{position:relative}.pz-f input{width:100%;min-height:52px;font:inherit;color:var(--ink);background:var(--raise);border:1px solid var(--line-strong);border-radius:14px;padding:0 14px;margin-top:6px}
.pz-r{list-style:none;margin:6px 0 0;padding:0}.pz-r button{width:100%;min-height:48px;text-align:left;font:inherit;color:var(--ink);background:none;border:0;border-top:1px solid var(--line);padding:8px 4px;cursor:pointer}
.pz-o{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(min(100%,270px),1fr));margin-top:18px}
.pz-o article{border:1px solid var(--line-strong);border-radius:18px;padding:16px}.pz-o h3{margin:0 0 6px;font-size:22px;overflow-wrap:anywhere}.pz-o .none{color:var(--muted)}
"""
JS = r"""<script>(function(){
var $=function(i){return document.getElementById(i)},N=[['s','Za volantom'],['a','Alkohol'],['l','Laktóza a cukry'],['c','Chladnička']],D=null,S=[];
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return '&#'+c.charCodeAt(0)+';'})}
function norm(s){return s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'')}
function draw(){$('pz-o').innerHTML=S.map(function(i,n){var x=D.l[i],q=D.q[x[2]];return '<article><h3><a href="/liek/'+esc(x[1])+'/">'+esc(x[0])+'</a></h3><dl class="pz-q">'+N.map(function(k){return '<div><dt>'+k[1]+'</dt>'+(q[k[0]]?'<dd>„'+esc(q[k[0]])+'“</dd>':'<dd class="none">Vetu sme v letáku nenašli. Pozrite celý leták.</dd>')+'</div>'}).join('')+'</dl><button type="button" class="nv-btn" data-x="'+n+'" aria-label="Odobrať '+esc(x[0])+'">Odobrať</button></article>'}).join('')}
$('pz-o').onclick=function(e){var b=e.target.closest('[data-x]');if(b){S.splice(+b.dataset.x,1);draw();$('pz-i').focus()}};
$('pz-r').onclick=function(e){var b=e.target.closest('[data-i]');if(!b)return;var i=+b.dataset.i;S=S.filter(function(x){return x!==i});S.unshift(i);S=S.slice(0,3);$('pz-i').value='';$('pz-r').innerHTML='';draw()};
$('pz-i').oninput=function(){var q=norm(this.value.trim());if(!D||q.length<2){$('pz-r').innerHTML='';return}var a=[],b=[];D.l.forEach(function(x,i){var p=D.n[i].indexOf(q);if(p===0)a.push(i);else if(p>0)b.push(i)});a=a.concat(b).slice(0,8);
$('pz-r').innerHTML=a.length?a.map(function(i){return '<li><button type="button" data-i="'+i+'">'+esc(D.l[i][0])+'</button></li>'}).join(''):'<li>Taký liek medzi letákmi nemáme.</li>'};
fetch('/pozor.json').then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(d){D=d;D.n=d.l.map(function(x){return norm(x[0])});S=d.u.slice(0,3);draw();if($('pz-i').value)$('pz-i').oninput()}).catch(function(){$('pz-o').innerHTML='<p>Letáky sa nepodarilo načítať. Skúste stránku obnoviť.</p>'});
})();</script>"""


def karta_pozor(q, esc, url):
    if not q or not (q.get("s") or q.get("a")):
        return ""
    rows = "".join(f'<div><dt>{esc(n)}</dt><dd>„{esc(q[k])}“</dd></div>' for k, n in NAZVY if q.get(k))
    return f"""
  <section class="card pz-card">
    <h2>Pozor z letáka</h2>
    <dl class="pz-q">{rows}</dl>
    <p class="hint">Doslovné vety z príbalového letáka, môžu byť skrátené. Rozhodujúci je <a href="{esc(url)}" rel="nofollow">celý leták v databáze ŠÚKL</a> a rada lekára alebo lekárnika. <a href="/pozor-z-letaka/">Porovnať s iným liekom</a></p>
  </section>"""


def build_pozor(c, products, pil_map, pozor):
    esc, page, write, crumbs, ld, urls = c["esc"], c["page"], c["write"], c["crumbs"], c["breadcrumb_ld"], c["urls"]
    lieky, q, seen = [], {}, set()
    for g, p in sorted(products, key=lambda t: c["norm"](t[1]["name"])):
        pid = pil_map.get(p["kod"], "")
        x = pozor.get(pid)
        if not x or not (x.get("s") or x.get("a")) or p["name"] in seen:
            continue
        seen.add(p["name"])
        q[pid] = x
        lieky.append([p["name"], p["slug"], pid, g["a"]])
    if not lieky:
        raise SystemExit("Pozor z letáka: chýbajú údaje (data/pil_pozor.json).")
    # úvodné porovnanie: bežné lieky na alergiu
    u = []
    for zn in ("zyrtec", "xyzal", "dithiaden"):
        i = next((i for i, x in enumerate(lieky) if c["norm"](x[0]).startswith(zn)), None)
        if i is not None:
            u.append(i)
    (c["SITE"] / "pozor.json").write_text(json.dumps({"l": [x[:3] for x in lieky], "q": q, "u": u}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    items = [("Domov", "/"), ("Šoférovanie a alkohol pri liekoch", None)]
    body = f"""{crumbs(items)}
  <section class="intro">
    <p class="eyebrow">Príbalové letáky</p>
    <h1 class="page-h1">Šoférovanie a alkohol pri liekoch</h1>
    <p class="page-sub">Smiem po lieku šoférovať? A pohár vína? Vyberte liek a prečítajte si presne to, čo píše jeho príbalový leták. Naraz porovnáte tri.</p>
  </section>
  <section class="card">
    <div class="pz-f"><label class="nv-lab" for="pz-i">Pridať liek<input id="pz-i" type="search" autocomplete="off" placeholder="napr. Xyzal"></label><ul class="pz-r" id="pz-r"></ul></div>
    <div class="pz-o" id="pz-o" aria-live="polite"><p>Načítavam letáky…</p></div>
  </section>
  <section class="card">
    <h2>Ako to čítať</h2>
    <p>Texty sú doslovné vety z príbalových letákov, nepíše ich umelá inteligencia. Dlhšie časti skracujeme na celé vety. Ak veta chýba, neznamená to, že je liek s alkoholom alebo za volantom bezpečný. Vtedy si pozrite celý leták alebo sa opýtajte lekárnika.</p>
    <p class="hint">Zdroj: písomné informácie pre používateľa z databázy ŠÚKL, {len(lieky)} liekov. Aktualizujeme raz za mesiac.</p>
  </section>"""
    write("/pozor-z-letaka/", page("Šoférovanie a alkohol pri liekoch podľa letáka",
          "Čo píše príbalový leták o šoférovaní, alkohole, laktóze a uchovávaní v chladničke. Porovnajte naraz až tri lieky, napríklad na alergiu.",
          "/pozor-z-letaka/", body, ld(items), script=JS))
    urls.append(("/pozor-z-letaka/", "0.7"))
    return len(lieky)
