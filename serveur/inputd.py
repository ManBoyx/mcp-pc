#!/usr/bin/env python3
"""Processus d'entrée/fenêtres pour le MCP du PC.

Lit une commande JSON par ligne sur stdin, répond une ligne JSON par commande.
Souris, clavier et molette passent par /dev/uinput (appareils virtuels).
La liste des fenêtres et leur focus passent par un script KWin qui rappelle
ce processus sur le bus D-Bus de session.
"""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import shutil
import socket
import threading
import time

import warnings
import gi
import dbus
import dbus.mainloop.glib
import dbus.service
from evdev import AbsInfo, UInput, ecodes as e
gi.require_version('Atspi', '2.0')
from gi.repository import Atspi, GLib

# qdbus-qt6 (Fedora/Nobara) ou qdbus6 (Arch/CachyOS)
QDBUS = shutil.which("qdbus-qt6") or shutil.which("qdbus6") or "qdbus"

warnings.filterwarnings('ignore')
try:
    Atspi.set_timeout(1500, 15000)
except Exception:
    pass

BUTTONS = {"left": e.BTN_LEFT, "right": e.BTN_RIGHT, "middle": e.BTN_MIDDLE}

NAMED = {
    "ctrl": e.KEY_LEFTCTRL, "control": e.KEY_LEFTCTRL, "shift": e.KEY_LEFTSHIFT,
    "alt": e.KEY_LEFTALT, "altgr": e.KEY_RIGHTALT, "super": e.KEY_LEFTMETA,
    "meta": e.KEY_LEFTMETA, "win": e.KEY_LEFTMETA,
    "enter": e.KEY_ENTER, "return": e.KEY_ENTER, "tab": e.KEY_TAB, "esc": e.KEY_ESC,
    "escape": e.KEY_ESC, "space": e.KEY_SPACE, "backspace": e.KEY_BACKSPACE,
    "delete": e.KEY_DELETE, "del": e.KEY_DELETE, "insert": e.KEY_INSERT,
    "up": e.KEY_UP, "down": e.KEY_DOWN, "left": e.KEY_LEFT, "right": e.KEY_RIGHT,
    "home": e.KEY_HOME, "end": e.KEY_END, "pageup": e.KEY_PAGEUP, "pagedown": e.KEY_PAGEDOWN,
    "menu": e.KEY_COMPOSE, "printscreen": e.KEY_SYSRQ, "capslock": e.KEY_CAPSLOCK,
    "minus": e.KEY_MINUS, "equal": e.KEY_EQUAL, "comma": e.KEY_COMMA, "dot": e.KEY_DOT,
    "slash": e.KEY_SLASH, "semicolon": e.KEY_SEMICOLON, "volumeup": e.KEY_VOLUMEUP,
    "volumedown": e.KEY_VOLUMEDOWN, "mute": e.KEY_MUTE, "playpause": e.KEY_PLAYPAUSE,
}


def disposition():
    """Disposition du clavier de KDE : (disposition, variante), par exemple ("fr", "")."""
    val = {}
    try:
        with open(os.path.expanduser("~/.config/kxkbrc")) as f:
            for l in f:
                if "=" in l:
                    k, v = l.strip().split("=", 1)
                    val[k.split("[")[0]] = v
    except OSError:
        pass
    noms = [x for x in val.get("LayoutList", "").split(",") if x]
    if noms:
        return noms[0], (val.get("VariantList", "").split(",") + [""])[0]
    try:
        for l in subprocess.run(["localectl", "status"], capture_output=True, text=True, timeout=5).stdout.splitlines():
            if "X11 Layout:" in l:
                return l.split(":", 1)[1].strip().split(",")[0], ""
    except Exception:
        pass
    return "us", ""


