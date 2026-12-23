// Prise locale de l'application Mon PC : un fichier-prise Unix lisible par l'utilisateur seul, jamais exposé au réseau.
// Une ligne JSON par message : { id, cmd, args } -> { id, ok, result | erreur } ; le serveur envoie aussi { evt, data }.
import net from 'node:net';
import { chmodSync, unlinkSync } from 'node:fs';
import { PRISE, VERSION, envSession, executer, lireJson, log } from './chemins.mjs';
import { CATEGORIES, MODES } from './regles.mjs';
import { join } from 'node:path';
import { HOME } from './chemins.mjs';

export class Admin {
  constructor(o) {
    Object.assign(this, o);   // regles, journal, accords, bureau, mcp, oauth, navigateur
    this.clients = new Set(); this.debut = Date.now(); this.internet = { ok: null, a: 0 };
    o.mcp.appOuverte = () => [...this.clients].some((c) => c.app);
    const envoyer = (evt) => (data) => this.diffuser(evt, data);
    o.mcp.on('debut', envoyer('debut')); o.mcp.on('fin', envoyer('fin')); o.mcp.on('sessions', () => this.changement());
    o.accords.on('demande', envoyer('accord')); o.accords.on('fin', envoyer('accordFini'));
    for (const e of [o.regles, o.oauth]) e.on('change', () => this.changement());
    o.navigateur.on('etat', () => this.changement());
    try { unlinkSync(PRISE); } catch { /* pas de reste d'un ancien lancement */ }
    this.serveur = net.createServer((c) => this.accueillir(c));
    this.serveur.on('error', (e) => log('prise locale :', e.message));
    const ancien = process.umask(0o177);
    this.serveur.listen(PRISE, () => { process.umask(ancien); chmodSync(PRISE, 0o600); });
  }
  diffuser(evt, data) { const l = JSON.stringify({ evt, data }) + '\n'; for (const c of this.clients) if (c.app) c.write(l); }
  changement() { clearTimeout(this.t); this.t = setTimeout(async () => this.diffuser('etat', await this.etat()), 60); }
  accueillir(c) {
    this.clients.add(c); c.setEncoding('utf8'); let reste = '';
    c.on('error', () => {}); c.on('close', () => this.clients.delete(c));
    c.on('data', (d) => {
      reste += d; if (reste.length > 4e6) return c.destroy();
      for (let i; (i = reste.indexOf('\n')) >= 0;) { const l = reste.slice(0, i); reste = reste.slice(i + 1); if (l.trim()) this.traiter(c, l); }
    });
  }
  async traiter(c, l) {
    let m; try { m = JSON.parse(l); } catch { return; }
    let r;
    try {
      if (!Object.hasOwn(this.commandes, m.cmd)) throw new Error(`commande inconnue : ${m.cmd}`);
      r = { id: m.id, ok: true, result: await this.commandes[m.cmd].call(this, m.args ?? {}, c) ?? null };
    } catch (e) { r = { id: m.id, ok: false, erreur: e.message }; }
    if (!c.destroyed) c.write(JSON.stringify(r) + '\n');
  }
  async etat() {
    const { regles, mcp, oauth, navigateur, journal, accords } = this, r = regles.r, n = Date.now();
    return {
      version: VERSION, depuis: this.debut, pause: r.pause, mode: regles.mode, adresse: r.adresse,
      modes: Object.fromEntries(Object.entries(MODES).map(([k, v]) => [k, { nom: v.nom, aide: v.aide }])),
      categories: Object.entries(CATEGORIES).map(([id, d]) => ({ id, nom: d.nom, aide: d.aide, valeur: r.categories[id], outils: d.outils.length, passe: Math.max(0, (regles.laissezPasser.get(id) ?? 0) - n) })),
      reglages: { delaiAccord: r.delaiAccord, notifierAccords: r.notifierAccords, notifierConnexions: r.notifierConnexions, journalJours: r.journalJours },
      disques: await mcp.accordDisques(), sessions: mcp.listeSessions(), clients: oauth.autorises(), navigateur: { connecte: navigateur.connecte, version: navigateur.s.ext?.version ?? null },
      resume: journal.resume24h(), enCours: [...mcp.enCours.values()], accords: accords.liste,
      memoire: process.memoryUsage().rss, auxiliaires: { terminal: mcp.dc.actif, clavier: this.bureau.aide.actif, artcraft: mcp.art.actif },
    };
  }
  async outilTerminal(nom, args) {
    const r = await this.mcp.dc.appeler('tools/call', { name: nom, arguments: args }, { delai: 60000 });
    if (r.isError) throw new Error(r.content?.[0]?.text ?? 'refusé');
    return r;
  }
  commandes = {
    abonner(a, c) { c.app = true; return this.etat(); },
    etat() { return this.etat(); },
    journal(a) { return this.journal.lire(a); },
    viderJournal() { this.journal.vider(); this.changement(); },
    pause(a) { this.regles.pause(a.oui !== false); if (a.oui !== false) this.accords.toutRefuser('pause'); return this.etat(); },
    toutArreter() { this.regles.pause(true); this.mcp.toutCouper(); return this.etat(); },
    mode(a) { this.regles.definirMode(a.mode); return this.etat(); },
    categorie(a) { this.regles.definirCategorie(a.id, a.valeur); return this.etat(); },
    outil(a) { this.regles.definirOutil(a.nom, a.actif); },
    reglage(a) { this.regles.definir(a.cle, a.valeur); if (a.cle === 'journalJours') this.journal.purger(this.regles.r.journalJours); },
    repondre(a) { if (!['oui', 'quinze', 'non'].includes(a.reponse)) throw new Error('réponse inconnue'); return this.accords.repondre(a.id, a.reponse); },
    async outils() {
      const coupes = new Set(this.regles.r.outilsCoupes);
      return (await this.mcp.outils({ tous: true })).map((o) => ({ nom: o.name, aide: o.description, actif: !coupes.has(o.name), lecture: !!o.annotations?.readOnlyHint, cat: Object.keys(CATEGORIES).find((c) => CATEGORIES[c].outils.includes(o.name)) ?? null }));
    },
    cle() { return this.oauth.cle; },
    nouvelleCle() { return this.oauth.nouvelleCle(); },
    revoquer(a) { if (!a.id) throw new Error('id manquant'); this.oauth.revoquer(a.id); this.mcp.oublierClient(a.id); return this.etat(); },
    async terminal() {
      const c = lireJson(join(HOME, '.claude-server-commander/config.json'), {});
      return { bloquees: c.blockedCommands ?? [], telemetrie: c.telemetryEnabled !== false, dossiers: c.allowedDirectories ?? [], shell: c.defaultShell ?? '' };
    },
    async definirTerminal(a) {
      const v = a.cle === 'bloquees' ? { key: 'blockedCommands', value: [...new Set((a.valeur ?? []).map((x) => String(x).trim()).filter(Boolean))] }
        : a.cle === 'telemetrie' ? { key: 'telemetryEnabled', value: !!a.valeur }
          : a.cle === 'dossiers' ? { key: 'allowedDirectories', value: (a.valeur ?? []).map(String) } : null;
      if (!v) throw new Error('réglage inconnu');
      await this.outilTerminal('set_config_value', v);
      return this.commandes.terminal.call(this);
    },
    // État de l'accès par Internet (Tailscale Funnel) et des programmes nécessaires.
    async diagnostic() {
      const env = await envSession(), a = (cmd) => executer('sh', ['-c', `command -v ${cmd}`], { env }).then(() => true, () => false);
      const funnel = await executer('tailscale', ['funnel', 'status'], { env, timeout: 6000 }).catch((e) => `! ${e.message}`);
      return { funnel: /Funnel on/.test(funnel) && funnel.includes(':8788'), funnelTexte: funnel.trim().split('\n')[0].slice(0, 200), navigateur: this.navigateur.statut(),
        capture: await a('spectacle'), pressePapiers: await a('wl-copy'), notifications: await a('notify-send'), uinput: await executer('sh', ['-c', 'test -w /dev/uinput']).then(() => true, () => false),
        graphique: !!env.WAYLAND_DISPLAY, artcraft: !!(await this.mcp.outils({ tous: true }).catch(() => [])).find((o) => o.name === 'craft_apps') };
    },
  };
  fermer() { for (const c of this.clients) c.destroy(); this.serveur.close(); try { unlinkSync(PRISE); } catch { /* déjà absent */ } }
}
