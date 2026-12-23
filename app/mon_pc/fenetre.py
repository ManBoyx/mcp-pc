"""Fenêtre principale : navigation, demandes d'accord, icône près de l'horloge."""
import time

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QButtonGroup, QFrame, QMenu, QPlainTextEdit, QPushButton, QSizePolicy, QStackedWidget, QSystemTrayIcon, QWidget

from . import theme
from .elements import CATEGORIES, Icone, Message, bouton, colonne, etiquette, pluriel, rangee, refaire_icones
from .lien import Lien, service
from .pages import PAGES, HorsLigne, preferences


class Demande(QFrame):
    """Une demande d'accord, avec le détail complet de l'action."""
    def __init__(self, f, d):
        super().__init__()
        self.setObjectName("demande")
        self.id, self.fin, self.autres = d["id"], d["fin"], 0
        rep = lambda r: lambda: f.lien.demander("repondre", {"id": d["id"], "reponse": r})
        self.reste = etiquette("", "petit")
        t = QPlainTextEdit(d["quoi"])
        t.setReadOnly(True)
        t.setFont(theme.police_code(13))
        t.setFixedHeight(min(130, 50 + 18 * (len(d["quoi"]) // 80)))
        t.setAccessibleName("Action demandée")
        self.detail = QPlainTextEdit(d["detail"])
        self.detail.setReadOnly(True)
        self.detail.setFont(theme.police_code(12))
        self.detail.setFixedHeight(170)
        self.detail.setAccessibleName("Détail de l'action")
        self.detail.hide()
        self.setLayout(colonne(
            rangee(Icone(d["categorie"], 20, "texte"), etiquette(f"{d['client']} demande ton accord", "section", True), self.reste, etirer=1),
            etiquette(d["nomCategorie"], "petit"), t, self.detail,
            rangee(bouton("Autoriser", rep("oui"), "principal", "ok"), bouton("Autoriser 15 minutes", rep("quinze"), aide=f"Ne plus demander pour « {d['nomCategorie']} » pendant 15 minutes"),
                   bouton("Refuser", rep("non"), "danger", "fermer"), None, bouton("Détail", lambda: self.detail.setVisible(not self.detail.isVisible()), "discret")),
            espace=10, marges=(20, 16, 20, 16)))
        self.tic()

    def tic(self):
        s = max(0, int(self.fin / 1000 - time.time()))
        autres = f"{pluriel(self.autres, 'autre demande', 'autres demandes')} ensuite  ·  " if self.autres else ""
        self.reste.setText(f"{autres}Refus dans {f'{s // 60} min {s % 60:02d} s' if s >= 60 else f'{s} s'}")


class Fenetre(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setObjectName("racine")
        self.setWindowTitle("Mon PC")
        self.setMinimumSize(820, 560)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        g = preferences().value("taille")
        self.resize(g if isinstance(g, QSize) else QSize(1080, 760))
        self.lien = Lien(self)

        self.marque = etiquette("Mon PC", "marque")
        self.logo = etiquette()
        self.logo.setAccessibleName("Logo Mon PC")
        cote = QFrame()
        cote.setObjectName("cote")
        cote.setFixedWidth(216)
        l = colonne(rangee(self.logo, self.marque, None, espace=11, marges=(8, 6, 0, 16)), espace=4, marges=(14, 18, 14, 16))
        self.pile, self.nav, self.pages = QStackedWidget(), QButtonGroup(self), {}
        for i, (k, nom, cls) in enumerate(PAGES):
            b = QPushButton()
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setAccessibleName(nom)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            t = etiquette(nom)
            t.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            b.setLayout(rangee(Icone(k, 20, "texte"), t, None, espace=11, marges=(10, 0, 8, 0)))
            b.clicked.connect(lambda _=False, k=k: self.aller(k))
            self.nav.addButton(b, i)
            l.addWidget(b)
            p = self.pages[k] = cls(self)
            self.pile.addWidget(p)
            QShortcut(QKeySequence(f"Alt+{i + 1}"), self, activated=lambda k=k: self.aller(k))
        self.hors_ligne = HorsLigne(self)
        self.pile.addWidget(self.hors_ligne)
        l.addStretch(1)
        self.b_pause = bouton("Mettre en pause", self.basculer, icone="pause")
        self.b_pause.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.voyant = etiquette("", "petit", True)
        l.addWidget(self.voyant)
        l.addSpacing(4)
        l.addWidget(self.b_pause)
        cote.setLayout(l)

        self.zone = colonne(espace=10, marges=(32, 20, 32, 0))
        self.haut = QWidget()
        self.haut.setLayout(self.zone)
        self.haut.hide()
        self.demandes = {}
        droite = colonne(self.haut, self.pile, espace=0)
        droite.setStretch(1, 1)
        self.haut.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.setLayout(rangee(cote, droite, espace=0, etirer=1))
        self.message = Message(self)
        QShortcut(QKeySequence.StandardKey.Quit, self, activated=self.quitter)
        QShortcut(QKeySequence.StandardKey.Close, self, activated=self.close)

        self.plateau = QSystemTrayIcon(self)
        self.menu = QMenu()
        self.menu.addAction("Ouvrir Mon PC", self.montrer)
        self.menu.addSeparator()
        self.a_pause = self.menu.addAction("Mettre en pause", self.basculer)
        self.a_stop = self.menu.addAction("Tout arrêter", self.tout_arreter)
        self.modes = {}
        self.menu.addSeparator()
        for k, n in (("complet", "Accès complet"), ("confirmation", "Avec mon accord"), ("lecture", "Lecture seule")):
            a = self.modes[k] = self.menu.addAction(n, lambda k=k: self.lien.changer("mode", {"mode": k}))
            a.setCheckable(True)
        self.menu.addSeparator()
        self.menu.addAction("Quitter", self.quitter)
        self.plateau.setContextMenu(self.menu)
        self.plateau.activated.connect(lambda r: self.basculer_fenetre() if r == QSystemTrayIcon.ActivationReason.Trigger else None)

        self.lien.etat.connect(self.etat)
        self.lien.evenement.connect(self.evenement)
        self.lien.connecte.connect(self.connecte)
        self.lien.probleme.connect(lambda t: self.dire(t, True))
        self.horloge = QTimer(self, interval=1000, timeout=self.tic)
        self.frais = QTimer(self, interval=2500, singleShot=True, timeout=lambda: self.lien.demander("etat", ok=self.lien._etat, ko=lambda *_: None))
        self.rafraichir = QTimer(self, interval=60000, timeout=lambda: self.isVisible() and self.lien.en_ligne and self.frais.start())
        self.rafraichir.start()
        self.courante = None
        self.dessiner()
        self.aller("accueil")
        self.connecte(False)
        self.setFocus()
        QTimer.singleShot(0, self.lien.ouvrir)
        app.styleHints().colorSchemeChanged.connect(lambda *_: self.changer_theme(None))

    # ---- apparence
    def dessiner(self):
        gris = not self.lien.en_ligne or self.lien.dernier.get("pause")
        self.logo.setPixmap(theme.logo(34, gris))
        self.plateau.setIcon(theme.icone_logo(gris))

    def changer_theme(self, choix):
        if choix:
            preferences().setValue("theme", choix)
        theme.appliquer(self.app, choix or preferences().value("theme", "systeme"))
        refaire_icones(self)
        for w in self.findChildren(QWidget):
            w.update()

    def dire(self, texte, probleme=False):
        self.message.dire(texte, probleme)

    def copier(self, texte, dit="Copié"):
        QGuiApplication.clipboard().setText(texte)
        self.dire(dit)

    # ---- navigation
    def aller(self, k):
        noms = [p[0] for p in PAGES]
        if k not in noms:
            return
        self.nav.button(noms.index(k)).setChecked(True)
        self.courante = k
        self._afficher()
        if self.lien.en_ligne:
            self.pages[k].montrer()

    def _afficher(self):
        utile = self.lien.en_ligne or self.courante in ("accueil", "reglages")
        self.pile.setCurrentWidget(self.pages[self.courante] if utile else self.hors_ligne)

    def voir_action(self, l):
        if isinstance(l, dict):
            self.aller("activite")
            self.pages["activite"].ouvrir(l)

    def recharger_tout(self):
        self.pages["accueil"].recharger()
        self.pages["activite"].recharger()

    # ---- serveur
    def connecte(self, oui):
        self._afficher()
        for a in (*self.modes.values(), self.a_stop):
            a.setEnabled(oui)
        if not oui:
            self.pages["accueil"].arrete()
            self.voyant.setText("Serveur arrêté")
            self._bouton("Démarrer", "reprendre")
            for i in list(self.demandes):
                self.retirer(i)
            self.plateau.setToolTip("Mon PC : serveur arrêté")
        self.dessiner()

    def _bouton(self, texte, icone):
        self.b_pause.setText(texte)
        self.a_pause.setText(texte)
        self.b_pause.setProperty("icone", icone)
        refaire_icones(self.b_pause.parentWidget())

    def etat(self, e):
        premier = not CATEGORIES
        CATEGORIES.update({c["id"]: c["nom"] for c in e["categories"]})
        for p in self.pages.values():
            p.etat(e)
        nom = "En pause" if e["pause"] else e["modes"].get(e["mode"], {}).get("nom", "Personnalisé")
        self.voyant.setText(nom)
        self.plateau.setToolTip(f"Mon PC : {nom}")
        self._bouton("Reprendre" if e["pause"] else "Mettre en pause", "reprendre" if e["pause"] else "pause")
        for k, a in self.modes.items():
            a.setChecked(k == e["mode"])
        ids = {d["id"] for d in e["accords"]}
        for d in e["accords"]:
            self.ajouter(d)
        for i in [i for i in self.demandes if i not in ids]:
            self.retirer(i)
        self.dessiner()
        if premier or not self.pages["accueil"].modele.lignes:
            self.pages["accueil"].recharger()
            self.pages[self.courante].montrer()

    def evenement(self, evt, d):
        if evt == "accord":
            self.ajouter(d)
        elif evt == "accordFini":
            self.retirer(d["id"])
            if d["reponse"] == "quinze":
                self.frais.start()
        elif evt == "fin" and not self.frais.isActive() and self.isVisible():
            self.frais.start()
        for p in self.pages.values():
            p.evenement(evt, d)

    def ajouter(self, d):
        if d["id"] not in self.demandes:
            w = self.demandes[d["id"]] = Demande(self, d)
            self.zone.addWidget(w)
            self._ranger()
            self.haut.show()
            self.horloge.start()
            self.app.alert(self)

    def retirer(self, i):
        w = self.demandes.pop(i, None)
        if w:
            w.hide()
            self.zone.removeWidget(w)
            w.deleteLater()
            self._ranger()
        if not self.demandes:
            self.haut.hide()
            self.horloge.stop()

    def _ranger(self):
        """Une demande à la fois : la plus ancienne d'abord, les autres suivent."""
        for i, w in enumerate(self.demandes.values()):
            w.autres = len(self.demandes) - 1
            w.setVisible(i == 0)
            w.tic()

    def tic(self):
        for w in self.demandes.values():
            w.tic()

    def basculer(self):
        if not self.lien.en_ligne:
            self.b_pause.setEnabled(False)
            service(self, "start", lambda c, t: (self.b_pause.setEnabled(True), c and self.dire(t.strip() or "Le serveur n'a pas démarré.", True)))
        else:
            self.lien.changer("pause", {"oui": not self.lien.dernier.get("pause")})

    def tout_arreter(self):
        self.lien.changer("toutArreter")
        self.dire("Tout est arrêté, Mon PC est en pause")

    # ---- fenêtre
    def montrer(self):
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()
        self.aller(self.courante)

    def basculer_fenetre(self):
        self.hide() if self.isVisible() and self.isActiveWindow() else self.montrer()

    def closeEvent(self, e):
        preferences().setValue("taille", self.size())
        if preferences().value("garder", True, bool) and QSystemTrayIcon.isSystemTrayAvailable():
            self.plateau.show()
            e.accept()
        else:
            e.accept()
            self.quitter()

    def quitter(self):
        self.plateau.hide()
        QApplication.quit()

