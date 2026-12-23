"""Apparence de Mon PC : neutre, claire ou sombre. La couleur est réservée au logo, le rouge aux problèmes."""
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

LOGO = Path(__file__).with_name("logo.svg")
SOMBRE = dict(fond="#0e0e10", cote="#121214", carte="#17171a", bord="#26262b", champ="#1f1f24", survol="#26262c", choisi="#303037",
              texte="#ececec", doux="#9c9ca5", tres_doux="#85858e", rouge="#ff7075", fond_rouge="#2b1a1c")
CLAIR = dict(fond="#f6f6f7", cote="#fbfbfc", carte="#ffffff", bord="#e3e3e7", champ="#f0f0f2", survol="#e9e9ec", choisi="#e0e0e5",
             texte="#17171a", doux="#5d5d66", tres_doux="#6d6d76", rouge="#c0282d", fond_rouge="#fdeeee")
C = dict(SOMBRE)

ICONES = {k: chr(v) for k, v in dict(
    accueil=0xF02DC, activite=0xF02DA, autorisations=0xF0565, connexions=0xF0339, outils=0xF1064, reglages=0xF0493,
    pause=0xF03E4, reprendre=0xF040A, stop=0xF04DB, ok=0xF012C, alerte=0xF0026, fermer=0xF0156, copier=0xF018F, oeil=0xF0208, oeil_ferme=0xF0209,
    cle=0xF0306, actualiser=0xF0450, chercher=0xF0349, disque=0xF02CA, attente=0xF051F, bas=0xF0140, droite=0xF0142, plus=0xF0415, corbeille=0xF01B4, interdit=0xF073A, libre=0xF05E0, main=0xF0E47,
    lecture=0xF0214, ecriture=0xF03EB, terminal=0xF018D, ecran=0xF0379, controle=0xF037D, web_lecture=0xF059F, web_action=0xF0CFE, applications=0xF14DE, artcraft=0xF03D8, serveur=0xF062E, autre=0xF0565,
).items()}


def police_icones(px):
    f = QFont("JetBrainsMono Nerd Font")
    f.setPixelSize(px)
    return f


def police_code(px=13):
    f = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    f.setFamilies(["JetBrainsMono Nerd Font", f.family()])
    f.setPixelSize(px)
    return f


def couleur(nom):
    return QColor(C[nom])


def systeme_sombre():
    return QApplication.styleHints().colorScheme() != Qt.ColorScheme.Light


def appliquer(app, choix="systeme"):
    sombre = systeme_sombre() if choix == "systeme" else choix == "sombre"
    C.clear()
    C.update(SOMBRE if sombre else CLAIR)
    app.setStyleSheet(QSS.replace("{", "{{").replace("}", "}}").replace("<<", "{").replace(">>", "}").format(**C))


def logo(taille, attenue=False):
    """Logo net à toutes les tailles. Atténué (gris) quand Mon PC est en pause ou arrêté."""
    pm = QPixmap(taille, taille)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    d = LOGO.read_text()
    if attenue:
        d = d.replace("#2F6BFF", "#8a8a93")
    QSvgRenderer(d.encode()).render(p, QRectF(0, 0, taille, taille))
    p.end()
    return pm


def icone_logo(attenue=False):
    i = QIcon()
    for t in (16, 22, 24, 32, 48, 64, 128, 256):
        i.addPixmap(logo(t, attenue))
    return i