def table_touches(layout, variant=""):
    """Caractère -> (code de touche, niveau) selon la vraie disposition (AZERTY, BÉPO…), calculé par libxkbcommon.
    Niveau 0 : touche seule, 1 : avec Maj, 2 : avec AltGr."""
    class Noms(ctypes.Structure):
        _fields_ = [(n, ctypes.c_char_p) for n in ("rules", "model", "layout", "variant", "options")]
    x = ctypes.CDLL("libxkbcommon.so.0")
    x.xkb_context_new.restype = x.xkb_keymap_new_from_names.restype = ctypes.c_void_p
    x.xkb_keymap_new_from_names.argtypes = [ctypes.c_void_p, ctypes.POINTER(Noms), ctypes.c_int]
    x.xkb_keymap_key_get_syms_by_level.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
                                                   ctypes.POINTER(ctypes.POINTER(ctypes.c_uint32))]
    x.xkb_keysym_to_utf32.argtypes = [ctypes.c_uint32]
    x.xkb_keysym_to_utf32.restype = ctypes.c_uint32
    x.xkb_keymap_unref.argtypes = x.xkb_context_unref.argtypes = [ctypes.c_void_p]
    ctx = x.xkb_context_new(0)
    km = x.xkb_keymap_new_from_names(ctx, ctypes.byref(Noms(None, None, layout.encode(), variant.encode(), None)), 0)
    if not km:
        x.xkb_context_unref(ctx)
        return {}
    out = {}
    for niveau in (0, 1, 2):
        for code in range(1, 89):          # touches du bloc principal
            if code in range(71, 84):       # pas le pavé numérique
                continue
            syms = ctypes.POINTER(ctypes.c_uint32)()
            if x.xkb_keymap_key_get_syms_by_level(km, code + 8, 0, niveau, ctypes.byref(syms)) == 1:
                c = x.xkb_keysym_to_utf32(syms[0])
                if c > 32:
                    out.setdefault(chr(c), (code, niveau))
    x.xkb_keymap_unref(km)
    x.xkb_context_unref(ctx)
    return out


TOUCHES = {}
try:
    TOUCHES = table_touches(*disposition())
except Exception as exc:  # bibliothèque absente : on garde la disposition QWERTY
    print("disposition du clavier inconnue :", exc, file=sys.stderr)
SYMBOLES = {"minus": "-", "equal": "=", "comma": ",", "dot": ".", "slash": "/", "semicolon": ";", "plus": "+"}


def keycodes(name):
    """Codes à enfoncer pour une touche, Maj ou AltGr compris si le caractère le demande."""
    n = name.strip()
    b = n.lower()
    car = SYMBOLES.get(b, b if len(b) == 1 else None)
    if car and car in TOUCHES:
        code, niveau = TOUCHES[car]
        return [m for m in ([], [e.KEY_LEFTSHIFT], [e.KEY_RIGHTALT])[niveau]] + [code]
    if b in NAMED:
        return [NAMED[b]]
    if len(b) == 1 and b.isascii() and b.isalnum():
        return [getattr(e, "KEY_" + b.upper())]
    if b.startswith("f") and b[1:].isdigit() and 1 <= int(b[1:]) <= 12:
        return [getattr(e, "KEY_" + b.upper())]
    raise ValueError("touche inconnue: " + name)


def combinaison(combo):
    """"ctrl+shift+t" -> liste des codes, sans doublon. "ctrl++" désigne la touche plus."""
    morceaux = combo.replace(" ", "")
    if morceaux.endswith("++") or morceaux == "+":
        morceaux = morceaux[:-1] + "plus"
    out = []
    for m in morceaux.split("+"):
        for k in keycodes(m) if m else []:
            if k not in out:
                out.append(k)
    if not out:
        raise ValueError("aucune touche")
    return out


W, H = 1920, 1080
kbd = ptr = wheel = None


