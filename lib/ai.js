// Workers AI niekedy odpovie až po desiatkach sekúnd alebo vôbec. Bez limitu by návštevník čakal donekonečna.

const textOf = (res) => String((res && (res.response ?? res.result?.response ?? res.choices?.[0]?.message?.content)) || '').trim();

/**
 * Spýta sa modelov v poradí a vráti prvú neprázdnu odpoveď { text, model }.
 * Ďalší model začne hneď po chybe predošlého, alebo keď predošlý neodpovie do `step` ms.
 * Pomalý model sa nezahodí, vyhráva ten, čo odpovie skôr. Po `max` ms skončí chybou.
 */
export function askModels(env, models, input, { step = 15000, max = 50000 } = {}) {
  return new Promise((resolve, reject) => {
    const errs = [];
    let next = 0, open = 0, done = false, wait;
    const finish = (fn, v) => { if (done) return; done = true; clearTimeout(wait); clearTimeout(limit); fn(v); };
    const fail = (why) => { const e = new Error(why); e.detail = errs.join(' | ') || why; finish(reject, e); };
    const start = () => {
      clearTimeout(wait);
      if (done) return;
      if (next >= models.length) { if (!open) fail('bez odpovede'); return; }
      const model = models[next++], name = model.split('/').pop();
      open++;
      if (next < models.length) wait = setTimeout(() => { errs.push(`${name}: nad ${step} ms`); start(); }, step);
      Promise.resolve().then(() => env.AI.run(model, input)).then((res) => {
        const text = textOf(res);
        if (!text) throw new Error('prázdna odpoveď');
        finish(resolve, { text, model });
      }).catch((e) => {
        open--;
        errs.push(`${name}: ${String((e && e.message) || e).slice(0, 160)}`);
        start();
      });
    };
    const limit = setTimeout(() => { errs.push(`limit ${max} ms`); fail('modely neodpovedali včas'); }, max);
    start();
  });
}
