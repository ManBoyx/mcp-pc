"""Lancement de Mon PC. Sans option : ouvre la fenêtre (une seule à la fois).
--discret : icône près de l'horloge ; --page NOM ; --pause, --reprendre, --arreter, --etat : depuis un terminal ou un raccourci clavier."""
import argparse
import json
import os
import signal
import socket
import sys


def commande(cmd, args=None):
    from .lien import PRISE
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(10)
    try:
        s.connect(PRISE)
        s.sendall((json.dumps({"id": 1, "cmd": cmd, "args": args or {}}) + "\n").encode())
        r = json.loads(s.makefile().readline())
    except OSError:
        sys.exit("Mon PC : le serveur est arrêté (systemctl --user start mcp-pc).")
    if not r["ok"]:
        sys.exit("Mon PC : " + r["erreur"])
    return r["result"]


def main():
    p = argparse.ArgumentParser(prog="mon-pc", description="Règle et surveille ce que Claude peut faire sur ce PC.")
    p.add_argument("--discret", action="store_true", help="démarrer dans la barre, sans fenêtre")
    p.add_argument("--page", help="accueil, activite, autorisations, connexions, outils ou reglages")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--pause", action="store_true", help="mettre en pause")
    g.add_argument("--reprendre", action="store_true", help="reprendre")
    g.add_argument("--arreter", action="store_true", help="mettre en pause et arrêter les commandes en cours")
    g.add_argument("--etat", action="store_true", help="afficher l'état")
    a = p.parse_args()
    if a.pause or a.reprendre or a.arreter or a.etat:
        e = commande("toutArreter") if a.arreter else commande("etat") if a.etat else commande("pause", {"oui": a.pause})
        print("En pause" if e["pause"] else e["modes"].get(e["mode"], {}).get("nom", "Réglages personnalisés"))
        return 0

    from PySide6.QtCore import QTimer
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication

    from . import theme
    from .lien import PRISE
    app = QApplication(sys.argv[:1])
    app.setApplicationName("mon-pc")
    app.setApplicationDisplayName("Mon PC")
    app.setDesktopFileName("mon-pc")
    app.setQuitOnLastWindowClosed(False)

    nom = PRISE.removesuffix(".sock") + "-fenetre"
    s = QLocalSocket()
    s.connectToServer(nom)
    if s.waitForConnected(300):  # déjà ouverte : on la ramène devant
        s.write(json.dumps({"page": a.page, "jeton": os.environ.get("XDG_ACTIVATION_TOKEN", ""), "discret": a.discret}).encode())
        s.waitForBytesWritten(1000)
        return 0
    QLocalServer.removeServer(nom)
    serveur = QLocalServer()
    serveur.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    serveur.listen(nom)

    from .fenetre import Fenetre
    from .pages import preferences
    theme.appliquer(app, preferences().value("theme", "systeme"))
    app.setWindowIcon(theme.icone_logo())
    f = Fenetre(app)

    def recevoir():
        c = serveur.nextPendingConnection()

        def lire():
            try:
                m = json.loads(bytes(c.readAll().data()))
            except ValueError:
                return
            if m.get("jeton"):
                os.environ["XDG_ACTIVATION_TOKEN"] = m["jeton"]
            if m.get("page"):
                f.aller(m["page"])
            if not m.get("discret"):
                f.montrer()
        c.readyRead.connect(lire)
        if c.bytesAvailable():
            lire()
    serveur.newConnection.connect(recevoir)
    if a.page:
        f.aller(a.page)
    if a.discret:
        f.plateau.show()
    else:
        f.show()
    signal.signal(signal.SIGTERM, lambda *_: f.quitter())
    signal.signal(signal.SIGINT, lambda *_: f.quitter())
    reveil = QTimer(interval=500, timeout=lambda: None)  # laisse Python traiter les signaux
    reveil.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
