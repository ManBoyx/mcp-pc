#!/usr/bin/env node
// « Mon PC » : point d'entrée unique du serveur (Claude web, extension navigateur, application).
import http from 'node:http';
import { PORT, VERSION, executer, log } from './chemins.mjs';
import { Regles } from './regles.mjs';
import { Journal } from './journal.mjs';
import { Accords, prevenir } from './accords.mjs';
import { Navigateur } from './navigateur.mjs';
import { Bureau } from './bureau.mjs';
import { OAuth } from './oauth.mjs';
import { Mcp } from './mcp.mjs';
import { Admin } from './admin.mjs';

const regles = new Regles(), journal = new Journal(regles.r.journalJours), accords = new Accords(regles), navigateur = new Navigateur(), bureau = new Bureau(navigateur);
const oauth = new OAuth(() => (regles.r.adresse || `http://127.0.0.1:${PORT}`).replace(/\/$/, ''));
const mcp = new Mcp({ regles, journal, accords, bureau });
const admin = new Admin({ regles, journal, accords, bureau, mcp, oauth, navigateur });

let dernierEchec = 0;   // au plus une notification toutes les 10 minutes : un inconnu ne doit pas pouvoir inonder l'écran
oauth.on('autorise', (nom) => { journal.ajouter({ quoi: `Nouvelle connexion autorisée : ${nom}`, ok: true }); if (regles.r.notifierConnexions) prevenir('Nouvelle connexion', `${nom} peut maintenant agir sur ce PC.`); });
oauth.on('echec', () => { journal.ajouter({ quoi: "Clé d'accès refusée", ok: false, erreur: "Quelqu'un a essayé de se connecter avec une mauvaise clé." }); if (regles.r.notifierConnexions && Date.now() - dernierEchec > 10 * 60e3) { dernierEchec = Date.now(); prevenir('Clé refusée', "Quelqu'un a essayé de se connecter à ton PC avec une mauvaise clé."); } });

const serveur = http.createServer(async (q, res) => {
  let url; try { url = new URL(q.url, 'http://x'); } catch { return res.writeHead(400).end('requête invalide'); }
  try {
    if (await oauth.traiter(q, res, url) !== false) return;
    const auth = oauth.verifier(q.headers.authorization);
    if (!auth) return res.writeHead(401, { 'WWW-Authenticate': `Bearer resource_metadata="${oauth.adresse()}/.well-known/oauth-protected-resource"` }).end('unauthorized');
    if (url.pathname !== '/mcp') return res.writeHead(404).end();
    await mcp.http(q, res, auth);
  } catch (e) {
    if (res.headersSent) return res.destroy();
    const code = e.status === 413 ? 413 : 500;
    if (code === 500) log('erreur :', e.message); else res.on('finish', () => q.destroy());
    res.writeHead(code, { 'Content-Type': 'application/json', Connection: 'close' }).end(JSON.stringify({ error: code === 413 ? 'payload_too_large' : 'server_error' }));
  }
});
serveur.requestTimeout = 0; serveur.headersTimeout = 30000; serveur.keepAliveTimeout = 65000;
serveur.on('error', (e) => { log(`port ${PORT} : ${e.message}`); process.exit(1); });
serveur.listen(PORT, '127.0.0.1', () => log(`Mon PC ${VERSION} : prêt sur 127.0.0.1:${PORT}`));

// Première mise en route : l'adresse publique vient de Tailscale.
if (!regles.r.adresse) executer('tailscale', ['status', '--json']).then((t) => { const n = JSON.parse(t).Self?.DNSName?.replace(/\.$/, ''); if (n) { regles.r.adresse = `https://${n}`; regles.enregistrer(); } }).catch(() => {});

setInterval(() => journal.purger(regles.r.journalJours), 24 * 3600e3).unref();
process.on('unhandledRejection', (e) => log('promesse rejetée :', e?.message ?? e));
let fini = false;
const quitter = () => { if (fini) return; fini = true; oauth.enregistrer(); admin.fermer(); navigateur.fermer(); mcp.toutCouper(); serveur.close(); setTimeout(() => process.exit(0), 400); };
for (const s of ['SIGTERM', 'SIGINT']) process.on(s, quitter);
