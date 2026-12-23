"""Captures de l'application, sans écran. Usage : apercu.py DOSSIER [sombre|clair] [page…]"""
import sys
import threading
from pathlib import Path

import bac

SORTIE, THEME, VOULUES = Path(sys.argv[1]), (sys.argv[2:3] or ["sombre"])[0], sys.argv[3:]
f, attendre = bac.ouvrir(THEME), bac.attendre
try:
    attendre(.6)
    for nom in VOULUES or ["accueil", "activite", "autorisations", "connexions", "outils", "reglages"]:
        if nom == "accord":
            f.lien.changer("mode", {"mode": "confirmation"})
            attendre(.3)
            threading.Thread(target=lambda: bac.outil("start_process", {"command": "ls -la ~/Projets/exemple && git log --oneline -5"}), daemon=True).start()
            f.aller("accueil")
        elif nom == "petit":
            f.resize(820, 560)
            f.aller("autorisations")
        elif nom == "arret":
            bac.srv.terminate()
            f.aller("accueil")
        else:
            f.aller(nom)
        attendre({"accord": .9, "outils": 1.6, "arret": .9}.get(nom, .45))
        if nom == "activite":
            f.pages["activite"].liste.setCurrentIndex(f.pages["activite"].modele.index(4, 0))
        if nom == "outils":
            f.pages["outils"].ouvrir(f.pages["outils"].groupes[2], True)
        attendre(.15)
        f.grab().save(str(SORTIE / f"{nom}-{THEME}.png"))
        p = f.pages.get(nom)
        if hasattr(p, "corps") and p.verticalScrollBar().maximum() > 0:
            p.widget().grab().save(str(SORTIE / f"{nom}-{THEME}-entier.png"))
finally:
    bac.fermer(f)
