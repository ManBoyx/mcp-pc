// Exécution des outils du bureau : écran, souris, clavier, fenêtres, applications, navigateur.
import { spawn } from 'node:child_process';
import { readdir, readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { HOME, ICI, RACINE, envSession, executer, log } from './chemins.mjs';
import { Enfant } from './enfants.mjs';
import { capturer } from './capture.mjs';

const texte = (t) => ({ content: [{ type: 'text', text: t }] });
const erreur = (t) => ({ ...texte(t), isError: true });
const DOSSIERS = ['/usr/share/applications', '/usr/local/share/applications', '/var/lib/flatpak/exports/share/applications',
  join(HOME, '.local/share/flatpak/exports/share/applications'), join(HOME, '.local/share/applications')];
const norm = (x) => String(x).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

export class Bureau {
  constructor(navigateur) {
    this.nav = navigateur; this.erreurs = {}; this.modules = null;
    this.aide = new Enfant({ nom: 'Assistant écran et clavier', commande: () => ['python3', [join(ICI, 'inputd.py')]], jsonrpc: false, delai: 20000, tuerSiDelai: true, inactif: 180000 });
  }
  demander(cmd, args) { return this.aide.appeler(cmd, args); }
  async fenetres() { return (await this.demander('windows')).windows; }
  async active() { const w = (await this.fenetres()).find((x) => x.active); return w ? `${w.app} - ${w.title}` : 'aucune'; }

  async applications() {
    const apps = new Map();
    for (const d of DOSSIERS) for (const f of await readdir(d).catch(() => [])) {
      if (!f.endsWith('.desktop')) continue;
      const t = await readFile(join(d, f), 'utf8').catch(() => ''), p = t.split(/\n\[/)[0];
      const lire = (k) => p.split('\n').find((l) => l.startsWith(k + '='))?.slice(k.length + 1).trim();
      const id = f.slice(0, -8);
      if ((lire('Type') ?? 'Application') !== 'Application' || !lire('Exec')) continue;
      if (lire('NoDisplay') === 'true' || lire('Hidden') === 'true') { apps.delete(id); continue; }
      apps.set(id, { id, nom: lire('Name[fr]') || lire('Name') || id, aide: lire('Comment[fr]') || lire('Comment') || '' });
    }
    return [...apps.values()].sort((a, b) => a.nom.localeCompare(b.nom, 'fr'));
  }
  async chargerModules() {
    if (this.modules) return this.modules;
    const d = join(RACINE, 'modules'), out = [];
    for (const f of await readdir(d).catch(() => [])) if (f.endsWith('.json')) {
      try { const m = JSON.parse(await readFile(join(d, f), 'utf8')); out.push({ ...m, re: new RegExp(m.match, 'i') }); } catch (e) { log('module invalide', f, e.message); }
    }
    return (this.modules = out);
  }

  async appeler(nom, a = {}) {
    try { return await this.executer(nom, a); }
    catch (e) {
      const g = nom.startsWith('browser_') ? 'navigateur' : nom.startsWith('ui_') ? 'accessibilité' : nom === 'screen_screenshot' ? 'capture' : null;
      if (g) this.erreurs[g] = { outil: nom, message: String(e.message).replace(/https?:\/\/\S+/g, '<url>').slice(0, 200), a: Date.now() };
      throw e;
    }
  }
  async executer(nom, a) {
    const avecActive = async (t) => texte(`${t} Fenêtre active : ${await this.active()}.`);
    switch (nom) {
      case 'browser_status': return texte(JSON.stringify(this.nav.statut(), null, 2));
      case 'browser_tabs': return texte(await this.nav.appeler('tabs'));
      case 'browser_read': return texte(await this.nav.appeler('read', a));
      case 'browser_click': return texte(await this.nav.appeler('act', { ...a, kind: 'click' }));
      case 'browser_type': return texte(await this.nav.appeler('act', { ...a, kind: 'type' }));
      case 'browser_navigate': return texte(a.back ? await this.nav.appeler('back', a) : await this.nav.appeler('navigate', a));
      case 'browser_extract': if (a.scroll_dy) await this.nav.appeler('scroll', { dy: a.scroll_dy, tab: a.tab }); return texte(await this.nav.appeler('extract', a));
      case 'browser_tab': return texte(await this.nav.appeler(a.action === 'close' ? 'close' : 'activate', a));

      case 'screen_screenshot': {
        const { data, w, h, plein } = await capturer({ region: a.region, scale: a.scale, quality: a.quality, env: await envSession() });
        const reduit = a.scale && a.scale < 1 ? ` (échelle ${a.scale} : multiplier les coordonnées par ${(1 / a.scale).toFixed(2)})` : '';
        const note = a.region ? `Zone recadrée (x=${a.region.x}, y=${a.region.y}), image ${w}x${h}${reduit}.` : `Écran ${plein}${reduit ? `, image ${w}x${h}${reduit}` : ' (pixels = coordonnées de la souris)'}.`;
        return { content: [{ type: 'image', data, mimeType: 'image/jpeg' }, { type: 'text', text: note }] };
      }
      case 'screen_click': await this.demander('click', a); return avecActive(`Clic ${a.double ? 'double ' : ''}${a.button ?? 'gauche'} en (${a.x}, ${a.y}).`);
      case 'screen_move': await this.demander('move', a); return texte(`Pointeur en (${a.x}, ${a.y}).`);
      case 'screen_drag': await this.demander('drag', a); return texte(`Glissé de (${a.x1}, ${a.y1}) à (${a.x2}, ${a.y2}).`);
      case 'screen_scroll': await this.demander('scroll', a); return texte('Défilement fait.');
      case 'keyboard_press': await this.demander('key', a); return avecActive(`Touche(s) ${a.keys} envoyée(s).`);
      case 'keyboard_type': await this.demander('type', a); return avecActive(`${[...String(a.text)].length} caractères saisis.`);
      case 'windows_list': return texte(JSON.stringify(await this.fenetres(), null, 1));
      case 'windows_control': {
        const r = await this.demander('window', a);
        if (!r.ok) return erreur('Fenêtre introuvable (id périmé ?).');
        if (a.action !== 'focus') return texte(`${a.action} fait.`);
        for (let i = 0; i < 3; i++) {
          await pause(400);
          const w = (await this.fenetres()).find((x) => x.id === a.id);
          if (w?.active) return texte(`Fenêtre au premier plan : ${w.app} - ${w.title}.`);
          await this.demander('window', a);
        }
        return erreur(`Le focus n'a pas pris. Fenêtre active : ${await this.active()}. Ne pas saisir de texte avant d'avoir vérifié.`);
      }
      case 'ui_read': case 'ui_find': case 'ui_click': case 'ui_set_text': return texte((await this.demander(nom, a)).text);

      case 'app_list': {
        const q = a.query ? norm(a.query) : '', out = (await this.applications()).filter((x) => !q || norm(x.nom).includes(q) || norm(x.id).includes(q));
        return texte(out.length ? out.map((x) => `${x.nom} [${x.id}]${x.aide ? ' : ' + x.aide : ''}`).join('\n') : 'Aucune application trouvée.');
      }
      case 'app_launch': return this.lancer(a);
      case 'app_profile': {
        const m = (await this.chargerModules()).find((x) => x.re.test(a.app));
        let ui; try { ui = (await this.demander('ui_read', { app: a.app })).text.split('\n').slice(0, 60).join('\n'); } catch (e) { ui = `(interface non lisible : ${e.message})`; }
        const cmds = Object.entries(m?.commands ?? {}).map(([k, c]) => `- ${k} : ${c.description} (${[...new Set(c.argv.join(' ').match(/\{(\w+)\}/g) ?? [])].join(', ') || 'sans argument'})`).join('\n');
        return texte([m ? `Conseils : ${m.hints}` : 'Aucun module pour cette application : utiliser ui_read / ui_click.', cmds && `Commandes (app_command) :\n${cmds}`, `Interface :\n${ui}`].filter(Boolean).join('\n\n'));
      }
      case 'app_command': {
        const c = (await this.chargerModules()).find((x) => x.re.test(a.app))?.commands?.[a.command];
        if (!c) return erreur(`Commande inconnue. Voir app_profile ${a.app}.`);
        const v = { ...(c.defaults ?? {}), ...(a.args ?? {}) };
        if (Object.values(v).some((x) => String(x).startsWith('-'))) return erreur('Argument refusé : il ne peut pas commencer par « - ».');
        const argv = c.argv.map((t) => t.replace(/\{(\w+)\}/g, (_, k) => String(v[k] ?? '')));
        if (argv.some((t, i) => i > 0 && (/\{/.test(t) || t === ''))) return erreur('Argument manquant pour ' + a.command);
        await this.detacher(argv[0], argv.slice(1));
        return texte(`Lancé : ${argv.join(' ')}`);
      }
      case 'tools_status': return texte(JSON.stringify(await this.diagnostic(), null, 1));
    }
    throw new Error(`outil inconnu : ${nom}`);
  }
  // Dans sa propre unité systemd : l'application reste ouverte même si « Mon PC » redémarre, et ne compte pas dans sa mémoire.
  async detacher(exe, args, enPlus = {}) {
    const env = { ...(await envSession()), ...enPlus };
    const passe = Object.keys(env).filter((k) => k in enPlus || /^(WAYLAND_DISPLAY|DISPLAY|XAUTHORITY|XDG_CURRENT_DESKTOP|XDG_SESSION_TYPE|KDE_FULL_SESSION|PATH)$/.test(k)).map((k) => `--setenv=${k}=${env[k]}`);
    await executer('systemd-run', ['--user', '--quiet', '--collect', '--slice=app.slice', '--property=ExitType=cgroup', `--working-directory=${HOME}`, ...passe, '--', exe, ...args], { env });
  }
  async lancer(a) {
    if (a.command) return erreur('Utiliser start_process pour une commande, ou app (et target) pour une application.');
    if (!a.app) return erreur('Fournir app (nom ou id).');
    const apps = await this.applications(), n = norm(a.app);
    const exact = apps.find((x) => norm(x.id) === n || norm(x.nom) === n), part = apps.filter((x) => norm(x.nom).includes(n) || norm(x.id).includes(n));
    const app = exact ?? (part.length === 1 ? part[0] : null);
    if (!app) return erreur(part.length ? `Plusieurs applications possibles, préciser l'id : ${part.slice(0, 8).map((x) => `${x.nom} [${x.id}]`).join(', ')}` : `Application introuvable : ${a.app}. Utiliser app_list.`);
    const cible = String(a.target ?? '').replace(/^~(?=\/|$)/, HOME);
    if (cible.startsWith('-')) return erreur('target doit être un fichier, un dossier ou une URL, pas une option.');
    await this.detacher('gtk-launch', [app.id, ...(cible ? [cible] : [])], { QT_ACCESSIBILITY: '1', QT_LINUX_ACCESSIBILITY_ALWAYS_ON: '1', GTK_A11Y: 'atspi' });
    return texte(`Lancé : ${app.nom} [${app.id}]`);
  }
  async diagnostic() {
    const env = await envSession(), r = { methodes: {} }, st = this.nav.statut();
    r.methodes.extension_navigateur = { disponible: st.connected, version: st.extension?.version ?? null, connecteDepuis_s: st.connectedForSeconds, reconnexions: st.reconnects };
    try {
      const at = (await this.demander('atspi_status')).apps, wins = await this.fenetres(), pids = new Set(at.map((x) => x.pid));
      r.methodes.accessibilite = { disponible: true, applications_exposees: at.filter((x) => x.enfants > 0).map((x) => x.name), fenetres_non_exposees: [...new Set(wins.filter((w) => !pids.has(w.pid)).map((w) => w.app))],
        conseil: 'relancer une application non exposée via app_launch' };
    } catch (e) { r.methodes.accessibilite = { disponible: false, cause: String(e.message).slice(0, 120) }; }
    r.binaires = {};
    for (const b of ['spectacle', 'wl-copy', 'notify-send', 'tesseract']) r.binaires[b] = await executer('sh', ['-c', `command -v ${b}`], { env }).then(() => true, () => false);
    r.derniere_erreur = Object.fromEntries(Object.entries(this.erreurs).map(([k, v]) => [k, { outil: v.outil, message: v.message, il_y_a_s: Math.round((Date.now() - v.a) / 1000) }]));
    return r;
  }
}
