// Capture d'écran fiable : une à la fois, attend la fin d'écriture, décode l'image en entier, jusqu'à 3 essais, aucun fichier laissé derrière.
import { readFile, stat, unlink } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { randomUUID } from 'node:crypto';
import { executer } from './chemins.mjs';

const dodo = (ms) => new Promise((r) => setTimeout(r, ms));
async function stable(f, max = 6000) {
  let avant = -1, fois = 0; const fin = Date.now() + max;
  while (Date.now() < fin) {
    const n = await stat(f).then((s) => s.size, () => 0);
    if (n > 0 && n === avant) { if (++fois >= 2) return; } else fois = 0;
    avant = n; await dodo(120);
  }
  throw new Error('capture non terminée (fichier absent, vide ou instable)');
}
// argv : png jpg x y w h échelle qualité (w = 0 : image entière)
const PY = `import sys
from PIL import Image
im=Image.open(sys.argv[1]);im.load();plein="%dx%d"%im.size
x,y,w,h=map(int,sys.argv[3:7]);sc=float(sys.argv[7]);q=int(sys.argv[8])
if w>0 and h>0:
    x=min(x,im.width-1);y=min(y,im.height-1)
    im=im.crop((x,y,min(x+w,im.width),min(y+h,im.height)))
if sc<1: im=im.resize((max(1,int(im.width*sc)),max(1,int(im.height*sc))),Image.LANCZOS)
im.convert("RGB").save(sys.argv[2],"JPEG",quality=q);Image.open(sys.argv[2]).load();print(im.width,im.height,plein)`;
let chaine = Promise.resolve();
export function capturer({ region, scale = 1, quality = 72, env, essais = 3, prise } = {}) {
  const [x, y, w, h] = region ? [region.x, region.y, region.w, region.h].map((v) => Math.max(0, Math.round(+v || 0))) : [0, 0, 0, 0];
  const ech = Math.min(1, Math.max(0.1, +scale || 1)), q = Math.min(95, Math.max(20, Math.round(+quality || 72)));
  prise ??= (png) => executer('spectacle', ['-b', '-n', '-f', '-o', png], { env });
  const travail = chaine.then(async () => {
    let derniere;
    for (let i = 1; i <= essais; i++) {
      const id = randomUUID(), png = join(tmpdir(), `mon-pc-${id}.png`), jpg = join(tmpdir(), `mon-pc-${id}.jpg`);
      try {
        await prise(png); await stable(png);
        const [l, t, plein] = (await executer('python3', ['-I', '-c', PY, png, jpg, x, y, w, h, ech, q].map(String))).trim().split(' ');
        return { data: (await readFile(jpg)).toString('base64'), w: +l, h: +t, plein };
      } catch (e) { derniere = e; await dodo(250 * i); }
      finally { await unlink(png).catch(() => {}); await unlink(jpg).catch(() => {}); }
    }
    throw new Error(`Capture d'écran impossible après ${essais} essais : ${String(derniere?.message ?? derniere).slice(0, 200)}`);
  });
  chaine = travail.catch(() => {});
  return travail;
}
