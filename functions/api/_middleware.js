// Spoločná ochrana /api/: roboty nesmú míňať AI (dôvod je v lib/roboti.js), ostatné cesty majú povolené.
import { robotNaAI } from '../../lib/roboti.js';

export function onRequest({ request, next }) {
  if (robotNaAI(new URL(request.url).pathname, request.headers.get('user-agent'))) {
    return new Response(JSON.stringify({ error: 'Táto služba je len pre návštevníkov webu.' }), {
      status: 403, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' },
    });
  }
  return next();
}
