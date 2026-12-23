// node --test tests/ai.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { askModels } from '../lib/ai.js';

const after = (ms, v) => new Promise((r) => setTimeout(() => r(v), ms));
const ai = (o) => { const calls = []; return { calls, AI: { run: (m) => { calls.push(m); return o[m](); } } }; };
const T = { step: 40, max: 200 };

test('rýchly prvý model odpovie sám', async () => {
  const e = ai({ a: () => after(5, { response: 'A' }), b: () => after(5, { response: 'B' }) });
  assert.deepEqual(await askModels(e, ['a', 'b'], {}, T), { text: 'A', model: 'a' });
  assert.deepEqual(e.calls, ['a']);
});
test('zaseknutý model nahradí ďalší', async () => {
  const e = ai({ a: () => new Promise(() => {}), b: () => after(5, { choices: [{ message: { content: 'B' } }] }) });
  assert.equal((await askModels(e, ['a', 'b'], {}, T)).model, 'b');
});
test('pomalý model sa nezahodí', async () => {
  const e = ai({ a: () => after(80, { response: 'A' }), b: () => new Promise(() => {}) });
  assert.equal((await askModels(e, ['a', 'b'], {}, T)).model, 'a');
});
test('po chybe a prázdnej odpovedi skúsi ďalší hneď', async () => {
  const e = ai({ a: () => { throw new Error('x'); }, b: () => after(1, { response: ' ' }), c: () => after(1, { response: 'C' }) });
  const t0 = Date.now();
  assert.equal((await askModels(e, ['a', 'b', 'c'], {}, T)).model, 'c');
  assert.ok(Date.now() - t0 < 40);
});
test('keď neodpovie nikto, skončí v limite s dôvodom', async () => {
  const never = () => new Promise(() => {});
  await assert.rejects(askModels(ai({ a: never, b: never }), ['a', 'b'], {}, T), (e) => /limit 200 ms/.test(e.detail));
  const bad = () => { throw new Error('padlo'); };
  await assert.rejects(askModels(ai({ a: bad, b: bad }), ['a', 'b'], {}, T), (e) => /a: padlo \| b: padlo/.test(e.detail));
});
