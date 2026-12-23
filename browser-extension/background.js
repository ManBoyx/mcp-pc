import { TOKEN, BRIDGE } from './config.js';
import { snapshot, act, extract, scrollPage } from './page.js';

const VERSION = chrome.runtime.getManifest().version;
const headersBase = { 'x-mcp-token': TOKEN };

// --- Délais : une commande ne peut jamais bloquer la boucle (le pont attend un peu plus longtemps que l'extension).
const DEFAULT_TIMEOUT = 12000;
const CMD_TIMEOUT = { navigate: 18000, back: 12000 };

// --- Pages où aucun script ne peut être injecté : refus immédiat et explicite au lieu d'attendre une réponse qui ne viendra pas.
const INTERNAL = /^(chrome|chrome-extension|chrome-error|chrome-untrusted|chrome-search|devtools|edge|brave|helium|about):/i;
const NO_SCRIPT = /^(data|blob|filesystem|javascript):/i;
function unscriptable(url = '') {
  if (/^view-source:/i.test(url)) return `Page non lisible par l'extension (view-source:). Utilise browser_navigate vers l'URL normale (${url.slice(12)}).`;
  if (INTERNAL.test(url)) return "Page interne du navigateur : non lisible par l'extension. Utiliser ui_read, ou browser_navigate vers une page web normale.";
  if (NO_SCRIPT.test(url)) return `Page non lisible par l'extension (${url.split(':')[0]}:). Utilise browser_navigate vers l'URL normale.`;
  return null;
}

// --- État rapporté au pont (aucun contenu de page : les URL sont retirées des messages)
const started = Date.now();
let lastError = '', lastErrorAt = 0, lastPollAt = 0, gen = 0;
const setErr = (where, e) => { lastError = `${where}: ${String(e?.message ?? e).replace(/https?:\/\/\S+/g, '<url>').replace(/\s+/g, ' ').slice(0, 140)}`; lastErrorAt = Date.now(); };
const infoHeader = () => encodeURIComponent(JSON.stringify({ v: VERSION, gen, up: Math.round((Date.now() - started) / 1000), err: lastError, errAt: lastErrorAt }));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const withTimeout = (p, ms, cmd) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error(`Délai dépassé (${Math.round(ms / 1000)} s) pour « ${cmd} » : la page ne répond pas ou n'est pas scriptable.`)), ms))]);

async function tabOf(id) {
  if (id) return chrome.tabs.get(id);
  const [t] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  if (!t) throw new Error('Aucun onglet actif.');
  return t;
}
async function scriptableTab(id) {
  const t = await tabOf(id);
  const msg = unscriptable(t.pendingUrl || t.url || '');
  if (msg) throw new Error(msg);
  return t;
}
async function inPage(tabId, func, arg) {
  const [r] = await chrome.scripting.executeScript({ target: { tabId }, func, args: [arg] });
  return r?.result;
}
async function waitLoaded(tabId, ms = 8000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const t = await chrome.tabs.get(tabId);
    if (t.status === 'complete') return;
    await sleep(150);
  }
}

