"""Essais de l'application : on clique vraiment sur les boutons et on vérifie l'effet sur le serveur (bac à sable)."""
import threading

import bac
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QPushButton

f, attendre, L = bac.ouvrir(), bac.attendre, Qt.MouseButton.LeftButton
E = lambda: f.lien.dernier
clic = lambda w: QTest.mouseClick(w, L)
texte = lambda r: r["content"][0]["text"]
fait = []


def bouton(racine, t):
    return next(b for b in racine.findChildren(QPushButton) if b.text() == t and b.isVisible())


def verifier(nom, ok):
    assert ok, nom
    fait.append(nom)


try:
    verifier("connexion au serveur", attendre(5, lambda: f.lien.en_ligne and E().get("mode") == "complet"))
    acc, aut, act = f.pages["accueil"], f.pages["autorisations"], f.pages["activite"]
    verifier("dernières actions affichées", attendre(3, lambda: len(acc.modele.lignes) == 6))
    clic(f.b_pause)
    verifier("pause depuis la barre latérale", attendre(3, lambda: E()["pause"]) and f.b_pause.text() == "Reprendre")
    verifier("un outil est refusé en pause", "en pause" in texte(bac.outil("list_directory", {"path": "/tmp"})))
    clic(acc.b_pause)
    verifier("reprise depuis l'accueil", attendre(3, lambda: not E()["pause"]))
    clic(acc.tuiles["lecture"])
    verifier("tuile lecture seule", attendre(3, lambda: E()["mode"] == "lecture") and acc.tuiles["lecture"].isChecked() and not acc.tuiles["complet"].isChecked())
    f.aller("autorisations")
    verifier("commandes bloquées listées", attendre(3, lambda: "sudo" in aut.bloquees))
    clic(aut.segs["terminal"].b["demande"])
    verifier("une autorisation change seule", attendre(3, lambda: E()["mode"] == "perso") and next(c for c in E()["categories"] if c["id"] == "terminal")["valeur"] == "demande")
    aut.nouv.setText("wget")
    QTest.keyClick(aut.nouv, Qt.Key.Key_Return)
    verifier("bloquer une commande", attendre(20, lambda: "wget" in aut.bloquees))

    def demander(cmd):
        r = {}
        t = threading.Thread(target=lambda: r.update(bac.outil("start_process", {"command": cmd})), daemon=True)
        t.start()
        assert attendre(5, lambda: any(d.isVisible() for d in f.demandes.values())), "demande non affichée"
        return r, next(d for d in f.demandes.values() if d.isVisible())
    r, d = demander("echo accord-oui")
    clic(bouton(d, "Autoriser"))
    verifier("autoriser une demande", attendre(8, lambda: r) and "accord-oui" in texte(r) and attendre(2, lambda: not f.demandes and not f.haut.isVisible()))
    r, d = demander("echo accord-non")
    clic(bouton(d, "Refuser"))
    verifier("refuser une demande", attendre(5, lambda: r) and "a refusé" in texte(r))
    r1, d1 = demander("echo premier")
    r2 = {}
    threading.Thread(target=lambda: r2.update(bac.outil("start_process", {"command": "echo second"})), daemon=True).start()
    verifier("une seule demande visible à la fois", attendre(5, lambda: len(f.demandes) == 2) and sum(d.isVisible() for d in f.demandes.values()) == 1)
    clic(bouton(d1, "Autoriser 15 minutes"))
    attendre(5, lambda: r1)
    clic(bouton(next(iter(f.demandes.values())), "Refuser"))
    verifier("autoriser 15 minutes", attendre(5, lambda: r2) and "second" not in texte(r2) and "encore" in texte(bac.outil("start_process", {"command": "echo encore"})))

    f.aller("activite")
    verifier("journal chargé", attendre(3, lambda: len(act.modele.lignes) > 50))
    act.rech.setText("accord-oui")
    verifier("recherche dans l'activité", attendre(3, lambda: len(act.modele.lignes) == 1))
    act.liste.setCurrentIndex(act.modele.index(1, 0))
    verifier("détail d'une action", act.detail.isVisible())
    act.rech.clear()
    clic(act.filtre.b["problemes"])
    verifier("filtre des problèmes", attendre(3, lambda: act.modele.lignes and all(x["ok"] is False for x in act.modele.lignes)))
    clic(act.filtre.b[""])
    attendre(3, lambda: len(act.modele.lignes) > 50)
    n = len(act.modele.lignes)
    bac.outil("list_directory", {"path": "/tmp"})
    verifier("nouvelle action ajoutée en direct", attendre(3, lambda: len(act.modele.lignes) == n + 1) and act.modele.lignes[0]["outil"] == "list_directory")

    f.aller("connexions")
    c = f.pages["connexions"]
    clic(c.b_oeil)
    verifier("clé affichée puis cachée en quittant la page", attendre(3, lambda: c.cle.text() == "cle-exemple") and (f.aller("outils") or "•" in c.cle.text()))
    bac.outil("start_process", {"command": "echo " + "mot " * 200 + "\necho fin"})
    f.aller("connexions")
    verifier("longue commande abrégée dans les conversations", attendre(4, lambda: any(w.text().startswith("echo mot") and w.text().endswith("…") and len(w.text()) <= 80 and w.height() >= w.heightForWidth(w.width())
                                                                                      for w in c.c_sessions.findChildren(QLabel))))
    f.aller("outils")
    o = f.pages["outils"]
    verifier("outils listés", attendre(8, lambda: len(o.groupes) >= 9))
    g = o.groupes[2]
    clic(g["tete"])
    inter = next(w for w in g["dedans"].findChildren(type(f.pages["reglages"].i_accords)) if w.accessibleName() == "kill_process")
    inter.click()
    verifier("désactiver un outil", attendre(3, lambda: "6 sur 7" in g["compte"].text()) and "désactivé" in texte(bac.outil("kill_process", {"pid": 1})))
    f.aller("reglages")
    g = f.pages["reglages"]
    clic(next(b for b in g.findChildren(QPushButton) if b.text() == "Clair"))
    verifier("thème clair", bac.theme.C["fond"] == bac.theme.CLAIR["fond"])
    g.i_connexions.click()
    verifier("réglage enregistré", attendre(3, lambda: E()["reglages"]["notifierConnexions"] is False))
    f.aller("accueil")
    clic(acc.b_stop)
    verifier("tout arrêter", attendre(4, lambda: E()["pause"] and not E()["auxiliaires"]["terminal"]))
    f.aller("activite")
    bac.srv.terminate()
    verifier("serveur arrêté signalé", attendre(5, lambda: not f.lien.en_ligne) and f.pile.currentWidget() is f.hors_ligne and f.b_pause.text() == "Démarrer")
    print(f"{len(fait)} vérifications réussies")
except BaseException:
    print("Réussies avant l'échec :", fait)
    raise
finally:
    bac.fermer(f)
