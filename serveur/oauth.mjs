// Connexion de Claude web : OAuth 2.1 (PKCE S256, inscription dynamique). Les jetons ne sont gardés que sous forme d'empreinte.
import { EventEmitter } from 'node:events';
import { createHash, randomBytes, timingSafeEqual } from 'node:crypto';
import { chmodSync, existsSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { SECRETS, ecrireJson, lireJson } from './chemins.mjs';

// Liste fermée des adresses de retour : Claude web uniquement.
const RETOURS = new Set(['https://claude.ai/api/mcp/auth_callback']);
const VIE_ACCES = 30 * 86400e3, VIE_RENOUV = 365 * 86400e3, FENETRE = 15 * 60e3, MAX_CLIENTS = 50, MAX_CORPS = 64 * 1024;
const F_CLE = join(SECRETS, 'token.txt'), F_ETAT = join(SECRETS, 'oauth-state.json');

const alea = () => randomBytes(32).toString('base64url');
const empreinte = (t) => createHash('sha256').update(String(t)).digest('hex');
const egal = (a, b) => { const x = Buffer.from(String(a)), y = Buffer.from(String(b)); return x.length === y.length && timingSafeEqual(x, y); };
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const json = (res, code, o) => res.writeHead(code, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' }).end(JSON.stringify(o));
const texte = (res, code, t) => res.writeHead(code, { 'Content-Type': 'text/plain; charset=utf-8' }).end(t);

export const lireCorps = (q, max = MAX_CORPS) => new Promise((ok, ko) => {
  const p = []; let n = 0;
  q.on('data', (c) => { n += c.length; if (n > max) { q.pause(); ko(Object.assign(new Error('corps trop gros'), { status: 413 })); } else p.push(c); });
  q.on('end', () => ok(Buffer.concat(p).toString('utf8')));
  q.on('error', ko);
});
// Tailscale Funnel transmet l'adresse du visiteur dans X-Forwarded-For.
const ip = (q) => String(q.headers['x-forwarded-for'] ?? '').split(',').pop().trim() || q.socket.remoteAddress || '?';
const limiteur = (parIp, total) => {
  let l = [];
  return {
    bloque(a) { const n = Date.now(); l = l.filter((h) => n - h.t < FENETRE); return l.length >= total || l.filter((h) => h.a === a).length >= parIp; },
    noter(a) { l.push({ a, t: Date.now() }); },
  };
};

export class OAuth extends EventEmitter {
  constructor(adresse) {
    super();
    this.adresse = adresse;   // fonction : l'adresse publique peut changer sans redémarrer
    if (!existsSync(F_CLE)) { writeFileSync(F_CLE, randomBytes(32).toString('hex'), { mode: 0o600 }); }
    chmodSync(F_CLE, 0o600);
    this.cle = readFileSync(F_CLE, 'utf8').trim();
    const e = lireJson(F_ETAT, {});
    this.e = { v: 2, clients: e.clients ?? {}, access: e.access ?? {}, refresh: e.refresh ?? {} };
    if (e.v !== 2) {   // ancien format : jetons en clair -> empreintes. Les connexions existantes restent valables.
      for (const k of ['access', 'refresh']) this.e[k] = Object.fromEntries(Object.entries(this.e[k]).map(([t, v]) => [empreinte(t), v]));
      this.enregistrer();
    }
    this.codes = new Map(); this.echecs = limiteur(5, 200); this.inscriptions = limiteur(10, 60);
  }
  enregistrer() {
    const n = Date.now();
    for (const k of ['access', 'refresh']) for (const [t, v] of Object.entries(this.e[k])) if (v.exp < n) delete this.e[k][t];
    ecrireJson(F_ETAT, this.e);
  }
  // Clients réellement autorisés (au moins un jeton valable), pour l'application.
  autorises() {
    const n = Date.now(), out = {};
    for (const k of ['access', 'refresh']) for (const v of Object.values(this.e[k])) {
      if (v.exp < n) continue;
      const c = this.e.clients[v.clientId]; const o = out[v.clientId] ??= { id: v.clientId, nom: c?.name || 'Claude', cree: c?.created ?? null, autorise: c?.autorise ?? null, vu: c?.vu ?? null, fin: 0 };
      o.fin = Math.max(o.fin, v.exp);
    }
    return Object.values(out).sort((a, b) => (b.vu ?? 0) - (a.vu ?? 0));
  }
  revoquer(id) {
    for (const k of ['access', 'refresh']) for (const [t, v] of Object.entries(this.e[k])) if (id === '*' || v.clientId === id) delete this.e[k][t];
    if (id === '*') this.e.clients = {}; else delete this.e.clients[id];
    for (const [c, v] of this.codes) if (id === '*' || v.clientId === id) this.codes.delete(c);
    this.enregistrer(); this.emit('change');
  }
  nouvelleCle() {
    const c = randomBytes(32).toString('hex');
    writeFileSync(F_CLE + '.nouveau', c, { mode: 0o600 }); renameSync(F_CLE + '.nouveau', F_CLE);
    this.cle = c; this.emit('change'); return c;
  }
  // -> { clientId, nom } ou null
  verifier(entete) {
    if (!entete?.startsWith('Bearer ')) return null;
    const t = entete.slice(7);
    if (egal(t, this.cle)) return { clientId: 'cle', nom: 'Clé directe' };
    const h = empreinte(t), a = Object.hasOwn(this.e.access, h) ? this.e.access[h] : null;
    if (!a || a.exp < Date.now()) return null;
    const c = this.e.clients[a.clientId];
    if (c && Date.now() - (c.vu ?? 0) > 60e3) { c.vu = Date.now(); clearTimeout(this.differe); this.differe = setTimeout(() => this.enregistrer(), 5000); this.differe.unref?.(); }
    return { clientId: a.clientId, nom: c?.name || 'Claude' };
  }
  delivrer(clientId) {
    const access = alea(), refresh = alea(), n = Date.now();
    this.e.access[empreinte(access)] = { clientId, exp: n + VIE_ACCES };
    this.e.refresh[empreinte(refresh)] = { clientId, exp: n + VIE_RENOUV };
    this.enregistrer(); this.emit('change');
    return { access_token: access, token_type: 'Bearer', expires_in: VIE_ACCES / 1000, refresh_token: refresh };
  }
  faireDeLaPlace() {
    const pris = new Set(this.autorises().map((c) => c.id));
    const libres = Object.entries(this.e.clients).filter(([id]) => !pris.has(id)).sort((a, b) => (a[1].created ?? 0) - (b[1].created ?? 0));
    while (Object.keys(this.e.clients).length >= MAX_CLIENTS && libres.length) delete this.e.clients[libres.shift()[0]];
    return Object.keys(this.e.clients).length < MAX_CLIENTS;
  }
  controler(p) {
    const c = Object.hasOwn(this.e.clients, p.client_id ?? '') ? this.e.clients[p.client_id] : null;
    if (!c) return 'client_id inconnu';
    if (!RETOURS.has(p.redirect_uri) || !c.redirect_uris.includes(p.redirect_uri)) return 'redirect_uri refusée';
    if (p.response_type !== 'code') return 'response_type invalide';
    if (!p.code_challenge || p.code_challenge_method !== 'S256') return 'PKCE S256 requis';
    return null;
  }
  page(res, p, erreur) {
    const caches = ['client_id', 'redirect_uri', 'state', 'code_challenge', 'code_challenge_method', 'response_type'].map((k) => `<input type="hidden" name="${k}" value="${esc(p[k] ?? '')}">`).join('');
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store', 'X-Frame-Options': 'DENY', 'Referrer-Policy': 'no-referrer',
      'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'" }).end(`<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mon PC</title>
<style>:root{color-scheme:light dark;--f:#f6f6f7;--c:#fff;--t:#17171a;--d:#6b6b73;--b:#dcdce0;--e:#c62f34}@media(prefers-color-scheme:dark){:root{--f:#0e0e10;--c:#17171a;--t:#ececec;--d:#94949c;--b:#2e2e34;--e:#ff6b70}}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--f);color:var(--t);font:16px/1.5 system-ui,sans-serif;padding:20px}
main{background:var(--c);border:1px solid var(--b);border-radius:16px;padding:28px;max-width:26rem;width:100%}h1{font-size:1.35rem;margin:0 0 .5rem}p{margin:0 0 1rem;color:var(--d)}.e{color:var(--e)}
label{display:block;font-weight:600;margin-bottom:.4rem}input{width:100%;padding:.75rem;font-size:1rem;border:1px solid var(--b);border-radius:10px;background:var(--f);color:var(--t)}
button{width:100%;margin-top:1rem;padding:.8rem;font:600 1rem system-ui;border:0;border-radius:10px;background:var(--t);color:var(--c);cursor:pointer}</style>
<main><h1>Donner accès à ton PC ?</h1><p>Claude pourra agir sur ton ordinateur, dans les limites réglées dans l'application Mon PC.</p>
${erreur ? `<p class="e" role="alert">${esc(erreur)}</p>` : ''}<form method="post" action="/authorize">${caches}<label for="s">Clé d'accès</label>
<input id="s" type="password" name="secret" autocomplete="current-password" autofocus required><button>Autoriser</button></form><p style="margin:1rem 0 0;font-size:.9rem">La clé se copie dans Mon PC, page Connexions.</p></main></html>`);
  }

  // Renvoie false si la requête ne concerne pas la connexion.
  async traiter(q, res, url) {
    const c = url.pathname, A = this.adresse();
    if (c === '/.well-known/oauth-protected-resource' || c.startsWith('/.well-known/oauth-protected-resource/')) return json(res, 200, { resource: `${A}/mcp`, authorization_servers: [A], bearer_methods_supported: ['header'] });
    if (c === '/.well-known/oauth-authorization-server' || c === '/.well-known/openid-configuration') return json(res, 200, {
      issuer: A, authorization_endpoint: `${A}/authorize`, token_endpoint: `${A}/token`, registration_endpoint: `${A}/register`, response_types_supported: ['code'],
      grant_types_supported: ['authorization_code', 'refresh_token'], code_challenge_methods_supported: ['S256'], token_endpoint_auth_methods_supported: ['none'] });
    if (c === '/register' && q.method === 'POST') {
      const a = ip(q);
      if (this.inscriptions.bloque(a)) return json(res, 429, { error: 'too_many_requests' });
      this.inscriptions.noter(a);
      let m; const brut = await lireCorps(q); try { m = JSON.parse(brut) ?? {}; } catch { return json(res, 400, { error: 'invalid_client_metadata' }); }
      const u = m.redirect_uris;
      if (!Array.isArray(u) || !u.length || u.some((x) => !RETOURS.has(x))) return json(res, 400, { error: 'invalid_redirect_uri' });
      if (!this.faireDeLaPlace()) return json(res, 503, { error: 'temporarily_unavailable' });
      const id = alea(), nom = String(m.client_name ?? '').slice(0, 100);
      this.e.clients[id] = { redirect_uris: [...new Set(u)], name: nom, created: Date.now() }; this.enregistrer();
      return json(res, 201, { client_id: id, client_name: nom, redirect_uris: u, grant_types: ['authorization_code', 'refresh_token'], response_types: ['code'], token_endpoint_auth_method: 'none' });
    }
    if (c === '/authorize' && (q.method === 'GET' || q.method === 'POST')) {
      const p = Object.fromEntries(q.method === 'GET' ? url.searchParams : new URLSearchParams(await lireCorps(q)));
      const e = this.controler(p);
      if (e) return texte(res, 400, e);
      if (q.method === 'GET') return this.page(res, p);
      const a = ip(q);
      if (this.echecs.bloque(a)) return this.page(res, p, 'Trop de tentatives, réessaie dans 15 minutes.');
      if (!egal(p.secret ?? '', this.cle)) { this.echecs.noter(a); this.emit('echec', a); return this.page(res, p, 'Clé incorrecte.'); }
      const code = alea();
      this.codes.set(code, { clientId: p.client_id, defi: p.code_challenge, exp: Date.now() + 5 * 60e3 });
      this.e.clients[p.client_id].autorise = Date.now(); this.enregistrer();
      this.emit('autorise', this.e.clients[p.client_id].name || 'Claude');
      const r = new URL(p.redirect_uri); r.searchParams.set('code', code); if (p.state) r.searchParams.set('state', p.state);
      return res.writeHead(302, { Location: r.toString() }).end();
    }
    if (c === '/token' && q.method === 'POST') {
      const p = Object.fromEntries(new URLSearchParams(await lireCorps(q)));
      if (p.grant_type === 'authorization_code') {
        const x = this.codes.get(p.code); this.codes.delete(p.code);
        const d = createHash('sha256').update(p.code_verifier ?? '').digest('base64url');
        if (!x || x.exp < Date.now() || x.clientId !== p.client_id || !egal(d, x.defi)) return json(res, 400, { error: 'invalid_grant' });
        return json(res, 200, this.delivrer(x.clientId));
      }
      if (p.grant_type === 'refresh_token') {
        const h = empreinte(p.refresh_token ?? ''), r = Object.hasOwn(this.e.refresh, h) ? this.e.refresh[h] : null;
        if (!r || r.exp < Date.now() || r.clientId !== p.client_id) return json(res, 400, { error: 'invalid_grant' });
        delete this.e.refresh[h];
        return json(res, 200, this.delivrer(r.clientId));
      }
      return json(res, 400, { error: 'unsupported_grant_type' });
    }
    return false;
  }
}
