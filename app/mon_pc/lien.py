"""Liaison avec le serveur : prise Unix locale, une ligne JSON par message, reconnexion automatique."""
import json
import os

from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from PySide6.QtNetwork import QLocalSocket

PRISE = os.environ.get("MONPC_PRISE") or os.path.join(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "mon-pc.sock")
SERVICE = "mcp-pc.service"


class Lien(QObject):
    etat = Signal(dict)
    evenement = Signal(str, object)
    connecte = Signal(bool)
    probleme = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.attente, self.n, self.reste, self.en_ligne, self.dernier = {}, 0, b"", False, {}
        self.s = QLocalSocket(self)
        self.s.connected.connect(self._ouvert)
        self.s.disconnected.connect(self._ferme)
        self.s.readyRead.connect(self._lire)
        self.minuteur = QTimer(self, interval=1500)
        self.minuteur.timeout.connect(self._essayer)

    def ouvrir(self):
        self._essayer()
        self.minuteur.start()

    def _essayer(self):
        if self.s.state() == QLocalSocket.LocalSocketState.UnconnectedState:
            self.s.connectToServer(PRISE)

    def _ouvert(self):
        self.reste, self.en_ligne = b"", True
        self.connecte.emit(True)
        self.demander("abonner", ok=self._etat)

    def _ferme(self):
        self.en_ligne = False
        attente, self.attente = self.attente, {}
        for _, ko in attente.values():
            if ko:
                ko("Le serveur s'est arrêté.")
        self.connecte.emit(False)

    def _etat(self, e):
        self.dernier = e
        self.etat.emit(e)

    def demander(self, cmd, args=None, ok=None, ko=None):
        if not self.en_ligne:
            (ko or self.probleme.emit)("Le serveur est arrêté.")
            return
        self.n += 1
        self.attente[self.n] = (ok, ko)
        self.s.write((json.dumps({"id": self.n, "cmd": cmd, "args": args or {}}) + "\n").encode())

    def changer(self, cmd, args=None):
        """Commande qui renvoie le nouvel état. En cas d'échec, l'ancien état est réaffiché avec le message."""
        def ko(t):
            self.probleme.emit(t)
            if self.dernier:
                self.etat.emit(self.dernier)
        self.demander(cmd, args, lambda e: self._etat(e) if isinstance(e, dict) else None, ko)

    def _lire(self):
        self.reste += bytes(self.s.readAll().data())
        while b"\n" in self.reste:
            l, self.reste = self.reste.split(b"\n", 1)
            try:
                m = json.loads(l)
            except ValueError:
                continue
            if "evt" in m:
                if m["evt"] == "etat":
                    self._etat(m["data"])
                else:
                    self.evenement.emit(m["evt"], m["data"])
                continue
            ok, ko = self.attente.pop(m.get("id"), (None, None))
            if m.get("ok"):
                if ok:
                    ok(m.get("result"))
            else:
                (ko or self.probleme.emit)(m.get("erreur", "Erreur inconnue"))


def lancer(parent, programme, args, fini=None):
    """Programme en arrière-plan, sans figer la fenêtre. fini(code, sortie)."""
    p = QProcess(parent)
    p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)

    def fin(code):
        t = bytes(p.readAll().data()).decode("utf-8", "replace")
        p.deleteLater()
        if fini:
            fini(code, t)
    p.finished.connect(lambda code, _s: fin(code))
    p.errorOccurred.connect(lambda e: fin(127) if e == QProcess.ProcessError.FailedToStart else None)
    p.start(programme, args)
    return p


def service(parent, action, fini=None):
    return lancer(parent, "systemctl", ["--user", action, SERVICE], fini)
