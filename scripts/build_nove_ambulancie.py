"""Stránka /nove-ambulancie/: čo pribudlo v registroch krajov (data/nove_ambulancie.json, scripts/nove_ambulancie.py).

Zvolený odbor a okres a dátum poslednej návštevy ostávajú len v prehliadači (localStorage „ambulancie.v1“).
"""
import json
import re

CSS = """
.na-f{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr))}
.na-c{width:100%;display:block;aspect-ratio:2.05;margin:14px 0;background:#05070a;border-radius:18px}
.na-new{background:#3df5b0;color:#04150e;border-radius:16px;padding:14px 18px;font-weight:600;margin:14px 0}
.na-l{list-style:none;margin:0;padding:0}.na-l li{display:grid;gap:2px;padding:14px 0;border-top:1px solid var(--line)}.na-l b{font-size:19px}.na-l small{color:var(--muted)}
.na-l em{font-style:normal;font-size:14px;font-weight:600;color:var(--accent)}
"""
JS = r"""<script>(function(){
var X=JSON.parse(document.getElementById('na-data').textContent),$=function(i){return document.getElementById(i)},K='ambulancie.v1',S={o:'',k:''},pred='';
try{var o=JSON.parse(localStorage.getItem(K)||'null');if(o){S.o=o.o||'';S.k=o.k||'';pred=o.d||''}}catch(e){}
function save(){try{localStorage.setItem(K,JSON.stringify({o:S.o,k:S.k,d:X.d}))}catch(e){}}
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return '&#'+c.charCodeAt(0)+';'})}
function sk(d){d=d.split('-');return +d[2]+'. '+ +d[1]+'. '+d[0]}
function has(s,v){s.value=v;if(s.selectedIndex<0||s.value!==v){s.value='';return ''}return v}
var so=$('na-o'),sk_=$('na-k');S.o=has(so,S.o);S.k=has(sk_,S.k);
var c=$('na-c'),g=c.getContext('2d'),W=0,H=0,sel=[],run=false,vis=false;
var still=matchMedia('(prefers-reduced-motion:reduce)').matches||document.documentElement.dataset.motion==='off';
function P(a,b){return [(b-16.75)/5.95*W,(49.68-a)/2.02*H]}
function draw(t){if(!W)return;g.clearRect(0,0,W,H);g.fillStyle='#4a6b78';var s=Math.max(1.3,W/420);X.bg.forEach(function(q){var p=P(q[0]*.012,q[1]*.018);g.fillRect(p[0],p[1],s,s)});
sel.forEach(function(r,i){var p=P(r[4],r[5]),f=still?.4:(t/1600+i*.13)%1;g.strokeStyle='rgba(61,245,176,'+(1-f)+')';g.lineWidth=2;g.beginPath();g.arc(p[0],p[1],3+f*W/38,0,7);g.stroke();g.fillStyle='#3df5b0';g.beginPath();g.arc(p[0],p[1],Math.max(3,W/190),0,7);g.fill()})}
function loop(t){if(!vis){run=false;return}draw(t);requestAnimationFrame(loop)}
function start(){if(still){draw(0);return}if(!run&&vis){run=true;requestAnimationFrame(loop)}}
function list(){sel=X.z.filter(function(r){return (!S.o||r[1].indexOf(S.o)>=0)&&(!S.k||r[2]===S.k)});
$('na-n').textContent=sel.length?'Počet nových záznamov: '+sel.length:'Pre tento výber zatiaľ nič nepribudlo. Skúste to znova o týždeň.';
$('na-l').innerHTML=sel.map(function(r){return '<li><b>'+esc(r[1].join(', '))+'</b><span>'+esc(r[3])+'</span><small>'+(r[2]?'okres '+esc(r[2])+', ':'')+'v registri od '+sk(r[0])+(pred&&r[0]>pred?' <em>nové od vašej návštevy</em>':'')+'</small></li>'}).join('');
var n=pred?sel.filter(function(r){return r[0]>pred}).length:0,b=$('na-new');b.hidden=!n;b.textContent=n?'Od vašej poslednej návštevy pribudlo: '+n:'';
$('na-m').href='/lekarne/?typ=lekari'+(S.o?'&odb='+encodeURIComponent(S.o):'');draw(0);start()}
so.onchange=function(){S.o=so.value;save();list()};sk_.onchange=function(){S.k=sk_.value;save();list()};
new ResizeObserver(function(){var r=Math.min(2,devicePixelRatio||1);W=c.clientWidth;H=c.clientHeight;c.width=W*r;c.height=H*r;g.setTransform(r,0,0,r,0,0);draw(0)}).observe(c);
new IntersectionObserver(function(e){vis=e[0].isIntersecting;start()}).observe(c);
save();list();
})();</script>"""


def odbory(o):
    return [x[:1].upper() + x[1:] for x in re.split(r",\s+(?=[A-ZČĎĽŠŤÚŽ])", o)]


