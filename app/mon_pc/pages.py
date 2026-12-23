"""Les six pages de Mon PC."""
import os
import time
from pathlib import Path

from PySide6.QtCore import QSettings, QTimer, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QButtonGroup, QLineEdit, QMessageBox, QPlainTextEdit, QSizePolicy, QSpinBox, QVBoxLayout, QWidget

from . import theme
from .elements import CATEGORIES, LIGNE, Carte, Choix, Defilant, abrege, Flot, Icone, Interrupteur, ListeActivite, ModeleActivite, Segment, Tuile
from .elements import bouton, colonne, duree, etiquette, heure, il_y_a, image_icone, jour, ligne, pluriel, rangee, statut, trait, vider
from .lien import lancer, service

ACCORD_DISQUES = "/etc/mcp-pc-accord-disques"
MODES = [("complet", "autorisations"), ("confirmation", "main"), ("lecture", "oeil")]
AUTOSTART = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart/mon-pc.desktop"


def preferences():
    return QSettings("mon-pc", "application")


def confirmer(parent, titre, texte, oui):
    b = QMessageBox(parent)
    b.setWindowTitle(titre)
    b.setText(f"<b>{titre}</b>")
    b.setInformativeText(texte)
    o = b.addButton(oui, QMessageBox.ButtonRole.AcceptRole)
    n = b.addButton("Annuler", QMessageBox.ButtonRole.RejectRole)
    b.setDefaultButton(n)
    b.setEscapeButton(n)
    b.exec()
    return b.clickedButton() is o


class Page(Defilant):
    titre = ""

    def __init__(self, f):
        super().__init__()
        self.f, self.lien = f, f.lien
        self.entete = rangee(etiquette(self.titre, "titre"), None)
        self.corps.addLayout(self.entete)
        self.construire()
        self.corps.addStretch(1)

    def construire(self): ...
    def etat(self, e): ...
    def evenement(self, evt, d): ...
    def montrer(self): ...


