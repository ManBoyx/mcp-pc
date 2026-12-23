**Français** · [English](#english)

# Mon PC (mcp-pc) — contrôle d'un PC Linux par Claude (serveur MCP)

Serveur [MCP](https://modelcontextprotocol.io) qui donne à Claude un accès à **un PC Linux à distance** : fichiers et terminal, écran, souris, clavier, fenêtres, lecture des applications **en texte** (AT-SPI), navigateur. La version 2 ajoute une application pour voir et régler ce qu'il peut faire.

> **Cet outil peut donner un contrôle complet de la machine** à quiconque possède la clé. Lisez la section [Sécurité](#sécurité) avant de l'exposer sur Internet. Projet personnel, sans audit externe.

## Nouveautés de la version 2
- Un seul processus Node, sans `supergateway`. Desktop Commander et ArtCraft sont lancés au premier besoin, puis arrêtés.
- Application **Mon PC** (PySide6) : activité en direct, autorisations par catégorie, connexions, outils, réglages.
- Trois modes : accès complet, avec mon accord (une notification avant chaque action), lecture seule. Pause immédiate.
- Jetons gardés sous forme d'empreinte, nombre d'inscriptions et taille des requêtes limités.

## Prérequis
KDE Plasma sous Wayland uniquement (KWin, `spectacle`, Klipper).

- Node.js 20 ou plus récent, Python 3 avec PySide6, `python-evdev`, `python-dbus`, `PyGObject` (Atspi) et `Pillow`.
- Accès en écriture à `/dev/uinput` (règle udev ou groupe `input`).
- Pour l'accès à distance : [Tailscale](https://tailscale.com) avec Funnel vers le port 8788, ou un autre tunnel HTTPS.

## Installation
```bash
./installer.sh
```
Sans droit administrateur : dépendances, service utilisateur `mcp-pc`, commande `mon-pc` et entrée de menu. Au premier lancement, `token.txt` (la clé à saisir pour autoriser Claude) et `browser-token.txt` sont créés.

L'adresse et la clé à donner à Claude sont dans l'application, page Connexions. Seule l'adresse de retour de Claude web est acceptée (`RETOURS` dans `serveur/oauth.mjs`).

**Extension navigateur :** dans `browser-extension/`, copiez `config.example.js` en `config.js`, collez-y le contenu de `browser-token.txt`, puis chargez le dossier comme extension non empaquetée.

**Au terminal :** `mon-pc --pause`, `--reprendre`, `--arreter`, `--etat`.

## Les fichiers
| Où | Quoi |
|---|---|
| `serveur/` | Le serveur : protocole, autorisations, accords, connexion, bureau, navigateur, journal |
| `app/mon_pc/` | L'application |
| `browser-extension/` | L'extension Chromium |
| `modules/` | Conseils et commandes par application (JSON), à compléter |
| `tests/` | `npm test` (serveur), `python3 tests/app.py` (application), dans un bac à sable |

Réglages : `~/.config/mon-pc/reglages.json`. Journal : `~/.local/state/mon-pc/`.

## Sécurité
- Quiconque a la clé de `token.txt` **et** atteint votre adresse agit avec vos droits, dans la limite des autorisations choisies.
- **Si le terminal est sur « Autorisé », une commande peut presque tout faire**, y compris contourner les autres blocages. Les garde-fous (disques, clés) évitent les erreurs, pas une volonté de nuire. Pour un vrai blocage : terminal sur « Demander » ou « Bloqué », ou pause.
- Une page web lue par l'assistant peut tenter de lui dicter des commandes : gardez les actions sensibles sur « Demander ».
- Le serveur n'écoute que sur `127.0.0.1`. L'application lui parle par une prise locale, jamais par le réseau.
- Ne versionnez jamais `token.txt`, `browser-token.txt`, `oauth-state.json` ni `browser-extension/config.js` (le `.gitignore` les exclut).

## Licence

[GPL-3.0](LICENSE). Dépendance : Desktop Commander (MIT).

---

# English

# Mon PC (mcp-pc) — control a Linux PC from Claude (MCP server)

[MCP](https://modelcontextprotocol.io) server giving Claude access to **a remote Linux PC**: files and terminal, screen, mouse, keyboard, windows, reading applications **as text** (AT-SPI), browser. Version 2 adds an application to see and set what it may do. The interface is in French.

> **This tool can give full control of the machine** to anyone who has the key. Read [Security](#security) before exposing it to the Internet. Personal project, no external audit.

## New in version 2
- A single Node process, without `supergateway`. Desktop Commander and ArtCraft start when first needed, then stop.
- **Mon PC** application (PySide6): live activity, permissions by category, connections, tools, settings.
- Three modes: full access, with my approval (a notification before each action), read only. Instant pause.
- Tokens stored as hashes, limits on registrations and request size.

## Requirements
KDE Plasma on Wayland only (KWin, `spectacle`, Klipper).

- Node.js 20 or newer, Python 3 with PySide6, `python-evdev`, `python-dbus`, `PyGObject` (Atspi) and `Pillow`.
- Write access to `/dev/uinput` (udev rule or `input` group).
- For remote access: [Tailscale](https://tailscale.com) with Funnel to port 8788, or another HTTPS tunnel.

## Installation
```bash
./installer.sh
```
No administrator rights needed: dependencies, `mcp-pc` user service, `mon-pc` command and menu entry. On first run, `token.txt` (the key to enter when authorizing Claude) and `browser-token.txt` are created.

The address and key to give Claude are in the application, on the "Connexions" page. Only Claude web's callback address is accepted (`RETOURS` in `serveur/oauth.mjs`).

**Browser extension:** in `browser-extension/`, copy `config.example.js` to `config.js`, paste the content of `browser-token.txt` into it, then load the folder as an unpacked extension.

**From a terminal:** `mon-pc --pause`, `--reprendre` (resume), `--arreter` (stop), `--etat` (status).

## Security
- Anyone who has the key in `token.txt` **and** can reach your address acts with your rights, within the permissions you chose.
- **If the terminal is set to "Autorisé" (allowed), a command can do almost anything**, including bypassing the other blocks. The safeguards (disks, keys) prevent mistakes, not malice. For a real block: set the terminal to ask or blocked, or pause.
- A web page read by the assistant may try to dictate commands to it: keep sensitive actions on "ask".
- The server only listens on `127.0.0.1`. The application talks to it through a local socket, never over the network.
- Never commit `token.txt`, `browser-token.txt`, `oauth-state.json` or `browser-extension/config.js` (the `.gitignore` excludes them).

## License

[GPL-3.0](LICENSE). Dependency: Desktop Commander (MIT).