const commands = {
  async tabs() {
    const tabs = await chrome.tabs.query({});
    return tabs.map((t) => `${t.id}${t.active ? '*' : ''} ${t.title?.slice(0, 70)} — ${t.url?.slice(0, 100)}`).join('\n');
  },
  async read(a) {
    const t = await scriptableTab(a.tab);
    return inPage(t.id, snapshot, a);
  },
  async act(a) {
    const t = await scriptableTab(a.tab);
    const r = await inPage(t.id, act, a);
    if (!r.ok) throw new Error(r.error);
    await sleep(300);
    const after = await chrome.tabs.get(t.id);
    return `Fait. Page : ${after.title} — ${after.url}`;
  },
  async extract(a) {
    const t = await scriptableTab(a.tab);
    const r = await inPage(t.id, extract, a);
    if (!r.ok) throw new Error(r.error);
    return r.text;
  },
  async scroll(a) {
    const t = await scriptableTab(a.tab);
    const r = await inPage(t.id, scrollPage, a);
    return `Position ${r.y}/${r.max}`;
  },
  async navigate(a) {
    let t;
    if (a.newTab) t = await chrome.tabs.create({ url: a.url });
    else { t = await tabOf(a.tab); await chrome.tabs.update(t.id, { url: a.url, active: true }); }
    await waitLoaded(t.id);
    const after = await chrome.tabs.get(t.id);
    const note = unscriptable(after.url || a.url || '') ? ' (page non lisible par browser_read/browser_extract)' : '';
    return `Onglet ${after.id} : ${after.title} — ${after.url}${note}`;
  },
  async activate(a) {
    const t = await chrome.tabs.update(a.tab, { active: true });
    await chrome.windows.update(t.windowId, { focused: true });
    return `Onglet ${t.id} actif.`;
  },
  async close(a) { await chrome.tabs.remove(a.tab); return 'Onglet fermé.'; },
  async back(a) { const t = await tabOf(a.tab); await chrome.tabs.goBack(t.id); await waitLoaded(t.id); return 'Retour.'; },
  // Ajouts (aucune permission nécessaire) : diagnostic, et rechargement pour appliquer une mise à jour du code sans toucher à helium://extensions.
  async ping() { return `extension v${VERSION}, boucle n°${gen}, active depuis ${Math.round((Date.now() - started) / 1000)} s`; },
  async reload() { setTimeout(() => chrome.runtime.reload(), 300); return 'Rechargement de l\'extension demandé.'; },
};

async function runCommand({ id, cmd, args }) {
  const fn = commands[cmd];
  if (!fn) return { id, ok: false, error: `Commande inconnue : ${cmd}` };
  try { return { id, ok: true, result: await withTimeout(fn(args || {}), CMD_TIMEOUT[cmd] ?? DEFAULT_TIMEOUT, cmd) }; }
  catch (e) { setErr(cmd, e); return { id, ok: false, error: String(e.message || e) }; }
}
async function postResult(out) {
  for (let i = 0; i < 3; i++) {
    try { const r = await fetch(BRIDGE + '/result', { method: 'POST', headers: { ...headersBase, 'x-ext-info': infoHeader() }, body: JSON.stringify(out), signal: AbortSignal.timeout(10000) }); if (r.ok) return; }
    catch (e) { setErr('result', e); }
    await sleep(300 * (i + 1));
  }
}

// Boucle de scrutation. Une nouvelle boucle (génération suivante) remplace l'ancienne si celle-ci se fige : plus de verrou « running » définitif.
async function loop() {
  const my = ++gen; let backoff = 1000;
  while (my === gen) {
    lastPollAt = Date.now();
    try {
      const res = await fetch(BRIDGE + '/poll', { headers: { ...headersBase, 'x-ext-info': infoHeader() }, signal: AbortSignal.timeout(35000) });
      backoff = 1000;
      if (res.status === 204) continue;
      if (!res.ok) throw new Error('HTTP ' + res.status);
      await postResult(await runCommand(await res.json()));
    } catch (e) {
      setErr('poll', e);
      await sleep(backoff * (0.7 + Math.random() * 0.6));      // attente progressive (1 s → 30 s) avec dispersion
      backoff = Math.min(backoff * 2, 30000);
    }
  }
}
// Chien de garde : si aucune scrutation n'a démarré depuis 60 s (boucle figée), on relance.
const watchdog = () => { if (Date.now() - lastPollAt > 60000) { setErr('watchdog', 'boucle figée, relancée'); loop(); } };

// Keepalive MV3 : alarme (30 s = minimum autorisé), + appel d'API toutes les 20 s qui remet à zéro le minuteur d'inactivité du service worker.
chrome.alarms.get('keepalive', (a) => { if (!a) chrome.alarms.create('keepalive', { periodInMinutes: 0.5 }); });
chrome.alarms.onAlarm.addListener(() => watchdog());
setInterval(() => { chrome.runtime.getPlatformInfo(() => {}); watchdog(); }, 20000);
chrome.runtime.onStartup.addListener(() => watchdog());
chrome.runtime.onInstalled.addListener(() => watchdog());
loop();
