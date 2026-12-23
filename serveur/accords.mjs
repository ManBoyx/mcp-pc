// Demandes d'accord : une notification KDE avec boutons, doublée dans l'application si elle est ouverte. La première réponse gagne.
import { EventEmitter } from 'node:events';
import { spawn } from 'node:child_process';
import { envSession, executer, log } from './chemins.mjs';

const echapper = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
export class Accords extends EventEmitter {
  constructor(regles) { super(); this.regles = regles; this.attente = new Map(); this.seq = 0; }
  get liste() { return [...this.attente.values()].map((x) => x.publique); }

  demander({ outil, categorie, nomCategorie, quoi, detail, client, signal }) {
    const id = ++this.seq, delai = this.regles.r.delaiAccord;
    const publique = { id, outil, categorie, nomCategorie, quoi, detail, client, t: Date.now(), fin: Date.now() + delai * 1000 };
    return new Promise((ok) => {
      const x = { publique, ok, notif: null, idNotif: null };
      this.attente.set(id, x);
      x.minuteur = setTimeout(() => this.repondre(id, 'delai'), delai * 1000);
      signal?.addEventListener('abort', () => this.repondre(id, 'abandon'), { once: true });
      this.emit('demande', publique);
      if (this.regles.r.notifierAccords) this.notifier(x);
      if (signal?.aborted) this.repondre(id, 'abandon');
    });
  }
  // reponse : oui | non | quinze (15 minutes pour cette catégorie) | delai | abandon | pause
  repondre(id, reponse) {
    const x = this.attente.get(id);
    if (!x) return false;
    this.attente.delete(id); clearTimeout(x.minuteur);
    if (reponse === 'quinze') this.regles.autoriserPendant(x.publique.categorie, 15);
    x.ferme = true; this.fermerNotif(x);
    this.emit('fin', { id, reponse });
    x.ok(reponse);
    return true;
  }
  toutRefuser(motif = 'pause') { for (const id of [...this.attente.keys()]) this.repondre(id, motif); }

  async notifier(x) {
    const { id, quoi, client, nomCategorie } = x.publique, env = await envSession();
    if (x.ferme) return;
    const p = spawn('notify-send', ['--app-name=Mon PC', '--icon=mon-pc', '--urgency=critical', '--expire-time=0', '--print-id', '--hint=string:desktop-entry:mon-pc',
      '--action=oui=Autoriser', '--action=quinze=Autoriser 15 minutes', '--action=non=Refuser',
      `${client || 'Claude'} demande ton accord`, `${echapper(nomCategorie)}\n${echapper(quoi.length > 220 ? quoi.slice(0, 219) + '…' : quoi)}`], { env, stdio: ['ignore', 'pipe', 'ignore'] });
    x.notif = p; let recu = '';
    p.on('error', (e) => log('notification impossible :', e.message));
    p.stdout.on('data', (d) => {
      recu += d;
      for (let i; (i = recu.indexOf('\n')) >= 0;) {
        const l = recu.slice(0, i).trim(); recu = recu.slice(i + 1);
        if (/^\d+$/.test(l)) { x.idNotif = l; if (x.ferme) this.fermerNotif(x); }
        else if (['oui', 'non', 'quinze'].includes(l)) this.repondre(id, l);
      }
    });
  }
  async fermerNotif(x) {
    if (!x.idNotif) return;
    const n = x.idNotif; x.idNotif = null;
    await executer('gdbus', ['call', '--session', '--dest', 'org.freedesktop.Notifications', '--object-path', '/org/freedesktop/Notifications',
      '--method', 'org.freedesktop.Notifications.CloseNotification', n], { env: await envSession(), timeout: 4000 }).catch(() => {});
    x.notif?.kill();
  }
}
export async function prevenir(titre, texte) {
  spawn('notify-send', ['--app-name=Mon PC', '--icon=mon-pc', '--hint=string:desktop-entry:mon-pc', titre, echapper(texte)], { env: await envSession(), stdio: 'ignore' }).on('error', () => {});
}
