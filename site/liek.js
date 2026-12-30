/* Stránka lieku: záložky a doplatok ako stĺpce mincí. Stĺpce sú hotové v HTML a CSS, 3D verzia ich nahradí neskôr (scena.js). */
(function () {
  'use strict';
  /* ---------- záložky ---------- */
  var tabs = [].slice.call(document.querySelectorAll('.lk-tabs [role="tab"]'));
  function ukaz(t, fokus) {
    tabs.forEach(function (x) {
      var on = x === t; x.setAttribute('aria-selected', on); x.tabIndex = on ? 0 : -1;
      document.getElementById(x.getAttribute('aria-controls')).classList.toggle('on', on);
    });
    if (fokus) t.focus();
  }
  tabs.forEach(function (t, i) {
    t.addEventListener('click', function () { ukaz(t); });
    t.addEventListener('keydown', function (e) {
      var k = e.key, j = k === 'ArrowRight' ? i + 1 : k === 'ArrowLeft' ? i - 1 : k === 'Home' ? 0 : k === 'End' ? tabs.length - 1 : null;
      if (j === null) return; e.preventDefault(); ukaz(tabs[(j + tabs.length) % tabs.length], true);
    });
  });
  function podlaAdresy() { // odkaz na časť stránky v skrytej záložke ju otvorí
    var el = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1))), p = el && el.closest('.lk-panel');
    if (!p) return;
    tabs.forEach(function (t) { if (t.getAttribute('aria-controls') === p.id) ukaz(t); });
    el.scrollIntoView();
  }
  window.addEventListener('hashchange', podlaAdresy); podlaAdresy();

  /* ---------- výber stĺpca ---------- */
  var box = document.querySelector('.mn'); if (!box) return;
  var st = [].slice.call(box.querySelectorAll('.mn-b')), vyb = Math.max(0, st.findIndex(function (b) { return b.classList.contains('me'); })), o = null;
  var n = document.querySelector('[data-lk-n]'), d = document.querySelector('[data-lk-d]'), a = document.querySelector('[data-lk-a]');
  function vyber(i) {
    if (st[i].tagName !== 'BUTTON') return;
    vyb = i;
    st.forEach(function (b, j) { b.setAttribute('aria-pressed', i === j); });
    n.textContent = st[i].getAttribute('data-name'); d.textContent = st[i].getAttribute('data-dop');
    d.classList.toggle('min', st[i].classList.contains('min')); d.classList.toggle('ine', !st[i].classList.contains('me') && !st[i].classList.contains('min'));
    var h = st[i].getAttribute('data-href'); a.hidden = !h; if (h) a.href = h;
    var r = document.querySelector('[data-lk-r]'), rz = st[i].getAttribute('data-roz'), nz = document.querySelector('[data-lk-0]');
    if (nz) { nz.hidden = rz !== '0,00 €'; nz.previousElementSibling.hidden = !nz.hidden; }
    if (r) r.textContent = rz; else document.querySelector('[data-lk-p]').hidden = !!h;
    if (o) o.hybaj();
  }
  function klik() { st.forEach(function (b, i) { b.addEventListener('click', function () { vyber(i); }); }); }
  klik();

  /* ---------- stránka látky: výber sily a balenia, stĺpce zo zoznamu pod nimi ---------- */
  var sel = document.getElementById('lat-s'), prekresli = null;
  function cislo(t) { return parseFloat(t.replace(/[^\d,]/g, '').replace(',', '.')) || 0; }
  function eur(x) { return x.toLocaleString('sk-SK', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' €'; }
  function skupina(i) {
    var L = [].map.call(document.querySelectorAll('.lat-g > li')[i].querySelectorAll('.gline'), function (g) {
      var a = g.querySelector('a'), t = g.querySelector('.mono').textContent; return { n: a.textContent, h: a.getAttribute('href'), t: t, v: cislo(t) };
    }), m = L.length, naj = L[m - 1].v, low = L[0].v, V = L, j;
    if (m > 5) V = [0, 1, 2, 3, 4].map(function (k) { return L[Math.round(k * (m - 1) / 4)]; });
    j = [.1, .2, .5, 1, 2, 5, 10, 20, 50, 100, 200, 500].find(function (d) { return naj / d <= 26; }) || 500;
    box.setAttribute('data-j', j); box.classList.toggle('bank', j >= 5);
    box.querySelector('.mn-st').replaceChildren.apply(box.querySelector('.mn-st'), V.map(function (x, k) {
      var b = document.createElement('button'), c = x.v > 0 ? Math.max(1, Math.round(x.v / j)) : 0, p = document.createElement('b'), s = document.createElement('span');
      b.type = 'button'; b.className = 'mn-b' + (x.v === low ? ' min' : '') + (k === V.length - 1 ? ' me' : ''); b.style.setProperty('--n', c);
      b.dataset.n = c; b.dataset.name = x.n; b.dataset.dop = x.t; b.dataset.roz = eur(x.v - low); b.dataset.href = x.h;
      p.textContent = x.t; s.className = 'sr-only'; s.textContent = x.n;
      b.append(p, Object.assign(document.createElement('i'), { className: 'mn-box' }), Object.assign(document.createElement('i'), { className: 'mn-k' }), s); return b;
    }));
    box.querySelector('figcaption').textContent = (naj <= 0 ? 'Všetky lieky v tejto skupine sú bez doplatku.' : (j >= 5 ? '1 bankovka = ' : '1 minca = ') + (j >= 1 ? j + ' €' : Math.round(j * 100) + ' centov') + '.')
      + (V.length < m ? ' Zobrazených ' + V.length + ' z ' + m + ' liekov, všetky sú v zozname nižšie.' : '');
    document.querySelector('[data-lk-min]').textContent = L[0].t;
    st = [].slice.call(box.querySelectorAll('.mn-b')); klik(); if (prekresli) prekresli(); vyber(st.length - 1);
  }
  if (sel) { sel.parentNode.hidden = false; sel.addEventListener('change', function () { skupina(+sel.value); }); if (sel.selectedIndex !== [].findIndex.call(sel.options, function (x) { return x.defaultSelected; })) skupina(+sel.value); }

  /* ---------- 3D ---------- */
  S3.ked(box, false, function () {
    var T = THREE, cv = document.createElement('canvas'), rnd = S3.nahoda(7), jed = box.getAttribute('data-j'), bank = +jed >= 5;
    cv.setAttribute('aria-hidden', 'true'); box.insertBefore(cv, box.firstChild);
    var R = 1.18, v = new T.Vector3(), S = [], N, vyska, poc, KROK, sKr, horna, sk = null;
    try {
      o = S3.scena(cv, 30, function (o, t) {
        S.forEach(function (g, i) {
          var c = i === vyb, kl = S3.klud();
          if (g.kr) { g.kr.rotation.y = -.35 + (kl ? 0 : Math.sin(t * .9 + i) * .14); g.kr.position.y = g.v + (c && !kl ? .05 + Math.sin(t * 2) * .04 : 0); }
          g.z.material.opacity += ((document.documentElement.dataset.eff === 'light' ? 0 : c ? .6 : .2) - g.z.material.opacity) * .1;
        });
      });
    } catch (e) { cv.remove(); return; }
    var s = o.s, k = o.k;
    s.add(new T.HemisphereLight(0xbfd8ff, 0x101820, .75));
    var dl = new T.DirectionalLight(0xffffff, 1.5); dl.position.set(-3, 6, 5); s.add(dl);
    var pl = new T.PointLight(0x3df5b0, 1.2, 12); pl.position.set(-3, 1, 3); s.add(pl);
    var pa = new T.PointLight(0xffb547, 1.4, 9); pa.position.set(3, 3, 3); s.add(pa);
    function postav() {
    if (sk) { s.remove(sk); sk.traverse(function (m) { if (m.geometry) m.geometry.dispose(); [].concat(m.material || []).forEach(function (x) { x.dispose(); }); }); }
    sk = new T.Group(); s.add(sk); jed = box.getAttribute('data-j'); bank = +jed >= 5; rnd = S3.nahoda(7);
    N = st.length; vyska = .001; poc = st.map(function (b) { return +b.getAttribute('data-n'); }); KROK = bank ? .085 : .1;
    poc.forEach(function (x) { vyska = Math.max(vyska, x * KROK); }); sKr = st[0].tagName === 'BUTTON'; horna = vyska + (sKr ? 1.05 : .45);
    var gm, mM;
    if (bank) {
      var fb = { 5: ['#a9b3ab', '#5d6a61'], 10: ['#e08d86', '#8d342e'], 20: ['#8fb4e0', '#2f5a90'], 50: ['#eab06a', '#8c5414'], 100: ['#a6cf97', '#3d6d2d'], 200: ['#e6cf74', '#80681a'] }[jed] || ['#c9b3e0', '#5a3a85'];
      var bok = S3.tex(256, 32, function (g, w, h) { g.fillStyle = '#e9edf0'; g.fillRect(0, 0, w, h); g.fillStyle = fb[0]; for (var y = 0; y < h; y += 5) g.fillRect(0, y, w, 2); g.fillStyle = fb[1]; g.fillRect(w * .42, 0, w * .16, h); });
      var vrch = S3.tex(256, 128, function (g, w, h) { g.fillStyle = fb[0]; g.fillRect(0, 0, w, h); g.strokeStyle = fb[1]; g.lineWidth = 6; g.strokeRect(9, 9, w - 18, h - 18); g.fillStyle = fb[1]; g.font = '700 58px sans-serif'; g.textAlign = 'center'; g.fillText(jed, w / 2, 84); });
      gm = new T.BoxGeometry(.98, KROK * .86, .54);
      var mb = new T.MeshStandardMaterial({ map: bok, roughness: .8 }), mv = new T.MeshStandardMaterial({ map: vrch, roughness: .75 });
      mM = [mb, mb, mv, mv, mb, mb];
    } else {
      var strieb = jed === '2', dvoj = +jed >= 1, kov = strieb ? '#c3ccd4' : '#d9a441', ryha = strieb ? '#77828c' : '#8a5f18', stred = jed === '1' ? '#cfd7de' : '#e2b04d';
      var hr = S3.tex(256, 16, function (g, w, h) { g.fillStyle = kov; g.fillRect(0, 0, w, h); g.fillStyle = ryha; for (var x = 0; x < w; x += 6) g.fillRect(x, 0, 2, h); });
      var lic = S3.tex(128, 128, function (g) {
        g.fillStyle = strieb ? '#c9d1d8' : '#e2b04d'; g.fillRect(0, 0, 128, 128);
        if (dvoj) { g.fillStyle = stred; g.beginPath(); g.arc(64, 64, 42, 0, 7); g.fill(); }
        g.strokeStyle = ryha; g.lineWidth = 5; g.beginPath(); g.arc(64, 64, 56, 0, 7); g.stroke();
        g.fillStyle = jed === '1' ? '#5e6a75' : '#8f641b'; g.font = '700 46px sans-serif'; g.textAlign = 'center'; g.fillText(dvoj ? jed : Math.round(jed * 100), 64, 80);
      });
      gm = new T.CylinderGeometry(.46, .46, .088, 40);
      var ml = new T.MeshStandardMaterial({ map: lic, metalness: .45, roughness: .4 });
      mM = [new T.MeshStandardMaterial({ map: hr, metalness: .55, roughness: .36 }), ml, ml];
    }
    var spolu = poc.reduce(function (x, y) { return x + y; }, 0), im = new T.InstancedMesh(gm, mM, Math.max(1, spolu)), q = 0;
    im.count = spolu; im.frustumCulled = false;
    var mt = new T.Matrix4(), qq = new T.Quaternion(), eu = new T.Euler(), v1 = new T.Vector3(1, 1, 1);
    S = st.map(function (b, i) {
      var g = { x: (i - (N - 1) / 2) * R, v: poc[i] * KROK + .33 }, F = b.classList.contains('min') ? '#3df5b0' : b.classList.contains('me') ? '#ffb547' : ['#8fb7ff', '#c3b5ff', '#7fd6e6'][i % 3];
      for (var j = 0; j < poc[i]; j++) im.setMatrixAt(q++, mt.compose(v.set(g.x + (rnd() - .5) * .05, .05 + j * KROK, (rnd() - .5) * .05), qq.setFromEuler(eu.set(0, bank ? -.3 + (rnd() - .5) * .16 : rnd() * 6, 0)), v1));
      if (sKr) {
        var kt = S3.tex(256, 170, function (c, w, h) { c.fillStyle = '#f7fafc'; c.fillRect(0, 0, w, h); c.fillStyle = F; c.fillRect(0, 0, w, 40); c.beginPath(); c.arc(210, 112, 28, 0, 7); c.fill(); c.fillStyle = '#1a2430'; c.fillRect(20, 64, 120, 13); c.fillStyle = '#9aa7b4'; c.fillRect(20, 90, 84, 8); c.fillRect(20, 106, 100, 8); c.fillRect(20, 122, 60, 8); });
        g.kr = new T.Mesh(new T.BoxGeometry(.92, .6, .3), [0, 1, 2, 3, 4, 5].map(function (p) { return new T.MeshStandardMaterial(p === 4 ? { map: kt, roughness: .6 } : { color: p === 2 ? 0xe6ecf1 : 0xdbe3ea, roughness: .7 }); }));
        g.kr.position.set(g.x, g.v, 0); g.kr.rotation.y = -.35; sk.add(g.kr);
      }
      g.z = S3.ziara(F, g.x, poc[i] * KROK * .5 + .2, -.5, 3, .2); sk.add(g.z);
      return g;
    });
    sk.add(im);
    var tien = S3.tex(128, 128, function (g) { var r = g.createRadialGradient(64, 64, 10, 64, 64, 64); r.addColorStop(0, 'rgba(0,0,0,.55)'); r.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = r; g.fillRect(0, 0, 128, 128); });
    S.forEach(function (g) { var m = new T.Mesh(new T.PlaneGeometry(1.7, 1.2), new T.MeshBasicMaterial({ map: tien, transparent: true, depthWrite: false })); m.rotation.x = -Math.PI / 2; m.position.set(g.x, .002, .05); sk.add(m); });
    }
    postav();
    o.zmena = function () {
      var tg = Math.tan(15 * Math.PI / 180), z = Math.max((horna + .5) / 2 / tg, (N * R + .5) / 2 / tg / k.aspect) + .5, y = horna / 2 - .12;
      k.position.set(0, y + z * .14, z); k.lookAt(0, y, 0); k.updateMatrixWorld();
      S.forEach(function (g, i) {
        v.set(g.x, g.v + (g.kr ? .5 : -.1), g.kr ? -.1 : 0).project(k); var x = (v.x + 1) / 2 * 100, h = (1 - v.y) / 2 * o.h;
        v.set(g.x + R / 2, 0, 0).project(k); var w = ((v.x + 1) / 2 * 100 - x) * 2;
        st[i].style.left = x + '%'; st[i].style.width = Math.max(10, w) + '%'; st[i].style.paddingTop = Math.max(0, h - 33) + 'px';
      });
    };
    o.strata = function () { box.classList.remove('d3'); cv.remove(); st.forEach(function (b) { b.removeAttribute('style'); b.style.setProperty('--n', b.getAttribute('data-n')); }); o = null; };
    box.classList.add('d3'); // stĺpce z CSS sa skryjú, tlačidlá zostanú na svojich miestach nad plátnom
    o.zmena();
    prekresli = function () { if (!o) return; postav(); o.zmena(); o.hybaj(); };
    o.hybaj();
  });
})();