QSS = """
* { color: <<texte>>; font-size: 14px; }
QWidget#racine, QDialog { background: <<fond>>; }
QFrame#cote { background: <<cote>>; border: none; border-right: 1px solid <<bord>>; }
QFrame#carte { background: <<carte>>; border: 1px solid <<bord>>; border-radius: 14px; }
QFrame#demande { background: <<carte>>; border: 1px solid <<tres_doux>>; border-radius: 14px; }
QFrame#trait { background: <<bord>>; border: none; min-height: 1px; max-height: 1px; }
QLabel { background: transparent; }
QLabel#marque { font-size: 17px; font-weight: 700; }
QLabel#titre { font-size: 26px; font-weight: 700; }
QLabel#etat { font-size: 22px; font-weight: 700; }
QLabel#section { font-size: 16px; font-weight: 600; }
QLabel#nom { font-weight: 600; }
QLabel#doux { color: <<doux>>; }
QLabel#petit { color: <<doux>>; font-size: 13px; }
QLabel#probleme { color: <<rouge>>; }
QToolTip { background: <<carte>>; color: <<texte>>; border: 1px solid <<bord>>; padding: 6px; }

QPushButton { background: <<champ>>; border: 1px solid <<bord>>; border-radius: 9px; padding: 9px 16px; }
QPushButton:hover { background: <<survol>>; }
QPushButton:pressed { background: <<choisi>>; }
QPushButton:focus { border-color: <<doux>>; }
QPushButton:disabled { color: <<tres_doux>>; }
QPushButton#principal { background: <<texte>>; color: <<fond>>; border-color: <<texte>>; font-weight: 600; }
QPushButton#principal:hover { background: <<doux>>; border-color: <<doux>>; }
QPushButton#principal:focus { border: 2px solid <<doux>>; padding: 8px 15px; }
QPushButton#discret { background: transparent; border-color: transparent; color: <<doux>>; }
QPushButton#discret:hover { background: <<survol>>; color: <<texte>>; }
QPushButton#discret:focus { border-color: <<doux>>; }
QPushButton#danger { background: transparent; border-color: <<bord>>; color: <<rouge>>; }
QPushButton#danger:hover { background: <<fond_rouge>>; border-color: <<rouge>>; }
QPushButton#danger:focus { border-color: <<rouge>>; }
QPushButton#nav { text-align: left; background: transparent; border: 1px solid transparent; border-radius: 10px; padding: 0; min-height: 40px; }
QPushButton#nav:hover { background: <<survol>>; }
QPushButton#nav:checked { background: <<choisi>>; }
QPushButton#nav:focus { border-color: <<doux>>; }
QFrame#segment { background: <<champ>>; border: 1px solid <<bord>>; border-radius: 10px; }
QPushButton#seg { background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 6px 13px; color: <<doux>>; }
QPushButton#seg:hover { color: <<texte>>; background: <<survol>>; }
QPushButton#seg:checked { background: <<texte>>; color: <<fond>>; font-weight: 600; }
QPushButton#seg:focus { border-color: <<doux>>; }
QPushButton#tuile { text-align: left; background: <<carte>>; border: 1px solid <<bord>>; border-radius: 14px; padding: 0; }
QPushButton#tuile:hover { background: <<survol>>; }
QPushButton#tuile:checked { border: 2px solid <<texte>>; }
QPushButton#tuile:focus { border-color: <<doux>>; }
QPushButton#icone { padding: 9px 11px; }
QPushButton#puce { background: <<champ>>; border: 1px solid <<bord>>; border-radius: 8px; padding: 5px 10px; font-size: 13px; }
QPushButton#puce:hover { background: <<survol>>; }
QPushButton#repli { text-align: left; background: transparent; border: 1px solid transparent; border-radius: 10px; padding: 10px; font-weight: 600; }
QPushButton#repli:hover { background: <<survol>>; }
QPushButton#repli:focus { border-color: <<doux>>; }

QLineEdit, QComboBox, QSpinBox { background: <<champ>>; border: 1px solid <<bord>>; border-radius: 9px; padding: 8px 12px; selection-background-color: <<doux>>; selection-color: <<fond>>; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: <<doux>>; }
QLineEdit#recherche { padding-left: 36px; }
QComboBox { padding-right: 30px; }
QComboBox::drop-down { border: none; width: 0; }
QComboBox QAbstractItemView { background: <<carte>>; border: 1px solid <<bord>>; padding: 4px; outline: none; selection-background-color: <<choisi>>; selection-color: <<texte>>; }
QSpinBox::up-button, QSpinBox::down-button { width: 0; border: none; }
QPlainTextEdit { background: <<champ>>; border: 1px solid <<bord>>; border-radius: 10px; padding: 8px; selection-background-color: <<doux>>; selection-color: <<fond>>; }
QListView { background: transparent; border: none; outline: none; }
QScrollArea, QScrollArea > QWidget > QWidget#page { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: <<choisi>>; border-radius: 5px; min-height: 36px; }
QScrollBar::handle:vertical:hover { background: <<tres_doux>>; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { height: 0; width: 0; background: none; }
QScrollBar:horizontal { height: 0; }
QMenu { background: <<carte>>; border: 1px solid <<bord>>; border-radius: 8px; padding: 6px; }
QMenu::item { padding: 8px 22px; border-radius: 6px; }
QMenu::item:selected { background: <<choisi>>; }
QMenu::item:disabled { color: <<tres_doux>>; }
QMenu::separator { height: 1px; background: <<bord>>; margin: 5px 8px; }
"""
