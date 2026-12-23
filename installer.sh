#!/bin/sh
# Installe Mon PC pour cet utilisateur : service, commande « mon-pc », icône et entrée de menu. Aucun droit administrateur.
# --fichiers : tout sauf le (re)démarrage du service.
set -eu
R="$(cd "$(dirname "$0")" && pwd)"
D="${XDG_DATA_HOME:-$HOME/.local/share}"; S="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
for b in node python3 systemctl; do command -v "$b" >/dev/null || { echo "Il manque : $b"; exit 1; }; done
python3 -c 'import PySide6.QtWidgets, PySide6.QtSvg, PySide6.QtNetwork' 2>/dev/null || { echo "Il manque PySide6 (paquet pyside6)."; exit 1; }
python3 -c 'import evdev, dbus, gi, PIL' 2>/dev/null || echo "Attention : il manque python-evdev, python-dbus, python-gobject ou python-pillow (écran, souris et clavier)."
[ -d "$R/node_modules/@wonderwhy-er/desktop-commander" ] || (cd "$R" && npm ci --omit=dev)

mkdir -p "$HOME/.local/bin" "$D/applications" "$D/icons/hicolor/scalable/apps" "$S"
install -m 644 "$R/app/mon_pc/logo.svg" "$D/icons/hicolor/scalable/apps/mon-pc.svg"
printf '#!/bin/sh\nPYTHONPATH="%s/app" exec python3 -P -m mon_pc "$@"\n' "$R" > "$HOME/.local/bin/mon-pc"
chmod 755 "$HOME/.local/bin/mon-pc"
cat > "$D/applications/mon-pc.desktop" <<F
[Desktop Entry]
Type=Application
Name=Mon PC
GenericName=Accès de Claude à ce PC
Comment=Règle et surveille ce que Claude peut faire sur ce PC
Exec=$HOME/.local/bin/mon-pc
Icon=mon-pc
Terminal=false
Categories=Utility;
Keywords=claude;mcp;ia;accès;autorisation;pause;
StartupWMClass=mon-pc
StartupNotify=true
Actions=pause;reprendre;arreter;

[Desktop Action pause]
Name=Mettre en pause
Exec=$HOME/.local/bin/mon-pc --pause

[Desktop Action reprendre]
Name=Reprendre
Exec=$HOME/.local/bin/mon-pc --reprendre

[Desktop Action arreter]
Name=Tout arrêter
Exec=$HOME/.local/bin/mon-pc --arreter
F
cat > "$S/mcp-pc.service" <<F
[Unit]
Description=Mon PC : accès de Claude à cet ordinateur (serveur MCP)
After=network-online.target

[Service]
ExecStart=$(command -v node) $R/serveur/index.mjs
Restart=always
RestartSec=3
KillMode=control-group
TimeoutStopSec=8
MemoryHigh=1.5G
MemoryMax=3G
TasksMax=400

[Install]
WantedBy=default.target
F
chmod 600 "$S/mcp-pc.service"
# Sans index à jour, la barre des tâches garde une page blanche à la place du logo.
gtk-update-icon-cache -f -t -q "$D/icons/hicolor" 2>/dev/null || touch "$D/icons/hicolor"
for g in 0 1 2 3 4 5; do dbus-send --session --type=signal /KIconLoader org.kde.KIconLoader.iconChanged int32:$g 2>/dev/null || true; done
kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
systemctl --user daemon-reload
[ "${1:-}" = "--fichiers" ] && { echo "Fichiers installés."; exit 0; }
systemctl --user enable --quiet mcp-pc.service
systemctl --user restart mcp-pc.service
echo "Mon PC est installé : cherche « Mon PC » dans le menu, ou tape mon-pc."
