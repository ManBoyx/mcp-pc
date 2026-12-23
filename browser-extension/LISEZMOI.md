# Extension « Contrôle PC »
Donne à l'assistant la lecture et le pilotage des pages web **en texte** (pas de capture d'écran).
Installation (Helium) : `helium://extensions` → activer « Mode développeur » → « Charger l'extension non empaquetée » → choisir ce dossier.
Elle ne parle qu'à `127.0.0.1:8790` (serveur mcp-pc), avec le jeton de `config.js` (ne pas partager ce dossier).

## Robustesse (v1.1.0)
- Chaque commande a un délai maximal (12 s, 18 s pour la navigation) ; les pages `view-source:`, `chrome://`, `about:`… renvoient tout de suite une erreur explicite.
- Reconnexion automatique avec attente progressive, chien de garde et keepalive (alarme 30 s + appel d'API toutes les 20 s).
- Diagnostic : l'outil `browser_status` (ou `curl` du point `/health` du pont) donne l'état, la dernière erreur et la version de l'extension.
- Mise à jour du code : après modification, la commande interne `reload` recharge l'extension sans passer par helium://extensions.
- Aucune permission ajoutée : `tabs`, `scripting`, `alarms`, `activeTab` et les mêmes `host_permissions` qu'avant.
