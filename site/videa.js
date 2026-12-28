(() => {
  const s = document.getElementById('videa'), d = document.getElementById('video-okno');
  if (!s || !d || !d.showModal) return;
  // video sa ukáže až po zverejnení na sieťach, najviac osem najnovších
  const k = [...s.querySelectorAll('[data-od]')].filter((b) => Date.parse(b.dataset.od) <= Date.now());
  k.slice(0, 8).forEach((b) => { b.hidden = false; const i = b.querySelector('img'); i.src = i.dataset.src; });
  if (!k.length) return;
  s.hidden = false;
  const v = d.querySelector('video'), st = d.querySelector('[role=status]');
  let adresa = '', cislo = 0;
  // Safari odmietne video zo servera, ktorý neposiela časti súboru; vtedy ho stiahneme celé
  const cele = async (u, n) => {
    st.textContent = 'Video sa načítava…';
    try {
      const o = await fetch(u);
      if (!o.ok) throw 0;
      const b = await o.blob();
      if (n !== cislo) return;
      v.src = adresa = URL.createObjectURL(b);
      st.textContent = '';
      v.play().catch(() => {});
    } catch { if (n === cislo) st.textContent = 'Video sa nepodarilo načítať. Skúste to znova.'; }
  };
  s.addEventListener('click', (e) => {
    const b = e.target.closest('[data-od]');
    if (!b) return;
    const u = b.dataset.video, n = ++cislo;
    d.setAttribute('aria-label', b.dataset.nazov);
    st.textContent = '';
    v.poster = b.querySelector('img').src;
    v.querySelector('track').src = u.replace('.mp4', '.vtt');
    v.onerror = () => { v.onerror = null; cele(u, n); };
    v.src = u;
    d.showModal();
    v.play().catch(() => {});
  });
  d.addEventListener('click', (e) => { if (e.target === d || e.target.closest('button')) d.close(); });
  d.addEventListener('close', () => {
    cislo++;
    v.onerror = null;
    v.pause();
    v.removeAttribute('src');
    v.load();
    if (adresa) URL.revokeObjectURL(adresa);
    adresa = '';
  });
})();