def build_nove_ambulancie(c):
    esc, page, write, crumbs, ld, urls, DATA = c["esc"], c["page"], c["write"], c["crumbs"], c["breadcrumb_ld"], c["urls"], c["DATA"]
    src = DATA / "nove_ambulancie.json"
    if not src.exists():
        return 0
    d = json.loads(src.read_text(encoding="utf-8"))
    z = [[r[0], odbory(r[1]), r[2], r[4], r[5], r[6]] for r in d["zaznamy"]]
    lek = json.loads((DATA / "lekari.json").read_text(encoding="utf-8"))
    bg = sorted({(round(r[0] / .012), round(r[1] / .018)) for r in lek["lekari"]})
    vsetky = sorted({o for r in z for o in r[1]}, key=c["norm"])
    okresy = sorted({v for m in json.loads((DATA / "obec_okres.json").read_text(encoding="utf-8"))["kraje"].values() for v in m.values() if isinstance(v, str)}, key=c["norm"])
    # ponuka odborov: čo pribudlo + bežné odbory, aby sa dal výber uložiť aj vopred
    bezne = ["Všeobecné lekárstvo", "Všeobecná starostlivosť o deti a dorast", "Vnútorné lekárstvo", "Zubné lekárstvo", "Gynekológia a pôrodníctvo", "Dermatovenerológia", "Kardiológia", "Neurológia", "Oftalmológia",
             "Ortopédia", "Psychiatria", "Urológia", "Endokrinológia", "Diabetológia, poruchy látkovej premeny a výživy", "Gastroenterológia", "Otorinolaryngológia"]
    zname = {o for x in lek["odbory"] for o in odbory(x)}
    vsetky = sorted(set(vsetky) | {b for b in bezne if b in zname}, key=c["norm"])
    data = json.dumps({"d": d["datum"], "z": z, "bg": bg}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    opt = lambda a: "".join(f'<option value="{esc(x)}">{esc(x)}</option>' for x in a)
    items = [("Domov", "/"), ("Nové ambulancie", None)]
    body = f"""{crumbs(items)}
  <section class="intro">
    <p class="eyebrow">Lekári</p>
    <h1 class="page-h1">Nové ambulancie</h1>
    <p class="page-sub">Ktoré ambulancie pribudli v registroch krajov od {c["sk_date"](d["od"])}. Vyberte odbor a okres, výber si zapamätáme a nabudúce uvidíte, čo je nové.</p>
    <!--art--><div class="kp-hero"><div class="kp-big"><b>{len(z)}</b><span>nových záznamov</span></div><div class="kp-big s"><b>{sum("Zubné lekárstvo" in r[1] for r in z)}</b><span>zubárov</span></div><div class="kp-big s"><b>{len({r[2] for r in z})}</b><span>okresov</span></div></div><!--/art-->
  </section>
  <section class="card">
    <div class="na-f">
      <label class="nv-lab" for="na-o">Odbor<select class="nv-sel" id="na-o"><option value="">Všetky odbory</option>{opt(vsetky)}</select></label>
      <label class="nv-lab" for="na-k">Okres<select class="nv-sel" id="na-k"><option value="">Celé Slovensko</option>{opt(okresy)}</select></label>
    </div>
    <p class="na-new" id="na-new" hidden></p>
    <canvas class="na-c" id="na-c" role="img" aria-label="Mapa Slovenska s novými ambulanciami"></canvas>
    <p id="na-n" aria-live="polite"></p>
    <ul class="na-l" id="na-l"></ul>
    <p><a class="chip" id="na-m" href="/lekarne/?typ=lekari">Všetci lekári na mape</a></p>
  </section>
  <section class="card">
    <h2>Čo zoznam znamená</h2>
    <p>Ide o nové zápisy v registri. Môže to byť nová ambulancia, ale aj lekár, ktorý sa presťahoval alebo zmenil firmu. Register neuvádza, či ambulancia prijíma nových pacientov ani s ktorou poisťovňou má zmluvu, to si overte telefonicky.</p>
    <p>Hľadáte lekára, ktorý vás nesmie odmietnuť pre plný stav? Pozrite, <a href="/kto-je-moj-lekar/">kto je váš obvodný lekár</a>.</p>
    <p class="hint">Zdroj: registre zdravotníckych zariadení samosprávnych krajov (e-VÚC), stav k {c["sk_date"](d["datum"])}. Aktualizujeme raz za týždeň. Váš výber ostáva len v tomto prehliadači.</p>
  </section>
  <script type="application/json" id="na-data">{data}</script>"""
    write("/nove-ambulancie/", page("Nové ambulancie lekárov v okresoch",
          "Ktoré ambulancie lekárov a zubárov pribudli na Slovensku. Výber podľa odboru a okresu, mapa a týždenná aktualizácia z registrov krajov.",
          "/nove-ambulancie/", body, ld(items), script=JS))
    urls.append(("/nove-ambulancie/", "0.6"))
    return len(z)
