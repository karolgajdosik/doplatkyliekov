import test from 'node:test';
import assert from 'node:assert/strict';
import { robotNaAI } from '../lib/roboti.js';

const CHROME = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36';

test('prehľadávač nemíňa AI', () => {
  assert.equal(robotNaAI('/api/asistent', `${CHROME} (compatible; meta-webindexer/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler))`), true);
  assert.equal(robotNaAI('/api/letak', 'Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)'), true);
});
test('ľudia, appka a strážca webu prejdú', () => {
  for (const ua of [CHROME, CHROME.replace('Chrome', 'HeadlessChrome'), 'doplatkyliekov-monitor/1.0', 'Mozilla/5.0 (Linux; Android 13; CUBOT P80) Chrome/159.0', 'Expo/57 CFNetwork/3826 Darwin/25', '', null]) {
    assert.equal(robotNaAI('/api/asistent', ua), false, String(ua));
  }
});
test('roboty smú čítať ostatné údaje', () => assert.equal(robotNaAI('/api/ceny', 'Googlebot/2.1'), false));