def appareils():
    """Crée les appareils virtuels au premier besoin seulement : lire une fenêtre n'ajoute ni souris ni clavier."""
    global kbd, ptr, wheel, W, H
    if kbd:
        return
    try:
        t = run_kwin(KW_TAILLE)
        W, H = max(1, int(t["w"])), max(1, int(t["h"]))
    except Exception as exc:
        print("taille de l'écran inconnue :", exc, file=sys.stderr)
    touches = sorted(set(NAMED.values()) | {c for c, _ in TOUCHES.values()} | {getattr(e, "KEY_" + c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"}
                     | {getattr(e, "KEY_F%d" % i) for i in range(1, 13)})
    ptr = UInput({e.EV_KEY: list(BUTTONS.values()),
                  e.EV_ABS: [(e.ABS_X, AbsInfo(0, 0, W - 1, 0, 0, 0)), (e.ABS_Y, AbsInfo(0, 0, H - 1, 0, 0, 0))]},
                 name="mcp-pc-pointeur")
    wheel = UInput({e.EV_KEY: [e.BTN_MIDDLE], e.EV_REL: [e.REL_WHEEL, e.REL_HWHEEL, e.REL_X, e.REL_Y]}, name="mcp-pc-molette")
    kbd = UInput({e.EV_KEY: touches}, name="mcp-pc-clavier")
    time.sleep(1.0)  # laisse KWin reconnaître les appareils


def move(x, y):
    appareils()
    x = max(0, min(W - 1, int(x)))
    y = max(0, min(H - 1, int(y)))
    for _ in range(2):  # le premier événement après le démarrage peut être décalé
        ptr.write(e.EV_ABS, e.ABS_X, x)
        ptr.write(e.EV_ABS, e.ABS_Y, y)
        ptr.syn()
        time.sleep(0.04)


def click(x, y, button="left", count=1):
    move(x, y)
    b = BUTTONS[button]
    for _ in range(count):
        ptr.write(e.EV_KEY, b, 1); ptr.syn(); time.sleep(0.04)
        ptr.write(e.EV_KEY, b, 0); ptr.syn(); time.sleep(0.06)


def drag(x1, y1, x2, y2):
    move(x1, y1)
    ptr.write(e.EV_KEY, e.BTN_LEFT, 1); ptr.syn(); time.sleep(0.1)
    steps = 12
    for i in range(1, steps + 1):
        move(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps)
    time.sleep(0.1)
    ptr.write(e.EV_KEY, e.BTN_LEFT, 0); ptr.syn()


def scroll(x, y, dy=0, dx=0):
    appareils()
    move(W // 2 if x is None else x, H // 2 if y is None else y)
    for _ in range(abs(int(dy))):
        wheel.write(e.EV_REL, e.REL_WHEEL, -1 if dy > 0 else 1); wheel.syn(); time.sleep(0.03)
    for _ in range(abs(int(dx))):
        wheel.write(e.EV_REL, e.REL_HWHEEL, 1 if dx > 0 else -1); wheel.syn(); time.sleep(0.03)


def press(combo):
    keys = combinaison(combo)
    appareils()
    for k in keys:
        kbd.write(e.EV_KEY, k, 1); kbd.syn(); time.sleep(0.02)
    time.sleep(0.04)
    for k in reversed(keys):
        kbd.write(e.EV_KEY, k, 0); kbd.syn(); time.sleep(0.02)


def klipper(*args):
    return subprocess.run([QDBUS, "org.kde.klipper", "/klipper", *args],
                          capture_output=True, text=True, timeout=5).stdout.rstrip("\n")


def presse_papiers():
    """Contenu actuel du presse-papiers, images comprises : (type, octets) ou None."""
    try:
        types = subprocess.run(["wl-paste", "--list-types"], capture_output=True, text=True, timeout=3).stdout.split()
        t = next((x for x in ("image/png", "text/uri-list", "text/plain;charset=utf-8", "text/plain") if x in types), None)
        if not t:
            return None
        d = subprocess.run(["wl-paste", "--no-newline", "--type", t], capture_output=True, timeout=5).stdout
        return (t, d) if d else None
    except Exception:
        return None


def type_text(text):
    """Colle le texte via le presse-papiers (indépendant de la disposition du clavier), puis remet ce qui y était."""
    appareils()
    ancien = presse_papiers()
    klipper("org.kde.klipper.klipper.setClipboardContents", text)
    time.sleep(0.15)
    try:
        press("ctrl+v")
        time.sleep(0.3)
    finally:
        if ancien:
            subprocess.run(["wl-copy", "--type", ancien[0]], input=ancien[1], timeout=5,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            klipper("org.kde.klipper.klipper.setClipboardContents", "")


# ---------------------------------------------------------------- fenêtres (KWin)
dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
bus = dbus.SessionBus()
SVC = "org.mcp.pc.p%d" % os.getpid()  # un nom par processus : une session MCP = un processus
_name = dbus.service.BusName(SVC, bus)
_result = {"event": threading.Event(), "data": None}


class Receiver(dbus.service.Object):
    @dbus.service.method("org.mcp.pc", in_signature="s", out_signature="")
    def report(self, payload):
        _result["data"] = payload
        _result["event"].set()


Receiver(bus, "/")
threading.Thread(target=GLib.MainLoop().run, daemon=True).start()

KW_LIST = """
var out = workspace.windowList().filter(function(w){return w.normalWindow}).map(function(w){
  return {id: String(w.internalId), title: w.caption, app: w.resourceClass, pid: w.pid,
          x: Math.round(w.frameGeometry.x), y: Math.round(w.frameGeometry.y),
          w: Math.round(w.frameGeometry.width), h: Math.round(w.frameGeometry.height),
          active: w === workspace.activeWindow, minimized: w.minimized};
});
callDBus("__SVC__", "/", "org.mcp.pc", "report", JSON.stringify({windows: out}));
"""
KW_ACT = """
var target = %s, action = %s, hit = false;
workspace.windowList().forEach(function(w){
  if (String(w.internalId) !== target) return;
  hit = true;
  if (action === "focus") { w.minimized = false; workspace.activeWindow = w; }
  else if (action === "close") { w.closeWindow(); }
  else if (action === "minimize") { w.minimized = true; }
  else if (action === "maximize") { w.setMaximize(true, true); }
});
callDBus("__SVC__", "/", "org.mcp.pc", "report", JSON.stringify({ok: hit}));
"""


def run_kwin(source):
    _result["event"].clear()
    _result["data"] = None
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(source.replace("__SVC__", SVC))
        path = f.name
    name = "mcp-pc-%d-%d" % (os.getpid(), int(time.time() * 1000))

    def kwin(obj, *args):
        return subprocess.run([QDBUS, "org.kde.KWin", obj, *args], capture_output=True, text=True, timeout=5).stdout.strip()
    try:
        sid = kwin("/Scripting", "org.kde.kwin.Scripting.loadScript", path, name)
        kwin("/Scripting/Script" + sid, "org.kde.kwin.Script.run")
        ok = _result["event"].wait(5)
    finally:  # même en cas d'erreur, ni script ni fichier temporaire ne restent
        try:
            kwin("/Scripting", "org.kde.kwin.Scripting.unloadScript", name)
        finally:
            os.unlink(path)
    if not ok:
        raise RuntimeError("KWin n'a pas répondu")
    return json.loads(_result["data"])


KW_TAILLE = """callDBus("__SVC__", "/", "org.mcp.pc", "report", JSON.stringify({w: workspace.virtualScreenSize.width, h: workspace.virtualScreenSize.height}));"""
KW_CUR = """callDBus("__SVC__", "/", "org.mcp.pc", "report", JSON.stringify({x: workspace.cursorPos.x, y: workspace.cursorPos.y}));"""


# ---------------------------------------------------------------- interface en texte (AT-SPI)
PRIORITY = ["press", "click", "activate", "toggle", "open", "select", "jump", "check", "expand or contract", "setfocus"]
SKIP_ROLES = {"filler", "redundant object", "unknown", "section", "scroll pane", "viewport", "separator"}


_a11y = {"prise": None}
ARRET = threading.Event()   # le processus se termine après sa réponse : le serveur en relance un neuf


def prise_a11y():
    """Identité de la prise du bus d'accessibilité, ou None si personne n'y répond."""
    try:
        adresse = str(bus.get_object("org.a11y.Bus", "/org/a11y/bus").GetAddress(dbus_interface="org.a11y.Bus", timeout=5))
        chemin = next((x[5:] for x in adresse.split(":", 1)[1].split(",") if x.startswith("path=")), None)
        if not chemin:
            return adresse
        with socket.socket(socket.AF_UNIX) as t:
            t.settimeout(2)
            t.connect(chemin)
        return "%s#%d" % (chemin, os.stat(chemin).st_ino)
    except Exception:
        return None


def verifier_a11y():
    """Sans ce contrôle, la bibliothèque AT-SPI arrête tout le processus quand le bus est mort."""
    ici = prise_a11y()
    if ici is None:
        subprocess.run(["systemctl", "--user", "restart", "at-spi-dbus-bus.service"], capture_output=True, timeout=10)
        for _ in range(20):
            time.sleep(0.15)
            ici = prise_a11y()
            if ici:
                break
        else:
            raise RuntimeError("le bus d'accessibilité de KDE ne répond pas (utiliser screen_screenshot)")
    if _a11y["prise"] not in (None, ici):
        ARRET.set()
        raise RuntimeError("le bus d'accessibilité vient de redémarrer : refaire le même appel")
    _a11y["prise"] = ici


def atspi_apps():
    verifier_a11y()
    d = Atspi.get_desktop(0)
    return [d.get_child_at_index(i) for i in range(d.get_child_count())]


def active_window_info():
    wins = run_kwin(KW_LIST)["windows"]
    act = next((w for w in wins if w["active"]), None)
    return act, wins


def find_app(want):
    """Application AT-SPI : par nom si fourni, sinon celle de la fenêtre active (via son pid)."""
    apps = atspi_apps()
    if want:
        w = want.lower()
        for a in apps:
            if w in (a.get_name() or "").lower():
                return a, None
        _, wins = active_window_info()
        for win in wins:
            if w in (win["app"] or "").lower() or w in (win["title"] or "").lower():
                for a in apps:
                    try:
                        if a.get_process_id() == win["pid"]:
                            return a, win
                    except Exception:
                        pass
        raise RuntimeError("application '%s' non exposée en accessibilité (relancer via app_launch, ou utiliser screen_screenshot)" % want)
    act, _ = active_window_info()
    if not act:
        raise RuntimeError("aucune fenêtre active")
    for a in apps:
        try:
            if a.get_process_id() == act["pid"]:
                return a, act
        except Exception:
            pass
    raise RuntimeError("la fenêtre active (%s) n'expose pas son interface (relancer l'application via app_launch, ou utiliser screen_screenshot)" % act["app"])


def node_at(root, path):
    n = root
    for i in path:
        n = n.get_child_at_index(i)
        if n is None:
            raise RuntimeError("élément introuvable (l'interface a changé, relire avec ui_read)")
    return n


def info(n):
    role = n.get_role_name()
    name = n.get_name() or ""
    st = n.get_state_set()
    actions = []
    try:
        ai = n.get_action_iface()
        if ai:
            actions = [ai.get_action_name(i) for i in range(ai.get_n_actions())]
    except Exception:
        pass
    value = None
    try:
        if "Text" in n.get_interfaces():
            value = Atspi.Text.get_text(n, 0, min(Atspi.Text.get_character_count(n), 300))
    except Exception:
        pass
    ext = None
    try:
        c = n.get_component_iface()
        if c:
            r = c.get_extents(Atspi.CoordType.WINDOW)
            ext = (r.x, r.y, r.width, r.height)
    except Exception:
        pass
    flags = [f for f, t in (("focus", Atspi.StateType.FOCUSED), ("coché", Atspi.StateType.CHECKED),
                            ("sélectionné", Atspi.StateType.SELECTED), ("désactivé", None)) if t and st.contains(t)]
    if not st.contains(Atspi.StateType.ENABLED) and st.contains(Atspi.StateType.SENSITIVE) is False:
        flags.append("désactivé")
    return role, name, actions, value, ext, flags, st.contains(Atspi.StateType.SHOWING)


def collect(root, filt, limit, role_filter=None, maxdepth=25):
    out, seen = [], [0]

    def walk(n, path, depth):
        if len(out) >= limit or seen[0] > 6000 or depth > maxdepth:
            return
        seen[0] += 1
        try:
            role, name, actions, value, ext, flags, showing = info(n)
        except Exception:
            return
        if depth > 0 and not showing:
            return
        interesting = (name or actions or value) and role not in SKIP_ROLES
        if interesting and (not role_filter or role_filter in role) and (not filt or filt in (name or "").lower() or filt in (value or "").lower() or filt in role):
            line = "[%s] %s" % (".".join(map(str, path)), role)
            if name:
                line += ' "%s"' % name[:80]
            if value:
                line += " = %r" % value[:120]
            if actions:
                line += " (%s)" % ",".join(actions[:3])
            if flags:
                line += " {%s}" % ",".join(flags)
            out.append(line)
        for i in range(n.get_child_count()):
            c = n.get_child_at_index(i)
            if c is not None:
                walk(c, path + [i], depth + 1)

    walk(root, [], 0)
    return out


LAST_READ = {}   # clé fenêtre/appli -> {id: ligne} pour le mode diff


def _split(line):
    i = line.index("]")
    return line[1:i], line


def ui_read(a):
    """Options (toutes facultatives, l'ancien appel reste valable) : filter, role, depth, max (lignes), maxChars (4000), offset, diff."""
    app, win = find_app(a.get("app"))
    max_lines = int(a.get("max", 250)); offset = max(0, int(a.get("offset", 0))); max_chars = int(a.get("maxChars", 4000))
    lines = collect(app, (a.get("filter") or "").lower() or None, offset + max_lines + 1,
                    (a.get("role") or "").lower() or None, int(a.get("depth", 25)))
    head = "Application : %s" % (app.get_name() or "?")
    if a.get("diff"):
        key = "%s|%s" % (app.get_name(), win["id"] if win else "")
        cur = dict(_split(l) for l in lines[:offset + max_lines])
        prev = LAST_READ.get(key)
        LAST_READ[key] = cur
        if prev is None:
            head += "\n(premier appel pour cette fenêtre : lecture complète, les suivants avec diff=true ne renverront que les changements)"
        else:
            added = [l for i, l in cur.items() if i not in prev]
            changed = [l for i, l in cur.items() if i in prev and prev[i] != l]
            removed = [i for i in prev if i not in cur]
            same = len(cur) - len(added) - len(changed)
            body = ["+ " + l for l in added] + ["~ " + l for l in changed] + ["- [%s]" % i for i in removed]
            return {"text": "%s\nDiff : +%d ~%d -%d, %d inchangés\n%s" % (head, len(added), len(changed), len(removed), same, "\n".join(body) or "(aucun changement)")}
    more = len(lines) > offset + max_lines
    page = lines[offset:offset + max_lines]
    out, used, cut = [], 0, False
    for l in page:
        if used + len(l) + 1 > max_chars and out:
            cut = True
            break
        out.append(l); used += len(l) + 1
    text = head + "\n" + ("\n".join(out) if out else "(aucun élément lisible)")
    if cut or more:
        text += "\n… tronqué après %d éléments : suite avec offset=%d, ou réduire avec filter / role / depth / ui_find." % (offset + len(out), offset + len(out))
    return {"text": text}


def ui_find(a):
    """Recherche d'éléments par texte : renvoie leurs id utilisables avec ui_click / ui_set_text, sans lire toute la fenêtre."""
    app, win = find_app(a.get("app"))
    q = (a.get("text") or "").lower()
    if not q:
        raise RuntimeError("fournir text")
    lim = int(a.get("limit", 10))
    lines = collect(app, q, lim + 1, (a.get("role") or "").lower() or None, 25)
    if not lines:
        return {"text": "Aucun élément contenant '%s' dans %s." % (a["text"], app.get_name() or "?")}
    more = len(lines) > lim
    return {"text": "%d résultat(s) pour '%s' (id utilisable dans ui_click / ui_set_text) :\n%s%s" % (min(len(lines), lim), a["text"], "\n".join(lines[:lim]), "\n… d'autres résultats : préciser role ou text." if more else "")}


def atspi_status(a):
    apps = atspi_apps()
    out = []
    for x in apps:
        try:
            out.append({"name": x.get_name(), "pid": x.get_process_id(), "enfants": x.get_child_count()})
        except Exception:
            pass
    return {"apps": out}


def locate(app, a):
    if a.get("id"):
        return node_at(app, [int(x) for x in a["id"].split(".") if x != ""])
    name = (a.get("name") or "").lower()
    role = (a.get("role") or "").lower()
    if not name:
        raise RuntimeError("fournir name ou id")
    exact, partial = [], []

    def walk(n, depth):
        if depth > 25 or len(exact) > 20:
            return
        try:
            r, nm, acts, val, ext, flags, showing = info(n)
            if depth > 0 and not showing:
                return
            if (not role or role in r) and nm:
                (exact if nm.lower() == name else partial if name in nm.lower() else []).append(n)
        except Exception:
            return
        for i in range(n.get_child_count()):
            c = n.get_child_at_index(i)
            if c is not None:
                walk(c, depth + 1)

    walk(app, 0)
    found = exact or partial
    if not found:
        raise RuntimeError("aucun élément nommé '%s' (voir ui_read)" % a["name"])
    if len(found) > 1 and not exact:
        names = sorted({info(n)[1] for n in found})[:8]
        raise RuntimeError("plusieurs éléments correspondent : %s. Préciser name, role ou id" % ", ".join(names))
    return found[0]


def ui_click(a):
    app, win = find_app(a.get("app"))
    n = locate(app, a)
    role, name, actions, value, ext, flags, showing = info(n)
    want = (a.get("action") or "").lower()
    ai = n.get_action_iface()
    if ai and actions:
        idx = None
        names = [x.lower() for x in actions]
        if want and want in names:
            idx = names.index(want)
        elif not want:
            for pr in PRIORITY:
                if pr in names:
                    idx = names.index(pr)
                    break
            if idx is None:
                idx = 0
        if idx is not None:
            ai.do_action(idx)
            return {"text": 'Action "%s" sur %s "%s".' % (actions[idx], role, name)}
    # Pas d'action : clic à la position estimée (approximatif sous Wayland).
    if ext and win:
        fr = app.get_child_at_index(0).get_component_iface().get_extents(Atspi.CoordType.WINDOW)
        fw, fh = fr.width, fr.height
        x = win["x"] + (win["w"] - fw) // 2 + ext[0] + ext[2] // 2
        y = win["y"] + (win["h"] - fh) + ext[1] + ext[3] // 2
        click(x, y)
        return {"text": 'Pas d\'action disponible : clic estimé en (%d, %d) sur %s "%s". À vérifier.' % (x, y, role, name)}
    raise RuntimeError("cet élément n'a pas d'action et pas de position")


def ui_set_text(a):
    app, win = find_app(a.get("app"))
    n = locate(app, a)
    role, name, actions, value, ext, flags, showing = info(n)
    text = a["text"]
    if "EditableText" in n.get_interfaces():
        Atspi.EditableText.set_text_contents(n, text)
        return {"text": 'Texte écrit dans %s "%s".' % (role, name)}
    c = n.get_component_iface()
    if c:
        c.grab_focus()
        time.sleep(0.2)
        type_text(text)
        return {"text": 'Texte collé dans %s "%s" (focus puis presse-papiers).' % (role, name)}
    raise RuntimeError("cet élément n'accepte pas de texte")


HANDLERS = {
    "move": lambda a: move(a["x"], a["y"]),
    "click": lambda a: click(a["x"], a["y"], a.get("button", "left"), 2 if a.get("double") else 1),
    "drag": lambda a: drag(a["x1"], a["y1"], a["x2"], a["y2"]),
    "scroll": lambda a: scroll(a.get("x"), a.get("y"), a.get("dy", 0), a.get("dx", 0)),
    "key": lambda a: press(a["keys"]),
    "type": lambda a: type_text(a["text"]),
    "cursor": lambda a: run_kwin(KW_CUR),
    "windows": lambda a: run_kwin(KW_LIST),
    "taille": lambda a: run_kwin(KW_TAILLE),
    "touches": lambda a: {"codes": combinaison(a["keys"])},
    "ui_read": ui_read,
    "ui_find": ui_find,
    "atspi_status": atspi_status,
    "ui_click": ui_click,
    "ui_set_text": ui_set_text,
    "window": lambda a: run_kwin(KW_ACT % (json.dumps(a["id"]), json.dumps(a["action"]))),
}

def principal():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req = None
        try:
            req = json.loads(line)
            res = HANDLERS[req["cmd"]](req.get("args") or {})
            reply = {"id": req.get("id"), "ok": True, "result": res}
        except Exception as exc:  # une commande ratée ne doit pas tuer le processus
            reply = {"id": req.get("id") if isinstance(req, dict) else None, "ok": False, "error": str(exc) or type(exc).__name__}
        sys.stdout.write(json.dumps(reply) + "\n")
        sys.stdout.flush()
        if ARRET.is_set():
            return


if __name__ == "__main__":
    principal()
