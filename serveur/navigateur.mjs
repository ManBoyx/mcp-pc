// Pont avec l'extension « Contrôle PC » (Helium/Chromium) : HTTP local, l'extension interroge /poll et répond sur /result.
import http from 'node:http';
import { EventEmitter } from 'node:events';
import { randomBytes, timingSafeEqual } from 'node:crypto';
import { chmodSync, existsSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { PORT_NAVIGATEUR, SECRETS, log } from './chemins.mjs';

const CONNECTE_MS = 40000, ATTENTE_FILE_MS = 12000, DELAI_MS = 15000;
const DELAIS = { navigate: 20000, back: 15000 };
const fichier = join(SECRETS, 'browser-token.txt');
const propre = (s) => String(s ?? '').replace(/https?:\/\/\S+/g, '<url>').replace(/[\r\n\t]+/g, ' ').slice(0, 160);

export class Navigateur extends EventEmitter {
  constructor() {
    super();
    if (!existsSync(fichier)) { writeFileSync(fichier, randomBytes(24).toString('hex')); chmodSync(fichier, 0o600); }
    this.jeton = Buffer.from(readFileSync(fichier, 'utf8').trim());
    this.file = []; this.attente = new Map(); this.guetteur = null; this.seq = 0;
    this.s = { debut: Date.now(), vu: 0, depuis: 0, reconnexions: 0, ext: null, enCours: null, derniere: null, erreur: null, ok: 0, erreurs: 0, delais: 0 };
    this.serveur = http.createServer((q, r) => this.traiter(q, r));
    this.serveur.on('error', (e) => log('pont navigateur :', e.message));
    this.serveur.listen(PORT_NAVIGATEUR, '127.0.0.1');
    this.dernierEtat = false;
    setInterval(() => this.verifierEtat(), 5000).unref();
  }
  get connecte() { return Date.now() - this.s.vu < CONNECTE_MS; }
  verifierEtat() { if (this.connecte !== this.dernierEtat) { this.dernierEtat = this.connecte; this.emit('etat', this.connecte); } }
  vu() {
    const n = Date.now();
    if (!this.connecte) { if (this.s.vu) this.s.reconnexions++; this.s.depuis = n; }
    this.s.vu = n; this.verifierEtat();
  }
  statut() {
    const n = Date.now(), s = this.s;
    return {
      connected: this.connecte, secondsSinceLastSeen: s.vu ? Math.round((n - s.vu) / 1000) : null, connectedForSeconds: this.connecte ? Math.round((n - s.depuis) / 1000) : 0,
      reconnects: s.reconnexions, extension: s.ext, commandInProgress: s.enCours ? { cmd: s.enCours.cmd, forSeconds: Math.round((n - s.enCours.t0) / 1000) } : null,
      queued: this.file.length, lastCommand: s.derniere, lastBridgeError: s.erreur, counters: { ok: s.ok, errors: s.erreurs, timeouts: s.delais },
      hint: this.connecte ? null : "Extension injoignable : vérifier que Helium est ouvert et l'extension « Contrôle PC » activée (helium://extensions) ; la recharger si besoin.",
    };
  }
  noter(cmd, ok, ms, erreur) {
    const s = this.s; s.derniere = { cmd, ok, ms, at: new Date().toISOString(), ...(erreur ? { error: propre(erreur) } : {}) };
    if (ok) s.ok++; else { s.erreurs++; s.erreur = { cmd, error: propre(erreur), at: new Date().toISOString() }; }
  }
  livrer() {
    if (!this.guetteur || !this.file.length) return;
    const p = this.guetteur; this.guetteur = null; clearTimeout(p.t);
    const c = this.file.shift(), w = this.attente.get(c.id);
    if (w) {
      w.livre = true; clearTimeout(w.t);
      const ms = DELAIS[c.cmd] ?? DELAI_MS;
      w.t = setTimeout(() => this.echouer(c.id, `L'extension n'a pas répondu en ${Math.round(ms / 1000)} s à « ${c.cmd} » (page non scriptable ou bloquée ?). Réessayer, ou utiliser browser_navigate vers l'URL normale.`, true), ms);
      this.s.enCours = { cmd: c.cmd, t0: Date.now() };
    }
    p.res.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify(c));
  }
  echouer(id, message, delai = false) {
    const w = this.attente.get(id); if (!w) return;
    this.attente.delete(id); clearTimeout(w.t);
    const i = this.file.findIndex((c) => c.id === id); if (i >= 0) this.file.splice(i, 1);   // une commande abandonnée ne s'exécute jamais plus tard
    if (w.livre) this.s.enCours = null;
    if (delai) this.s.delais++;
    this.noter(w.cmd, false, Date.now() - w.t0, message); w.ko(new Error(message));
  }
  appeler(cmd, args = {}) {
    if (cmd === '__status') return Promise.resolve(this.statut());
    if (!this.connecte) return Promise.reject(new Error("Extension navigateur non connectée. Ouvrir Helium avec l'extension « Contrôle PC » activée. Détail : outil browser_status."));
    return new Promise((ok, ko) => {
      const id = ++this.seq;
      const t = setTimeout(() => this.echouer(id, `L'extension est occupée (attente de plus de ${ATTENTE_FILE_MS / 1000} s). Réessayer ; voir browser_status.`, true), ATTENTE_FILE_MS);
      this.attente.set(id, { ok, ko, t, cmd, t0: Date.now(), livre: false });
      this.file.push({ id, cmd, args }); this.livrer();
    });
  }
  autorise(q) {
    const t = Buffer.from(String(q.headers['x-mcp-token'] ?? ''));
    return t.length === this.jeton.length && timingSafeEqual(t, this.jeton) && (!q.headers.origin || q.headers.origin.startsWith('chrome-extension://'));
  }
  traiter(q, res) {
    const fin = (c) => res.writeHead(c).end();
    if (!this.autorise(q)) return fin(403);
    if (q.url === '/poll' || q.url === '/result') {
      this.vu();
      const h = q.headers['x-ext-info'];
      if (h) { try { const j = JSON.parse(decodeURIComponent(h)); this.s.ext = { version: propre(j.v), gen: Number(j.gen) || 0, upSeconds: Number(j.up) || 0, lastError: propre(j.err) }; } catch { /* en-tête illisible */ } }
    }
    if (q.method === 'GET' && q.url === '/poll') {
      if (this.guetteur) { clearTimeout(this.guetteur.t); this.guetteur.res.writeHead(204).end(); }
      this.guetteur = { res, t: setTimeout(() => { this.guetteur = null; fin(204); }, 25000) };
      res.on('close', () => { if (this.guetteur?.res === res) { clearTimeout(this.guetteur.t); this.guetteur = null; } });
      return this.livrer();
    }
    if (q.method === 'GET' && q.url === '/health') return res.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify(this.statut()));
    if (q.method === 'POST' && q.url === '/result') {
      const parts = []; let n = 0;
      q.on('data', (c) => { n += c.length; if (n > 8e6) q.destroy(); else parts.push(c); });
      q.on('end', () => {
        try {
          const r = JSON.parse(Buffer.concat(parts).toString('utf8')), w = this.attente.get(r.id);
          if (w) {
            this.attente.delete(r.id); clearTimeout(w.t); if (w.livre) this.s.enCours = null;
            this.noter(w.cmd, !!r.ok, Date.now() - w.t0, r.ok ? null : r.error);
            r.ok ? w.ok(r.result) : w.ko(new Error(r.error));
          }
          fin(204);
        } catch { fin(400); }
      });
      return;
    }
    fin(404);
  }
  fermer() { this.serveur.close(); this.serveur.closeAllConnections?.(); }
}