class Accueil(Page):
    titre = "Accueil"

    def construire(self):
        self.t, self.st = etiquette("Connexion au serveur…", "etat", True), etiquette("", "doux", True)
        self.b_pause = bouton("Mettre en pause", self.f.basculer, "principal", "pause")
        self.b_stop = bouton("Tout arrêter", self.f.tout_arreter, "danger", "stop", "Met en pause et arrête les commandes en cours")
        self.corps.addWidget(Carte(rangee(colonne(self.t, self.st), self.b_stop, self.b_pause, espace=12, etirer=0), marges=(22, 20, 22, 20)))

        self.corps.addSpacing(8)
        self.corps.addWidget(etiquette("Ce que Claude peut faire", "section"))
        self.g, self.tuiles = QButtonGroup(self), {}
        l = rangee(espace=12)
        noms = {"complet": ("Accès complet", "Claude agit sans rien demander."), "confirmation": ("Avec mon accord", "Claude lit librement et demande avant chaque action."),
                "lecture": ("Lecture seule", "Claude regarde, mais ne peut rien changer.")}
        for k, i in MODES:
            t = self.tuiles[k] = Tuile(*noms[k], i)
            t.clicked.connect(lambda _=False, k=k: self.lien.changer("mode", {"mode": k}))
            self.g.addButton(t)
            l.addWidget(t)
        self.corps.addLayout(l)
        self.perso = QWidget()
        self.perso.setLayout(rangee(etiquette("Tu utilises des réglages personnalisés.", "petit"), bouton("Voir le détail", lambda: self.f.aller("autorisations"), "discret"), None, espace=4))
        self.corps.addWidget(self.perso)
        self.perso.hide()

        self.corps.addSpacing(8)
        self.corps.addLayout(rangee(etiquette("Dernières actions", "section"), None, bouton("Tout voir", lambda: self.f.aller("activite"), "discret")))
        self.modele = ModeleActivite(jours=False, maximum=6)
        self.liste = ListeActivite(self.modele, fixe=True)
        self.liste.clicked.connect(lambda i: self.f.voir_action(i.data(LIGNE)))
        self.vide = etiquette("Rien pour le moment. Les actions de Claude s'affichent ici en direct.", "doux", True)
        self.liste.hide()
        self.c_liste = Carte(self.liste, self.vide, marges=(8, 8, 8, 8))
        self.vide.setContentsMargins(12, 14, 12, 14)
        self.corps.addWidget(self.c_liste)

        self.corps.addSpacing(8)
        self.corps.addWidget(etiquette("État", "section"))
        self.sante = Carte()
        self.corps.addWidget(self.sante)
        self.diag, self.vu = {}, None
        self.minuteur = QTimer(self, interval=30000, timeout=self.diagnostiquer)

    def montrer(self):
        self.diagnostiquer()
        self.minuteur.start()

    def diagnostiquer(self):
        if self.lien.en_ligne and self.isVisible():
            self.lien.demander("diagnostic", ok=self._diag, ko=lambda *_: None)

    def _diag(self, d):
        self.diag = d
        self.dessiner_sante()

    def recharger(self):
        self.lien.demander("journal", {"limite": 6}, self._journal)

    def _journal(self, l):
        self.modele.mettre(l)
        self.vide.setVisible(not l)
        self.liste.setVisible(bool(l))

    def evenement(self, evt, d):
        if evt == "fin":
            self._journal([d["ligne"], *self.modele.lignes])

    def arrete(self):
        self.t.setText("Le serveur est arrêté")
        self.st.setText("Claude ne peut rien faire sur ce PC.")
        self.b_pause.setText("Démarrer")
        self._icone("reprendre")
        self.b_stop.hide()
        for t in self.tuiles.values():
            t.setEnabled(False)
        self.diag, self.vu = {}, None
        self.dessiner_sante()

    def _icone(self, n):
        self.b_pause.setProperty("icone", n)
        self.b_pause.setIcon(image_icone(n, "fond"))

    def etat(self, e):
        p = e["pause"]
        actifs = [s for s in e["sessions"] if time.time() * 1000 - s["vu"] < 30 * 60e3]
        self.t.setText("En pause" if p else {"complet": "Claude a accès à ton PC", "confirmation": "Claude demande avant d'agir", "lecture": "Claude peut seulement regarder"}.get(e["mode"], "Claude a un accès personnalisé"))
        n = e["resume"]["total"]
        self.st.setText("Aucune action n'est possible tant que tu n'as pas repris." if p else
                        f"{pluriel(len(actifs), 'conversation active', 'conversations actives') if actifs else 'Aucune conversation active'}  ·  {pluriel(n, 'action')} en 24 heures")
        self.b_pause.setText("Reprendre" if p else "Mettre en pause")
        self._icone("reprendre" if p else "pause")
        self.b_stop.setVisible(not p)
        for k, t in self.tuiles.items():
            t.setEnabled(True)
            self.g.setExclusive(False)
            t.setChecked(k == e["mode"])
            self.g.setExclusive(True)
        self.perso.setVisible(e["mode"] == "perso")
        self.dessiner_sante()

    def dessiner_sante(self):
        e, d = self.lien.dernier if self.lien.en_ligne else {}, self.diag
        if not e:
            points = [("Serveur", "Arrêté", False)]
        else:
            nav = e["navigateur"]["connecte"]
            points = [("Navigateur", "Extension connectée" if nav else "Extension non connectée. Ouvre Helium pour que Claude puisse lire tes pages.", nav)]
            if d:
                points.insert(0, ("Accès depuis Claude", "En ligne, par Tailscale" if d["funnel"] else "Hors ligne : Tailscale Funnel ne répond pas.", d["funnel"]))
                manque = [n for k, n in (("graphique", "la session graphique"), ("capture", "Spectacle (captures)"), ("uinput", "l'accès à la souris et au clavier"), ("pressePapiers", "wl-clipboard"), ("notifications", "notify-send")) if not d[k]]
                points.append(("Écran, souris et clavier", "Prêts" if not manque else "Il manque : " + ", ".join(manque), not manque))
            ouvert = e["disques"] > 0
            points.append(("Disques et partitions", f"Modification autorisée encore {max(1, round(e['disques'] / 60000))} min" if ouvert else "Protégés", not ouvert))
        if points == self.vu:
            return
        self.vu = points
        self.sante.vider()
        for i, (n, t, bon) in enumerate(points):
            if i:
                self.sante.corps.addWidget(trait())
            w = QWidget()
            w.setLayout(rangee(Icone("ok" if bon else "alerte", 18, "texte" if bon else "rouge"), etiquette(n, "nom"), None, etiquette(t, "doux" if bon else "probleme"), espace=12, marges=(0, 11, 0, 11)))
            self.sante.corps.addWidget(w)


