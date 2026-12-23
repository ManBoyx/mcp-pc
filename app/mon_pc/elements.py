"""Briques d'interface partagées par les pages."""
import time
from datetime import date, datetime

from PySide6.QtCore import (Property, QAbstractListModel, QEasingCurve, QEvent, QModelIndex, QPoint, QPropertyAnimation, QRect, QRectF, QSize, Qt,
                            QTimer, Signal)
from PySide6.QtGui import QColor, QFontMetrics, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel, QLayout, QListView, QPushButton, QScrollArea,
                               QSizePolicy, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from .theme import ICONES, couleur, police_code, police_icones

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
CATEGORIES = {}  # id -> nom, rempli avec l'état du serveur


def jour(ms):
    d = date.fromtimestamp(ms / 1000)
    n = (date.today() - d).days
    if n in (0, 1):
        return ("Aujourd'hui", "Hier")[n]
    return f"{JOURS[d.weekday()].capitalize()} {d.day if d.day > 1 else '1er'} {MOIS[d.month - 1]}"


def heure(ms):
    return datetime.fromtimestamp(ms / 1000).strftime("%H:%M")


def il_y_a(ms):
    if not ms:
        return "jamais"
    s = max(0, time.time() - ms / 1000)
    for seuil, div, un, plusieurs in ((60, 1, None, None), (3600, 60, "minute", "minutes"), (86400, 3600, "heure", "heures"), (9e9, 86400, "jour", "jours")):
        if s < seuil:
            if un is None:
                return "à l'instant"
            n = int(s // div)
            return f"il y a {n} {un if n == 1 else plusieurs}"


def duree(ms):
    s = ms / 1000
    return f"{int(ms)} ms" if s < 1 else f"{s:.1f} s".replace(".", ",") if s < 60 else f"{int(s // 60)} min {int(s % 60):02d} s"


def pluriel(n, un, plusieurs=None):
    return f"{n} {un if n < 2 else plusieurs or un + 's'}"


def etiquette(texte="", nom=None, retour=False, choisir=False):
    l = QLabel(texte)
    l.setTextFormat(Qt.TextFormat.PlainText)
    if nom:
        l.setObjectName(nom)
    if retour:
        l.setWordWrap(True)
        l.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
    if choisir:
        l.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return l


class Icone(QWidget):
    def __init__(self, nom, taille=20, teinte="doux", bord=False):
        super().__init__()
        self.nom, self.taille, self.teinte, self.bord = nom, taille, teinte, bord
        self.setFixedSize(taille + 4, taille + 4)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def changer(self, nom, teinte=None):
        self.nom, self.teinte = nom, teinte or self.teinte
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setFont(police_icones(self.taille))
        p.setPen(couleur(self.teinte))
        if self.bord:  # collée à gauche, alignée avec le texte en dessous
            r = p.fontMetrics().tightBoundingRect(ICONES[self.nom])
            p.drawText(-r.x(), (self.height() - r.height()) // 2 - r.y(), ICONES[self.nom])
        else:
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, ICONES[self.nom])


def bouton(texte, action=None, nom=None, icone=None, aide=None):
    b = QPushButton(texte)
    if nom or not texte:
        b.setObjectName(nom or "icone")
    b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    if icone:
        b.setIcon(image_icone(icone, "fond" if nom == "principal" else "rouge" if nom == "danger" else "texte"))
        b.setProperty("icone", icone)
        b.setIconSize(QSize(18, 18))
    if aide:
        b.setToolTip(aide)
        b.setAccessibleName(aide if not texte else f"{texte}, {aide}")
    if action:
        b.clicked.connect(lambda *_: action())
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return b


def image_icone(nom, teinte="texte", taille=18):
    pm = QPixmap(taille * 2, taille * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setFont(police_icones(taille * 2 - 4))
    p.setPen(couleur(teinte))
    r = p.fontMetrics().tightBoundingRect(ICONES[nom])  # centrée sur le dessin réel, avec un peu d'air avant le texte
    p.drawText(max(0, taille - 2 - r.width() // 2) - r.x(), taille - r.height() // 2 - r.y(), ICONES[nom])
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


def refaire_icones(racine):
    """Après un changement de thème, les icônes des boutons reprennent la bonne teinte."""
    for b in racine.findChildren(QPushButton):
        if b.property("icone"):
            n = b.objectName()
            b.setIcon(image_icone(b.property("icone"), "fond" if n == "principal" else "rouge" if n == "danger" else "texte"))


def rangee(*w, espace=10, marges=(0, 0, 0, 0), etirer=None):
    l = QHBoxLayout()
    l.setSpacing(espace)
    l.setContentsMargins(*marges)
    for i, x in enumerate(w):
        if x is None:
            l.addStretch(1)
        elif isinstance(x, QLayout):
            l.addLayout(x, 1 if etirer == i else 0)
        else:
            l.addWidget(x, 1 if etirer == i else 0)
    return l


def colonne(*w, espace=4, marges=(0, 0, 0, 0)):
    l = QVBoxLayout()
    l.setSpacing(espace)
    l.setContentsMargins(*marges)
    for x in w:
        if x is None:
            l.addStretch(1)
        elif isinstance(x, QLayout):
            l.addLayout(x)
        else:
            l.addWidget(x)
    return l


class Carte(QFrame):
    def __init__(self, *w, espace=0, marges=(20, 8, 20, 8), nom="carte"):
        super().__init__()
        self.setObjectName(nom)
        self.corps = colonne(*w, espace=espace, marges=marges)
        self.setLayout(self.corps)

    def vider(self):
        vider(self.corps)


def vider(l):
    while l.count():
        x = l.takeAt(0)
        if x.widget():
            x.widget().hide()
            x.widget().deleteLater()
        elif x.layout():
            vider(x.layout())


def trait():
    f = QFrame()
    f.setObjectName("trait")
    return f


def abrege(texte, n=80):
    """Une commande longue ou sur plusieurs lignes, ramenée à une ligne courte."""
    t = " ".join(str(texte).split())
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


def ligne(titre, aide="", *fin, icone=None):
    """Une ligne de réglage : nom et explication à gauche, commande à droite."""
    w = QWidget()
    g = colonne(etiquette(titre, "nom", True), espace=2)
    if aide:
        g.addWidget(etiquette(aide, "petit", True))
    g.setAlignment(Qt.AlignmentFlag.AlignVCenter)
    parts = ([Icone(icone)] if icone else []) + [g, *fin]
    w.setLayout(rangee(*parts, espace=14, marges=(0, 12, 0, 12), etirer=1 if icone else 0))
    for f in fin:
        if isinstance(f, QAbstractButton) and not f.text() and not f.accessibleName():
            f.setAccessibleName(titre)
    return w


class Interrupteur(QAbstractButton):
    def __init__(self, actif=False, action=None):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(actif)
        self._x = 1.0 if actif else 0.0
        self.setFixedSize(44, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.anim = QPropertyAnimation(self, b"x_", self, duration=140, easingCurve=QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._bouger)
        if action:
            self.clicked.connect(lambda: action(self.isChecked()))

    def _bouger(self, v):
        self.anim.stop()
        if self.isVisible():
            self.anim.setEndValue(1.0 if v else 0.0)
            self.anim.start()
        else:
            self._x = 1.0 if v else 0.0
            self.update()

    def lire(self):
        return self._x

    def ecrire(self, v):
        self._x = v
        self.update()
    x_ = Property(float, lire, ecrire)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        a, b = couleur("choisi"), couleur("texte")
        t = self._x
        fond = QColor(*(int(x + (y - x) * t) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3], strict=True)))
        p.setPen(couleur("doux") if self.hasFocus() else couleur("tres_doux") if t < .5 else Qt.PenStyle.NoPen)
        p.setBrush(fond)
        p.drawRoundedRect(QRectF(1, 2, 42, 22), 11, 11)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(couleur("fond") if t > .5 else couleur("doux"))
        p.drawEllipse(QRectF(5 + 18 * t, 5, 16, 16))


class Segment(QFrame):
    """Choix exclusif entre deux ou trois valeurs."""
    choisi = Signal(str)

    def __init__(self, choix, valeur=None, nom=""):
        super().__init__()
        self.setObjectName("segment")
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.g, self.b = QButtonGroup(self), {}
        l = rangee(espace=2, marges=(3, 3, 3, 3))
        for k, t in choix:
            b = QPushButton(t)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setAccessibleName(f"{nom} : {t}" if nom else t)
            f = b.font()
            f.setBold(True)
            f.setPixelSize(14)
            b.setMinimumWidth(QFontMetrics(f).horizontalAdvance(t) + 32)
            b.clicked.connect(lambda _=False, k=k: self.choisi.emit(k))
            self.g.addButton(b)
            self.b[k] = b
            l.addWidget(b)
        self.setLayout(l)
        self.mettre(valeur)

    def mettre(self, k):
        self.g.setExclusive(False)
        for c, b in self.b.items():
            b.setChecked(c == k)
        self.g.setExclusive(True)


class Tuile(QPushButton):
    def __init__(self, titre, aide, icone):
        super().__init__()
        self.setObjectName("tuile")
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(f"{titre}. {aide}")
        self.coche = Icone("libre", 18, "texte")
        t, a = etiquette(titre, "nom"), etiquette(aide, "petit", True)
        for w in (t, a):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setLayout(colonne(rangee(Icone(icone, 20, "texte", True), None, self.coche), t, a, None, espace=6, marges=(16, 14, 16, 12)))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(124)
        self.toggled.connect(self.coche.setVisible)
        self.coche.hide()


class Contenu(QWidget):
    """Hauteur calculée pour la vraie largeur : sinon les textes sur plusieurs lignes ajoutent du vide en bas."""
    def minimumSizeHint(self):
        w = self.parentWidget().width() if self.parentWidget() else self.width()
        l = self.layout()
        return QSize(0, l.totalHeightForWidth(w) if l and l.hasHeightForWidth() else super().minimumSizeHint().height())

    def sizeHint(self):
        return self.minimumSizeHint()


class Choix(QComboBox):
    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setFont(police_icones(16))
        p.setPen(couleur("doux"))
        p.drawText(self.rect().adjusted(0, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, ICONES["bas"])


class Defilant(QScrollArea):
    """Page défilante, contenu centré et limité en largeur pour rester lisible."""
    def __init__(self, largeur=860):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        page, dedans = Contenu(), QWidget()
        page.setObjectName("page")
        dedans.setMaximumWidth(largeur)
        dedans.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.corps = colonne(espace=14, marges=(0, 0, 0, 0))
        dedans.setLayout(self.corps)
        h = QHBoxLayout(page)
        h.setContentsMargins(32, 28, 32, 32)
        h.addStretch(1)
        h.addWidget(dedans, 1000)
        h.addStretch(1)
        self.setWidget(page)


class Flot(QLayout):
    """Éléments à la suite, avec retour à la ligne."""
    def __init__(self, espace=8):
        super().__init__()
        self.e, self.items = espace, []
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, i):
        self.items.append(i)

    def count(self):
        return len(self.items)

    def itemAt(self, i):
        return self.items[i] if 0 <= i < len(self.items) else None

    def takeAt(self, i):
        return self.items.pop(i) if 0 <= i < len(self.items) else None

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._placer(QRect(0, 0, w, 0), False)

    def setGeometry(self, r):
        super().setGeometry(r)
        self._placer(r, True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for i in self.items:
            s = s.expandedTo(i.minimumSize())
        return s

    def _placer(self, r, vrai):
        x, y, h = r.x(), r.y(), 0
        for i in self.items:
            t = i.sizeHint()
            if x + t.width() > r.right() + 1 and h:
                x, y, h = r.x(), y + h + self.e, 0
            if vrai:
                i.setGeometry(QRect(QPoint(x, y), t))
            x += t.width() + self.e
            h = max(h, t.height())
        return y + h - r.y()


# ---------------------------------------------------------------- liste d'activité
LIGNE = Qt.ItemDataRole.UserRole


class ModeleActivite(QAbstractListModel):
    """Actions, de la plus récente à la plus ancienne, avec un titre par jour."""
    def __init__(self, jours=True, maximum=None):
        super().__init__()
        self.avec_jours, self.maximum, self.lignes, self.vue = jours, maximum, [], []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.vue)

    def data(self, i, role=Qt.ItemDataRole.DisplayRole):
        if not i.isValid():
            return None
        x = self.vue[i.row()]
        if role == LIGNE:
            return x
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole):
            return x if isinstance(x, str) else f"{x['quoi']}, {heure(x['t'])}{', ' + statut(x) if x.get('ok') is False else ''}"
        return None

    def flags(self, i):
        f = Qt.ItemFlag.ItemIsEnabled
        return f if not i.isValid() or isinstance(self.vue[i.row()], str) else f | Qt.ItemFlag.ItemIsSelectable

    def mettre(self, lignes):
        self.beginResetModel()
        self.lignes = lignes[:self.maximum]
        self.vue, j = [], None
        for l in self.lignes:
            if self.avec_jours and jour(l["t"]) != j:
                j = jour(l["t"])
                self.vue.append(j)
            self.vue.append(l)
        self.endResetModel()

    def ajouter(self, l):
        if not self.avec_jours or not self.lignes or jour(self.lignes[0]["t"]) != jour(l["t"]):
            return self.mettre([l, *self.lignes])
        self.beginInsertRows(QModelIndex(), 1, 1)
        self.lignes.insert(0, l)
        self.vue.insert(1, l)
        self.endInsertRows()

    def completer(self, lignes):
        self.mettre(self.lignes + lignes)


def statut(l):
    if l.get("ok") is not False:
        return ""
    return {"delai": "Sans réponse", "pause": "En pause", "abandon": "Annulé"}.get(l.get("accord"), "Refusé") if l.get("refus") else "Échec"


class PeintreActivite(QStyledItemDelegate):
    H, HJ = 56, 42

    def sizeHint(self, o, i):
        return QSize(200, self.HJ if isinstance(i.data(LIGNE), str) else self.H)

    def paint(self, p, o, i):
        l, r = i.data(LIGNE), QRect(o.rect)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = QApplication.font()
        if isinstance(l, str):
            f.setPixelSize(14)
            f.setBold(True)
            p.setFont(f)
            p.setPen(couleur("doux"))
            p.drawText(r.adjusted(12, 8, -12, 0), Qt.AlignmentFlag.AlignVCenter, l)
            return p.restore()
        if o.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver):
            c = QPainterPath()
            c.addRoundedRect(QRectF(r.adjusted(0, 1, 0, -1)), 10, 10)
            p.fillPath(c, couleur("choisi" if o.state & QStyle.StateFlag.State_Selected else "survol"))
        rate = l.get("ok") is False
        p.setFont(police_icones(20))
        p.setPen(couleur("rouge" if rate else "doux"))
        p.drawText(QRect(r.x() + 10, r.y(), 28, r.height()), Qt.AlignmentFlag.AlignCenter, ICONES.get(l.get("cat") or "autre", ICONES["autre"]))
        f.setPixelSize(13)
        p.setFont(f)
        droite = heure(l["t"]) if not l.get("en_cours") else "en cours"
        w = QFontMetrics(f).horizontalAdvance(droite) + 12
        p.setPen(couleur("doux"))
        p.drawText(r.adjusted(0, 8, -12, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, droite)
        zone = r.adjusted(50, 0, -12, 0)
        code = l.get("cat") == "terminal" and l.get("outil") == "start_process"
        ft = police_code(13) if code else QApplication.font()
        if not code:
            ft.setPixelSize(14)
        p.setFont(ft)
        p.setPen(couleur("texte"))
        p.drawText(QRect(zone.x(), r.y() + 7, zone.width() - w, 22), Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(ft).elidedText(abrege(l["quoi"], 400), Qt.TextElideMode.ElideRight, zone.width() - w))
        p.setFont(f)
        y, x = QRect(zone.x(), r.y() + 29, zone.width(), 19), 0
        if rate:
            t = statut(l)
            p.setPen(couleur("rouge"))
            p.drawText(y, Qt.AlignmentFlag.AlignVCenter, t)
            x = QFontMetrics(f).horizontalAdvance(t + "  ")
        suite = "  ·  ".join(t for t in (CATEGORIES.get(l.get("cat")), l.get("client"), duree(l["ms"]) if l.get("ms", 0) >= 1000 else None) if t)
        p.setPen(couleur("doux"))
        p.drawText(y.adjusted(x, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, QFontMetrics(f).elidedText(suite, Qt.TextElideMode.ElideRight, y.width() - x))
        if o.state & QStyle.StateFlag.State_HasFocus and o.state & QStyle.StateFlag.State_Selected:
            p.setPen(couleur("tres_doux"))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(r.adjusted(1, 2, -1, -2)), 10, 10)
        p.restore()


class ListeActivite(QListView):
    def __init__(self, modele, fixe=False):
        super().__init__()
        self.fixe = fixe
        self.setModel(modele)
        self.setItemDelegate(PeintreActivite(self))
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAccessibleName("Activité")
        if fixe:
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            for s in (modele.modelReset, modele.rowsInserted):
                s.connect(self.ajuster)
            self.ajuster()

    def ajuster(self, *_):
        self.setFixedHeight(max(1, self.model().rowCount()) * PeintreActivite.H + 2)

    def wheelEvent(self, e):
        if self.fixe:
            e.ignore()  # la page entière défile, pas la petite liste
        else:
            super().wheelEvent(e)


class Message(QFrame):
    """Petit message en bas de la fenêtre, qui disparaît seul."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("demande")
        self.ic, self.t = Icone("ok", 18, "texte"), etiquette("", None, False)
        self.setLayout(rangee(self.ic, self.t, espace=10, marges=(16, 10, 18, 10)))
        self.fin = QTimer(self, singleShot=True)
        self.fin.timeout.connect(self.hide)
        self.hide()
        parent.installEventFilter(self)

    def dire(self, texte, probleme=False):
        self.ic.changer("alerte" if probleme else "ok", "rouge" if probleme else "texte")
        self.t.setWordWrap(len(texte) > 70)
        self.t.setMinimumWidth(460 if len(texte) > 70 else 0)
        self.t.setText(texte[:300])
        self.adjustSize()
        self.placer()
        self.show()
        self.raise_()
        self.fin.start(7000 if probleme else 3000)

    def placer(self):
        r = self.parent().rect()
        self.move((r.width() - self.width()) // 2, r.height() - self.height() - 22)

    def eventFilter(self, o, e):
        if e.type() == QEvent.Type.Resize and self.isVisible():
            self.placer()
        return False

