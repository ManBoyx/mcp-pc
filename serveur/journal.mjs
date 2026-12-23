// Journal d'activité lisible : qui a fait quoi, quand, avec quel résultat. Jamais le contenu des fichiers, des pages ni du texte saisi.
import { EventEmitter } from 'node:events';
import { appendFileSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { ETAT, HOME } from './chemins.mjs';
import { categorieDe } from './regles.mjs';

const FICHIER = join(ETAT, 'journal.jsonl');
const MAX_MEMOIRE = 4000, MAX_OCTETS = 6e6;

const SECRETS = [
  [/\b(bearer|basic)\s+[\w.~+/=-]{8,}/gi, '$1 ***'],
  [/((?:pass(?:word|wd)?|mdp|token|secret|api[_-]?key|cl[eé]|authorization)["']?\s*[=:]\s*["']?)[^\s"'&;]{3,}/gi, '$1***'],
  [/\b(sk|ghp|gho|ghs|github_pat|glpat|xox[abp]|AKIA|AIza)[\w-]{10,}/g, '$1***'],
  [/(--?(?:password|token|secret|pass|api-key)[= ])\S+/gi, '$1***'],
  [/(:\/\/[^\s:/@]+:)[^\s@/]+@/g, '$1***@'],
];
export const masquer = (t) => SECRETS.reduce((x, [r, p]) => x.replace(r, p), String(t));
const court = (t, n = 300) => { t = String(t ?? '').replace(/\s+/g, ' ').trim(); return t.length > n ? t.slice(0, n - 1) + '…' : t; };
const chemin = (p) => { p = String(p ?? ''); return court(p === HOME || p.startsWith(HOME + '/') ? '~' + p.slice(HOME.length) : p, 200); };
const url = (u) => { try { const x = new URL(u); return court(x.host + (x.pathname === '/' ? '' : x.pathname), 120); } catch { return court(u, 80); } };
const lignes = (t) => { const n = String(t ?? '').split('\n').length; return `${n} ligne${n > 1 ? 's' : ''}`; };
const commande = (t) => court(masquer(t), 500);

// Une phrase simple par outil.
const PHRASES = {
  read_file: (a) => (a.isUrl ? `Lit la page ${url(a.path)}` : `Lit ${chemin(a.path)}`),
  read_multiple_files: (a) => `Lit ${a.paths?.length ?? 0} fichiers : ${(a.paths ?? []).slice(0, 3).map(chemin).join(', ')}${a.paths?.length > 3 ? '…' : ''}`,
  list_directory: (a) => `Regarde le dossier ${chemin(a.path)}`,
  get_file_info: (a) => `Regarde les informations de ${chemin(a.path)}`,
  start_search: (a) => `Cherche « ${court(masquer(a.pattern), 80)} » dans ${chemin(a.path)}`,
  get_more_search_results: () => 'Lit la suite de la recherche', stop_search: () => 'Arrête la recherche', list_searches: () => 'Regarde les recherches en cours',
  write_file: (a) => `${a.mode === 'append' ? 'Ajoute' : 'Écrit'} ${lignes(a.content)} dans ${chemin(a.path)}`,
  edit_block: (a) => `Modifie ${chemin(a.file_path)}`,
  write_pdf: (a) => `Crée le PDF ${chemin(a.outputPath || a.path)}`,
  move_file: (a) => `Déplace ${chemin(a.source)} vers ${chemin(a.destination)}`,
  create_directory: (a) => `Crée le dossier ${chemin(a.path)}`,
  start_process: (a) => commande(a.command),
  interact_with_process: (a) => `Envoie au programme ${a.pid} : ${commande(a.input)}`,
  read_process_output: (a) => `Lit la sortie du programme ${a.pid}`,
  force_terminate: (a) => `Arrête le programme ${a.pid}`, kill_process: (a) => `Arrête le processus ${a.pid}`,
  list_sessions: () => 'Regarde les terminaux ouverts', list_processes: () => 'Regarde les programmes en cours',
  screen_screenshot: (a) => (a.region ? "Capture une zone de l'écran" : "Capture l'écran"),
  windows_list: () => 'Regarde les fenêtres ouvertes',
  ui_read: (a) => `Lit la fenêtre ${a.app ? court(a.app, 60) : 'active'}`, ui_find: (a) => `Cherche « ${court(a.text, 60)} » dans ${a.app ? court(a.app, 60) : 'la fenêtre active'}`,
  screen_click: (a) => `Clique en ${a.x}, ${a.y}`, screen_move: (a) => `Déplace la souris en ${a.x}, ${a.y}`,
  screen_drag: (a) => `Glisse de ${a.x1}, ${a.y1} à ${a.x2}, ${a.y2}`, screen_scroll: () => 'Fait défiler',
  keyboard_press: (a) => `Appuie sur ${court(a.keys, 60)}`, keyboard_type: (a) => `Écrit ${[...String(a.text ?? '')].length} caractères au clavier`,
  windows_control: (a) => `${{ focus: 'Affiche', close: 'Ferme', minimize: 'Réduit', maximize: 'Agrandit' }[a.action] ?? 'Change'} une fenêtre`,
  ui_click: (a) => `Clique sur « ${court(a.name || a.id, 80)} »${a.app ? ` dans ${court(a.app, 60)}` : ''}`,
  ui_set_text: (a) => `Remplit « ${court(a.name || a.id, 80)} »${a.app ? ` dans ${court(a.app, 60)}` : ''}`,
  browser_tabs: () => 'Regarde les onglets', browser_read: () => 'Lit la page ouverte', browser_extract: () => 'Lit le texte de la page', browser_status: () => 'Vérifie le navigateur',
  browser_click: (a) => `Clique sur l'élément ${a.ref} de la page`, browser_type: (a) => `Écrit ${[...String(a.text ?? '')].length} caractères dans la page${a.submit ? ' et valide' : ''}`,
  browser_navigate: (a) => (a.back ? 'Revient à la page précédente' : `Ouvre ${url(a.url)}`), browser_tab: (a) => (a.action === 'close' ? 'Ferme un onglet' : 'Change d\'onglet'),
  app_launch: (a) => `Ouvre ${court(a.app, 80)}${a.target ? ` avec ${/^https?:/.test(a.target) ? url(a.target) : chemin(a.target)}` : ''}`,
  app_command: (a) => `Commande « ${court(a.command, 60)} » de ${court(a.app, 60)}`, app_list: () => 'Regarde les applications installées', app_profile: (a) => `Découvre l'application ${court(a.app, 60)}`,
  craft_apps: () => 'Regarde les applications ArtCraft', craft_tools: (a) => `Regarde les outils de ${court(a.app, 40)}`, craft_describe: (a) => `Regarde l'outil ${court(a.tool, 60)}`,
  craft_call: (a) => `${court(a.app, 40)} : ${court(a.tool, 80)}`, craft_launch: (a) => `Ouvre ${court(a.app, 40)}`, craft_workflow: () => 'Lance un enchaînement ArtCraft',
  get_config: () => 'Lit les réglages du terminal', set_config_value: (a) => `Change le réglage « ${court(a.key, 60)} »`,
  tools_status: () => 'Vérifie les outils disponibles',
};
export const resumer = (outil, args) => { try { return PHRASES[outil]?.(args ?? {}) || outil; } catch { return outil; } };

export class Journal extends EventEmitter {
  constructor(jours = 30) {
    super();
    this.lignes = []; this.seq = 0; this.octets = 0;
    let brut = '';
    for (const f of [FICHIER + '.1', FICHIER]) { try { brut += readFileSync(f, 'utf8'); } catch { /* premier lancement */ } }
    for (const l of brut.split('\n')) { if (!l) continue; try { this.lignes.push(JSON.parse(l)); } catch { /* ligne coupée */ } }
    this.purger(jours);
    this.seq = this.lignes.reduce((m, l) => Math.max(m, l.n ?? 0), 0);
  }
  purger(jours) {
    const limite = Date.now() - jours * 86400e3;
    this.lignes = this.lignes.filter((l) => l.t >= limite).slice(-MAX_MEMOIRE);
    try {
      writeFileSync(FICHIER + '.nouveau', this.lignes.map((l) => JSON.stringify(l) + '\n').join(''), { mode: 0o600 });
      renameSync(FICHIER + '.nouveau', FICHIER); rmSync(FICHIER + '.1', { force: true });
      this.octets = statSync(FICHIER).size;
    } catch { this.octets = 0; }
  }
  ajouter(e) {
    const l = { n: ++this.seq, t: Date.now(), ...e };
    this.lignes.push(l); if (this.lignes.length > MAX_MEMOIRE) this.lignes.shift();
    const s = JSON.stringify(l) + '\n';
    try {
      if (this.octets + s.length > MAX_OCTETS) { renameSync(FICHIER, FICHIER + '.1'); this.octets = 0; }
      appendFileSync(FICHIER, s, { mode: 0o600 }); this.octets += s.length;
    } catch { /* disque plein : on continue sans journal sur disque */ }
    this.emit('ligne', l);
    return l;
  }
  lire({ limite = 200, avant, categorie, recherche, etat } = {}) {
    const q = String(recherche ?? '').toLowerCase(), out = [];
    for (let i = this.lignes.length - 1; i >= 0 && out.length < Math.min(limite, 1000); i--) {
      const l = this.lignes[i];
      if (avant && l.n >= avant) continue;
      if (categorie && l.cat !== categorie) continue;
      if (etat === 'problemes' && l.ok !== false) continue;
      if (q && !`${l.quoi} ${l.outil} ${l.client ?? ''} ${l.erreur ?? ''}`.toLowerCase().includes(q)) continue;
      out.push(l);
    }
    return out;
  }
  vider() { this.lignes = []; try { rmSync(FICHIER, { force: true }); rmSync(FICHIER + '.1', { force: true }); } catch { /* déjà absent */ } this.octets = 0; }
  resume24h() {
    const d = Date.now() - 86400e3, r = { total: 0, problemes: 0, parCategorie: {} };
    for (const l of this.lignes) if (l.t >= d && l.outil) { r.total++; if (l.ok === false) r.problemes++; const c = l.cat ?? 'autre'; r.parCategorie[c] = (r.parCategorie[c] ?? 0) + 1; }
    return r;
  }
}
export { categorieDe };
