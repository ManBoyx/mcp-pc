// Autorisations : ce que Claude peut faire, demande avant de faire, ou ne peut pas faire.
import { EventEmitter } from 'node:events';
import { join } from 'node:path';
import { CONFIG, SECRETS, ecrireJson, lireJson } from './chemins.mjs';

// « libres » : outils de lecture ou de suite d'une action déjà acceptée ; en mode « demande » ils ne redemandent pas.
export const CATEGORIES = {
  lecture: { nom: 'Lire les fichiers', aide: 'Ouvrir, lister et chercher des fichiers et des dossiers.',
    outils: ['read_file', 'read_multiple_files', 'list_directory', 'get_file_info', 'start_search', 'get_more_search_results', 'stop_search', 'list_searches'],
    libres: ['get_more_search_results', 'stop_search', 'list_searches'] },
  ecriture: { nom: 'Modifier les fichiers', aide: 'Créer, modifier et déplacer des fichiers.',
    outils: ['write_file', 'edit_block', 'write_pdf', 'move_file', 'create_directory'], libres: [] },
  terminal: { nom: 'Terminal et programmes', aide: 'Lancer des commandes. Avec ce droit, presque tout le reste est possible.',
    outils: ['start_process', 'interact_with_process', 'read_process_output', 'force_terminate', 'list_sessions', 'list_processes', 'kill_process'],
    libres: ['read_process_output', 'force_terminate', 'list_sessions', 'list_processes'] },
  ecran: { nom: "Voir l'écran", aide: "Lire les fenêtres en texte et faire des captures d'écran.",
    outils: ['screen_screenshot', 'windows_list', 'ui_read', 'ui_find'], libres: [] },
  controle: { nom: 'Souris, clavier et fenêtres', aide: 'Cliquer, écrire au clavier, déplacer ou fermer des fenêtres.',
    outils: ['screen_click', 'screen_move', 'screen_drag', 'screen_scroll', 'keyboard_press', 'keyboard_type', 'windows_control', 'ui_click', 'ui_set_text'], libres: [] },
  web_lecture: { nom: 'Lire le navigateur', aide: 'Voir les onglets ouverts et le texte des pages.',
    outils: ['browser_tabs', 'browser_read', 'browser_extract', 'browser_status'], libres: ['browser_status'] },
  web_action: { nom: 'Agir dans le navigateur', aide: 'Cliquer, remplir des champs, ouvrir ou fermer des onglets.',
    outils: ['browser_click', 'browser_type', 'browser_navigate', 'browser_tab'], libres: [] },
  applications: { nom: 'Lancer des applications', aide: 'Ouvrir les applications installées sur le PC.',
    outils: ['app_launch', 'app_command', 'app_list', 'app_profile'], libres: ['app_list', 'app_profile'] },
  artcraft: { nom: 'ArtCraft', aide: 'Piloter PhotoCraft, FilmCraft, SoundCraft et les autres.',
    outils: ['craft_call', 'craft_workflow', 'craft_launch', 'craft_apps', 'craft_tools', 'craft_describe'], libres: ['craft_apps', 'craft_tools', 'craft_describe'] },
  serveur: { nom: 'Réglages du terminal', aide: 'Lire et changer les réglages de Desktop Commander (commandes bloquées, dossiers autorisés).',
    outils: ['get_config', 'set_config_value'], libres: ['get_config'] },
};
const toutes = (v, sauf = {}) => Object.fromEntries(Object.keys(CATEGORIES).map((c) => [c, sauf[c] ?? v]));
const LIRE = { lecture: 'autorise', ecran: 'autorise', web_lecture: 'autorise' };
export const MODES = {
  complet: { nom: 'Accès complet', aide: 'Claude agit sans rien demander.', categories: toutes('autorise') },
  confirmation: { nom: 'Avec mon accord', aide: 'Claude lit librement et demande avant chaque action.', categories: toutes('demande', LIRE) },
  lecture: { nom: 'Lecture seule', aide: 'Claude regarde, mais ne peut rien changer.', categories: toutes('bloque', LIRE) },
};
const VALEURS = new Set(['autorise', 'demande', 'bloque']);
const INDEX = new Map(Object.entries(CATEGORIES).flatMap(([c, d]) => d.outils.map((o) => [o, c])));
export const categorieDe = (outil) => INDEX.get(outil) ?? null;

