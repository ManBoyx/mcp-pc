// Programmes auxiliaires (Desktop Commander, ArtCraft, assistant souris/clavier) : un seul exemplaire de chacun pour toutes les conversations,
// lancé au premier besoin, relancé s'il tombe, arrêté quand il ne sert plus.
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { envSession, log } from './chemins.mjs';

export class Enfant {
  // options : nom, commande() -> [exe, args], jsonrpc, inactif (ms), delai (ms, 0 = illimité), occupe() -> bool, env, tuerSiDelai, surNotification
  constructor(o) { Object.assign(this, { jsonrpc: true, inactif: 180000, delai: 0, env: {}, tuerSiDelai: false }, o); this.proc = null; this.pret = null; this.attente = new Map(); this.seq = 0; }
  get actif() { return !!this.proc; }

  async demarrer() {
    if (this.pret) return this.pret;
    const mine = this.pret = (async () => {
      const [exe, args] = this.commande();
      const env = { ...(await envSession()), ...this.env };
      const p = spawn(exe, args, { stdio: ['pipe', 'pipe', 'inherit'], env, cwd: env.HOME });
      const fin = (raison) => {
        if (this.proc !== p) return;
        this.proc = null; this.pret = null; clearTimeout(this.minuteur);
        for (const [id, w] of [...this.attente]) { this.attente.delete(id); clearTimeout(w.t); w.ko(new Error(raison)); }
      };
      this.proc = p; this.depuis = Date.now();
      p.on('error', (e) => fin(`${this.nom} ne démarre pas : ${e.message}`));
      p.on('exit', (code, sig) => { if (this.proc === p) log(`${this.nom} arrêté (${sig ?? code})`); fin(`${this.nom} s'est arrêté`); });
      p.stdin.on('error', () => {});
      createInterface({ input: p.stdout }).on('line', (l) => this.ligne(l));
      if (this.jsonrpc) {
        const r = await this.envoyer('initialize', { protocolVersion: '2025-11-25', capabilities: {}, clientInfo: { name: 'mon-pc', version: '2' } }, { delai: 30000 });
        this.info = r;
        p.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');
      }
      this.toucher();
    })();
    mine.catch(() => { if (this.pret === mine) this.arreter(); });
    return mine;
  }
  ligne(l) {
    let m; try { m = JSON.parse(l); } catch { return; }
    if (m.id === undefined || m.method) { this.surNotification?.(m); return; }
    const w = this.attente.get(m.id);
    if (!w) return;
    this.attente.delete(m.id); clearTimeout(w.t); this.toucher();
    if (this.jsonrpc) m.error ? w.ko(Object.assign(new Error(m.error.message), { rpc: m.error })) : w.ok(m.result);
    else m.ok ? w.ok(m.result) : w.ko(new Error(m.error));
  }
  envoyer(methode, params, { delai = this.delai, surId } = {}) {
    return new Promise((ok, ko) => {
      const p = this.proc;
      if (!p) return ko(new Error(`${this.nom} s'est arrêté`));
      const id = ++this.seq, w = { ok, ko };
      this.attente.set(id, w); surId?.(id);
      if (delai) w.t = setTimeout(() => {
        if (!this.attente.delete(id)) return;
        ko(new Error(`${this.nom} n'a pas répondu en ${Math.round(delai / 1000)} s`));
        if (this.tuerSiDelai) this.arreter();   // un assistant bloqué ne doit pas bloquer les appels suivants
      }, delai);
      p.stdin.write(JSON.stringify(this.jsonrpc ? { jsonrpc: '2.0', id, method: methode, params } : { id, cmd: methode, args: params }) + '\n');
    });
  }
  async appeler(methode, params = {}, opts) { await this.demarrer(); this.toucher(); return this.envoyer(methode, params, opts); }
  notifier(methode, params) { this.proc?.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: methode, params }) + '\n'); }
  toucher() {
    clearTimeout(this.minuteur);
    this.minuteur = setTimeout(async () => {
      if (this.attente.size || (await this.occupe?.().catch(() => true))) return this.toucher();
      if (this.attente.size) return this.toucher();
      this.arreter();
    }, this.inactif);
    this.minuteur.unref?.();
  }
  arreter() {
    const p = this.proc; clearTimeout(this.minuteur);
    this.proc = null; this.pret = null;
    for (const [id, w] of [...this.attente]) { this.attente.delete(id); clearTimeout(w.t); w.ko(new Error(`${this.nom} a été arrêté`)); }
    if (p) { p.kill(); setTimeout(() => { try { if (p.exitCode === null && p.signalCode === null) p.kill('SIGKILL'); } catch { /* déjà fini */ } }, 3000).unref(); }
  }
}
