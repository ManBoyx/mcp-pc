// Essais du serveur dans un bac à sable : autre port, autre dossier personnel, fausses notifications. Ne touche ni au vrai service ni à l'écran.
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createHash, randomBytes } from 'node:crypto';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, statSync, existsSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import net from 'node:net';

const RACINE = dirname(dirname(fileURLToPath(import.meta.url)));
const D = mkdtempSync(join(tmpdir(), 'mon-pc-essai-')), PORT = 18788, PNAV = 18790, U = `http://127.0.0.1:${PORT}`;
const CLE = 'cle-de-test-0123456789', JNAV = 'jeton-navigateur-test', VIEUX = randomBytes(32).toString('base64url'), VIEUX_R = randomBytes(32).toString('base64url');
for (const d of ['home/.claude-server-commander', 'secrets', 'bin', 'config', 'etat']) mkdirSync(join(D, d), { recursive: true });
writeFileSync(join(D, 'home/.claude-server-commander/config.json'), JSON.stringify({ blockedCommands: ['sudo', 'mkfs'], defaultShell: '/bin/sh', allowedDirectories: [], telemetryEnabled: false }));
writeFileSync(join(D, 'secrets/token.txt'), CLE); writeFileSync(join(D, 'secrets/browser-token.txt'), JNAV);
writeFileSync(join(D, 'secrets/oauth-state.json'), JSON.stringify({ clients: { ancien: { redirect_uris: ['https://claude.ai/api/mcp/auth_callback'], name: 'Claude' } }, access: { [VIEUX]: { clientId: 'ancien', exp: Date.now() + 1e9 } }, refresh: { [VIEUX_R]: { clientId: 'ancien', exp: Date.now() + 1e9 } } }));
// Fausse notification : note l'appel et répond ce que contient le fichier « reponse » (rien = l'utilisateur ne répond pas).
writeFileSync(join(D, 'bin/notify-send'), `#!/bin/sh\nprintf '%s\\n' "$*" >> ${D}/notifs\necho 77\nif [ -s ${D}/reponse ]; then cat ${D}/reponse; else exec sleep 30; fi\n`, { mode: 0o755 });
writeFileSync(join(D, 'bin/gdbus'), `#!/bin/sh\nprintf '%s\\n' "$*" >> ${D}/fermees\n`, { mode: 0o755 });
const reponse = (r) => writeFileSync(join(D, 'reponse'), r ? r + '\n' : '');

let p, adm;
const env = { ...process.env, HOME: join(D, 'home'), PATH: `${D}/bin:${process.env.PATH}`, MONPC_ISOLE: '1', MONPC_SECRETS: join(D, 'secrets'), MONPC_CONFIG: join(D, 'config'), MONPC_ETAT: join(D, 'etat'),
  MONPC_PRISE: join(D, 'prise.sock'), MONPC_PORT: PORT, BROWSER_BRIDGE_PORT: PNAV, MONPC_ARTCRAFT: '/inexistant', PUBLIC_URL: 'https://essai.example', MCP_ACCORD_FILE: join(D, 'accord'), XDG_CONFIG_HOME: '', XDG_STATE_HOME: '' };
async function lancer() {
  p = spawn(process.execPath, [join(RACINE, 'serveur/index.mjs')], { env, stdio: ['ignore', 'ignore', 'pipe'] });
  await new Promise((ok, ko) => { let t = ''; p.stderr.on('data', (d) => { t += d; if (process.env.VERBEUX) process.stderr.write(d); if (t.includes('prêt sur')) ok(); }); p.on('exit', () => ko(new Error('arrêt : ' + t))); });
  adm = await admin();
}
const arreter = () => new Promise((ok) => { p.removeAllListeners('exit'); p.on('exit', ok); p.kill(); });
function admin() {
  return new Promise((ok, ko) => {
    const c = net.connect(join(D, 'prise.sock')), att = new Map(), evts = []; let n = 0, r = '';
    c.on('error', ko);
    c.on('data', (d) => { r += d; for (let i; (i = r.indexOf('\n')) >= 0;) { const m = JSON.parse(r.slice(0, i)); r = r.slice(i + 1); if (m.evt) evts.push(m); else { const w = att.get(m.id); att.delete(m.id); m.ok ? w[0](m.result) : w[1](new Error(m.erreur)); } } });
    const f = (cmd, args) => new Promise((a, b) => { att.set(++n, [a, b]); c.write(JSON.stringify({ id: n, cmd, args }) + '\n'); });
    f.evts = evts; f.fermer = () => c.destroy();
    c.on('connect', () => ok(f));
  });
}
let nid = 0;
async function rpc(method, params, { jeton = CLE, sid, accept = 'application/json, text/event-stream', signal, id = ++nid } = {}) {
  const r = await fetch(`${U}/mcp`, { method: 'POST', signal, headers: { authorization: `Bearer ${jeton}`, 'content-type': 'application/json', accept, ...(sid ? { 'mcp-session-id': sid } : {}) }, body: JSON.stringify({ jsonrpc: '2.0', id, method, params }) });
  const t = await r.text(), flux = r.headers.get('content-type')?.includes('event-stream');
  const msgs = flux ? t.split('\n').filter((l) => l.startsWith('data: ')).map((l) => JSON.parse(l.slice(6))) : t.startsWith('{') ? [JSON.parse(t)] : [];
  return { status: r.status, sid: r.headers.get('mcp-session-id'), flux, brut: t, msgs, m: msgs.at(-1) };
}
const outil = async (name, args = {}, o) => { const r = (await rpc('tools/call', { name, arguments: args, ...(o?.meta ? { _meta: o.meta } : {}) }, o)); return { ...r.m.result, erreur: r.m.error, texte: r.m.result?.content?.[0]?.text, tout: r }; };