const FICHIER = join(CONFIG, 'reglages.json');
const DEFAUT = {
  pause: false, categories: { ...MODES.complet.categories }, outilsCoupes: [], adresse: process.env.PUBLIC_URL || '',
  delaiAccord: 120, notifierAccords: true, notifierConnexions: true, journalJours: 30,
};

export class Regles extends EventEmitter {
  constructor() {
    super();
    const lu = lireJson(FICHIER, {});
    this.r = { ...DEFAUT, ...lu, categories: { ...DEFAUT.categories } };
    for (const [c, v] of Object.entries(lu.categories ?? {})) if (CATEGORIES[c] && VALEURS.has(v)) this.r.categories[c] = v;
    if (!Array.isArray(this.r.outilsCoupes)) this.r.outilsCoupes = [];
    this.laissezPasser = new Map();   // catégorie -> date de fin, en mémoire seulement
  }
  get mode() {
    return Object.keys(MODES).find((m) => Object.keys(CATEGORIES).every((c) => MODES[m].categories[c] === this.r.categories[c])) ?? 'perso';
  }
  enregistrer() { ecrireJson(FICHIER, this.r); this.emit('change'); }
  definirMode(m) {
    if (!MODES[m]) throw new Error('mode inconnu');
    this.r.categories = { ...MODES[m].categories }; this.laissezPasser.clear(); this.enregistrer();
  }
  definirCategorie(c, v) {
    if (!CATEGORIES[c] || !VALEURS.has(v)) throw new Error('réglage inconnu');
    this.r.categories[c] = v; this.laissezPasser.delete(c); this.enregistrer();
  }
  definirOutil(o, actif) {
    if (!categorieDe(o)) throw new Error('outil inconnu');
    const s = new Set(this.r.outilsCoupes); actif ? s.delete(o) : s.add(o);
    this.r.outilsCoupes = [...s]; this.enregistrer();
  }
  pause(oui) { this.r.pause = !!oui; if (oui) this.laissezPasser.clear(); this.enregistrer(); }
  definir(cle, v) {
    const bornes = { delaiAccord: [15, 600], journalJours: [1, 365] };
    if (bornes[cle]) { v = Math.round(Number(v)); if (!(v >= bornes[cle][0] && v <= bornes[cle][1])) throw new Error('valeur hors limites'); }
    else if (['notifierAccords', 'notifierConnexions'].includes(cle)) v = !!v;
    else throw new Error('réglage inconnu');
    this.r[cle] = v; this.enregistrer();
  }
  autoriserPendant(c, minutes) { this.laissezPasser.set(c, Date.now() + minutes * 60e3); this.emit('change'); }

  // -> { decision: 'autorise' | 'demande' | 'refuse', motif }
  juger(outil) {
    if (outil === 'tools_status') return { decision: 'autorise' };
    if (this.r.pause) return { decision: 'refuse', motif: "L'utilisateur a mis « Mon PC » en pause. Rien ne peut être fait sur l'ordinateur tant qu'il n'a pas repris depuis l'application Mon PC. Le lui dire et attendre." };
    const c = categorieDe(outil);
    if (!c) return { decision: 'refuse', motif: `Outil inconnu : ${outil}.` };
    if (this.r.outilsCoupes.includes(outil)) return { decision: 'refuse', motif: `L'utilisateur a désactivé l'outil ${outil} dans l'application Mon PC.` };
    const v = this.r.categories[c];
    if (v === 'bloque') return { decision: 'refuse', motif: `« ${CATEGORIES[c].nom} » est bloqué par l'utilisateur dans l'application Mon PC. Ne pas chercher à contourner : lui expliquer ce qui serait nécessaire.` };
    if (v === 'demande' && !CATEGORIES[c].libres.includes(outil) && !((this.laissezPasser.get(c) ?? 0) > Date.now())) return { decision: 'demande' };
    return { decision: 'autorise' };
  }
}

