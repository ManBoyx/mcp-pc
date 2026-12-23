"""Bac à sable commun aux essais de l'application : un vrai serveur sur d'autres ports, rempli d'exemples, et une fenêtre sans écran."""
import json
import os
import random
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

R = Path(__file__).resolve().parent.parent
D = Path(tempfile.mkdtemp(prefix="mon-pc-apercu-"))
for d in ("home/.claude-server-commander", "secrets", "config", "etat", "bin", "xdg"):
    (D / d).mkdir(parents=True)
(D / "home/.claude-server-commander/config.json").write_text(json.dumps({"blockedCommands": ["sudo", "su", "mkfs", "fdisk", "dd", "parted", "mount", "umount", "passwd", "shutdown", "reboot", "poweroff", "iptables", "usermod", "visudo"], "telemetryEnabled": False}))
(D / "secrets/token.txt").write_text("cle-exemple")
now = int(time.time() * 1000)
(D / "secrets/oauth-state.json").write_text(json.dumps({"v": 2, "clients": {"a": {"redirect_uris": [], "name": "Claude", "created": now - 9 * 864e5, "vu": now - 4e5}}, "access": {"x": {"clientId": "a", "exp": now + 9e9}}, "refresh": {}}))
ex = [("terminal", "start_process", "git status --short && npm test -- --watch=false", 8200, None), ("lecture", "read_file", "Lit ~/Projets/exemple/src/main.rs", 40, None), ("ecriture", "edit_block", "Modifie ~/Projets/exemple/src/montage.rs", 60, None),
      ("web_action", "browser_navigate", "Ouvre github.com/ManBoyx/exemple", 1900, None), ("terminal", "start_process", "sudo pacman -Syu", 5, "Command not allowed: sudo"), ("ecran", "ui_read", "Lit la fenêtre Kate", 300, None),
      ("controle", "keyboard_type", "Écrit 42 caractères au clavier", 700, None), ("applications", "app_launch", "Ouvre Dolphin avec ~/Images", 210, None), ("artcraft", "craft_call", "filmcraft : timeline_add_clip", 2400, None)]
random.seed(4)
t = now - 2 * 864e5
with open(D / "etat/journal.jsonl", "w") as f:
    for n in range(1, 160):
        c, o, q, ms, err = random.choice(ex)
        t += (now - 6e4 - t) / (160 - n) * random.uniform(.3, 1.6)
        l = dict(n=n, t=int(min(t, now - 5000)), client=random.choice(["Claude", "Claude Code"]), session="abc", outil=o, cat=c, quoi=q, ok=not err, ms=ms)
        if err:
            l["erreur"] = err
        f.write(json.dumps(l) + "\n")
(D / "bin/notify-send").write_text("#!/bin/sh\necho 1\nexec sleep 20\n")
(D / "bin/notify-send").chmod(0o755)


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return str(s.getsockname()[1])


env = {**os.environ, "HOME": str(D / "home"), "PATH": f"{D}/bin:{os.environ['PATH']}", "MONPC_ISOLE": "1", "MONPC_SECRETS": str(D / "secrets"), "MONPC_CONFIG": str(D / "config"), "MONPC_ETAT": str(D / "etat"), "MONPC_PRISE": str(D / "p.sock"),
       "MONPC_PORT": port(), "BROWSER_BRIDGE_PORT": port(), "MONPC_ARTCRAFT": "/inexistant", "PUBLIC_URL": "https://mon-pc.exemple.ts.net"}
srv = subprocess.Popen(["node", str(R / "serveur/index.mjs")], env=env, stderr=subprocess.PIPE, text=True)
srv.stderr.readline()
os.environ.update(MONPC_PRISE=str(D / "p.sock"), QT_QPA_PLATFORM="offscreen", XDG_CONFIG_HOME=str(D / "xdg"))
sys.path.insert(0, str(R / "app"))
from PySide6.QtWidgets import QApplication  # noqa: E402
from mon_pc import theme  # noqa: E402
from mon_pc.fenetre import Fenetre  # noqa: E402

app = QApplication([])
app.setApplicationName("mon-pc")


def ouvrir(theme_voulu="sombre"):
    theme.appliquer(app, theme_voulu)
    f = Fenetre(app)
    f.resize(1080, 760)
    f.show()
    return f


def attendre(s, quand=None):
    """Laisse vivre la fenêtre ; s'arrête dès que quand() est vrai."""
    fin = time.time() + s
    while time.time() < fin:
        app.processEvents()
        if quand and quand():
            return True
        time.sleep(.01)
    return not quand


def outil(nom, args, delai=15):
    q = urllib.request.Request(f"http://127.0.0.1:{env['MONPC_PORT']}/mcp", json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": nom, "arguments": args}}).encode(),
                               {"Authorization": "Bearer cle-exemple", "Mcp-Session-Id": "conversation-1"})
    return json.loads(urllib.request.urlopen(q, timeout=delai).read())["result"]


def fermer(f):
    srv.terminate()
    f.lien.minuteur.stop()
