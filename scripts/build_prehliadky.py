"""Stránka /prehliadky/: na aké preventívne prehliadky a skríningy má človek nárok podľa veku a pohlavia.

Pravidlá sú overené ručne (OVERENE): zákon č. 577/2004 Z. z., § 2 ods. 1 v znení účinnom od 31. 12. 2026 a skríningové programy
podľa VšZP. Vyhláška o organizovaných skríningoch (§ 2b) bola v čase overenia len návrhom – po jej vydaní treba SKRINING
v JS doplniť a zmeniť OVERENE. Dátum poslednej prehliadky ostáva len v prehliadači (localStorage „prehliadky.v1“).
"""
OVERENE = "25. 12. 2026"
ZDROJE = [
    ("https://www.slov-lex.sk/ezbierky/pravne-predpisy/SK/ZZ/2004/577/", "Zákon č. 577/2004 Z. z., § 2 (znenie od 31. 12. 2026)"),
    ("https://www.vszp.sk/prevencia/", "VšZP: preventívne prehliadky u lekára"),
    ("https://www.vszp.sk/poistenci/zdravotna-starostlivost/skriningove-programy/", "VšZP: skríningové programy"),
    ("https://www.vszp.sk/files/poskytovatelia/zdravotna-starostlivost/revizne-pravidla/mamograficke-vysetrenie-skriningova-mamografia-od-01-07-2026.pdf", "VšZP: skríningová mamografia od 1. 7. 2026"),
]
TABULKA = [
    ("Pediater", "do 1 roka", "9 prehliadok, z toho aspoň 3 do troch mesiacov"),
    ("Pediater", "18 mesiacov", "1 prehliadka"),
    ("Pediater", "3 – 18 rokov", "raz za 2 roky"),
    ("Všeobecný lekár", "od 18 rokov", "raz za 2 roky, evidovaní darcovia krvi, orgánov a tkanív raz za rok"),
    ("Zubár", "do 18 rokov", "2-krát za kalendárny rok"),
    ("Zubár", "od 18 rokov", "raz za rok, v tehotenstve dve prehliadky"),
    ("Gynekológ", "od 18 rokov alebo od prvého tehotenstva", "raz za rok, v tehotenstve raz za mesiac a raz šesť týždňov po pôrode"),
    ("Mamografia", "ženy 45 – 74 rokov", "raz za 2 roky"),
    ("Urológ, prostata", "muži nad 50 rokov", "raz za 3 roky"),
    ("Urológ, prostata", "muži nad 40 rokov, ak mal rakovinu prostaty otec, brat alebo syn", "raz za 1 až 3 roky podľa výsledku PSA"),
    ("Test na skryté krvácanie do stolice", "50 – 75 rokov", "raz za 2 roky"),
    ("Kolonoskopia", "nad 50 rokov", "raz za 10 rokov, pri zvýšenom riziku raz za 5 rokov v každom veku"),
]
CSS = """
.pv-row{display:flex;flex-wrap:wrap;gap:8px}
.nv-btn{min-height:48px;font:inherit;font-weight:600;color:var(--ink);background:var(--raise);border:1px solid var(--line-strong);border-radius:99px;padding:0 20px;cursor:pointer}
.nv-btn[aria-pressed=true]{background:var(--ink);color:var(--bg)}
.pv-age{display:flex;align-items:baseline;gap:12px;margin-top:8px}.pv-age output{font-size:clamp(84px,24vw,140px);line-height:1;font-weight:700;letter-spacing:-.04em;color:var(--accent);font-variant-numeric:tabular-nums}
.pv-range{width:100%;height:48px;accent-color:var(--accent)}
.pv-li{list-style:none;margin:8px 0 0;padding:0}.pv-li li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 16px;padding:16px 0;border-top:1px solid var(--line)}
.pv-li b{font-size:20px}.pv-li .kedy{font-weight:600;color:var(--accent);text-align:right}.pv-li small,.pv-li .pv-d{grid-column:1/-1}.pv-li small{color:var(--muted)}
.pv-d{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center}.pv-d input{min-height:44px;font:inherit;color:var(--ink);background:var(--raise);border:1px solid var(--line-strong);border-radius:12px;padding:0 10px}
.pv-d a{min-height:44px;display:inline-flex;align-items:center}
.pv-t{width:100%;border-collapse:collapse}.pv-t th,.pv-t td{text-align:left;vertical-align:top;padding:10px 8px 10px 0;border-top:1px solid var(--line)}.pv-t small{display:block;color:var(--muted);font-weight:400}
"""
JS = r"""<script>(function(){
var $=function(i){return document.getElementById(i)},K='prehliadky.v1',S={v:52,z:1,d:{}};
try{var o=JSON.parse(localStorage.getItem(K)||'null');if(o&&typeof o.v==='number')S={v:Math.min(100,Math.max(0,o.v)),z:o.z?1:0,d:o.d||{}}}catch(e){}
function save(){try{localStorage.setItem(K,JSON.stringify(S))}catch(e){}}
/* [kľúč, názov, ako často, poznámka, mesiace do ďalšej, odkaz] */
function plan(v,z){var L=[],M='/lekarne/?typ=lekari&odb=';
if(v<1)L.push(['ped','Pediater','9-krát do 1 roka','Z toho aspoň tri do troch mesiacov.',0,M+encodeURIComponent('Všeobecná starostlivosť o deti a dorast')]);
if(v===1)L.push(['ped','Pediater','raz','Vo veku 18 mesiacov.',0,M+encodeURIComponent('Všeobecná starostlivosť o deti a dorast')]);
if(v>=3&&v<18)L.push(['ped','Pediater','raz za 2 roky','',24,M+encodeURIComponent('Všeobecná starostlivosť o deti a dorast')]);
if(v>=18)L.push(['vl','Všeobecný lekár','raz za 2 roky',(v>=40?'Od 40 rokov aj EKG a cholesterol. ':'')+'Evidovaní darcovia krvi, orgánov a tkanív raz za rok.',24,M+encodeURIComponent('Všeobecné lekárstvo')]);
L.push(v<18?['zub','Zubár','2-krát za rok','Kto prehliadku vynechá, platí na ďalší rok aj základnú plombu.',6,'/zubar/']:['zub','Zubár','raz za rok','Kto prehliadku vynechá, platí na ďalší rok aj základnú plombu.'+(z&&v<50?' V tehotenstve dve prehliadky.':''),12,'/zubar/']);
if(z&&v>=18)L.push(['gyn','Gynekológ','raz za rok',(v>=23&&v<=65?'Pri prehliadke sa robí aj skríning rakoviny krčka maternice, poisťovňa naň pozýva ženy od 23 do 65 rokov. ':'')+(v<50?'V tehotenstve raz za mesiac.':''),12,M+encodeURIComponent('Gynekológia a pôrodníctvo')]);
if(z&&v>=45&&v<75)L.push(['mam','Mamografia','raz za 2 roky','Skríning pre ženy od 45 do 74 rokov, len na pracoviskách zo zoznamu ministerstva.',24,'']);
if(!z&&v>=50)L.push(['uro','Urológ, prostata','raz za 3 roky','Pre mužov nad 50 rokov. Ak mal rakovinu prostaty otec, brat alebo syn, môže to byť častejšie podľa výsledku PSA.',36,M+encodeURIComponent('Urológia')]);
else if(!z&&v>=40)L.push(['uro','Urológ, prostata','raz za 1 až 3 roky','Len pre mužov nad 40 rokov, ak mal rakovinu prostaty otec, brat alebo syn. Ako často, určí výsledok PSA.',0,M+encodeURIComponent('Urológia')]);
if(v>=50&&v<=75)L.push(['tok','Test na skryté krvácanie do stolice','raz za 2 roky','Vyhodnotí ho všeobecný lekár. Poisťovňa posiela pozvánky ľuďom od 50 do 75 rokov.',24,'']);
if(v>=50)L.push(['kol','Kolonoskopia','raz za 10 rokov','Pre ľudí nad 50 rokov. Pri zvýšenom riziku raz za 5 rokov v každom veku.',120,M+encodeURIComponent('Gastroenterológia')]);
return L}
function iso(d){return d.getFullYear()+'-'+('0'+(d.getMonth()+1)).slice(-2)+'-'+('0'+d.getDate()).slice(-2)}
function dalsia(s,m){var p=s.split('-'),d=new Date(+p[0],+p[1]-1+m,1),last=new Date(d.getFullYear(),d.getMonth()+1,0).getDate();d.setDate(Math.min(+p[2],last));return d}
function sk(d){return d.getDate()+'. '+(d.getMonth()+1)+'. '+d.getFullYear()}
function ics(n,d){var a=iso(d).replace(/-/g,''),e=new Date(d);e.setDate(e.getDate()+1);return 'data:text/calendar;charset=utf-8,'+encodeURIComponent(['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//doplatkyliekov.sk//prehliadky//SK','BEGIN:VEVENT','UID:'+a+'-'+Math.random().toString(36).slice(2)+'@doplatkyliekov.sk','DTSTAMP:'+iso(new Date()).replace(/-/g,'')+'T000000Z','DTSTART;VALUE=DATE:'+a,'DTEND;VALUE=DATE:'+iso(e).replace(/-/g,''),'SUMMARY:Objednať sa: '+n.replace(/,/g,'\\,'),'BEGIN:VALARM','ACTION:DISPLAY','DESCRIPTION:Preventívna prehliadka','TRIGGER:-P14D','END:VALARM','END:VEVENT','END:VCALENDAR'].join('\r\n'))}
function info(l,el){var s=S.d[l[0]];if(!s||!l[4]){el.innerHTML='';return}var d=dalsia(s,l[4]),po=d<=new Date();el.innerHTML=(po?'<strong>Môžete ísť znova už teraz.</strong>':'<span>Znova okolo <strong>'+sk(d)+'</strong></span> <a download="prehliadka.ics" href="'+ics(l[1],d)+'">Pridať do kalendára</a>')}
function draw(){var v=S.v,L=plan(v,S.z);$('pv-v').textContent=v;$('pv-r').value=v;$('pv-r').setAttribute('aria-valuetext',v+' rokov');$('pv-w').textContent=v===1?'rok':v>1&&v<5?'roky':'rokov';$('pv-z').setAttribute('aria-pressed',!!S.z);$('pv-m').setAttribute('aria-pressed',!S.z);
var ul=$('pv-l');ul.innerHTML='';L.forEach(function(l){var li=document.createElement('li');li.innerHTML='<b>'+l[1]+'</b><span class="kedy">'+l[2]+'</span>'+(l[3]?'<small>'+l[3]+'</small>':'')+'<div class="pv-d">'+(l[4]?'<label>Naposledy <input type="date" max="'+iso(new Date())+'"></label><span class="pv-i"></span>':'')+(l[5]?'<a href="'+l[5]+'">'+(l[0]==='zub'?'Čo platí poisťovňa u zubára':'Nájsť na mape')+'</a>':'')+'</div>';ul.appendChild(li);
var i=li.querySelector('input');if(i){i.value=S.d[l[0]]||'';i.setAttribute('aria-label','Dátum poslednej prehliadky: '+l[1]);i.onchange=function(){if(i.value)S.d[l[0]]=i.value;else delete S.d[l[0]];save();info(l,li.querySelector('.pv-i'))};info(l,li.querySelector('.pv-i'))}})}
$('pv-r').oninput=function(){S.v=+this.value;draw()};$('pv-r').onchange=save;$('pv-z').onclick=function(){S.z=1;save();draw()};$('pv-m').onclick=function(){S.z=0;save();draw()};
$('pv-x').onclick=function(){S.d={};try{localStorage.removeItem(K)}catch(e){}draw()};draw();
})();</script>"""