// ---------------------------------------------------------------- garde-fous
// Ce sont des garde-fous contre les erreurs, pas une barrière étanche : un terminal autorisé peut toujours les contourner.
const DEBUT = String.raw`(^|[\s;&|\`("'\\/])`;
const DISQUES = [
  new RegExp(DEBUT + String.raw`(mkfs(\.\w+)?|mkswap|parted|fdisk|cfdisk|sfdisk|sgdisk|gdisk|blkdiscard|shred|cryptsetup|resize2fs|tune2fs|e2fsck|xfs_repair|fsck(\.\w+)?)(["']|\s|$)`),
  new RegExp(DEBUT + String.raw`(pv|vg|lv)(create|remove|move|resize|extend|reduce|rename|change|convert|split|merge)(["']|\s|$)`),
  new RegExp(DEBUT + String.raw`dd\s[^;&|]*\bof=["']?\/dev\/(?!null|zero|std|fd|tty|shm)`),
  new RegExp(DEBUT + String.raw`(truncate|tee)\s[^;&|]*\/dev\/(sd|nvme|vd|hd|mmcblk|mapper|dm-|loop|zram)`),
  new RegExp(DEBUT + String.raw`cp\s[^;&|]*\s["']?\/dev\/(sd|nvme|vd|hd|mmcblk|mapper|dm-|loop|zram)\S*\s*($|[;&|])`),
  />\s*["']?\/dev\/(sd|nvme|vd|hd|mmcblk|mapper|dm-|loop|zram)/,
];
export function toucheAuxDisques(cmd) {
  if (new RegExp(DEBUT + String.raw`wipefs(["']|\s|$)`).test(cmd) && !/\s(-n|--no-act)(\s|$)/.test(cmd)) return true;
  if (/(^|\s)(parted|sfdisk|fdisk|sgdisk)\s+(-l|--list|-p|--print)(\s|$)/.test(cmd) && !/[;&|]/.test(cmd)) return false;
  return DISQUES.some((r) => r.test(cmd));
}

// Clés du serveur et réglages d'autorisation : jamais lus ni modifiés par Claude à travers ses outils.
const PROTEGES = [join(SECRETS, 'token.txt'), join(SECRETS, 'oauth-state.json'), join(SECRETS, 'browser-token.txt'), join(CONFIG, 'reglages.json')];
const MOTIFS = [/oauth-state\.json/, /browser-token\.txt/, /mcp-pc\/token\.txt/, /mcp-pc\/browser-extension\/config\.js\b/, /mon-pc\.sock/, /mon-pc\/reglages\.json/];
export function toucheAuxSecrets(outil, args = {}) {
  const textes = outil === 'start_process' ? [args.command] : outil === 'interact_with_process' ? [args.input]
    : [args.path, args.file_path, args.source, args.destination, args.outputPath, args.target, ...(Array.isArray(args.paths) ? args.paths : [])];
  return textes.filter((t) => typeof t === 'string').some((t) => PROTEGES.some((p) => t.includes(p)) || MOTIFS.some((m) => m.test(t)));
}
export function toucheAuSecretsOuDisques(outil, args) {
  if (toucheAuxSecrets(outil, args)) return 'secrets';
  const c = outil === 'start_process' ? args.command : outil === 'interact_with_process' ? args.input : '';
  return typeof c === 'string' && c && toucheAuxDisques(c) ? 'disques' : null;
}