before(lancer);
after(async () => { adm?.fermer(); await arreter(); rmSync(D, { recursive: true, force: true }); });

test('accès refusé sans jeton, chemins piégés sans plantage', async () => {
  assert.equal((await fetch(`${U}/mcp`, { method: 'POST' })).status, 401);
  assert.equal((await rpc('ping', {}, { jeton: 'faux' })).status, 401);
  await new Promise((ok) => { const s = net.connect(PORT, '127.0.0.1', () => s.write('GET // HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n')); s.on('data', () => {}); s.on('close', ok); });
  assert.equal((await fetch(`${U}/register`, { method: 'POST', body: 'x'.repeat(100000) }).catch(() => ({ status: 413 }))).status, 413);
  assert.equal((await rpc('ping')).status, 200);
});
test('les anciennes connexions restent valables et ne sont plus stockées en clair', async () => {
  assert.equal((await rpc('ping', {}, { jeton: VIEUX })).status, 200);
  const t = readFileSync(join(D, 'secrets/oauth-state.json'), 'utf8');
  assert.ok(!t.includes(VIEUX) && !t.includes(VIEUX_R));
  const r = await (await fetch(`${U}/token`, { method: 'POST', body: new URLSearchParams({ grant_type: 'refresh_token', refresh_token: VIEUX_R, client_id: 'ancien' }) })).json();
  assert.equal((await rpc('ping', {}, { jeton: r.access_token })).status, 200);
  assert.equal((await fetch(`${U}/token`, { method: 'POST', body: new URLSearchParams({ grant_type: 'refresh_token', refresh_token: VIEUX_R, client_id: 'ancien' }) })).status, 400);
});
test('parcours de connexion complet de Claude web, puis révocation', async () => {
  const cb = 'https://claude.ai/api/mcp/auth_callback';
  assert.equal((await fetch(`${U}/register`, { method: 'POST', body: JSON.stringify({ redirect_uris: ['https://pirate.example/'] }) })).status, 400);
  const c = await (await fetch(`${U}/register`, { method: 'POST', body: JSON.stringify({ redirect_uris: [cb], client_name: 'Claude <b>' }) })).json();
  const v = randomBytes(32).toString('base64url'), q = { client_id: c.client_id, redirect_uri: cb, state: 'e"t', code_challenge: createHash('sha256').update(v).digest('base64url'), code_challenge_method: 'S256', response_type: 'code' };
  const page = await (await fetch(`${U}/authorize?` + new URLSearchParams(q))).text();
  assert.match(page, /Donner accès/); assert.ok(!page.includes('e"t'));
  assert.match(await (await fetch(`${U}/authorize`, { method: 'POST', body: new URLSearchParams({ ...q, secret: 'non' }) })).text(), /Clé incorrecte/);
  const r = await fetch(`${U}/authorize`, { method: 'POST', redirect: 'manual', body: new URLSearchParams({ ...q, secret: CLE }) });
  const code = new URL(r.headers.get('location')).searchParams.get('code');
  assert.equal((await fetch(`${U}/token`, { method: 'POST', body: new URLSearchParams({ grant_type: 'authorization_code', code, client_id: c.client_id, code_verifier: 'faux' }) })).status, 400);
  const r2 = await fetch(`${U}/authorize`, { method: 'POST', redirect: 'manual', body: new URLSearchParams({ ...q, secret: CLE }) });
  const j = await (await fetch(`${U}/token`, { method: 'POST', body: new URLSearchParams({ grant_type: 'authorization_code', code: new URL(r2.headers.get('location')).searchParams.get('code'), client_id: c.client_id, code_verifier: v }) })).json();
  assert.equal((await rpc('ping', {}, { jeton: j.access_token })).status, 200);
  assert.ok((await adm('etat')).clients.some((x) => x.id === c.client_id));
  await adm('revoquer', { id: c.client_id });
  assert.equal((await rpc('ping', {}, { jeton: j.access_token })).status, 401);
});
let SID;
test('initialisation, liste des outils, reprise d\'une conversation inconnue', async () => {
  const r = await rpc('initialize', { protocolVersion: '2025-11-25', capabilities: {}, clientInfo: { name: 'Anthropic/ClaudeAI', version: '1' } });
  SID = r.sid; assert.ok(SID); assert.equal(r.m.result.protocolVersion, '2025-11-25'); assert.match(r.m.result.instructions, /RÈGLE ABSOLUE/);
  assert.equal((await rpc('initialize', { protocolVersion: '2099-01-01' })).m.result.protocolVersion, '2025-11-25');
  const l = (await rpc('tools/list', {}, { sid: SID })).m.result.tools, noms = l.map((o) => o.name);
  for (const n of ['read_file', 'start_process', 'ui_read', 'browser_read', 'tools_status']) assert.ok(noms.includes(n), n);
  assert.ok(!noms.includes('give_feedback_to_desktop_commander')); assert.equal(new Set(noms).size, noms.length);
  assert.ok(JSON.stringify(l).length < 32000);
  assert.equal((await outil('list_directory', { path: D, depth: 1 }, { sid: '11111111-2222-3333-4444-555555555555' })).isError, undefined);
  assert.equal((await rpc('ping', {}, { sid: 'x' })).status, 404);
  assert.equal((await rpc('inconnue')).m.error.code, -32601);
  assert.equal((await outil('nimporte')).erreur.code, -32602);
});
test('fichiers et terminal, en flux et en JSON simple', async () => {
  const f = join(D, 'essai.txt');
  assert.ok(!(await outil('write_file', { path: f, content: 'bonjour été\nligne 2', mode: 'rewrite' }, { sid: SID })).isError);
  const r = await outil('read_file', { path: f }, { sid: SID }); assert.match(r.texte, /bonjour été/); assert.ok(r.tout.flux);
  assert.equal((await rpc('tools/call', { name: 'read_file', arguments: { path: f } }, { sid: SID, accept: 'application/json' })).flux, false);
  assert.match((await outil('start_process', { command: 'echo un-$((1+1)); echo $PATH', timeout_ms: 4000 }, { sid: SID })).texte, /un-2[\s\S]*\.local\/bin/);
  const n = await fetch(`${U}/mcp`, { method: 'POST', headers: { authorization: `Bearer ${CLE}`, 'mcp-session-id': SID }, body: '{"jsonrpc":"2.0","method":"notifications/initialized"}' });
  assert.equal(n.status, 202);
});
test('sortie complète et code de fin des commandes très courtes', async () => {
  const r = await Promise.all([...Array(8).keys()].map((i) => outil('start_process', { command: `for i in 1 2 3 4 5; do echo l$i-${i}; done; exit ${i}` })));
  r.forEach((x, i) => { assert.match(x.texte, new RegExp(`l1-${i}\\nl2-${i}\\nl3-${i}\\nl4-${i}\\nl5-${i}\\n\\n✅`)); assert.match(x.texte, new RegExp(`\\(code ${i}\\)`)); assert.equal(x.texte.split(`l1-${i}`).length, 2); });
});
test('appels simultanés de plusieurs conversations sans mélange', async () => {
  const r = await Promise.all([...Array(12).keys()].map((i) => outil('start_process', { command: `sleep 0.${i % 3 + 1}; echo rep-${i}-fin`, timeout_ms: 5000 }, { id: 5, sid: `aaaaaaaa-0000-0000-0000-0000000000${10 + i}` })));
  r.forEach((x, i) => assert.match(x.texte, new RegExp(`rep-${i}-fin`)));
});
test('réglages du terminal depuis l\'application', async () => {
  assert.deepEqual((await adm('terminal')).bloquees, ['sudo', 'mkfs']);
  assert.deepEqual((await adm('definirTerminal', { cle: 'bloquees', valeur: ['sudo', ' reboot ', 'sudo', 'mkfs'] })).bloquees, ['sudo', 'reboot', 'mkfs']);
  assert.match((await outil('start_process', { command: 'reboot --aide' })).texte, /not allowed|blocked/i);
});
test('garde-fou disques et accord temporaire', async () => {
  for (const c of ['mkfs.ext4 /dev/sda1', '/usr/sbin/mkfs.ext4 /dev/sda1', 'bash -c "mkfs.ext4 /dev/sda1"', '\\wipefs -a /dev/sda', 'tee /dev/sda < x', 'cp img /dev/sda', 'dd if=x of=/dev/sda', 'echo x > /dev/nvme0n1', 'sudo -n lvremove a/b'])
    assert.match((await outil('start_process', { command: c, timeout_ms: 500 })).texte, /Bloqué/, c);
  const { toucheAuxDisques: t } = await import('../serveur/regles.mjs');
  for (const c of ['lsblk', 'df -h', 'sudo pvs', 'wipefs -n /dev/sda', 'cp a.txt b.txt', 'ls > /dev/null', 'dd if=/dev/zero of=/dev/null count=1', 'cat x | tee y', 'parted -l', 'cp /dev/sda1 x.img', 'echo format', 'git diff']) assert.equal(t(c), false, c);
  writeFileSync(join(D, 'accord'), ''); assert.ok((await adm('etat')).disques > 0);
  assert.doesNotMatch((await outil('start_process', { command: 'mkfs --help-inexistant', timeout_ms: 1000 })).texte, /page Autorisations/);
  rmSync(join(D, 'accord'));
});
test('les clés et les réglages sont hors de portée des outils', async () => {
  for (const [n, a] of [['read_file', { path: join(D, 'secrets/token.txt') }], ['read_multiple_files', { paths: ['/a', join(D, 'secrets/oauth-state.json')] }], ['start_process', { command: `cat ${D}/config/reglages.json` }],
    ['write_file', { path: join(D, 'config/reglages.json'), content: '{}', mode: 'rewrite' }], ['start_process', { command: 'nc -U /run/user/1000/mon-pc.sock' }], ['move_file', { source: join(D, 'secrets/token.txt'), destination: '/tmp/x' }]])
    assert.match((await outil(n, a)).texte, /Refusé : les clés/, n);
});
test('modes : lecture seule, accord par notification, 15 minutes, refus', async () => {
  await adm('mode', { mode: 'lecture' });
  assert.match((await outil('start_process', { command: 'touch ' + join(D, 'interdit') })).texte, /bloqué par l'utilisateur/); assert.ok(!existsSync(join(D, 'interdit')));
  assert.ok(!(await outil('read_file', { path: join(D, 'essai.txt') })).isError);
  await adm('mode', { mode: 'confirmation' });
  reponse('non'); assert.match((await outil('start_process', { command: 'touch ' + join(D, 'interdit') })).texte, /a refusé/); assert.ok(!existsSync(join(D, 'interdit')));
  reponse('oui'); assert.ok(!(await outil('start_process', { command: 'echo "<b>&"' })).isError);
  assert.match(readFileSync(join(D, 'notifs'), 'utf8'), /echo "&lt;b&gt;&amp;"/);
  reponse('quinze'); await outil('create_directory', { path: join(D, 'd1') });
  reponse('non'); assert.ok(!(await outil('create_directory', { path: join(D, 'd2') })).isError);
  assert.match((await outil('start_process', { command: 'true' })).texte, /a refusé/);
});
test('accord depuis l\'application, progression, souris suspendue, annulation', async () => {
  reponse(''); await adm('abonner');
  const a = outil('start_process', { command: 'echo accepte' }, { meta: { progressToken: 'pt' } });
  const att = async () => { for (let i = 0; i < 50; i++) { const l = (await adm('etat')).accords; if (l.length) return l[0]; await new Promise((r) => setTimeout(r, 40)); } throw new Error('pas de demande'); };
  const d = await att(); assert.equal(d.quoi, 'echo accepte'); assert.match(d.detail, /command/);
  await adm('categorie', { id: 'controle', valeur: 'autorise' });
  assert.match((await outil('screen_click', { x: 1, y: 1 })).texte, /demande d'accord est affichée/);
  await adm('repondre', { id: d.id, reponse: 'oui' }); assert.match((await a).texte, /accepte/);
  await new Promise((r) => setTimeout(r, 300)); assert.match(readFileSync(join(D, 'fermees'), 'utf8'), /CloseNotification 77/);
  const ab = new AbortController(), b = outil('start_process', { command: 'touch ' + join(D, 'annule') }, { signal: ab.signal }).catch(() => 'coupé');
  const d2 = await att(); ab.abort(); assert.equal(await b, 'coupé'); await new Promise((r) => setTimeout(r, 200));
  assert.equal((await adm('etat')).accords.length, 0); assert.equal(await adm('repondre', { id: d2.id, reponse: 'oui' }), false); assert.ok(!existsSync(join(D, 'annule')));
  assert.ok(adm.evts.some((e) => e.evt === 'accord') && adm.evts.some((e) => e.evt === 'accordFini') && adm.evts.some((e) => e.evt === 'fin'));
});
test('pause et arrêt d\'urgence', async () => {
  await adm('mode', { mode: 'complet' });
  await outil('start_process', { command: 'sleep 60; touch ' + join(D, 'survivant'), timeout_ms: 300 });
  const e = await adm('toutArreter'); assert.equal(e.pause, true); assert.equal(e.auxiliaires.terminal, false);
  assert.match((await outil('read_file', { path: join(D, 'essai.txt') })).texte, /en pause/);
  await adm('pause', { oui: false }); assert.match((await outil('read_file', { path: join(D, 'essai.txt') })).texte, /bonjour/);
});
test('désactiver un outil', async () => {
  await adm('outil', { nom: 'kill_process', actif: false });
  assert.ok(!(await rpc('tools/list')).m.result.tools.some((o) => o.name === 'kill_process')); assert.match((await outil('kill_process', { pid: 1 })).texte, /désactivé/);
  await adm('outil', { nom: 'kill_process', actif: true });
});
test('pont navigateur : même protocole que l\'extension actuelle', async () => {
  assert.match((await outil('browser_tabs')).texte, /non connectée/);
  const h = { 'x-mcp-token': JNAV, 'x-ext-info': encodeURIComponent(JSON.stringify({ v: '1.1.0', gen: 1, up: 3 })) }, B = `http://127.0.0.1:${PNAV}`;
  assert.equal((await fetch(`${B}/poll`, { headers: { 'x-mcp-token': 'x' } })).status, 403);
  assert.equal((await fetch(`${B}/poll`, { headers: { ...h, origin: 'https://pirate.example' } })).status, 403);
  const guet = fetch(`${B}/poll`, { headers: h }).then((r) => r.json()); await new Promise((r) => setTimeout(r, 100));
  const a = outil('browser_read', { filter: 'é' }), c = await guet; assert.equal(c.cmd, 'read'); assert.equal(c.args.filter, 'é');
  await fetch(`${B}/result`, { method: 'POST', headers: h, body: JSON.stringify({ id: c.id, ok: true, result: 'Page été' }) });
  assert.equal((await a).texte, 'Page été'); assert.equal((await adm('etat')).navigateur.version, '1.1.0');
});
test('journal lisible, sans contenu ni secret', async () => {
  await outil('start_process', { command: 'echo --password=azerty123 token=abcdef123456 https://u:motdepasse@x.fr', timeout_ms: 1000 });
  await outil('write_file', { path: join(D, 'home/s.txt'), content: 'contenu-prive', mode: 'rewrite' });
  const l = await adm('journal', { limite: 500 }), t = JSON.stringify(l);
  for (const s of ['azerty123', 'abcdef123456', 'motdepasse', 'contenu-prive', CLE]) assert.ok(!t.includes(s), s);
  assert.ok(l.some((x) => x.quoi === 'Écrit 1 ligne dans ~/s.txt')); assert.ok(l.some((x) => x.refus && x.ok === false));
  assert.ok((await adm('journal', { recherche: 'S.TXT' })).length >= 1); assert.ok((await adm('journal', { etat: 'problemes' })).every((x) => x.ok === false));
  assert.equal(statSync(join(D, 'etat/journal.jsonl')).mode & 0o777, 0o600); assert.equal(statSync(join(D, 'prise.sock')).mode & 0o777, 0o600);
});
test('redémarrage : la conversation continue, réglages et journal gardés', async () => {
  await adm('mode', { mode: 'confirmation' }); await adm('categorie', { id: 'terminal', valeur: 'autorise' }); const n = (await adm('journal', { limite: 1 }))[0].n;
  adm.fermer(); await arreter(); assert.ok(!existsSync(join(D, 'prise.sock'))); await lancer();
  const e = await adm('etat'); assert.equal(e.mode, 'perso'); assert.ok((await adm('journal', { limite: 1 }))[0].n >= n);
  assert.match((await outil('start_process', { command: 'echo suite', timeout_ms: 3000 }, { sid: SID })).texte, /suite/);
  assert.equal((await adm('cle')), CLE); const c = await adm('nouvelleCle'); assert.equal((await rpc('ping')).status, 401); assert.equal((await rpc('ping', {}, { jeton: c })).status, 200);
});
