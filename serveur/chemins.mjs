// Emplacements et petits utilitaires partagés. Tout est réglable par variable d'environnement pour les tests.
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { homedir, userInfo } from 'node:os';
import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { execFile } from 'node:child_process';

export const VERSION = '2.0.0';
export const ICI = dirname(fileURLToPath(import.meta.url));
export const RACINE = dirname(ICI);
export const HOME = homedir();
const env = process.env;

export const SECRETS = env.MONPC_SECRETS || RACINE;                                   // token.txt, oauth-state.json, browser-token.txt
export const CONFIG = env.MONPC_CONFIG || join(env.XDG_CONFIG_HOME || join(HOME, '.config'), 'mon-pc');
export const ETAT = env.MONPC_ETAT || join(env.XDG_STATE_HOME || join(HOME, '.local/state'), 'mon-pc');
export const PRISE = env.MONPC_PRISE || join(env.XDG_RUNTIME_DIR || `/run/user/${userInfo().uid}`, 'mon-pc.sock');
export const PORT = Number(env.MONPC_PORT || 8788);
export const PORT_NAVIGATEUR = Number(env.BROWSER_BRIDGE_PORT || 8790);
for (const d of [CONFIG, ETAT]) mkdirSync(d, { recursive: true, mode: 0o700 });

export const log = (...a) => process.stderr.write(a.join(' ') + '\n');

// Écriture atomique : un arrêt en plein milieu ne laisse jamais un fichier de réglages ou de jetons vide.
export function ecrireJson(fichier, objet) {
  const tmp = `${fichier}.nouveau`;
  writeFileSync(tmp, JSON.stringify(objet, null, 1), { mode: 0o600 });
  renameSync(tmp, fichier);
}
export function lireJson(fichier, defaut) {
  try { return JSON.parse(readFileSync(fichier, 'utf8')); } catch { return defaut; }
}

export const executer = (cmd, args, opts = {}) => new Promise((ok, ko) =>
  execFile(cmd, args, { timeout: 15000, ...opts }, (err, stdout, stderr) =>
    (err ? ko(new Error((String(stderr).trim() || err.message).split('\n').pop())) : ok(stdout))));

// Variables de la session graphique, relues à la demande : le service peut démarrer avant la connexion à KDE.
const VOULUES = /^(WAYLAND_DISPLAY|DISPLAY|XDG_CURRENT_DESKTOP|XDG_SESSION_TYPE|KDE_FULL_SESSION|XAUTHORITY|DBUS_SESSION_BUS_ADDRESS)=(.*)$/;
let cacheEnv = null, cacheEnvA = 0;
export async function envSession() {
  if (cacheEnv && Date.now() - cacheEnvA < 30000) return cacheEnv;
  const e = { ...env };
  try {
    for (const l of (await executer('systemctl', ['--user', 'show-environment'], { timeout: 4000 })).split('\n')) {
      const m = l.match(VOULUES);
      if (m && !env.MONPC_ISOLE) e[m[1]] = m[2].replace(/^\$'(.*)'$/, '$1');
    }
  } catch { /* pas de systemd utilisateur : on garde l'environnement du processus */ }
  const local = join(HOME, '.local/bin');
  if (!(e.PATH ?? '').split(':').includes(local)) e.PATH = `${local}:${e.PATH ?? '/usr/local/bin:/usr/bin:/bin'}`;
  cacheEnv = e; cacheEnvA = Date.now();
  return e;
}
