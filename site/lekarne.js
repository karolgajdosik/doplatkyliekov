/* Mapa v okolí: lekárne (/lekarne.json, OSM), výdajne pomôcok, optiky a pobočky poisťovní (/miesta.json),
   ambulancie lekárov a pohotovosti z registrov VÚC (/lekari.json, načíta sa až pri výbere kategórie).
   Mapa na celú plochu, vyhľadávanie s návrhmi obcí, kategórie, zoznam vo vysúvacom paneli, ktorý sleduje výrez mapy.
   Riadok miesta: [lat, lon, názov, adresa, obec, hodiny OSM, telefón, druh, odkaz]. Poloha sa nikam neposiela. */
(function () {
  'use strict';
  var root = document.getElementById('lek-root');
  if (!root) return;
  var $ = function (id) { return document.getElementById(id); };
  var mapEl = $('lek-map'), listEl = $('lek-list'), msg = $('lek-msg'), q = $('lek-q'), sug = $('lek-sug');
  var sheet = $('lek-sheet'), grip = $('lek-grip'), openBtn = $('lek-open'), insBox = $('lek-ins'), odbSel = $('lek-odb');
  var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  var desktop = window.matchMedia ? matchMedia('(min-width: 900px)') : { matches: false };

  var TYP = {
    lekarne: { color: '#087a5f', forms: ['lekáreň', 'lekárne', 'lekární'], none: 'žiadna lekáreň' },
    pohotovost: { color: '#c0262d', forms: ['pohotovosť', 'pohotovosti', 'pohotovostí'], none: 'žiadna pohotovosť', src: 'p' },
    lekari: { color: '#1d5fbf', forms: ['ambulancia', 'ambulancie', 'ambulancií'], none: 'žiadna ambulancia', src: 'l' },
    nemocnice: { color: '#8a2357', forms: ['nemocnica', 'nemocnice', 'nemocníc'], none: 'žiadna nemocnica', src: 'n' },
    pomocky: { color: '#0b6b8a', forms: ['výdajňa pomôcok', 'výdajne pomôcok', 'výdajní pomôcok'], none: 'žiadna výdajňa pomôcok', f: ['zp'] },
    optiky: { color: '#6a4bb3', forms: ['optika', 'optiky', 'optík'], none: 'žiadna optika', f: ['opt', 'sluch'] },
    poistovne: { color: '#b34700', forms: ['pobočka poisťovne', 'pobočky poisťovní', 'pobočiek poisťovní'], none: 'žiadna pobočka poisťovne', f: ['vszp', 'dovera', 'union'] }
  };
  var LABEL = { zp: 'Zdravotnícke potreby', opt: 'Optika', sluch: 'Načúvacie prístroje', vszp: 'VšZP', dovera: 'Dôvera', union: 'Union' };
  var ICON = {
    lekarne: '<path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z"/>',
    pohotovost: '<path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm-1.6 4.8h3.2v3.6h3.6v3.2h-3.6v3.6h-3.2v-3.6H6.8v-3.2h3.6z"/>',
    nemocnice: '<path d="M4 21V5l8-3 8 3v16h-6v-5h-4v5zm6.5-14v2h-2v2.5h2v2h3v-2h2V9h-2V7z"/>',
    lekari: '<path d="M5 3h3v2H7v5a3 3 0 0 0 6 0V5h-1V3h3v7a5 5 0 0 1-4 4.9V16a3 3 0 0 0 6 0v-2.2a2.5 2.5 0 1 1 2 0V16a5 5 0 0 1-10 0v-1.1A5 5 0 0 1 5 10z"/>',
    pomocky: '<path d="M7 3h4v2H9v5.2l5.7 7.3H17v2h-3.3L9 13.4V21H7z"/><circle cx="16.5" cy="6.5" r="2.5"/>',
    optiky: '<path d="M2 12.5a4.5 4.5 0 0 0 9 0h2a4.5 4.5 0 0 0 9 0V11h-1.2L18.5 6H17l2 5h-5.1a2 2 0 0 0-3.8 0H5l2-5H5.5L3.2 11H2zm4.5 2.5A2.5 2.5 0 0 1 4 12.5h5A2.5 2.5 0 0 1 6.5 15zm11 0a2.5 2.5 0 0 1-2.5-2.5h5a2.5 2.5 0 0 1-2.5 2.5z"/>',
    poistovne: '<path d="M12 2 3 6v2h18V6zM5 10h2v7H5zm4 0h2v7H9zm4 0h2v7h-2zm4 0h2v7h-2zM3 19h18v2H3z"/>'
  };
  function svg(t, size) { return '<svg viewBox="0 0 24 24" width="' + (size || 16) + '" height="' + (size || 16) + '" fill="currentColor" aria-hidden="true">' + ICON[t] + '</svg>'; }

  var typ = (/[?&]typ=(\w+)/.exec(location.search) || [])[1];
  if (!TYP[typ]) typ = 'lekarne';
  var openOnly = false, ins = '', here = null, selected = null, map = null, layer = null, meMarker = null;
  var cache = {}, miesta = null, lek = null, places = null, lekari = null, odb = '', duty = /[?&]sluzba=1/.test(location.search);
  var dutyBtn = $('lek-duty'), zzsBtn = $('lek-zzs'), zzsOn = /[?&]zzs=1/.test(location.search);
  /* ?typ=nemocnice&n=<adresa stránky> – odkaz „Na mape“ zo stránky nemocnice: na mape je len táto nemocnica, kým návštevník nehľadá inde */
  var only = typ === 'nemocnice' && !zzsOn && (/[?&]n=([a-z0-9-]+)/.exec(location.search) || [])[1] || '';
  if (only) only = '/nemocnica/' + only + '/';
  function dropOnly() {
    if (!only) return;
    only = '';
    try { history.replaceState(null, '', '?typ=' + typ); } catch (e) { /* bez histórie */ }
  }
  var ZZS_T = { 'AŠP': 'Ambulancia špecializovanej prepravy', 'RLP': 'Rýchla lekárska pomoc', 'RLP/MIJ': 'Rýchla lekárska pomoc / mobilná intenzívna jednotka', 'RV': 'Rýchla lekárska pomoc (stretávací režim)', 'RLZP': 'Rýchla lekárska a zdravotná pomoc', 'RZP': 'Rýchla zdravotná pomoc', 'RZP „S“': 'Rýchla zdravotná pomoc „S“', 'VZZS': 'Letecká záchranná služba' };
  var today = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function norm(s) { return (s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, ''); }
  function plural(n, f) { return n === 1 ? f[0] : n >= 2 && n <= 4 ? f[1] : f[2]; }
  function say(t) { msg.textContent = t; }
  function getLek() { return lek || (lek = fetch('/lekarne.json').then(function (r) { return r.json(); }).then(function (j) { return j.lekarne; })); }
  function skd(iso) { return +iso.slice(8, 10) + '. ' + +iso.slice(5, 7) + '.'; }
  function splitAddr(a) {
    var m = /^(.*?),?\s*(\d{3}\s?\d{2})\s+(.+)$/.exec(a || '');
    return m ? [m[1], m[3]] : [a || '', ''];
  }
  function evuc(kraj, pid) { return 'https://www.e-vuc.sk/index.html?page_id=' + pid; }
  function apsKind(n) { n = norm(n); return /zubn/.test(n) ? 'Zubná pohotovosť' : /deti/.test(n) ? 'Pre deti a dorast' : 'Pre dospelých'; }
  /* ambulancie: [lat, lon, názov, adresa, odbornosť, neprítomnosť, kraj, page_id]; pohotovosti: [lat, lon, názov, adresa, čas, druh, kraj, page_id] */
  var sluzba = null, sluzbaRaw = null;
  function cap(s) { return s ? s[0].toUpperCase() + s.slice(1) : ''; }
  /* /sluzba.json: pohotovosti p, nemocnice n [lat, lon, názov, adresa, druh, oddelenia, kraj, page_id, stránka nemocnice],
     pohotovostné lekárne lm {page_id: [lat, lon, názov, adresa, kraj]} a rozpis lr {dátum: [[page_id, čas]]} */
  function getSluzba() {
    return sluzba || (sluzba = fetch('/sluzba.json').then(function (r) { return r.json(); }).then(function (j) {
      sluzbaRaw = j;
      var out = { p: [], n: [], lp: [], z: [] };
      j.n.forEach(function (r) {
        var a = splitAddr(r[3]), x = [r[0], r[1], r[2], a[0], a[1], '', '', 'nem', r[7] ? evuc(r[6], r[7]) : ''];
        x.kind = cap(r[4]); x.odd = r[5]; if (r[8]) x.page = r[8]; out.n.push(x);
      });
      (j.lr[today] || []).forEach(function (e) {
        var m = j.lm[e[0]]; if (!m) return;
        var a = splitAddr(m[3]), x = [m[0], m[1], m[2], a[0], a[1], '', '', 'lp', evuc(m[4], e[0])];
        x.cas = e[1]; out.lp.push(x);
      });
      (j.z || []).forEach(function (r) {
        var x = [r[0], r[1], r[2], r[3], '', '', '', 'zzs', ''];
        x.kind = ZZS_T[r[4]] || 'Stanica záchrannej služby'; x.cas = r[5]; x.zzs = 1; out.z.push(x);
      });
      j.p.forEach(function (r) {
        var a = splitAddr(r[3]), x = [r[0], r[1], r[2], a[0], a[1], '', '', 'aps', evuc(r[6], r[7])];
        x.cas = r[4]; x.kind = apsKind(r[2]); out.p.push(x);
      });
      return out;
    }));
  }
  function getLekari() {
    return lekari || (lekari = fetch('/lekari.json').then(function (r) { return r.json(); }).then(function (j) {
      var out = { o: j.o, l: [] };
      j.l.forEach(function (r) {
        var a = splitAddr(r[3]), x = [r[0], r[1], r[2], a[0], a[1], '', '', 'amb', evuc(r[6], r[7])];
        x.odb = r[4]; x.abs = r[5] || null; out.l.push(x);
      });
      fillOdb(out);
      lekari._d = out;
      return out;
    }));
  }
  function fillOdb(d) {
    if (!odbSel || odbSel.options.length > 1) return;
    var cnt = {};
    d.l.forEach(function (x) { cnt[x.odb] = (cnt[x.odb] || 0) + 1; });
    var idx = Object.keys(cnt).filter(function (k) { return k >= 0 && d.o[k]; });
    var top = idx.slice().sort(function (a, b) { return cnt[b] - cnt[a]; }).slice(0, 8);
    function grp(label, keys) {
      var g = document.createElement('optgroup'); g.label = label;
      keys.forEach(function (k) { var o = document.createElement('option'); o.value = k; o.textContent = d.o[k] + ' (' + cnt[k] + ')'; g.append(o); });
      odbSel.append(g);
    }
    grp('Najčastejšie', top);
    grp('Všetky odbornosti', idx.sort(function (a, b) { return d.o[a].localeCompare(d.o[b], 'sk'); }));
    /* ?odb=Kardiológia – predvolená odbornosť (odkazy z 3D tela) */
    var q = (/[?&]odb=([^&]+)/.exec(location.search) || [])[1];
    if (q) { try { q = decodeURIComponent(q.replace(/\+/g, ' ')); } catch (e) { q = ''; } }
    var hit = q && idx.filter(function (k) { return d.o[k] === q; })[0];
    if (hit != null && hit !== undefined && hit !== '') { odbSel.value = hit; odb = String(hit); }
  }
  function load(t) {
    t = t || typ;
    if (t === 'nemocnice' && zzsOn) {
      return cache.zzs || (cache.zzs = getSluzba().then(function (d) { d.z.forEach(function (x, i) { x.id = 'zz' + i; x.t = 'nemocnice'; }); return d.z; }));
    }
    if (t === 'lekarne' && duty) {
      return cache.duty || (cache.duty = getSluzba().then(function (d) { d.lp.forEach(function (x, i) { x.id = 'lp' + i; x.t = 'lekarne'; }); return d.lp; }));
    }
    if (!cache[t]) {
      var T = TYP[t];
      cache[t] = (T.src ? (T.src === 'l' ? getLekari() : getSluzba()).then(function (d) { return d[T.src]; }) : T.f ? (miesta = miesta || fetch('/miesta.json').then(function (r) { return r.json(); })).then(function (j) {
        return j.m.filter(function (x) { return T.f.indexOf(x[7]) >= 0; });
      }) : getLek()).then(function (l) { l.forEach(function (x, i) { x.id = t + i; x.t = t; }); return l; });
    }
    return cache[t];
  }
  function dist(a, b) {
    var R = 6371, dLat = (b[0] - a[0]) * Math.PI / 180, dLon = (b[1] - a[1]) * Math.PI / 180;
    var x = Math.sin(dLat / 2) * Math.sin(dLat / 2) + Math.cos(a[0] * Math.PI / 180) * Math.cos(b[0] * Math.PI / 180) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
    return 2 * R * Math.asin(Math.sqrt(x));
  }
  function km(d) { return d < 1 ? Math.round(d * 100) * 10 + ' m' : d.toFixed(d < 10 ? 1 : 0).replace('.', ',') + ' km'; }

  /* ---------- otváracie hodiny (OSM: „Mo-Fr 08:00-12:00,13:00-16:00; Sa off“) ---------- */
  var DAYS = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'], SKD = { Mo: 'Po', Tu: 'Ut', We: 'St', Th: 'Št', Fr: 'Pi', Sa: 'So', Su: 'Ne', PH: 'sviatky' };
  function spansFor(oh, day) {
    if (!oh) return null;
    if (/24\/7/.test(oh)) return [[0, 1440]];
    var known = false, spans = [];
    oh.split(';').forEach(function (rule) {
      var m = /^\s*([A-Za-z,\- ]+?)\s+([\d:,\- ]+|off|closed)\s*$/.exec(rule.trim());
      if (!m) return;
      var ok = m[1].split(',').some(function (part) {
        var r = part.trim().split('-');
        if (r.length === 1) return r[0] === day;
        var a = (DAYS.indexOf(r[0]) + 6) % 7, b = (DAYS.indexOf(r[1]) + 6) % 7, x = (DAYS.indexOf(day) + 6) % 7;
        if (DAYS.indexOf(r[0]) < 0 || DAYS.indexOf(r[1]) < 0) return false;
        return a <= b ? x >= a && x <= b : x >= a || x <= b;
      });
      if (!ok) return;
      known = true; spans = [];
      if (/off|closed/.test(m[2])) return;
      m[2].split(',').forEach(function (s) {
        var t = /(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})/.exec(s);
        if (t) spans.push([+t[1] * 60 + +t[2], +t[3] * 60 + +t[4]]);
      });
    });
    return known ? spans : null;
  }
  function hm(m) { return Math.floor(m / 60) + ':' + ('0' + m % 60).slice(-2); }
  /* zatvorené dni z registra kraja (napr. 24. 12.) majú prednosť pred bežným časom */
  function closedToday(x) {
    var a = x[10]; if (!a || !a.length) return null;
    for (var i = 0; i < a.length; i++) if (a[i][0] <= today && today <= a[i][1]) return a[i];
    return null;
  }
  function stx(x) {
    var c = closedToday(x);
    if (c) return { open: false, text: c[0] === c[1] ? 'Dnes zatvorené' : 'Zatvorené do ' + skd(c[1]) };
    return status(x[5]);
  }
  var regData = null;
  function getReg() { return regData || (regData = fetch('/lekarne_reg.json').then(function (r) { return r.ok ? r.json() : { r: {} }; }).catch(function () { return { r: {} }; })); }
  function status(oh) {
    var now = new Date(), mins = now.getHours() * 60 + now.getMinutes();
    var sp = spansFor(oh, DAYS[now.getDay()]);
    if (sp === null) return null;
    for (var i = 0; i < sp.length; i++) {
      if (mins >= sp[i][0] && mins < sp[i][1]) return { open: true, text: sp[i][1] >= 1440 ? 'Otvorené nonstop' : 'Otvorené do ' + hm(sp[i][1]) };
    }
    for (i = 0; i < sp.length; i++) if (sp[i][0] > mins) return { open: false, text: 'Zatvorené · otvára o ' + hm(sp[i][0]) };
    return { open: false, text: 'Dnes už zatvorené' };
  }
  function skHours(oh) { return oh.replace(/\b(Mo|Tu|We|Th|Fr|Sa|Su|PH)\b/g, function (x) { return SKD[x]; }).replace(/\boff\b/g, 'zatvorené').replace(/;\s*/g, '\n'); }

  /* ---------- kategórie a filtre ---------- */
  var cats = root.querySelectorAll('[data-typ]');
  function syncCats() {
    cats.forEach(function (b) {
      var on = b.getAttribute('data-typ') === typ;
      b.setAttribute('aria-checked', on ? 'true' : 'false');
      b.tabIndex = on ? 0 : -1;
    });
    insBox.hidden = typ !== 'poistovne';
    if (odbSel) odbSel.parentNode.hidden = typ !== 'lekari';
    openBtn.hidden = !!TYP[typ].src;
    if (dutyBtn) { dutyBtn.hidden = typ !== 'lekarne'; dutyBtn.setAttribute('aria-pressed', duty && typ === 'lekarne' ? 'true' : 'false'); }
    if (zzsBtn) { zzsBtn.hidden = typ !== 'nemocnice'; zzsBtn.setAttribute('aria-pressed', zzsOn && typ === 'nemocnice' ? 'true' : 'false'); }
    root.style.setProperty('--cat', TYP[typ].color);
    var on = root.querySelector('[data-typ="' + typ + '"]'), row = on && on.parentNode;
    if (row && row.scrollWidth > row.clientWidth) row.scrollLeft = Math.max(0, on.offsetLeft - row.offsetLeft - 12);
  }
  cats.forEach(function (b, i) {
    var t = b.getAttribute('data-typ');
    b.addEventListener('click', function () { setTyp(t); });
    b.addEventListener('keydown', function (e) {
      if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
      e.preventDefault();
      var n = cats[(i + (e.key === 'ArrowRight' ? 1 : cats.length - 1)) % cats.length];
      n.focus(); n.click();
    });
  });
  function setTyp(t) {
    if (t === typ) return;
    if (only) { only = ''; place = null; showCtx(); if (map) map.fitBounds(SK, pad()); }
    typ = t; selected = null; ins = ''; if (TYP[t].src) openOnly = false;
    insBox.querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', b.getAttribute('data-ins') === '' ? 'true' : 'false'); });
    try { history.replaceState(null, '', typ === 'lekarne' ? location.pathname : '?typ=' + typ); } catch (e) { /* bez histórie */ }
    syncCats(); refresh();
  }
  if (dutyBtn) dutyBtn.addEventListener('click', function () {
    duty = !duty; selected = null; if (duty) { openOnly = false; openBtn.setAttribute('aria-pressed', 'false'); }
    syncCats(); refresh();
  });
  if (zzsBtn) zzsBtn.addEventListener('click', function () {
    if (only) { dropOnly(); clearPlace(); }
    zzsOn = !zzsOn; selected = null; syncCats(); refresh();
  });
  openBtn.addEventListener('click', function () {
    openOnly = !openOnly; openBtn.setAttribute('aria-pressed', openOnly ? 'true' : 'false'); refresh();
  });
  insBox.querySelectorAll('button').forEach(function (b) {
    b.addEventListener('click', function () {
      ins = b.getAttribute('data-ins');
      insBox.querySelectorAll('button').forEach(function (o) { o.setAttribute('aria-pressed', o === b ? 'true' : 'false'); });
      refresh();
    });
  });
  if (odbSel) odbSel.addEventListener('change', function () { odb = odbSel.value; selected = null; refresh(); });
  function filtered(l) {
    return l.filter(function (x) {
      if (only && x.page !== only) return false;
      if (ins && x[7] !== ins) return false;
      if (typ === 'lekari' && odb !== '' && String(x.odb) !== odb) return false;
      if (openOnly) { var s = stx(x); if (!s || !s.open) return false; }
      return true;
    });
  }

  /* ---------- mapa ---------- */
  var SK = [[47.73, 16.83], [49.61, 22.57]];
  /* podklad: vektorová mapa OpenFreeMap (MapLibre, ostrá a plynulá, tmavá aj svetlá bez CSS filtra);
     bez WebGL alebo pri chybe načítania rastrové dlaždice OpenStreetMap */
  var STYLE = { dark: 'https://tiles.openfreemap.org/styles/dark', light: 'https://tiles.openfreemap.org/styles/positron' };
  function eff() { return document.documentElement.dataset.eff === 'dark' ? 'dark' : 'light'; }
  function script(src) {
    return new Promise(function (res, rej) { var s = document.createElement('script'); s.src = src; s.onload = res; s.onerror = rej; document.body.append(s); });
  }
  function addCss(href) { var css = document.createElement('link'); css.rel = 'stylesheet'; css.href = href; document.head.append(css); }
  function webgl() {
    try { var c = document.createElement('canvas'); return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl'))); } catch (e) { return false; }
  }
  function leaflet() {
    if (window.L) return Promise.resolve();
    addCss('/vendor/leaflet/leaflet.css');
    var gl = webgl() ? (addCss('/vendor/maplibre/maplibre-gl.css'), script('/vendor/maplibre/maplibre-gl.js')) : null;
    return script('/vendor/leaflet/leaflet.js').then(function () {
      return gl ? gl.then(function () { return script('/vendor/maplibre/leaflet-maplibre-gl.js'); }).catch(function () {}) : null;
    });
  }
  /* úprava štýlu: slovenské názvy miest a v tmavom režime čitateľnejšie cesty a nápisy (farby „Nočný pulz“) */
  function tune(gm) {
    var dark = eff() === 'dark', ls = (gm.getStyle() || {}).layers || [];
    var P = dark ? {
      background: '#0d131a', water: '#0b2030', waterway: '#0f2a3d', landuse_residential: '#151c25', landcover_wood: '#101c17', landuse_park: '#101c17',
      highway_minor: '#222b36', highway_major_inner: '#2b3643', highway_major_casing: '#3a4655', highway_major_subtle: '#2f3a47',
      highway_motorway_inner: '#4a5563', highway_motorway_casing: '#5a6574', highway_motorway_subtle: '#3a4655',
      boundary_country_z5: '#56627a', boundary_state: '#3a4655', building: '#121820'
    } : null;
    if (satMode) {
      ls.forEach(function (l) {
        try {
          if (l.type !== 'symbol') gm.setLayoutProperty(l.id, 'visibility', 'none');
          else {
            if (/^(place_|label_(other|village|town|state|city|country))/.test(l.id) && l.layout && l.layout['text-field'])
              gm.setLayoutProperty(l.id, 'text-field', ['coalesce', ['get', 'name:sk'], ['get', 'name:latin'], ['get', 'name']]);
            gm.setPaintProperty(l.id, 'text-color', '#ffffff'); gm.setPaintProperty(l.id, 'text-halo-color', 'rgba(0,0,0,.85)'); gm.setPaintProperty(l.id, 'text-halo-width', 1.6); }
        } catch (e) { /* vrstva bez textu */ }
      });
    }
    ls.forEach(function (l) {
      if (satMode) return;
      try {
        if (l.type === 'symbol' && /^(place_|label_(other|village|town|state|city|country))/.test(l.id) && l.layout && l.layout['text-field'])
          gm.setLayoutProperty(l.id, 'text-field', ['coalesce', ['get', 'name:sk'], ['get', 'name:latin'], ['get', 'name']]);
        if (!P) return;
        if (l.type === 'symbol' && /^place_/.test(l.id)) {
          gm.setPaintProperty(l.id, 'text-color', /city|country|state/.test(l.id) ? '#d4dbe4' : /town/.test(l.id) ? '#b3bdca' : '#8e99a8');
          gm.setPaintProperty(l.id, 'text-halo-color', 'rgba(5,7,10,.85)');
        } else if (l.type === 'symbol' && /name/.test(l.id)) {
          gm.setPaintProperty(l.id, 'text-color', /water/.test(l.id) ? '#5b8db3' : '#7d8896');
          gm.setPaintProperty(l.id, 'text-halo-color', 'rgba(5,7,10,.85)');
        } else {
          var key = Object.keys(P).filter(function (k) { return l.id.indexOf(k) === 0; })[0];
          if (!key) return;
          var prop = l.type === 'background' ? 'background-color' : l.type === 'fill' ? 'fill-color' : l.type === 'line' ? 'line-color' : null;
          if (prop) gm.setPaintProperty(l.id, prop, P[key]);
        }
      } catch (e) {}
    });
  }
  /* satelitná mapa: ortofotomozaika SR (© GKÚ, NLC; dlaždice Freemap.sk); popisy obcí a ciest ostanú z vektorovej mapy */
  var satMode = false, satLayer = null, glLayer = null, osmLayer = null;
  try { satMode = localStorage.getItem('mapa.sat') === '1'; } catch (e) { /* bez úložiska */ }
  function setSat(on) {
    satMode = on;
    try { localStorage.setItem('mapa.sat', on ? '1' : '0'); } catch (e) { /* bez úložiska */ }
    if (!map) return;
    if (on) {
      if (!satLayer) satLayer = L.tileLayer('https://ofmozaika.tiles.freemap.sk/{z}/{x}/{y}.jpg', { pane: 'satPane', maxZoom: 20, maxNativeZoom: 19, minZoom: 7,
        attribution: 'Ortofoto © <a href="https://www.geoportal.sk/">GKÚ</a>, NLC · <a href="https://www.freemap.sk/">Freemap.sk</a>' });
      satLayer.addTo(map);
      if (osmLayer) map.removeLayer(osmLayer);
    } else {
      if (satLayer) map.removeLayer(satLayer);
      if (osmLayer && !map.hasLayer(osmLayer)) osmLayer.addTo(map);
    }
    mapEl.classList.toggle('sat', on);
    var gm = glLayer && glLayer.getMaplibreMap && glLayer.getMaplibreMap();
    if (gm) { try { if (on) tune(gm); else gm.setStyle(STYLE[eff()]); } catch (e) { /* štýl sa ešte načítava */ } }
    if (layerCtl) layerCtl.querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', (b.getAttribute('data-sat') === '1') === on ? 'true' : 'false'); });
  }
  var layerCtl = null;
  function layerControl() {
    var C = L.Control.extend({ options: { position: desktop.matches ? 'topright' : 'bottomright' }, onAdd: function () {
      var d = L.DomUtil.create('div', 'mapa-layers'); d.setAttribute('role', 'group'); d.setAttribute('aria-label', 'Podklad mapy');
      [['0', 'Mapa'], ['1', 'Satelit']].forEach(function (o) {
        var b = L.DomUtil.create('button', '', d); b.type = 'button'; b.textContent = o[1]; b.setAttribute('data-sat', o[0]);
        b.setAttribute('aria-pressed', (o[0] === '1') === satMode ? 'true' : 'false');
        L.DomEvent.on(b, 'click', function () { setSat(o[0] === '1'); });
      });
      L.DomEvent.disableClickPropagation(d);
      layerCtl = d; return d;
    } });
    new C().addTo(map);
  }
  function baseLayer() {
    var osm = '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
    if (window.maplibregl && L.maplibreGL) {
      try {
        var b = glLayer = L.maplibreGL({ style: STYLE[eff()], attribution: '<a href="https://openfreemap.org">OpenFreeMap</a> © <a href="https://www.openmaptiles.org/">OpenMapTiles</a> ' + osm }).addTo(map);
        mapEl.classList.add('vec');
        var gm = b.getMaplibreMap && b.getMaplibreMap();
        if (gm) { gm.on('style.load', function () { tune(gm); }); if (gm.isStyleLoaded && gm.isStyleLoaded()) tune(gm); }
        var cur = eff();
        new MutationObserver(function () {
          var e = eff(); if (e === cur) return; cur = e;
          try { b.getMaplibreMap().setStyle(STYLE[e]); } catch (er) {}
        }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-eff'] });
        return;
      } catch (e) { mapEl.classList.remove('vec'); }
    }
    osmLayer = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: osm }).addTo(map);
  }
  function initMap() {
    map = L.map(mapEl, { zoomControl: false, attributionControl: true, zoomSnap: 0.5, wheelPxPerZoomLevel: 120, tap: true });
    map.attributionControl.setPrefix(false);
    map.fitBounds(SK, pad());
    map.createPane('satPane').style.zIndex = 150;
    baseLayer();
    layerControl();
    if (satMode) setSat(true);  // až po nastavení pohľadu, inak Leaflet odloží onAdd a mapa MapLibre ešte neexistuje
    L.control.zoom({ position: 'bottomright', zoomInTitle: 'Priblížiť', zoomOutTitle: 'Oddialiť' }).addTo(map);
    layer = L.layerGroup().addTo(map);
    var t = null;
    map.on('moveend', function () { clearTimeout(t); t = setTimeout(refresh, 80); });
    mapEl.classList.add('ready');
    /* veľkosť mapy sa môže zmeniť po načítaní písma alebo zmene veľkosti písma; kým s mapou nikto nehýbal, znova ukáž celé Slovensko */
    var touched = false;
    map.on('dragstart zoomstart', function (e) { if (!fitting) touched = true; });
    var fitting = false, lastW = mapEl.clientWidth, lastH = mapEl.clientHeight;
    if (window.ResizeObserver) new ResizeObserver(function () {
      var w = mapEl.clientWidth, h = mapEl.clientHeight; if (w === lastW && h === lastH) return; lastW = w; lastH = h;
      map.invalidateSize({ pan: false });
      if (!touched) { fitting = true; map.fitBounds(SK, pad()); setTimeout(function () { fitting = false; }, 50); }
    }).observe(mapEl);
  }
  /* časť mapy zakrytá panelom: na mobile hore vyhľadávanie a dole panel (na počítači je panel vedľa mapy) */
  function pad() {
    if (desktop.matches) return { paddingTopLeft: [30, 30], paddingBottomRight: [70, 30] };
    var top = root.querySelector('.mapa-top'), t = top ? top.offsetTop + top.offsetHeight + 8 : 120;
    var z = parseFloat(getComputedStyle(root).getPropertyValue('--z')) || 1;  // mapa má vlastný zoom 1, ovládanie je zväčšené
    return { paddingTopLeft: [12, t * z], paddingBottomRight: [12, (peekH() + 12) * z] };
  }
  /* výška zbaleného panelu = výška jeho hlavičky (mení sa s veľkosťou písma a obsahom) */
  function peekH() { var h = $('lek-sheet-head'); return h ? Math.min(h.offsetHeight + 4, root.clientHeight * 0.5) : 118; }
  function syncPeek() { root.style.setProperty('--peek', peekH() + 'px'); }
  function focusOn(ll, z) {
    var dx = 0, dy = desktop.matches ? 0 : (sheetState === 'peek' ? 10 : mapEl.clientHeight * (sheetState === 'card' ? 0.17 : 0.24));
    var p = map.project(ll, z).add([-dx, dy]);
    map.setView(map.unproject(p, z), z, { animate: !reduce });
  }
  function pinIcon(x, sel) {
    var t = x.t, extra = t === 'poistovne' ? '<b>' + (x[7] === 'vszp' ? 'V' : x[7] === 'dovera' ? 'D' : 'U') + '</b>'
      : t === 'pohotovost' ? '<b>' + (x.kind === 'Zubná pohotovosť' ? 'Z' : x.kind === 'Pre deti a dorast' ? 'D' : 'A') + '</b>' : '';
    var s = stx(x);
    return L.divIcon({
      className: 'mapa-pin-wrap',
      html: '<span class="mapa-pin' + (sel ? ' sel' : '') + (s && s.open ? ' open' : '') + '" style="--c:' + TYP[t].color + '"><i>' + svg(t, 14) + '</i>' + (extra || '<em></em>') + '</span>',
      iconSize: [44, 26], iconAnchor: [22, 13]
    });
  }
  function draw(items) {
    if (!map) return;
    layer.clearLayers();
    var z = map.getZoom(), b = map.getBounds().pad(0.25), vis = items.filter(function (x) { return b.contains([x[0], x[1]]); });
    {
      // hladné zoskupovanie: stredy skupín sú od seba aspoň R px, takže sa značky (44 × 26 px) neprekrývajú
      var R = z >= 18 ? 0 : 54, hash = {}, groups = [], selX = null;
      var ranked = [];
      vis.forEach(function (x) {
        if (x.id === selected) { selX = x; return; }  // vybrané miesto vždy samostatne
        if (rank[x.id]) { ranked.push(x); return; }   // očíslované miesta zo zoznamu vždy samostatne
        var p = map.project([x[0], x[1]], z), hit = null;
        var cx = R ? Math.floor(p.x / R) : 0, cy = R ? Math.floor(p.y / R) : 0;
        if (R) {
          for (var i = -1; i <= 1 && !hit; i++) for (var j = -1; j <= 1 && !hit; j++) {
            (hash[(cx + i) + ':' + (cy + j)] || []).some(function (g) {
              if (Math.abs(g.p.x - p.x) < R && Math.abs(g.p.y - p.y) < R * 0.75) { hit = g; return true; }
              return false;
            });
          }
        }
        if (hit) hit.items.push(x);
        else { var g = { p: p, items: [x] }; groups.push(g); if (R) (hash[cx + ':' + cy] = hash[cx + ':' + cy] || []).push(g); }
      });
      var grid = {};
      groups.forEach(function (g, i) { grid[i] = g.items; grid[i].c = map.unproject(g.p, z); });
      Object.keys(grid).forEach(function (k) {
        var g = grid[k];
        if (g.length === 1) {
          var m1 = L.marker([g[0][0], g[0][1]], { icon: pinIcon(g[0], false), title: g[0][2], riseOnHover: true });
          m1.on('click', function () { select(g[0], true); });
          return layer.addLayer(m1);
        }
        var size = g.length < 10 ? 36 : g.length < 100 ? 42 : 48;
        var m = L.marker(g.c, {
          title: g.length + ' ' + plural(g.length, TYP[typ].forms) + ' – priblížiť',
          icon: L.divIcon({ className: 'mapa-pin-wrap', html: '<span class="mapa-cl" style="--c:' + TYP[typ].color + ';--s:' + size + 'px">' + g.length + '</span>', iconSize: [size, size], iconAnchor: [size / 2, size / 2] })
        });
        m.on('click', function () {
          var bb = L.latLngBounds(g.map(function (x) { return [x[0], x[1]]; }));
          map.fitBounds(bb, { padding: [60, 60], maxZoom: 16, animate: !reduce });
        });
        layer.addLayer(m);
      });
      ranked.forEach(function (x) {
        var n = rank[x.id], st = stx(x);
        var mk = L.marker([x[0], x[1]], { title: n + '. ' + x[2], zIndexOffset: 500 - n, riseOnHover: true,
          icon: L.divIcon({ className: 'mapa-pin-wrap', html: '<span class="mapa-num' + (st && st.open ? ' open' : '') + '" style="--c:' + TYP[x.t].color + '">' + n + '</span>', iconSize: [30, 30], iconAnchor: [15, 15] }) });
        mk.on('click', function () { select(x, true); });
        layer.addLayer(mk);
      });
      if (selX) {
        var ms = L.marker([selX[0], selX[1]], { icon: pinIcon(selX, true), title: selX[2], zIndexOffset: 1000 });
        ms.on('click', function () { select(selX, true); });
        layer.addLayer(ms);
      }
    }
    if (here) {
      if (!meMarker) meMarker = L.marker(here, { icon: L.divIcon({ className: 'mapa-pin-wrap', html: '<span class="mapa-me"></span>', iconSize: [22, 22], iconAnchor: [11, 11] }), title: 'Vaša poloha', keyboard: false, zIndexOffset: 2000 });
      meMarker.setLatLng(here); layer.addLayer(meMarker);
    }
  }

  /* ---------- zoznam ---------- */
  /* miesto, okolo ktorého sa zoznam radí (mesto, poloha, hľadaná obec); drží sa pri posune mapy aj zmene kategórie */
  var place = null, ctxBox = $('lek-ctx'), ctxName = $('lek-ctx-n'), hereBtn = $('lek-here'), NEAR_KM = 10;
  var rank = {}, ctxLab = $('lek-ctx-l'), ctxBtn = $('lek-ctx-x');
  function showCtx() {
    if (!place) { ctxBox.hidden = true; return; }
    ctxBox.hidden = false;
    ctxLab.textContent = only ? '' : place.sel ? 'Najbližšie k:' : 'Okolie:';
    ctxName.textContent = place.n;
    ctxBtn.textContent = only ? 'Všetky nemocnice' : place.sel && place.prev ? 'Späť: ' + place.prev.n : 'Zmeniť miesto';
    ctxBox.classList.toggle('is-sel', !!place.sel);
  }
  function setPlace(n, ll, z, bb, noMove) {
    dropOnly();
    place = { n: n, ll: ll };
    showCtx(); hereBtn.hidden = true; selected = null;
    if (!desktop.matches) setSheet('half');
    if (map && !noMove) {
      if (bb) {
        var o = pad(); o.maxZoom = 14; o.animate = !reduce;
        if (!desktop.matches) o.paddingBottomRight = [10, mapEl.clientHeight * 0.5];
        map.fitBounds(bb, o);
      } else focusOn(ll, z || 13);
    }
    refresh();
  }
  function clearPlace() {
    dropOnly();
    place = null; here = null; selected = null; rank = {}; ctxBox.hidden = true; hereBtn.hidden = true; q.value = '';
    if (map) map.fitBounds(SK, pad());
    refresh();
  }
  ctxBtn.addEventListener('click', function () {
    if (place && place.sel && place.prev) { var p0 = place.prev; selected = null; place = p0; showCtx(); if (map) focusOn(p0.ll, 13); refresh(); }
    else clearPlace();
  });
  hereBtn.addEventListener('click', function () {
    var c = map.getCenter();
    setPlace('vybraná časť mapy', [c.lat, c.lng], null, null, true);
  });
  function refresh() {
    load().then(function (all) {
      var items = filtered(all);
      if (place) return refreshNear(items);
      rank = {};
      draw(items);
      var inView = map ? items.filter(function (x) { return map.getBounds().contains([x[0], x[1]]); }) : items;
      var ref = here && map && map.getBounds().contains(here) ? here : map ? [map.getCenter().lat, map.getCenter().lng] : [48.7, 19.5];
      inView.forEach(function (x) { x.d = dist(ref, x); });
      inView.sort(function (a, b) { return a.d - b.d; });
      var n = inView.length, T = TYP[typ];
      if (typ === 'nemocnice' && zzsOn) T = { forms: ['stanica záchrannej služby', 'stanice záchrannej služby', 'staníc záchrannej služby'], none: 'žiadna stanica záchrannej služby' };
      if (typ === 'lekarne' && duty) T = { forms: ['lekáreň s pohotovostnou službou dnes', 'lekárne s pohotovostnou službou dnes', 'lekární s pohotovostnou službou dnes'], none: 'žiadna lekáreň s pohotovostnou službou dnes' };
      var whole = !map || map.getZoom() < 8.5;
      say(n ? (whole ? n + ' ' + plural(n, T.forms) + (openOnly ? ', ktoré sú teraz otvorené' : '') + ' na Slovensku'
        : n + ' ' + plural(n, T.forms) + (openOnly ? ' otvorených' : '') + ' v tejto oblasti')
        : (openOnly ? 'Teraz tu nie je otvorená ' + T.none.replace('žiadna ', '') + '.' : 'V tejto oblasti nie je ' + T.none + '.'));
      renderList(inView.slice(0, 40), whole && !here);
    }).catch(function () { say('Zoznam sa nepodarilo načítať. Skúste obnoviť stránku.'); });
  }
  /* celé Slovensko bez polohy: namiesto náhodného zoznamu ponuka, kde hľadať */
  var MESTA = [['Bratislava', 48.1486, 17.1077], ['Košice', 48.7164, 21.2611], ['Prešov', 48.9984, 21.2339], ['Žilina', 49.2231, 18.7394],
    ['Banská Bystrica', 48.7395, 19.1535], ['Nitra', 48.3069, 18.0864], ['Trnava', 48.3774, 17.5883], ['Trenčín', 48.8945, 18.0444]];
  function startCard() {
    var li = el('li', 'mapa-start');
    li.append(el('p', 'ms-h', 'Kde hľadáte?'), el('p', 'ms-t', 'Napíšte obec alebo ulicu do poľa hore, alebo použite polohu – zoznam ukáže najbližšie miesta a čo je práve otvorené.'));
    var me = el('button', 'mapa-btn pri ms-me', 'Použiť moju polohu'); me.type = 'button';
    me.addEventListener('click', function () { $('lek-geo').click(); });
    li.append(me, el('p', 'ms-l', 'Alebo vyberte mesto'));
    var row = el('div', 'ms-mesta');
    MESTA.forEach(function (m) {
      var b = el('button', 'mapa-chip', m[0]); b.type = 'button';
      b.addEventListener('click', function () { q.value = m[0]; setPlace(m[0], [m[1], m[2]], 13); });
      row.append(b);
    });
    li.append(row);
    if (typ === 'nemocnice') { var a = el('a', 'ms-more', 'Zoznam všetkých nemocníc podľa krajov →'); a.href = '/nemocnice/'; li.append(a); }
    return li;
  }
  var GENERIC = /^(lekáreň|lekaren|lekáreň plus|pharmacy|optika|očná optika)$/i;
  /* názvy z registra krajov sú dlhé („Druh, ulica, obec, (prevádzkovateľ)“): v zozname prevádzkovateľ, druh je v riadku pod ním */
  function listName(x) {
    var n = (x[2] || '').trim();
    if (GENERIC.test(n) && x[4]) return n + ' · ' + x[4];
    var m = /^(.*?),.*\(([^()]+)\)\s*$/.exec(n);
    if (m && (x.t === 'nemocnice' || x.t === 'lekari')) return m[2].trim();
    if (m && n.length > 60) return m[1].trim();
    return n;
  }
  function typForms() {
    var T = TYP[typ];
if (typ === 'nemocnice' && zzsOn) T = { forms: ['stanica záchrannej služby', 'stanice záchrannej služby', 'staníc záchrannej služby'], none: 'žiadna stanica záchrannej služby' };
    if (typ === 'lekarne' && duty) T = { forms: ['lekáreň s pohotovostnou službou dnes', 'lekárne s pohotovostnou službou dnes', 'lekární s pohotovostnou službou dnes'] };
    return T.forms;
  }
  function refreshNear(items) {
    var ref = place.ll, R = place.sel ? 2 : NEAR_KM;
    items.forEach(function (x) { x.d = x.id === selected ? -1 : dist(ref, x); });
    var sorted = items.slice().sort(function (a, b) { return a.d - b.d; });
    var n = 0; while (n < sorted.length && sorted[n].d <= R) n++;
    if (place.sel && sorted.length && sorted[0].id === selected) n--;
    var F = typForms(), top = sorted.slice(0, 40);
    rank = {}; var k = 0;
    top.forEach(function (x) { if (x.id !== selected && k < 20) rank[x.id] = ++k; });
    draw(items);
    if (!sorted.length) say(openOnly ? 'Teraz nie je otvorené nič z tejto kategórie.' : 'V tejto kategórii nič nie je.');
    else if (only) say('Na mape je len táto nemocnica');
    else if (place.sel) say(n > 0 ? n + ' ' + plural(n, F) + ' do 2 km od vybranej' : 'Do 2 km nič ďalšie – najbližšie ' + F[2] + ':');
    else if (n) say(n + ' ' + plural(n, F) + (openOnly ? ' otvorených' : '') + ' do ' + R + ' km');
    else say('Do ' + R + ' km nič – najbližšie ' + F[2] + ':');
    // mapu niekto posunul ďaleko od miesta → ponúknuť hľadanie v novej časti mapy
    if (map) {
      var c = map.getCenter(), bnd = map.getBounds(), cl = [c.lat, c.lng];
      var viewR = dist(cl, [bnd.getNorth(), bnd.getEast()]);
      hereBtn.hidden = dist(cl, ref) < Math.max(3, viewR * 0.6);
    }
    renderList(top, false);
  }
  function renderList(items, noDist) {
    listEl.replaceChildren();
    sheet.classList.toggle('is-sel', !!selected);  // na mobile pri vybranom mieste skryť počet a filtre, nech je vidno kartu
    if (noDist && !duty && !openOnly) { listEl.append(startCard()); return; }
    if (!items.length) {
      var e = el('li', 'mapa-empty');
      e.append(el('p', null, 'Oddiaľte mapu, hľadajte inú obec' + (openOnly ? ' alebo vypnite „Otvorené teraz“.' : '.')));
      listEl.append(e); return;
    }
    items.forEach(function (x) {
      var li = el('li', 'mapa-item' + (selected === x.id ? ' sel' : ''));
      li.id = 'pl-' + x.id; li.style.setProperty('--c', TYP[x.t].color);
      if (selected === x.id) { li.classList.add('has-card'); li.append(detailCard(x)); listEl.append(li); return; }
      var main = el('button', 'mapa-main'); main.type = 'button';
      var ic = el('span', 'mapa-ic');
      if (x.id === selected && place && place.sel) { ic.classList.add('is-sel'); ic.innerHTML = svg(x.t, 18); }
      else if (rank[x.id]) { ic.classList.add('num'); ic.textContent = rank[x.id]; }
      else ic.innerHTML = svg(x.t, 18);
      var body = el('span', 'mapa-body');
      body.append(el('span', 'mapa-name', listName(x)));
      var noHours = false;
      var s = stx(x);
      var meta = el('span', 'mapa-meta');
      if (x.t === 'lekari') {
        var kd = lekariOdb(x) || ((/^(.*?),/.exec(x[2] || '') || [])[1] || '');
        if (kd) meta.append(el('span', 'mapa-kind', kd));
        if (x.abs && x.abs[1] >= today) meta.append(el('span', 'mapa-st off', x.abs[0] <= today ? 'Neprítomnosť do ' + skd(x.abs[1]) : 'Neprítomnosť ' + skd(x.abs[0]) + '–' + skd(x.abs[1])));
      } else if (x[7] === 'lp') {
        meta.append(el('span', 'mapa-kind', 'Pohotovostná služba'));
        meta.append(el('span', 'mapa-st on', 'Dnes ' + (/^0:00 - 24:00/.test(x.cas) ? 'nonstop' : x.cas.replace(/ - /g, '–'))));
      } else if (x.t === 'nemocnice') {
        meta.append(el('span', 'mapa-kind', x.kind));
        if (x.zzs && x.cas) meta.append(el('span', 'mapa-st na', x.cas));
      } else if (x.t === 'pohotovost') {
        meta.append(el('span', 'mapa-kind', x.kind));
        meta.append(el('span', 'mapa-st na', x.cas ? 'Ordinačný čas ' + x.cas.replace(/ - /g, '–') : 'Čas neuvedený'));
      } else {
        if (LABEL[x[7]] && x.t !== 'lekarne') meta.append(el('span', 'mapa-kind', LABEL[x[7]]));
        if (s) meta.append(el('span', 'mapa-st ' + (s.open ? 'on' : 'off'), s.text)); else noHours = true;
      }
      if (meta.childNodes.length) body.append(meta);
      var adr = el('span', 'mapa-addr', [x[3], x[4]].filter(Boolean).join(', ') || 'Adresa neuvedená');
      if (noHours) adr.append(el('span', 'mapa-nh', ' · hodiny neuvedené'));
      body.append(adr);
      main.append(ic, body);
      if (x.id === selected && place && place.sel) main.append(el('span', 'mapa-tag-sel', 'Vybraná'));
      else if (!noDist && x.d != null && x.d >= 0) main.append(el('span', 'mapa-dist', km(x.d)));
      main.addEventListener('click', function () { select(x, false); });
      li.append(main);
      var acts = el('div', 'mapa-acts');
      var nav = el('a', 'mapa-btn pri', 'Navigovať'); nav.href = 'https://www.google.com/maps/dir/?api=1&destination=' + x[0] + ',' + x[1]; nav.target = '_blank'; nav.rel = 'noopener';
      acts.append(nav);
      if (x[6]) { var tel = el('a', 'mapa-btn', 'Zavolať'); tel.href = 'tel:' + x[6].replace(/[^\d+]/g, ''); acts.append(tel); }
      if (x[8]) { var w = el('a', 'mapa-btn', x.t === 'lekari' || x.t === 'pohotovost' || x.t === 'nemocnice' || x[7] === 'lp' ? 'Detail v registri' : 'Web'); w.href = x[8]; w.target = '_blank'; w.rel = 'noopener'; acts.append(w); }
      if (x.page) { var pg = el('a', 'mapa-btn', 'O nemocnici'); pg.href = x.page; acts.append(pg); }
      if (x.odd) {
        var dd = el('details', 'mapa-hours'); dd.append(el('summary', null, 'Oddelenia'), el('p', null, x.odd)); acts.append(dd);
      }
      if (x[5]) {
        var d = el('details', 'mapa-hours'), su = el('summary', null, 'Otváracie hodiny');
        d.append(su, el('pre', null, skHours(x[5]))); acts.append(d);
      }
      li.append(acts);
      listEl.append(li);
    });
  }
  /* ---------- karta vybraného miesta: letecký pohľad, stav, kontakty, hodiny ---------- */
  var KIND = { lekarne: 'Lekáreň', pohotovost: 'Pohotovosť', lekari: 'Ambulancia', nemocnice: 'Nemocnica', pomocky: 'Zdravotnícke pomôcky', optiky: 'Optika', poistovne: 'Pobočka poisťovne' };
  function aerial(lat, lon) {
    var z = 18, n = Math.pow(2, z), px = (lon + 180) / 360 * n * 256;
    var py = (1 - Math.log(Math.tan(lat * Math.PI / 180) + 1 / Math.cos(lat * Math.PI / 180)) / Math.PI) / 2 * n * 256;
    var tx = Math.floor(px / 256), ty = Math.floor(py / 256);
    var box = el('div', 'mc-air'), grid = el('div', 'mc-tiles');
    grid.style.transform = 'translate(' + (-(px - (tx - 1) * 256)) + 'px,' + (-(py - (ty - 1) * 256)) + 'px)';
    for (var j = -1; j <= 1; j++) for (var i = -1; i <= 1; i++) {
      var im = document.createElement('img'); im.alt = ''; im.loading = 'lazy'; im.decoding = 'async';
      im.src = 'https://ofmozaika.tiles.freemap.sk/' + z + '/' + (tx + i) + '/' + (ty + j) + '.jpg';
      im.onerror = function () { this.style.visibility = 'hidden'; };
      grid.append(im);
    }
    box.append(grid, el('span', 'mc-pin'));
    return box;
  }
  function weekHours(oh) {
    var order = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'], todayK = DAYS[new Date().getDay()], rows = [], any = false;
    order.forEach(function (d) {
      var sp = spansFor(oh, d);
      if (sp !== null) any = true;
      rows.push([d, sp === null ? 'neuvedené' : sp.length ? sp.map(function (a) { return a[1] >= 1440 && a[0] === 0 ? 'nonstop' : hm(a[0]) + '–' + hm(a[1]); }).join(', ') : 'zatvorené']);
    });
    if (!any) return null;
    var t = el('table', 'mc-week');
    rows.forEach(function (r) {
      var tr = el('tr', r[0] === todayK ? 'today' : null);
      tr.append(el('th', null, SKD[r[0]]), el('td', null, r[1])); t.append(tr);
    });
    return t;
  }
  function dutyDates(x) {
    if (!sluzbaRaw || x.t !== 'lekarne') return [];
    var ids = Object.keys(sluzbaRaw.lm || {}).filter(function (k) { var m = sluzbaRaw.lm[k]; return dist([x[0], x[1]], m) < 0.05; });
    if (!ids.length) return [];
    var out = [];
    Object.keys(sluzbaRaw.lr || {}).sort().forEach(function (d) {
      if (d < today || out.length >= 4) return;
      sluzbaRaw.lr[d].forEach(function (e) { if (ids.indexOf(String(e[0])) >= 0 && out.length < 4) out.push([d, e[1]]); });
    });
    return out;
  }
  function detailCard(x) {
    var c = el('div', 'mc'), top = aerial(x[0], x[1]);
    top.append(el('span', 'mc-kind', x.zzs ? 'Záchranná služba' : x[7] === 'lp' ? 'Pohotovostná lekáreň' : (LABEL[x[7]] && x.t !== 'lekarne' ? LABEL[x[7]] : KIND[x.t] || '')));
    if (place && place.prev && x.d >= 0) top.append(el('span', 'mc-dist', km(x.d)));
    c.append(top);
    var b = el('div', 'mc-body');
    b.append(el('h3', 'mc-name', listName(x)));
    var s = stx(x);
    if (x.t === 'lekari') {
      var od = lekariOdb(x) || ((/^(.*?),/.exec(x[2] || '') || [])[1] || '');
      if (od) b.append(el('p', 'mc-sub', od));
      if (x.abs && x.abs[1] >= today) b.append(el('p', 'mc-st off', x.abs[0] <= today ? 'Neprítomnosť do ' + skd(x.abs[1]) : 'Neprítomnosť ' + skd(x.abs[0]) + '–' + skd(x.abs[1])));
    } else if (x.kind) b.append(el('p', 'mc-sub', x.kind));
    if (x[7] === 'lp') b.append(el('p', 'mc-st on', 'Dnes pohotovosť ' + (/^0:00 - 24:00/.test(x.cas) ? 'nonstop' : x.cas.replace(/ - /g, '–'))));
    else if (x.zzs) b.append(el('p', 'mc-st na', 'Prevádzka ' + x.cas));
    else if (x.cas) b.append(el('p', 'mc-st na', 'Ordinačný čas ' + x.cas.replace(/ - /g, '–')));
    else if (s) b.append(el('p', 'mc-st ' + (s.open ? 'on' : 'off'), s.text));
    var adr = [x[3], x[4]].filter(Boolean).join(', ');
    if (adr) b.append(el('p', 'mc-adr', adr));
    if (x.zzs) {
      b.append(el('p', 'mc-note', 'Sídlo stanice podľa vyhlášky MZ SR č. 116/2025 Z. z. – poloha obce alebo jej časti, nie presná adresa. Stanica neprijíma pacientov: pri ohrození života volajte 155 alebo 112.'));
      c.append(b); return c;
    }
    var acts = el('div', 'mc-acts');
    var nav = el('a', 'mapa-btn pri', 'Navigovať'); nav.href = 'https://www.google.com/maps/dir/?api=1&destination=' + x[0] + ',' + x[1]; nav.target = '_blank'; nav.rel = 'noopener';
    acts.append(nav);
    if (x[6]) { var tel = el('a', 'mapa-btn', 'Zavolať ' + x[6]); tel.href = 'tel:' + x[6].replace(/[^\d+]/g, ''); acts.append(tel); }
    if (x[8]) { var w = el('a', 'mapa-btn', x.t === 'lekari' || x.t === 'pohotovost' || x.t === 'nemocnice' || x[7] === 'lp' ? 'Detail v registri' : 'Web'); w.href = x[8]; w.target = '_blank'; w.rel = 'noopener'; acts.append(w); }
    if (x.page) { var pg = el('a', 'mapa-btn', 'O nemocnici'); pg.href = x.page; acts.append(pg); }
    var sh = el('button', 'mapa-btn', 'Zdieľať'); sh.type = 'button';
    sh.addEventListener('click', function () {
      var gm = 'https://www.google.com/maps/search/?api=1&query=' + x[0] + ',' + x[1];
      var txt = listName(x) + (adr ? ', ' + adr : '') + '\n' + gm;
      if (navigator.share) navigator.share({ title: listName(x), text: txt }).catch(function () {});
      else if (navigator.clipboard) navigator.clipboard.writeText(txt).then(function () { sh.textContent = 'Skopírované'; setTimeout(function () { sh.textContent = 'Zdieľať'; }, 1800); });
    });
    acts.append(sh);
    b.append(acts);
    var wk = x[5] && weekHours(x[5]);
    if (wk) { b.append(el('p', 'mc-h', 'Otváracie hodiny')); b.append(wk); }
    else if (x.t === 'lekarne' || x.t === 'pomocky' || x.t === 'optiky') b.append(el('p', 'mc-note', 'Otváracie hodiny zatiaľ nie sú zverejnené.'));
    if (x[9]) {
      var rbox = el('div', 'mc-reg'); b.append(rbox);
      getReg().then(function (j) {
        var r = (j.r || {})[x[9]]; if (!r) return;
        rbox.append(el('p', 'mc-h', 'Z registra kraja'));
        var dl = el('dl', 'mc-dl');
        function row(k, v, href) { if (!v) return; dl.append(el('dt', null, k)); var dd0 = el('dd'); if (href) { var a = el('a', null, v); a.href = href; dd0.append(a); } else dd0.textContent = v; dl.append(dd0); }
        row('Názov', r[0]); row('Druh', r[1]);
        row('Prevádzkovateľ', r[5] + (r[6] ? ' (IČO ' + r[6] + ')' : ''));
        row('Odborný zástupca', r[7]);
        row('Telefón', r[2], r[2] ? 'tel:' + r[2].split(/[,;]/)[0].replace(/[^\d+]/g, '') : null);
        row('E-mail', r[3], r[3] ? 'mailto:' + r[3].split(/[,;\s]/)[0] : null);
        row('Web', r[4], r[4] ? (/^https?:/.test(r[4]) ? r[4] : 'https://' + r[4]) : null);
        row('Adresa', r[11]);
        if (r[8]) row('Prevádzkový čas', 'platný od ' + r[8].replace(/(\d+)\.(\d+)\.(\d+)/, '$1. $2. $3'));
        var ab = (x[10] || []).filter(function (a) { return a[1] >= today; });
        if (ab.length) row('Zatvorené', ab.map(function (a) { return a[0] === a[1] ? skd(a[0]) : skd(a[0]) + '–' + skd(a[1]); }).join(', '));
        rbox.append(dl);
        var lk = el('a', 'mapa-btn', 'Detail v registri'); lk.href = evuc('', x[9]); lk.target = '_blank'; lk.rel = 'noopener';
        rbox.append(lk);
        rbox.append(el('p', 'mc-note', 'Zdroj: register zdravotníckych zariadení ' + ({ bsk: 'Bratislavského', ttsk: 'Trnavského', tsk: 'Trenčianskeho', nsk: 'Nitrianskeho', zsk: 'Žilinského', bbsk: 'Banskobystrického', psk: 'Prešovského', ksk: 'Košického' }[r[10]] || '') + ' kraja (e-VÚC), stav ' + skd(j.datum || '') + (j.datum || '').slice(0, 4)));
      });
    }
    var dd = dutyDates(x);
    if (dd.length) {
      b.append(el('p', 'mc-h', 'Pohotovostná služba'));
      var ul = el('ul', 'mc-duty');
      dd.forEach(function (e) { ul.append(el('li', null, skd(e[0]) + ' · ' + (/^0:00 - 24:00/.test(e[1]) ? 'nonstop' : e[1].replace(/ - /g, '–')))); });
      b.append(ul);
    }
    if (x.odd) { b.append(el('p', 'mc-h', 'Oddelenia')); b.append(el('p', 'mc-odd', x.odd)); }
    if (x.t === 'lekarne' || x.t === 'pomocky' || x.t === 'optiky') {
      var fix = el('a', 'mc-fix', 'Nesedí niečo? Opravte údaje v OpenStreetMap');
      fix.href = 'https://www.openstreetmap.org/note/new#map=19/' + x[0] + '/' + x[1]; fix.target = '_blank'; fix.rel = 'noopener';
      b.append(fix);
    }
    c.append(b);
    return c;
  }
  function lekariOdb(x) { var d = lekari && lekari._d; return d && x.odb >= 0 ? d.o[x.odb] : ''; }
  function select(x, fromMap) {
    if (only && x.page !== only) dropOnly();
    selected = x.id;
    var prev = place ? (place.sel ? place.prev : place) : null;
    place = { n: listName(x), ll: [x[0], x[1]], sel: true, prev: prev };
    showCtx(); hereBtn.hidden = true;
    if (!desktop.matches) {
      if (sheetState !== 'full') setSheet('card');
      // celá mapa medzi hornou a spodnou lištou (scrollIntoView na položke zoznamu by posunul aj stránku)
      var rr = root.getBoundingClientRect(); if (rr.top < 0 || rr.bottom > innerHeight) root.scrollIntoView({ block: 'start', behavior: reduce ? 'auto' : 'smooth' });
    }
    listEl.scrollTop = 0;
    if (!fromMap && map) focusOn([x[0], x[1]], Math.max(map.getZoom(), only ? 16 : 15));
    refresh();
    if (x.t === 'lekarne' && !sluzbaRaw) getSluzba().then(refresh).catch(function () {});
    setTimeout(function () {
      var li = $('pl-' + x.id);
      if (li) { listEl.scrollTo({ top: Math.max(0, li.offsetTop - listEl.offsetTop - 6), behavior: reduce ? 'auto' : 'smooth' }); var b = li.querySelector('.mapa-main'); if (b && fromMap) b.focus({ preventScroll: true }); }
    }, 250);
  }

  /* ---------- poloha ---------- */
  $('lek-geo').addEventListener('click', function () {
    if (!navigator.geolocation) return say('Tento prehliadač nevie zistiť polohu. Napíšte názov obce.');
    say('Zisťujem vašu polohu…');
    navigator.geolocation.getCurrentPosition(function (p) {
      here = [p.coords.latitude, p.coords.longitude];
      q.value = '';
      setPlace('vaša poloha', here, 14);
    }, function () { say('Polohu sa nepodarilo zistiť. Napíšte názov obce alebo ulice.'); }, { enableHighAccuracy: false, timeout: 15000, maximumAge: 600000 });
  });

  /* ---------- vyhľadávanie s návrhmi ---------- */
  function gazetteer() {
    return places || (places = getLek().then(function (l) {
      var m = {};
      l.forEach(function (x) {
        if (!x[4]) return;
        var k = x[4], o = m[k] || (m[k] = { n: k, k: norm(k), la: [], lo: [], c: 0 });
        o.la.push(x[0]); o.lo.push(x[1]); o.c++;
      });
      return Object.keys(m).map(function (k) { return m[k]; }).sort(function (a, b) { return b.c - a.c; });
    }));
  }
  var sugItems = [], active = -1, st = null;
  function closeSug() { sug.hidden = true; q.setAttribute('aria-expanded', 'false'); active = -1; q.removeAttribute('aria-activedescendant'); }
  function pick(i) {
    var s = sugItems[i]; if (!s) return;
    closeSug(); q.value = s.label;
    if (s.city) {
      var c = s.city, bb = L.latLngBounds(c.la.map(function (la, j) { return [la, c.lo[j]]; })), cc = bb.getCenter();
      here = null;
      setPlace(c.n, [cc.lat, cc.lng], null, bb);
    } else if (s.place) select(s.place, false);
  }
  q.addEventListener('input', function () {
    clearTimeout(st);
    st = setTimeout(function () {
      var t = norm(q.value.trim());
      if (t.length < 2) return closeSug();
      Promise.all([gazetteer(), load()]).then(function (r) {
        var cities = r[0].filter(function (c) { return c.k.indexOf(t) === 0; }).concat(r[0].filter(function (c) { return c.k.indexOf(t) > 0; })).slice(0, 5);
        var pl = r[1].filter(function (x) { return norm(x[2] + ' ' + x[3]).indexOf(t) >= 0; }).slice(0, 4);
        sugItems = cities.map(function (c) { return { label: c.n, sub: c.c + ' ' + plural(c.c, TYP.lekarne.forms), city: c }; })
          .concat(pl.map(function (x) { return { label: x[2], sub: [x[3], x[4]].filter(Boolean).join(', '), place: x }; }));
        sug.replaceChildren();
        sugItems.forEach(function (s, i) {
          var li = el('li', s.city ? 'is-city' : 'is-place'); li.id = 'sg-' + i; li.setAttribute('role', 'option');
          li.append(el('span', 'sg-l', s.label), el('span', 'sg-s', s.sub));
          li.addEventListener('mousedown', function (e) { e.preventDefault(); pick(i); });
          sug.append(li);
        });
        if (!sugItems.length) { var no = el('li', 'sg-none', 'Nič sme nenašli. Skúste názov obce.'); sug.append(no); }
        sug.hidden = false; q.setAttribute('aria-expanded', 'true'); active = -1;
      });
    }, 150);
  });
  q.addEventListener('keydown', function (e) {
    if (sug.hidden) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      active = (active + (e.key === 'ArrowDown' ? 1 : -1) + sugItems.length) % Math.max(sugItems.length, 1);
      sug.querySelectorAll('li').forEach(function (li, i) { li.classList.toggle('act', i === active); });
      q.setAttribute('aria-activedescendant', 'sg-' + active);
    } else if (e.key === 'Enter') { e.preventDefault(); pick(active < 0 ? 0 : active); }
    else if (e.key === 'Escape') closeSug();
  });
  q.addEventListener('blur', function () { setTimeout(closeSug, 150); });
  $('lek-form').addEventListener('submit', function (e) { e.preventDefault(); });

  /* ---------- vysúvací panel (mobil) ---------- */
  var sheetState = 'peek';
  function setSheet(s) {
    sheetState = s; sheet.setAttribute('data-state', s); sheet.style.transform = '';
    grip.setAttribute('aria-expanded', s === 'peek' ? 'false' : 'true');
    grip.setAttribute('aria-label', s === 'full' ? 'Zbaliť zoznam' : 'Rozbaliť zoznam');
  }
  function cycle() { setSheet(sheetState === 'peek' ? 'half' : sheetState === 'half' || sheetState === 'card' ? 'full' : 'peek'); }
  var tapped = false;
  // klávesnica (Enter/medzerník); ťuknutie rieši pointerup, lebo pri zachytení ukazovateľa click na úchyt nepríde
  grip.addEventListener('click', function () { if (tapped) { tapped = false; return; } if (!moved) cycle(); });
  var startY = 0, startT = 0, moved = false, dragging = false;
  function curT() { var tr = getComputedStyle(sheet).transform; return tr && tr !== 'none' ? new DOMMatrix(tr).m42 : 0; }
  $('lek-sheet-head').addEventListener('pointerdown', function (e) {
    if (desktop.matches || e.target.closest('button:not(#lek-grip), a, select, input, label')) return;
    dragging = true; moved = false; startY = e.clientY; startT = curT();
    sheet.classList.add('drag'); e.currentTarget.setPointerCapture(e.pointerId);
  });
  $('lek-sheet-head').addEventListener('pointermove', function (e) {
    if (!dragging) return;
    var dy = e.clientY - startY; if (Math.abs(dy) > 6) moved = true;
    sheet.style.transform = 'translateY(' + Math.max(0, startT + dy) + 'px)';
  });
  $('lek-sheet-head').addEventListener('pointerup', function (e) {
    if (!dragging) return;
    dragging = false; sheet.classList.remove('drag');
    if (!moved) { sheet.style.transform = ''; if (!e.target.closest('select, input, label')) { tapped = true; cycle(); setTimeout(function () { tapped = false; }, 400); } return; }
    var y = curT(), h = sheet.offsetHeight, peek = h - peekH(), half = h * 0.45;
    var best = [['full', 0], [selected ? 'card' : 'half', selected ? h * 0.3 : half], ['peek', peek]].sort(function (a, b) { return Math.abs(a[1] - y) - Math.abs(b[1] - y); })[0][0];
    setSheet(best);
    setTimeout(function () { moved = false; }, 50);
  });

  /* ---------- štart ---------- */
  syncCats();
  syncPeek();
  if (window.ResizeObserver) new ResizeObserver(syncPeek).observe($('lek-sheet-head'));
  setSheet('peek');
  if (only) {
    load().then(function (l) {
      var x = l.filter(function (h) { return h.page === only; })[0];
      if (x) { select(x, false); if (desktop.matches) root.scrollIntoView({ block: 'center' }); } else { dropOnly(); refresh(); }
    }).catch(refresh);
  } else refresh();
  var start = function () {
    leaflet().then(function () { initMap(); if (only && place) focusOn(place.ll, 16); refresh(); })
      .catch(function () { mapEl.classList.add('fail'); say('Mapu sa nepodarilo načítať, zoznam funguje aj bez nej.'); });
  };
  start();
})();
