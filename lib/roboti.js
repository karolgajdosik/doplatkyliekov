// Prehľadávače (napríklad meta-webindexer) spúšťajú skripty stránky a otvárajú aj odkazy zakázané v robots.txt.
// Pri odkazoch /asistent/?q= by tak za hodinu minuli denný bezplatný limit AI, spoločný pre všetky weby.
const ROBOT = /(?<!cu)bot\b|crawler|spider|webindexer|externalagent|externalhit|externalfetcher/i; // CUBOT je značka telefónu
const AI_CESTY = new Set(['asistent', 'kontrola', 'letak', 'foto', 'blocek']);

/** Má sa požiadavka odmietnuť, lebo ju poslal robot na koncový bod, ktorý míňa AI? */
export function robotNaAI(cesta, userAgent) {
  const [, api, meno] = String(cesta).split('/');
  return api === 'api' && AI_CESTY.has(meno) && ROBOT.test(userAgent || '');
}