def build_prehliadky(c):
    esc, page, write, crumbs, ld, urls = c["esc"], c["page"], c["write"], c["crumbs"], c["breadcrumb_ld"], c["urls"]
    items = [("Domov", "/"), ("Preventívne prehliadky", None)]
    rows = "".join(f'<tr><th scope="row">{esc(a)}<small>{esc(b)}</small></th><td>{esc(d)}</td></tr>' for a, b, d in TABULKA)
    body = f"""{crumbs(items)}
  <section class="intro">
    <p class="eyebrow">Prevencia</p>
    <h1 class="page-h1">Prehliadky zadarmo podľa veku</h1>
    <p class="page-sub">Zadajte vek a uvidíte, na aké preventívne prehliadky máte nárok a ako často. Platí ich poisťovňa.</p>
  </section>
  <section class="card">
    <div class="pv-row" role="group" aria-label="Pohlavie"><button type="button" class="nv-btn" id="pv-z" aria-pressed="true">Žena</button><button type="button" class="nv-btn" id="pv-m" aria-pressed="false">Muž</button></div>
    <div class="pv-age"><output id="pv-v" for="pv-r">52</output><span id="pv-w">rokov</span></div>
    <input class="pv-range" type="range" id="pv-r" min="0" max="100" value="52" aria-label="Vek">
    <ul class="pv-li" id="pv-l"></ul>
    <p class="hint">Vek a dátumy ostávajú len vo vašom prehliadači, nikam ich neposielame. Termín ďalšej prehliadky je orientačný, presný vám povie lekár. <button type="button" class="btn-ghost" id="pv-x">Vymazať moje dátumy</button></p>
  </section>
  <section class="card">
    <h2>Prehľad všetkých prehliadok</h2>
    <table class="pv-t"><tbody>{rows}</tbody></table>
    <p>Mladí športovci do 18 rokov majú raz ročne aj športovú prehliadku, tú poisťovňa hradí len čiastočne.</p>
  </section>
  <section class="card">
    <h2>Dobré vedieť</h2>
    <p>Plne hradená je prehliadka u lekára, ktorý má zmluvu s vašou poisťovňou. Ak máte ťažkosti, na prehliadku nečakajte a objednajte sa hneď.</p>
    <p>Ministerstvo zdravotníctva pripravuje vyhlášku, ktorá skríningy rakoviny zjednotí a doplní. Kým nezačne platiť, uvádzame dnešné pravidlá.</p>
    <p class="hint">Overené {OVERENE}. Zdroje:</p>
    <ul class="hint">{"".join(f'<li><a href="{esc(u)}" rel="nofollow">{esc(t)}</a></li>' for u, t in ZDROJE)}</ul>
  </section>"""
    write("/prehliadky/", page("Preventívne prehliadky zadarmo podľa veku",
          "Na aké preventívne prehliadky a skríningy máte nárok podľa veku a pohlavia, ako často a kedy ísť znova. Všeobecný lekár, zubár, gynekológ, urológ, mamografia.",
          "/prehliadky/", body, ld(items), script=JS))
    urls.append(("/prehliadky/", "0.7"))
    return 1
