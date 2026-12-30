/* Spoločný základ 3D scén (stránka lieku, kvíz, zmeny doplatkov). three.js r128 z /vendor sa stiahne, až keď je scéna
   blízko obrazovky a stránka je hotová. Bez WebGL, v režime pre slabozrakých a pri šetrení dát zostáva náhrada v HTML/CSS. */
(function () {
  'use strict';
  var root = document.documentElement, src = document.currentScript.getAttribute('data-three'), stav = 0, caka = [];
  function klud() { return root.getAttribute('data-motion') === 'off' || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches); }
  function vhodne() {
    if (root.getAttribute('data-contrast') || (navigator.connection && navigator.connection.saveData)) return false;
    try { var c = document.createElement('canvas'), g = c.getContext('webgl2') || c.getContext('webgl'); if (!g) return false; var e = g.getExtension('WEBGL_lose_context'); if (e) e.loseContext(); return true; } catch (x) { return false; }
  }
  function nacitaj(fn) {
    if (stav === 2) return fn();
    caka.push(fn);
    if (stav) return;
    stav = 1;
    var s = document.createElement('script'); s.src = src; s.async = true;
    s.onload = function () { stav = 2; caka.splice(0).forEach(function (f) { f(); }); };
    s.onerror = function () { stav = 0; caka = []; };
    document.head.appendChild(s);
  }
  /* spustí fn, keď je prvok blízko obrazovky; hned = nečakať na prvý dotyk alebo 3,5 s po načítaní */
  function ked(el, hned, fn) {
    if (!vhodne()) return;
    var hotovo = false;
    function blizko() {
      if (hotovo) return; hotovo = true;
      if (!('IntersectionObserver' in window)) return nacitaj(fn);
      var io = new IntersectionObserver(function (e) { if (e[0].isIntersecting) { io.disconnect(); nacitaj(fn); } }, { rootMargin: '300px' });
      io.observe(el);
    }
    if (hned) return blizko();
    ['pointerdown', 'keydown', 'scroll', 'touchstart'].forEach(function (u) { window.addEventListener(u, blizko, { once: true, passive: true }); });
    if (document.readyState === 'complete') setTimeout(blizko, 3500); else window.addEventListener('load', function () { setTimeout(blizko, 3500); }, { once: true });
  }
  /* plátno, kamera a slučka: kreslí sa len viditeľná scéna; pri vypnutých animáciách len po zmene (o.hybaj()) */
  function scena(c, fov, krok) {
    var T = THREE, r = new T.WebGLRenderer({ canvas: c, antialias: true, alpha: true });
    r.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); r.outputEncoding = T.sRGBEncoding; r.toneMapping = T.ACESFilmicToneMapping; r.toneMappingExposure = 1.15;
    var o = { r: r, s: new T.Scene(), k: new T.PerspectiveCamera(fov, 1, .1, 200), w: 1, h: 1 }, bezi = false, vidno = false, t0 = 0, dokedy = 0, n = 0, cas = 0, pomale = false;
    function f(t) {
      if (!bezi) return;
      if (!vidno || document.hidden || ((pomale || klud()) && t > dokedy)) { bezi = false; return; }
      // slabé zariadenie (pod 14 snímok za sekundu): hrubšie rozlíšenie a kreslenie len po zmene, nie stále
      if (!pomale && t0 && ++n > 3) { cas += t - t0; if (n === 13) { if (cas > 700) { pomale = true; r.setPixelRatio(1); dokedy = t + 2500; } n = 3; cas = 0; } }
      var dt = Math.min(pomale ? .25 : .05, (t0 && (t - t0) / 1000) || .016); t0 = t; krok(o, t / 1000, dt); r.render(o.s, o.k); requestAnimationFrame(f);
    }
    function start() { if (!bezi && vidno) { bezi = true; t0 = 0; requestAnimationFrame(f); } }
    o.hybaj = function (ms) { dokedy = performance.now() + (ms || 2500); start(); };
    new ResizeObserver(function () {
      var b = c.parentElement.getBoundingClientRect(); if (!b.width || !b.height) return;
      o.w = b.width; o.h = b.height; r.setSize(b.width, b.height, false); o.k.aspect = b.width / b.height; o.k.updateProjectionMatrix(); if (o.zmena) o.zmena(); o.hybaj();
    }).observe(c.parentElement);
    new IntersectionObserver(function (e) { vidno = e[0].isIntersecting; if (vidno) o.hybaj(); }, { rootMargin: '80px' }).observe(c);
    document.addEventListener('visibilitychange', function () { o.hybaj(); });
    c.addEventListener('webglcontextlost', function (e) { e.preventDefault(); vidno = false; if (o.strata) o.strata(); });
    return o;
  }
  function tex(w, h, kr) {
    var c = document.createElement('canvas'); c.width = w; c.height = h; kr(c.getContext('2d'), w, h);
    var t = new THREE.CanvasTexture(c); t.encoding = THREE.sRGBEncoding; t.anisotropy = 4; return t;
  }
  var zi;
  function ziara(col, x, y, z, s, op) {
    zi = zi || tex(128, 128, function (g) { var q = g.createRadialGradient(64, 64, 0, 64, 64, 64); q.addColorStop(0, 'rgba(255,255,255,1)'); q.addColorStop(.35, 'rgba(255,255,255,.32)'); q.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = q; g.fillRect(0, 0, 128, 128); });
    var m = new THREE.Sprite(new THREE.SpriteMaterial({ map: zi, color: col, transparent: true, opacity: op, blending: THREE.AdditiveBlending, depthWrite: false }));
    m.position.set(x, y, z); m.scale.set(s, s, 1); return m;
  }
  function nahoda(z) { return function () { return (z = (z * 16807) % 2147483647) / 2147483647; }; }
  window.S3 = { klud: klud, vhodne: vhodne, ked: ked, scena: scena, tex: tex, ziara: ziara, nahoda: nahoda };
})();