class Activite(QWidget):
    """Journal complet : recherche, filtre et détail de l'action choisie."""
    def __init__(self, f):
        super().__init__()
        self.f, self.lien, self.fini, self.charge = f, f.lien, False, False
        self.rech = QLineEdit(placeholderText="Chercher une commande, un fichier…", clearButtonEnabled=True)
        self.rech.setObjectName("recherche")
        self.rech.setAccessibleName("Chercher dans l'activité")
        ic = Icone("chercher", 16)
        ic.setParent(self.rech)
        ic.move(11, 10)
        self.cat = Choix()
        self.cat.setAccessibleName("Type d'action")
        self.cat.addItem("Toutes les actions", "")
        self.filtre = Segment([("", "Tout"), ("problemes", "Problèmes")], "", "Afficher")
        self.modele = ModeleActivite()
        self.liste = ListeActivite(self.modele)
        self.vide = etiquette("Aucune action ne correspond.", "doux")
        self.vide.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail = Carte(espace=10, marges=(20, 16, 20, 18))
        self.detail.hide()
        self.setLayout(colonne(etiquette("Activité", "titre"), rangee(self.rech, self.cat, self.filtre, etirer=0), self.liste, self.vide, self.detail, espace=14, marges=(32, 28, 32, 24)))
        self.layout().setStretch(2, 1)
        self.layout().setStretch(3, 1)
        self.valeur_filtre = ""
        self.attente = QTimer(self, interval=220, singleShot=True, timeout=self.recharger)
        self.rech.textChanged.connect(lambda _: self.attente.start())
        self.cat.currentIndexChanged.connect(lambda _: self.recharger())
        self.filtre.choisi.connect(self._filtrer)
        self.liste.selectionModel().currentChanged.connect(lambda i, _: self.montrer_detail(i.data(LIGNE)))
        self.liste.verticalScrollBar().valueChanged.connect(self._bas)

    def _filtrer(self, v):
        self.valeur_filtre = v
        self.recharger()

    def montrer(self):
        self.recharger()

    def etat(self, e):
        if self.cat.count() == 1:
            self.cat.blockSignals(True)
            for c in e["categories"]:
                self.cat.addItem(c["nom"], c["id"])
            self.cat.blockSignals(False)

    def criteres(self, **k):
        return {"limite": 200, "recherche": self.rech.text().strip(), "categorie": self.cat.currentData() or None, "etat": self.valeur_filtre or None, **k}

    def recharger(self):
        self.lien.demander("journal", self.criteres(), self._recu, lambda *_: None)

    def _recu(self, l):
        self.fini = len(l) < 200
        self.modele.mettre(l)
        self.liste.setVisible(bool(l))
        self.vide.setVisible(not l)
        self.vide.setText("Aucune action ne correspond." if self.rech.text() or self.cat.currentData() or self.valeur_filtre else "Rien pour le moment. Les actions de Claude s'affichent ici en direct.")
        self.detail.hide()

    def _bas(self, v):
        if v < self.liste.verticalScrollBar().maximum() - 200 or self.fini or self.charge or not self.modele.lignes:
            return
        self.charge = True

        def suite(l):
            self.charge, self.fini = False, len(l) < 200
            if l:
                y = self.liste.verticalScrollBar().value()
                self.modele.completer(l)
                self.liste.verticalScrollBar().setValue(y)
        self.lien.demander("journal", self.criteres(avant=self.modele.lignes[-1]["n"]), suite, lambda *_: setattr(self, "charge", False))

    def evenement(self, evt, d):
        if evt != "fin" or not self.isVisible():
            return
        l, c = d["ligne"], self.criteres()
        if (c["categorie"] and l.get("cat") != c["categorie"]) or (c["etat"] and l.get("ok") is not False) or c["recherche"].lower() not in f"{l['quoi']} {l.get('outil')} {l.get('client')} {l.get('erreur', '')}".lower():
            return
        self.modele.ajouter(l)
        self.liste.show()
        self.vide.hide()

    def montrer_detail(self, l):
        if not isinstance(l, dict):
            return self.detail.hide()
        self.detail.vider()
        q = QPlainTextEdit(l["quoi"])
        q.setReadOnly(True)
        q.setFont(theme.police_code(13))
        q.setAccessibleName("Action")
        q.setFixedHeight(min(150, 50 + 18 * (len(l["quoi"]) // 90 + l["quoi"].count("\n"))))
        titre = statut(l) or "Réussi"
        t = colonne(rangee(etiquette(titre, "probleme" if l.get("ok") is False else "nom"), etiquette(f"{jour(l['t'])} à {heure(l['t'])}", "doux"), None,
                           bouton("Copier", lambda: self.f.copier(l["quoi"]), "discret", "copier"), bouton("", self._fermer, "discret", "fermer", "Fermer le détail"), espace=10), q, espace=8)
        self.detail.corps.addLayout(t)
        if l.get("erreur"):
            self.detail.corps.addWidget(etiquette(l["erreur"], "doux", True, True))
        infos = [CATEGORIES.get(l.get("cat")), l.get("client"), f"Outil {l['outil']}" if l.get("outil") else None, f"Durée {duree(l['ms'])}" if "ms" in l else None,
                 {"oui": "Accord donné", "quinze": "Accord donné pour 15 minutes"}.get(l.get("accord"))]
        self.detail.corps.addWidget(etiquette("  ·  ".join(x for x in infos if x), "petit", True))
        self.detail.show()

    def _fermer(self):
        self.detail.hide()
        self.liste.clearSelection()
        self.liste.setCurrentIndex(self.modele.index(-1, 0))

    def ouvrir(self, l):
        self.rech.clear()
        self.cat.setCurrentIndex(0)
        self.filtre.mettre("")
        self.valeur_filtre = ""

        def fini(r):
            self._recu(r)
            for i, x in enumerate(self.modele.vue):
                if isinstance(x, dict) and x["n"] == l["n"]:
                    self.liste.setCurrentIndex(self.modele.index(i, 0))
                    self.liste.scrollTo(self.modele.index(i, 0))
                    self.montrer_detail(x)
        self.lien.demander("journal", self.criteres(), fini)


class Autorisations(Page):
    titre = "Autorisations"

    def construire(self):
        self.mode = Segment([("complet", "Accès complet"), ("confirmation", "Avec mon accord"), ("lecture", "Lecture seule")], None, "Mode")
        self.mode.choisi.connect(lambda k: self.lien.changer("mode", {"mode": k}))
        self.aide = etiquette("", "doux", True)
        self.corps.addLayout(rangee(self.mode, None))
        self.corps.addWidget(self.aide)
        self.cartes, self.segs, self.passes = Carte(), {}, {}
        self.corps.addWidget(self.cartes)
        self.corps.addWidget(etiquette("Si le terminal est autorisé, Claude peut techniquement faire presque tout le reste par une commande. Pour un vrai blocage, règle aussi le terminal sur « Demander » ou « Bloqué ».", "petit", True))

        self.corps.addSpacing(8)
        self.corps.addWidget(etiquette("Disques et partitions", "section"))
        self.d_txt = etiquette("", "petit", True)
        self.d_b = bouton("Autoriser 15 minutes", self.disques, icone="disque")
        self.corps.addWidget(Carte(rangee(colonne(etiquette("Formater ou modifier un disque", "nom"), self.d_txt, espace=2), self.d_b, espace=14, marges=(0, 12, 0, 12), etirer=0)))

        self.corps.addSpacing(8)
        self.corps.addWidget(etiquette("Commandes toujours bloquées", "section"))
        self.corps.addWidget(etiquette("Le terminal refuse ces commandes, même en accès complet.", "doux", True))
        self.flot = Flot()
        w = QWidget()
        w.setLayout(self.flot)
        self.nouv = QLineEdit(placeholderText="Ajouter une commande, par exemple : reboot")
        self.nouv.setAccessibleName("Commande à bloquer")
        self.nouv.returnPressed.connect(self.ajouter)
        self.corps.addWidget(Carte(w, rangee(self.nouv, bouton("Bloquer", self.ajouter, icone="interdit"), etirer=0), espace=14, marges=(20, 18, 20, 18)))
        self.bloquees, self.ouvert = [], False

    def montrer(self):
        self.lien.demander("terminal", ok=self._terminal, ko=lambda *_: None)

    def etat(self, e):
        if not self.segs:
            for i, c in enumerate(e["categories"]):
                if i:
                    self.cartes.corps.addWidget(trait())
                s = self.segs[c["id"]] = Segment([("autorise", "Autorisé"), ("demande", "Demander"), ("bloque", "Bloqué")], c["valeur"], c["nom"])
                s.choisi.connect(lambda v, k=c["id"]: self.lien.changer("categorie", {"id": k, "valeur": v}))
                self.cartes.corps.addWidget(ligne(c["nom"], c["aide"], s, icone=c["id"]))
        self.mode.mettre(e["mode"])
        self.aide.setText(e["modes"][e["mode"]]["aide"] if e["mode"] in e["modes"] else "Réglage personnalisé.")
        for c in e["categories"]:
            self.segs[c["id"]].mettre(c["valeur"])
            self.segs[c["id"]].b["demande"].setText(f"Demander ({max(1, round(c['passe'] / 60000))} min libres)" if c["passe"] and c["valeur"] == "demande" else "Demander")
        self.ouvert = e["disques"] > 0
        self.d_txt.setText(f"Autorisé encore {max(1, round(e['disques'] / 60000))} minutes." if self.ouvert else "Bloqué. Ton mot de passe sera demandé pour l'autoriser pendant 15 minutes.")
        self.d_b.setText("Bloquer de nouveau" if self.ouvert else "Autoriser 15 minutes")

    def disques(self):
        def fini(code, _t):
            self.f.dire({0: "Disques de nouveau protégés" if ferme else "Disques modifiables pendant 15 minutes", 126: "Annulé"}.get(code, "Le changement n'a pas pu être fait."), code not in (0, 126))
            self.lien.changer("etat")
        ferme = self.ouvert
        lancer(self, "pkexec", ["rm", "-f", ACCORD_DISQUES] if ferme else ["touch", ACCORD_DISQUES], fini)

    def _terminal(self, t):
        self.bloquees = t["bloquees"]
        vider(self.flot)
        for c in sorted(self.bloquees):
            self.flot.addWidget(bouton(c, lambda c=c: self.retirer(c), "puce", "fermer", "Ne plus bloquer"))
        if not self.bloquees:
            self.flot.addWidget(etiquette("Aucune commande bloquée.", "doux"))
        self.flot.invalidate()

    def _envoyer(self, l, texte):
        self.lien.demander("definirTerminal", {"cle": "bloquees", "valeur": l}, lambda t: (self._terminal(t), self.f.dire(texte)))

    def ajouter(self):
        c = self.nouv.text().strip()
        if c and c not in self.bloquees:
            self.nouv.clear()
            self._envoyer([*self.bloquees, c], f"« {c} » est bloquée")

    def retirer(self, c):
        if confirmer(self, f"Ne plus bloquer « {c} » ?", "Claude pourra lancer cette commande dans le terminal, selon les autorisations ci-dessus.", "Ne plus bloquer"):
            self._envoyer([x for x in self.bloquees if x != c], f"« {c} » n'est plus bloquée")


class Connexions(Page):
    titre = "Connexions"

    def construire(self):
        self.corps.addWidget(etiquette("Pour relier Claude : dans Claude, ouvre Paramètres, puis Connecteurs, ajoute un connecteur personnalisé avec cette adresse, et colle la clé quand elle est demandée.", "doux", True))
        self.adr, self.cle = QLineEdit(readOnly=True), QLineEdit("•" * 24, readOnly=True)
        self.adr.setAccessibleName("Adresse du connecteur")
        self.cle.setAccessibleName("Clé d'accès")
        self.visible = False
        self.b_oeil = bouton("", self.voir, icone="oeil", aide="Afficher la clé")
        self.corps.addWidget(Carte(
            colonne(etiquette("Adresse", "nom"), rangee(self.adr, bouton("Copier", lambda: self.f.copier(self.adr.text()), icone="copier"), etirer=0), espace=6),
            colonne(etiquette("Clé d'accès", "nom"), rangee(self.cle, self.b_oeil, bouton("Copier", self.copier_cle, icone="copier"), bouton("Changer", self.changer_cle, icone="actualiser"), etirer=0), espace=6),
            espace=16, marges=(20, 18, 20, 20)))
        self.corps.addSpacing(8)
        self.b_tout = bouton("Tout déconnecter", lambda: self.revoquer("*", "tous les appareils"), "danger")
        self.corps.addLayout(rangee(etiquette("Accès autorisés", "section"), None, self.b_tout))
        self.c_clients = Carte()
        self.corps.addWidget(self.c_clients)
        self.corps.addSpacing(8)
        self.corps.addWidget(etiquette("Conversations des dernières 24 heures", "section"))
        self.c_sessions = Carte()
        self.corps.addWidget(self.c_sessions)

    def cacher(self):
        self.visible = False
        self.cle.setText("•" * 24)
        self.b_oeil.setProperty("icone", "oeil")
        self.b_oeil.setIcon(image_icone("oeil"))

    def voir(self):
        if self.visible:
            return self.cacher()

        def ok(c):
            self.visible = True
            self.cle.setText(c)
            self.b_oeil.setProperty("icone", "oeil_ferme")
            self.b_oeil.setIcon(image_icone("oeil_ferme"))
            QTimer.singleShot(30000, self.cacher)
        self.lien.demander("cle", ok=ok)

    def hideEvent(self, e):
        self.cacher()
        super().hideEvent(e)

    def copier_cle(self):
        def ok(c):
            self.f.copier(c, "Clé copiée, effacée du presse-papiers dans 1 minute")
            QTimer.singleShot(60000, lambda: QGuiApplication.clipboard().clear() if QGuiApplication.clipboard().text() == c else None)
        self.lien.demander("cle", ok=ok)

    def changer_cle(self):
        if confirmer(self, "Changer la clé d'accès ?", "L'ancienne clé ne fonctionnera plus pour une nouvelle connexion. Les accès déjà autorisés restent valables : déconnecte-les en dessous si besoin.", "Changer la clé"):
            self.lien.demander("nouvelleCle", ok=lambda _: (self.cacher(), self.f.dire("Nouvelle clé créée")))

    def revoquer(self, i, nom):
        if confirmer(self, f"Déconnecter {nom} ?", "Claude n'aura plus accès à ce PC par cette connexion. Il faudra la clé pour la rétablir.", "Déconnecter"):
            self.lien.changer("revoquer", {"id": i})
            self.f.dire("Accès retiré")

    def etat(self, e):
        self.adr.setText(e["adresse"].rstrip("/") + "/mcp" if e["adresse"] else "")
        self.c_clients.vider()
        self.b_tout.setVisible(len(e["clients"]) > 1)
        for i, c in enumerate(e["clients"]):
            if i:
                self.c_clients.corps.addWidget(trait())
            quand = f"Autorisé le {jour(c['autorise'] or c['cree']).lower()}. " if c["autorise"] or c["cree"] else ""
            self.c_clients.corps.addWidget(ligne(c["nom"], f"{quand}Utilisé {il_y_a(c['vu'])}." if c["vu"] else quand.strip() or "Pas encore utilisé.",
                                                 bouton("Déconnecter", lambda c=c: self.revoquer(c["id"], c["nom"]), aide=c["nom"]), icone="cle"))
        if not e["clients"]:
            self.c_clients.corps.addWidget(ligne("Aucun accès autorisé", "Claude ne peut pas encore se connecter à ce PC."))
        self.c_sessions.vider()
        for i, s in enumerate(e["sessions"][:12]):
            if i:
                self.c_sessions.corps.addWidget(trait())
            self.c_sessions.corps.addWidget(ligne(s["nom"], abrege(s.get("derniere") or "") or "Aucune action pour le moment", etiquette(f"{pluriel(s['appels'], 'action')}, {il_y_a(s['vu'])}", "doux")))
        if not e["sessions"]:
            self.c_sessions.corps.addWidget(ligne("Aucune conversation", "Elles apparaissent dès que Claude utilise ce PC."))


class Outils(Page):
    titre = "Outils"

    def construire(self):
        self.corps.addWidget(etiquette("Un outil désactivé disparaît pour Claude à sa prochaine conversation, et ne répond plus dès maintenant.", "doux", True))
        self.rech = QLineEdit(placeholderText="Chercher un outil…", clearButtonEnabled=True)
        self.rech.setObjectName("recherche")
        self.rech.setAccessibleName("Chercher un outil")
        ic = Icone("chercher", 16)
        ic.setParent(self.rech)
        ic.move(11, 10)
        self.rech.textChanged.connect(self.filtrer)
        self.corps.addWidget(self.rech)
        self.zone = QVBoxLayout()
        self.zone.setSpacing(10)
        self.corps.addLayout(self.zone)
        self.groupes = []
        self.ouverts, self.recus = set(), None

    def montrer(self):
        self.lien.demander("outils", ok=self._recu, ko=lambda *_: None)

    def _recu(self, outils):
        if outils == self.recus:  # rien de neuf : ne pas reconstruire sous la souris
            return
        self.recus = outils
        vider(self.zone)
        self.groupes = []
        for k, nom in [*CATEGORIES.items(), (None, "Diagnostic")]:
            l = [o for o in outils if o["cat"] == k]
            if not l:
                continue
            tete = bouton("", nom="repli")
            tete.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            tete.setMinimumHeight(44)
            compte, fleche = etiquette("", "petit"), Icone("droite", 18)
            for w in (compte,):
                w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            nom_l = etiquette(nom, "nom")
            nom_l.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            tete.setLayout(rangee(Icone(k or "autre"), nom_l, None, compte, fleche, espace=12, marges=(10, 0, 10, 0)))
            tete.setAccessibleName(nom)
            dedans, rangs = QWidget(), []
            dl = colonne(espace=0, marges=(14, 0, 12, 4))
            for o in l:
                i = Interrupteur(o["actif"]) if k else None
                aide = o["aide"].split(". ")[0].split("\n")[0].rstrip(".:") + "."
                r = ligne(o["nom"], aide[:200], *([i] if i else []))
                if i:
                    i.setAccessibleName(o["nom"])
                    i.clicked.connect(lambda v, o=o: self.regler(o, v))
                b = QWidget()
                b.setLayout(colonne(trait(), r, espace=0))
                dl.addWidget(b)
                rangs.append((f"{o['nom']} {aide}".lower(), b))
            dedans.setLayout(dl)
            g = dict(cle=k, tete=tete, dedans=dedans, rangs=rangs, fleche=fleche, compte=compte, outils=l, carte=Carte(tete, dedans, marges=(6, 6, 6, 6)))
            tete.clicked.connect(lambda _=False, g=g: self.ouvrir(g, not g["dedans"].isVisible()))
            self.groupes.append(g)
            self.zone.addWidget(g["carte"])
            self.ouvrir(g, k in self.ouverts)
            self.compter(g)
        self.filtrer(self.rech.text())

    def ouvrir(self, g, oui, retenir=True):
        g["dedans"].setVisible(oui)
        g["fleche"].changer("bas" if oui else "droite")
        if retenir:
            (self.ouverts.add if oui else self.ouverts.discard)(g["cle"])

    def compter(self, g):
        n, a = len(g["outils"]), sum(o["actif"] for o in g["outils"])
        g["compte"].setText(pluriel(n, "outil") if a == n else f"{a} sur {n} actifs")

    def regler(self, o, v):
        def ok(_):
            o["actif"] = v
            for g in self.groupes:
                self.compter(g)
            self.f.dire(f"{o['nom']} {'activé' if v else 'désactivé'}")

        def rate(t):  # remettre l'interrupteur dans son vrai état
            self.recus = None
            self.f.dire(t, True)
            self.montrer()
        self.lien.demander("outil", {"nom": o["nom"], "actif": v}, ok, rate)

    def filtrer(self, q):
        q = q.strip().lower()
        for g in self.groupes:
            n = 0
            for t, b in g["rangs"]:
                b.setVisible(q in t)
                n += q in t
            g["carte"].setVisible(n > 0)
            self.ouvrir(g, True if q else g["cle"] in self.ouverts, False)


class Reglages(Page):
    titre = "Réglages"

    def construire(self):
        p = preferences()
        self.corps.addWidget(etiquette("Apparence", "section"))
        th = Segment([("systeme", "Système"), ("clair", "Clair"), ("sombre", "Sombre")], p.value("theme", "systeme"), "Thème")
        th.choisi.connect(self.f.changer_theme)
        self.corps.addWidget(Carte(ligne("Thème", "« Système » suit le thème de KDE.", th)))

        self.corps.addSpacing(8)
        self.corps.addWidget(etiquette("Démarrage", "section"))
        self.i_serveur = Interrupteur(True, self.demarrage_serveur)
        self.i_icone = Interrupteur(AUTOSTART.exists(), self.demarrage_icone)
        self.i_garder = Interrupteur(p.value("garder", True, bool), lambda v: p.setValue("garder", v))
        self.corps.addWidget(Carte(ligne("Lancer le serveur avec la session", "Claude peut joindre ton PC dès que tu ouvres ta session.", self.i_serveur), trait(),
                                   ligne("Afficher l'icône au démarrage", "Mon PC s'ouvre discrètement près de l'horloge. Utile pour mettre en pause d'un clic, sinon facultatif.", self.i_icone), trait(),
                                   ligne("Garder l'icône quand je ferme la fenêtre", "La fenêtre se ferme, l'icône reste près de l'horloge.", self.i_garder)))

        self.corps.addSpacing(8)
        self.corps.addWidget(etiquette("Demandes d'accord et notifications", "section"))
        self.i_accords = Interrupteur(True, lambda v: self.regler("notifierAccords", v))
        self.i_connexions = Interrupteur(True, lambda v: self.regler("notifierConnexions", v))
        self.delai = QSpinBox(minimum=15, maximum=600, singleStep=15, suffix=" s")
        self.delai.setAccessibleName("Temps pour répondre")
        self.delai.setFixedWidth(100)
        self.delai.editingFinished.connect(lambda: self.regler("delaiAccord", self.delai.value()))
        self.corps.addWidget(Carte(ligne("Demander par notification", "Si c'est coupé, les demandes ne s'affichent que dans cette fenêtre.", self.i_accords), trait(),
                                   ligne("Temps pour répondre", "Sans réponse, l'action est refusée.", self.delai), trait(),
                                   ligne("Prévenir des nouvelles connexions", "Une notification quand un accès est autorisé, ou quand une clé fausse est essayée.", self.i_connexions)))

        self.corps.addSpacing(8)
        self.corps.addWidget(etiquette("Vie privée", "section"))
        self.jours = QSpinBox(minimum=1, maximum=365, suffix=" jours")
        self.jours.setAccessibleName("Garder l'activité")
        self.jours.setFixedWidth(110)
        self.jours.editingFinished.connect(lambda: self.regler("journalJours", self.jours.value()))
        self.i_tele = Interrupteur(False, lambda v: self.lien.demander("definirTerminal", {"cle": "telemetrie", "valeur": v}, lambda t: self.i_tele.setChecked(t["telemetrie"]), lambda t: (self.i_tele.setChecked(not v), self.f.dire(t, True))))
        self.corps.addWidget(Carte(ligne("Garder l'activité", "Le journal reste sur ce PC. Il ne contient ni le contenu des fichiers, ni les textes saisis, ni les mots de passe reconnus.", self.jours), trait(),
                                   ligne("Effacer l'activité", "Supprime tout le journal.", bouton("Effacer", self.effacer, "danger", "corbeille")), trait(),
                                   ligne("Statistiques envoyées à Desktop Commander", "Le programme qui gère les fichiers et le terminal peut envoyer des statistiques d'utilisation à son éditeur.", self.i_tele)))

        self.corps.addSpacing(8)
        self.corps.addWidget(etiquette("Entretien", "section"))
        self.version = etiquette("", "petit", True)
        self.corps.addWidget(Carte(ligne("Redémarrer le serveur", "Les conversations reprennent ensuite. Les commandes en cours s'arrêtent.", bouton("Redémarrer", self.redemarrer, icone="actualiser")), trait(),
                                   ligne("Messages techniques du serveur", "Pour comprendre une panne.", bouton("Afficher", self.messages)), trait(),
                                   colonne(self.version, marges=(0, 12, 0, 12))))
        self.sortie = QPlainTextEdit(readOnly=True)
        self.sortie.setFont(theme.police_code(12))
        self.sortie.setAccessibleName("Messages techniques")
        self.sortie.setFixedHeight(260)
        self.sortie.hide()
        self.corps.addWidget(self.sortie)

    def montrer(self):
        lancer(self, "systemctl", ["--user", "is-enabled", "mcp-pc.service"], lambda c, _: self.i_serveur.setChecked(c == 0))
        self.lien.demander("terminal", ok=lambda t: self.i_tele.setChecked(t["telemetrie"]), ko=lambda *_: None)

    def etat(self, e):
        r = e["reglages"]
        self.i_accords.setChecked(r["notifierAccords"])
        self.i_connexions.setChecked(r["notifierConnexions"])
        for s, k in ((self.delai, "delaiAccord"), (self.jours, "journalJours")):
            if not s.hasFocus():
                s.setValue(r[k])
        self.version.setText(f"Mon PC {e['version']}, serveur démarré {il_y_a(e['depuis'])}, {round(e['memoire'] / 1e6)} Mo de mémoire.")

    def regler(self, k, v):
        if self.lien.dernier.get("reglages", {}).get(k) != v:
            self.lien.demander("reglage", {"cle": k, "valeur": v})

    def demarrage_serveur(self, v):
        service(self, "enable" if v else "disable", lambda c, t: (self.f.dire(t.strip() or "Le réglage n'a pas pu être changé.", True), self.i_serveur.setChecked(not v)) if c else None)

    def demarrage_icone(self, v):
        try:
            if v:
                AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
                AUTOSTART.write_text(f"[Desktop Entry]\nType=Application\nName=Mon PC\nIcon=mon-pc\nExec={Path.home()}/.local/bin/mon-pc --discret\nX-KDE-autostart-phase=2\n")
            else:
                AUTOSTART.unlink(missing_ok=True)
        except OSError as x:
            self.i_icone.setChecked(not v)
            self.f.dire(f"Impossible de changer ce réglage : {x.strerror}", True)

    def effacer(self):
        if confirmer(self, "Effacer toute l'activité ?", "Le journal des actions de Claude sera supprimé de ce PC. C'est définitif.", "Effacer"):
            self.lien.demander("viderJournal", ok=lambda _: (self.f.recharger_tout(), self.f.dire("Activité effacée")))

    def redemarrer(self):
        if not self.lien.dernier.get("enCours") or confirmer(self, "Redémarrer pendant une action ?", "Claude est en train de faire quelque chose. Cette action sera coupée.", "Redémarrer"):
            service(self, "restart", lambda c, t: self.f.dire("Serveur redémarré" if not c else t.strip() or "Échec du redémarrage", bool(c)))

    def messages(self):
        def fini(_c, t):
            self.sortie.setPlainText(t.strip() or "Aucun message.")
            self.sortie.show()
            QTimer.singleShot(50, lambda: (self.sortie.verticalScrollBar().setValue(self.sortie.verticalScrollBar().maximum()), self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())))
        lancer(self, "journalctl", ["--user", "-u", "mcp-pc.service", "-n", "200", "--no-pager", "-o", "short", "--grep", "^(?!.*supergateway)"], fini)


class HorsLigne(QWidget):
    """Affichée à la place des pages qui ont besoin du serveur quand il est arrêté."""
    def __init__(self, f):
        super().__init__()
        t, a = etiquette("Le serveur est arrêté", "etat"), etiquette("Démarre-le pour voir cette page. Claude pourra de nouveau joindre ton PC.", "doux")
        self.setLayout(colonne(None, *(rangee(None, w, None) for w in (Icone("stop", 34), t, a, bouton("Démarrer", f.basculer, "principal", "reprendre"))), None, espace=12))


PAGES = [("accueil", "Accueil", Accueil), ("activite", "Activité", Activite), ("autorisations", "Autorisations", Autorisations), ("connexions", "Connexions", Connexions), ("outils", "Outils", Outils), ("reglages", "Réglages", Reglages)]
