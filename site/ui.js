/* Rozhranie: vysúvacie menu, panel Zobrazenie (farebný režim, veľkosť písma, režim pre slabozrakých).
   Voľba sa ukladá len v prehliadači (localStorage „zobrazenie.v1“). */
(function () {
  'use strict';
  var KEY = 'zobrazenie.v1';
  var FS = [90, 100, 115, 130, 150];
  var root = document.documentElement;
  var HU = root.lang === 'hu', UK = root.lang === 'uk';

  function load() { try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { return {}; } }
  function save(s) { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* bez úložiska */ } }
  var prefs = load();
  function cur() {
    return { t: prefs.t || 'dark', f: prefs.f != null ? +prefs.f : 1, c: !!prefs.c, m: !!prefs.m };
  }
  function apply() {
    var p = cur();
    root.dataset.theme = p.t;
    root.dataset.eff = (p.t === 'dark' || (p.t === 'auto' && window.matchMedia('(prefers-color-scheme: dark)').matches)) ? 'dark' : 'light';
    root.dataset.fs = String(p.f);
    if (p.c) root.dataset.contrast = 'high'; else delete root.dataset.contrast;
    if (p.m) root.dataset.motion = 'off'; else delete root.dataset.motion;
    var light = root.dataset.eff === 'light';
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', p.c ? (light ? '#ffffff' : '#000000') : (light ? '#ffffff' : '#05070a'));
    paint();
  }
  function paint() {
    var p = cur();
    document.querySelectorAll('[data-theme-toggle]').forEach(function (b) { b.setAttribute('aria-label', UK ? (root.dataset.eff === 'light' ? 'Увімкнути темний режим' : 'Увімкнути світлий режим') : HU ? (root.dataset.eff === 'light' ? 'Váltás sötét módra' : 'Váltás világos módra') : (root.dataset.eff === 'light' ? 'Prepnúť na tmavý režim' : 'Prepnúť na svetlý režim')); b.setAttribute('aria-pressed', root.dataset.eff === 'light' ? 'true' : 'false'); });
    document.querySelectorAll('input[name="theme"]').forEach(function (r) { r.checked = r.value === p.t; });
    var out = document.getElementById('fs-out');
    if (out) out.textContent = FS[p.f] + ' %';
    document.querySelectorAll('[data-fs]').forEach(function (b) {
      if (b.tagName !== 'BUTTON') return;
      var d = +b.getAttribute('data-fs');
      b.disabled = (d < 0 && p.f <= 0) || (d > 0 && p.f >= FS.length - 1);
    });
    var c = document.getElementById('set-contrast');
    if (c) c.checked = p.c;
    var mo = document.getElementById('set-motion');
    if (mo) mo.checked = p.m;
  }
  function set(k, v) {
    prefs[k] = v;
    if (k === 't' && v === 'dark') delete prefs.t;
    if (k === 'f' && v === 1) delete prefs.f;
    if (k === 'c' && !v) delete prefs.c;
    if (k === 'm' && !v) delete prefs.m;
    save(prefs); apply();
  }

  /* vysúvacie panely */
  var openEl = null, lastFocus = null;
  var backdrop = document.querySelector('.sheet-backdrop');
  function focusables(el) {
    return Array.prototype.filter.call(el.querySelectorAll('a[href], button:not([disabled]), input, select, [tabindex]:not([tabindex="-1"])'),
      function (x) { return x.offsetParent !== null; });
  }
  function open(id, from) {
    var el = document.getElementById(id);
    if (!el) return;
    if (openEl && openEl !== el) openEl.hidden = true; else lastFocus = from || document.activeElement;
    openEl = el; el.hidden = false; if (backdrop) backdrop.hidden = false;
    document.body.classList.add('sheet-open');
    document.querySelectorAll('[data-open="' + id + '"]').forEach(function (b) { b.setAttribute('aria-expanded', 'true'); });
    paint();
    var f = el.querySelector('input:checked') || focusables(el)[0];
    if (f) f.focus();
  }
  function close() {
    if (!openEl) return;
    var id = openEl.id;
    openEl.hidden = true; openEl = null;
    if (backdrop) backdrop.hidden = true;
    document.body.classList.remove('sheet-open');
    document.querySelectorAll('[data-open="' + id + '"]').forEach(function (b) { b.setAttribute('aria-expanded', 'false'); });
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  /* Otázka z odkazu na asistenta sa odošle sama len po skutočnom kliknutí (asistent.js), inak by roboty prechádzaním odkazov míňali AI. */
  document.addEventListener('click', function (e) {
    var a = e.isTrusted && e.target.closest && e.target.closest('a[href^="/asistent/?"]');
    if (a) try { sessionStorage.setItem('asistent.klik', String(Date.now())); } catch (err) { /* bez úložiska */ }
  }, true);
  document.addEventListener('click', function (e) {
    var t = e.target.closest ? e.target : null;
    if (!t) return;
    var o = t.closest('[data-open]');
    if (o) { e.preventDefault(); open(o.getAttribute('data-open'), o); return; }
    if (t.closest('[data-close]')) { e.preventDefault(); close(); return; }
    var fs = t.closest('button[data-fs]');
    if (fs) { var p = cur(); set('f', Math.max(0, Math.min(FS.length - 1, p.f + +fs.getAttribute('data-fs')))); return; }
    if (t.closest('#set-reset')) { prefs = {}; save(prefs); apply(); }
    if (t.closest('[data-theme-toggle]')) {
      var next = root.dataset.eff === 'light' ? 'dark' : 'light';
      set('t', next);
      var b = t.closest('[data-theme-toggle]');
      b.setAttribute('aria-label', UK ? (next === 'light' ? 'Увімкнути темний режим' : 'Увімкнути світлий режим') : HU ? (next === 'light' ? 'Váltás sötét módra' : 'Váltás világos módra') : (next === 'light' ? 'Prepnúť na tmavý režim' : 'Prepnúť na svetlý režim'));
    }
  });
  document.addEventListener('change', function (e) {
    if (e.target.name === 'theme') set('t', e.target.value);
    if (e.target.id === 'set-contrast') set('c', e.target.checked);
    if (e.target.id === 'set-motion') set('m', e.target.checked);
  });
  document.addEventListener('keydown', function (e) {
    if (!openEl) return;
    if (e.key === 'Escape') { e.preventDefault(); close(); return; }
    if (e.key === 'Tab') {
      var f = focusables(openEl);
      if (!f.length) return;
      var first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
  try {
    window.matchMedia('(prefers-color-scheme: light)').addEventListener('change', function () { if (cur().t === 'auto') apply(); });
  } catch (e) { /* staršie prehliadače */ }
  document.querySelectorAll('[data-open]').forEach(function (b) { b.setAttribute('aria-expanded', 'false'); });
  apply();
})();

/* Poslať rodine, Vytlačiť pre lekára, Pomohla vám táto stránka? (stránka lieku) */
(function () {
  'use strict';
  document.addEventListener('click', function (e) {
    var sh = e.target.closest && e.target.closest('[data-share]');
    if (sh) {
      var text = sh.getAttribute('data-text'), url = sh.getAttribute('data-url');
      if (navigator.share) { navigator.share({ text: text, url: url }).catch(function () {}); return; }
      var row = sh.parentNode, old = row.parentNode.querySelector('.share-menu');
      if (old) { old.remove(); return; }
      var m = document.createElement('div'); m.className = 'share-menu';
      var full = text + ' ' + url;
      [['WhatsApp', 'https://wa.me/?text=' + encodeURIComponent(full)], ['SMS', 'sms:?&body=' + encodeURIComponent(full)],
       ['E-mail', 'mailto:?subject=' + encodeURIComponent('Lacnejší liek') + '&body=' + encodeURIComponent(full)]].forEach(function (x) {
        var a = document.createElement('a'); a.className = 'btn-ghost'; a.textContent = x[0]; a.href = x[1];
        if (x[0] === 'WhatsApp') { a.target = '_blank'; a.rel = 'noopener'; }
        m.appendChild(a);
      });
      var c = document.createElement('button'); c.type = 'button'; c.className = 'btn-ghost'; c.textContent = 'Kopírovať odkaz';
      c.addEventListener('click', function () {
        (navigator.clipboard ? navigator.clipboard.writeText(full) : Promise.reject()).then(function () { c.textContent = 'Skopírované'; }, function () { c.textContent = url; });
      });
      m.appendChild(c);
      row.insertAdjacentElement('afterend', m);
      return;
    }
    if (e.target.closest && e.target.closest('[data-print-doc]')) {
      document.body.classList.add('pd');
      window.addEventListener('afterprint', function done() { document.body.classList.remove('pd'); window.removeEventListener('afterprint', done); });
      window.print();
      setTimeout(function () { document.body.classList.remove('pd'); }, 1000);
      return;
    }
    var fb = e.target.closest && e.target.closest('[data-feedback] [data-v]');
    if (fb) {
      var box = fb.closest('[data-feedback]'), kod = box.getAttribute('data-feedback');
      try { localStorage.setItem('fb:' + kod, fb.getAttribute('data-v')); } catch (err) {}
      try { navigator.sendBeacon('/api/hodnotenie', new Blob([JSON.stringify({ kod: kod, v: fb.getAttribute('data-v') })], { type: 'application/json' })); } catch (err) {}
      box.querySelector('.fb-btns').hidden = true; box.querySelector('.fb-q').hidden = true;
      box.querySelector('.fb-thanks').hidden = false;
    }
  });
  // kto už hodnotil, nevidí otázku znova
  var box = document.querySelector('[data-feedback]');
  if (box) { try { if (localStorage.getItem('fb:' + box.getAttribute('data-feedback'))) box.hidden = true; } catch (err) {} }
  // dizajn Nočný pulz: trvalé animácie (žiara, obiehajúci okraj, pás úspor) až po načítaní alebo pri prvej interakcii
  /* hľadanie v lište: na úvode zameria pole, inde prejde na úvod; skratky Ctrl/⌘ K a „/“ */
  (function () {
    function go(e) {
      var q = document.getElementById('q');
      if (q) { if (e) e.preventDefault(); q.scrollIntoView({ block: 'center' }); q.focus({ preventScroll: true }); return; }
      if (!e) location.href = '/#q';
    }
    document.addEventListener('click', function (e) { var a = e.target.closest && e.target.closest('[data-search]'); if (a) go(e); });
    document.addEventListener('keydown', function (e) {
      var t = e.target, typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
      if (((e.ctrlKey || e.metaKey) && (e.key === 'k' || e.key === 'K')) || (e.key === '/' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey)) {
        if (!document.querySelector('[data-search]')) return;
        e.preventDefault(); go(null);
        var q = document.getElementById('q'); if (q) q.focus();
      }
    });
    if (location.hash === '#q') { var q = document.getElementById('q'); if (q) setTimeout(function () { q.focus(); }, 50); }
    var pq = (/[?&]q=([^&#]*)/.exec(location.search) || [])[1];
    if (pq) { var qi = document.getElementById('q'); if (qi) setTimeout(function () { qi.value = decodeURIComponent(pq.replace(/\+/g, ' ')); qi.focus(); qi.dispatchEvent(new Event('input', { bubbles: true })); }, 80); }
  })();
  /* horná lišta na počítači: položky v skrytom druhom riadku vyradiť aj z poradia klávesnice */
  (function () {
    var nav = document.querySelector('.top-nav');
    if (!nav || !window.matchMedia) return;
    var wide = matchMedia('(min-width: 1240px)');
    function fit() {
      var a = nav.querySelectorAll('a'), top = a.length ? a[0].offsetTop : 0;
      for (var i = 0; i < a.length; i++) a[i].classList.toggle('nav-off', wide.matches && a[i].offsetTop > top + 4);
    }
    fit();
    if (window.ResizeObserver) new ResizeObserver(fit).observe(nav); else window.addEventListener('resize', fit);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
  })();
  function pzOn() { document.documentElement.classList.add('pz-on'); }
  ['pointerdown', 'keydown', 'scroll', 'touchstart'].forEach(function (ev) { window.addEventListener(ev, pzOn, { once: true, passive: true }); });
  if (document.readyState === 'complete') setTimeout(pzOn, 3500); else window.addEventListener('load', function () { setTimeout(pzOn, 3500); }, { once: true });
  // ročná úspora podľa počtu balení mesačne (stránka lieku, .year-save)
  document.addEventListener('change', function (e) {
    var t = e.target; if (!t || t.name !== 'ys') return;
    var box = t.closest('.year-save'); if (!box) return;
    var n = parseFloat(t.value), s = parseFloat(box.getAttribute('data-save')) || 0;
    var v = (Math.round(s * n * 12 * 100) / 100).toFixed(2).replace('.', ',').replace(/\B(?=(\d{3})+(?!\d))/g, ' ') + ' €';
    var out = box.querySelector('[data-ys]'), txt = box.querySelector('[data-ys-txt]');
    if (out) out.textContent = v;
    if (txt) txt.textContent = n === 0.5 ? 'Ak vám balenie vydrží dva mesiace' : 'Ak užívate ' + (n === 1 ? 'jedno balenie' : n === 2 ? 'dve balenia' : 'tri balenia') + ' mesačne';
    try { localStorage.setItem('ys.n', t.value); } catch (er) { /* bez úložiska */ }
  });
  (function () {
    var n = null; try { n = localStorage.getItem('ys.n'); } catch (er) { /* bez úložiska */ }
    if (!n || n === '1') return;
    var r = document.querySelector('.year-save input[name="ys"][value="' + n + '"]');
    if (r) { r.checked = true; r.dispatchEvent(new Event('change', { bubbles: true })); }
  })();
})();
