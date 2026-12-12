"""Arcadia (barre de lancement) — fenetre : une barre de lancement collee a un bord de l'ecran principal.

Deux onglets (Applications / Jeux), icones lancees d'un clic, glisser-deposer
pour ajouter, clic droit pour tout regler. Le style (transparence, angles,
couleurs, effets) se regle dans « Style… » avec apercu en direct.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import math
import sys
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import (
    QAbstractNativeEventFilter, QEasingCurve, QFileInfo, QFileSystemWatcher, QMimeData,
    QPoint, QPointF, QRect, QRectF, QSize, Qt, QThread, QTimer, QUrl, QVariantAnimation, Signal,
)
from PySide6.QtGui import QAction, QColor, QCursor, QDrag, QFont, QIcon, QKeySequence, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient, QShortcut
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QFileIconProvider, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton, QScrollArea, QSlider,
    QToolTip, QVBoxLayout, QWidget,
)

from barre import core

HORIZONTAL = ("haut", "bas")
MIME_ICONE = "application/x-barre-icone"  # glisser une icone DANS la barre (reordonner)
EFFETS = (("aucun", "Aucun"), ("zoom", "Agrandir"), ("halo", "Halo lumineux"), ("zoom_halo", "Agrandir + halo"))
STYLE_MENUS = """
QMenu { background: #151b23; color: #dfe7ef; border: 1px solid #2a3644; padding: 4px; }
QMenu::item { padding: 6px 18px; border-radius: 4px; }
QMenu::item:selected { background: #2ee6c8; color: #0b1016; }
QDialog, QLabel, QCheckBox, QComboBox, QPushButton { color: #dfe7ef; font-family: 'Segoe UI'; font-size: 10pt; }
QDialog { background: #0f1319; }
QPushButton { background: #1b2430; border: 1px solid #2a3644; border-radius: 8px; padding: 6px 12px; }
QPushButton:hover { border-color: #2ee6c8; }
QComboBox { background: #0f1319; border: 1px solid #2a3644; border-radius: 6px; padding: 4px 6px; }
QToolTip { background: #151b23; color: #dfe7ef; border: 1px solid #2ee6c8; padding: 4px; }
"""


def journal(texte: str) -> None:
    from datetime import datetime
    try:
        with (core.ICI / "barre_journal.log").open("a", encoding="utf-8") as j:
            j.write(f"{datetime.now():%H:%M:%S} {texte}\n")
    except OSError:
        pass


def couleur(code: str, alpha: int | None = None) -> QColor:
    c = QColor(code)
    if alpha is not None:
        c.setAlpha(max(0, min(255, alpha)))
    return c


_CACHE_ICONES: dict[tuple[str, int], QIcon] = {}
INACTIFS: set[str] = set()  # icones dont le logiciel a disparu (mises a jour par l'entretien automatique)
_PALETTE_MONO = ("#2563eb", "#0d9488", "#7c3aed", "#db2777", "#ea580c", "#0284c7", "#4f46e5", "#059669")


def _icone_monogramme(nom_app: str) -> QIcon:
    """Genere une pastille coloree nette avec initiales quand la cible du raccourci est absente."""
    from PySide6.QtGui import QPixmap
    mots = [m for m in nom_app.replace("-", " ").replace("_", " ").split() if m]
    if len(mots) >= 2:
        init = (mots[0][0] + mots[1][0]).upper()
    elif mots:
        init = mots[0][:2].upper()
    else:
        init = "?"
    idx = sum(ord(c) for c in nom_app) % len(_PALETTE_MONO)
    coul = QColor(_PALETTE_MONO[idx])
    pm = QPixmap(128, 128)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(255, 255, 255, 55), 4))
    p.setBrush(coul)
    p.drawRoundedRect(6, 6, 116, 116, 26, 26)
    p.setPen(QColor("#ffffff"))
    p.setFont(QFont("Segoe UI", 44, QFont.Weight.Bold))
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, init)
    p.end()
    return QIcon(pm)


def _charger_fichier_icone(fichier: Path) -> QIcon | None:
    if not fichier.is_file():
        return None
    cand = QIcon(str(fichier)) if fichier.suffix.lower() in (".ico", ".png") \
        else QFileIconProvider().icon(QFileInfo(str(fichier)))
    return cand if not cand.isNull() else None


def icone_de(chemin: Path) -> QIcon:
    """Icone d'un raccourci (avec cache). Restaure l'icone reelle ou affiche un monogramme propre."""
    try:
        mtime = chemin.stat().st_mtime_ns
    except OSError:
        mtime = 0
    cle = (str(chemin), mtime)
    if cle in _CACHE_ICONES:
        return _CACHE_ICONES[cle]
    icone: QIcon | None = None
    ext = chemin.suffix.lower()
    if ext == ".url":
        try:
            for ligne in chemin.read_text(encoding="utf-8", errors="ignore").splitlines():
                if ligne.lower().startswith("iconfile="):
                    icone = _charger_fichier_icone(Path(ligne.split("=", 1)[1].strip()))
                    if icone:
                        break
        except OSError:
            pass
        if icone is None:
            icone = _icone_monogramme(core.nom(chemin))
    elif ext == ".lnk":
        cible, icon_loc = core.infos_raccourci(chemin)
        if icon_loc:
            icone = _charger_fichier_icone(Path(icon_loc))
        if icone is None and cible:
            icone = _charger_fichier_icone(Path(cible))
        if icone is None:
            icone = _icone_monogramme(core.nom(chemin))
    else:
        icone = QFileIconProvider().icon(QFileInfo(str(chemin)))
    _CACHE_ICONES[cle] = icone
    return icone


class Icone(QWidget):
    """Une icone : survol anime (agrandir / halo), clic = lancer, clic droit = menu."""

    lancee = Signal(Path)
    menu = Signal(Path, QPoint)

    def __init__(self, chemin: Path, reglages: core.Reglages) -> None:
        super().__init__()
        self.chemin = chemin
        self.r = reglages
        self.icone = icone_de(chemin)
        # Pas de setToolTip : l'infobulle Qt s'ouvrait SOUS la souris et annulait le survol ;
        # le nom est affiche hors de la barre dans enterEvent.
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._survol = 0.0
        self._anim = QVariantAnimation(self, duration=140, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._sur_anim)
        # Clic : l'icone s'enfonce, puis rebondit avec une onde lumineuse (1 -> 0).
        self._enfonce = False
        self._clic = 0.0
        self._anim_clic = QVariantAnimation(self, duration=480, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim_clic.valueChanged.connect(lambda v: (setattr(self, "_clic", float(v)), self.update()))
        self.redimensionner()

    def redimensionner(self) -> None:
        cote = int(self.r.taille * 1.45)
        if self.r.afficher_noms:
            self.setFixedSize(max(cote, 52), cote + 14)
        else:
            self.setFixedSize(cote, cote)

    def _sur_anim(self, v) -> None:
        self._survol = float(v)
        self.update()

    def _animer(self, vers: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._survol)
        self._anim.setEndValue(vers)
        self._anim.start()

    def enterEvent(self, _e) -> None:
        self._animer(1.0)
        # Nom affiche tout de suite, HORS de la barre : sous la souris, la bulle faisait
        # « sortir » la souris de l'icone et annulait l'effet de survol (bug 2026-11-23).
        barre = self.window()
        bord = getattr(getattr(barre, "r", None), "bord", "haut")
        g = barre.geometry()
        ici = self.mapToGlobal(self.rect().center())
        coin = {"haut": QPoint(ici.x() - 20, g.bottom() + 6), "bas": QPoint(ici.x() - 20, g.top() - 34),
                "gauche": QPoint(g.right() + 6, ici.y() - 10), "droite": QPoint(g.left() - 180, ici.y() - 10)}[bord]
        QToolTip.showText(coin, core.nom(self.chemin), barre)

    def leaveEvent(self, _e) -> None:
        self._animer(0.0)
        QToolTip.hideText()

    def mousePressEvent(self, e) -> None:
        e.accept()  # indispensable : sans cela Qt envoie le relachement a la barre
        if e.button() == Qt.MouseButton.LeftButton:
            self._enfonce = True
            self._depart = e.position().toPoint()
            self.update()

    def mouseMoveEvent(self, e) -> None:
        """Glisser l'icone (au-dela du seuil Windows) : la deplacer dans la barre."""
        depart = getattr(self, "_depart", None)
        if depart is None or not (e.buttons() & Qt.MouseButton.LeftButton):
            return
        if (e.position().toPoint() - depart).manhattanLength() < QApplication.startDragDistance():
            return
        self._depart = None
        self._enfonce = False
        self.update()
        donnees = QMimeData()
        donnees.setData(MIME_ICONE, self.chemin.name.encode("utf-8"))
        donnees.setUrls([QUrl.fromLocalFile(str(self.chemin))])
        glisse = QDrag(self)
        glisse.setMimeData(donnees)
        glisse.setPixmap(self.icone.pixmap(QSize(self.r.taille, self.r.taille)))
        glisse.setHotSpot(QPoint(self.r.taille // 2, self.r.taille // 2))
        glisse.exec(Qt.DropAction.MoveAction | Qt.DropAction.CopyAction, Qt.DropAction.MoveAction)
        barre = self.window()
        QTimer.singleShot(200, lambda c=self.chemin, b=barre: b.remplir() if hasattr(b, "remplir") and not c.exists() else None)

    def mouseReleaseEvent(self, e) -> None:
        self._enfonce = False
        if getattr(self, "_depart", None) is None and e.button() == Qt.MouseButton.LeftButton:
            self.update()
            return  # fin d'un glisser : pas de lancement
        self._depart = None
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self._anim_clic.stop()
            self._anim_clic.setStartValue(1.0)
            self._anim_clic.setEndValue(0.0)
            self._anim_clic.start()
            self.lancee.emit(self.chemin)
        elif e.button() == Qt.MouseButton.RightButton:
            self.menu.emit(self.chemin, e.globalPosition().toPoint())
        self.update()

    def wheelEvent(self, e) -> None:
        w = self.parentWidget()
        while w is not None:
            if isinstance(w, ZoneDefilante):
                w.wheelEvent(e)
                return
            w = w.parentWidget()
        super().wheelEvent(e)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        effet, s = self.r.effet_survol, self._survol
        zone_ico = int(self.r.taille * 1.45)
        centre = QPointF(self.width() / 2, zone_ico / 2 if self.r.afficher_noms else self.height() / 2)
        rayon = zone_ico / 2
        if s > 0 and "halo" in effet:
            # Halo bien visible sur tout fond : coeur lumineux + anneau net.
            halo = QRadialGradient(centre, rayon)
            halo.setColorAt(0.0, couleur(self.r.accent, int(210 * s)))
            halo.setColorAt(0.45, couleur(self.r.accent, int(120 * s)))
            halo.setColorAt(1.0, couleur(self.r.accent, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            p.drawEllipse(centre, rayon, rayon)
            p.setPen(QPen(couleur(self.r.accent, int(200 * s)), 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(centre, rayon * 0.78, rayon * 0.78)
        if self._clic > 0:
            # Onde du clic : anneau qui s'elargit et s'efface.
            onde = rayon * (0.45 + 0.6 * (1 - self._clic))
            p.setPen(QPen(couleur(self.r.accent, int(255 * self._clic)), 2.5))
            p.setBrush(couleur(self.r.accent, int(70 * self._clic)))
            p.drawEllipse(centre, onde, onde)
        zoom = 1.0 + (0.28 * s if "zoom" in effet else 0.06 * s)  # leger soulevement meme sans « Agrandir »
        if self._enfonce:
            zoom *= 0.84
        elif self._clic > 0:
            zoom *= 1.0 + 0.18 * self._clic * (1 - self._clic) * 4 / 2  # rebond
        cote = self.r.taille * zoom
        image = self.icone.pixmap(QSize(256, 256))
        inactive = str(self.chemin) in INACTIFS
        if inactive:
            p.setOpacity(0.35)  # logiciel disparu : icone grisee
        p.drawPixmap(QRectF(centre.x() - cote / 2, centre.y() - cote / 2, cote, cote), image, QRectF(image.rect()))
        if inactive:
            p.setOpacity(1.0)
            d = max(8.0, self.r.taille * 0.28)
            pastille = QRectF(centre.x() + cote / 2 - d * 0.8, centre.y() - cote / 2 - d * 0.2, d, d)
            p.setPen(QPen(QColor("#0b1016"), 1.5))
            p.setBrush(QColor("#ef4444"))
            p.drawEllipse(pastille)
        if self.r.afficher_noms:
            p.setFont(QFont("Segoe UI", 8))
            p.setPen(couleur(self.r.accent) if s > 0.3 else QColor("#dfe7ef"))
            rect_txt = QRect(2, zone_ico - 1, self.width() - 4, 16)
            texte = p.fontMetrics().elidedText(core.nom(self.chemin), Qt.TextElideMode.ElideRight, rect_txt.width())
            p.drawText(rect_txt, Qt.AlignmentFlag.AlignCenter, texte)


class Roue(QPushButton):
    """Petite roue dentee dessinee (aucune image) : ouvre les options."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(24, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setObjectName("Roue")
        self._survol = False

    def enterEvent(self, _e) -> None:
        self._survol = True
        self.update()

    def leaveEvent(self, _e) -> None:
        self._survol = False
        self.update()

    def paintEvent(self, _e) -> None:
        import math
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        barre = self.window()
        accent = QColor(getattr(getattr(barre, "r", None), "accent", "#2ee6c8"))
        c = accent if self._survol else QColor("#9fb0c2")
        cx, cy = self.width() / 2, self.height() / 2
        dents = QPainterPath()
        for i in range(16):  # 8 dents : alternance rayon exterieur / interieur
            a = math.pi * 2 * i / 16
            rayon = 10.0 if i % 2 == 0 else 7.6
            pt = QPointF(cx + rayon * math.cos(a), cy + rayon * math.sin(a))
            dents.moveTo(pt) if i == 0 else dents.lineTo(pt)
        dents.closeSubpath()
        trou = QPainterPath()
        trou.addEllipse(QPointF(cx, cy), 3.2, 3.2)
        p.fillPath(dents.subtracted(trou), c)


class Loupe(QPushButton):
    """Petite loupe dessinee : ouvre / ferme le champ de recherche."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(24, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._survol = False

    def enterEvent(self, _e) -> None:
        self._survol = True
        self.update()

    def leaveEvent(self, _e) -> None:
        self._survol = False
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        accent = QColor(getattr(getattr(self.window(), "r", None), "accent", "#2ee6c8"))
        c = accent if self._survol else QColor("#9fb0c2")
        p.setPen(QPen(c, 2.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(10.5, 10.5), 6, 6)
        stylo = QPen(c, 3.0)
        stylo.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(stylo)
        p.drawLine(QPointF(15, 15), QPointF(20, 20))


class Onglet(QPushButton):
    def __init__(self, texte: str, barre: "Barre | None" = None) -> None:
        super().__init__(texte)
        self.categorie = texte
        self.barre = barre
        self.setCheckable(True)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasFormat(MIME_ICONE) or e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e) -> None:
        if e.mimeData().hasFormat(MIME_ICONE) or e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        if self.barre is None:
            return
        if e.mimeData().hasFormat(MIME_ICONE):
            nom = bytes(e.mimeData().data(MIME_ICONE)).decode("utf-8")
            src = next((core.dossier(c) / nom for c in core.categories() if (core.dossier(c) / nom).exists()), None)
            if src is not None and src.parent.name != self.categorie:
                core.changer_categorie(src, self.categorie)
                e.acceptProposedAction()
                QTimer.singleShot(0, self.barre.remplir)
            return
        for url in e.mimeData().urls():
            chemin = Path(url.toLocalFile())
            if chemin.is_file() and chemin.suffix.lower() in core.EXTENSIONS:
                core.ajouter(chemin, self.categorie)
        e.acceptProposedAction()
        QTimer.singleShot(0, self.barre.remplir)


class ZoneDefilante(QScrollArea):
    """QScrollArea qui convertit la molette verticale en defilement horizontal quand besoin."""

    def wheelEvent(self, e) -> None:
        delta = e.angleDelta().y() or e.angleDelta().x()
        if delta:
            horiz = self.horizontalScrollBarPolicy() != Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            sb = self.horizontalScrollBar() if horiz else self.verticalScrollBar()
            if sb.maximum() > sb.minimum():
                sb.setValue(sb.value() - int(delta * 0.75))
                e.accept()
                return
        super().wheelEvent(e)


class BoutonAjouter(QPushButton):
    """Petit bouton '+' dessine : ouvre le selecteur pour ajouter un logiciel."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(24, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Ajouter un logiciel ou un jeu à la barre")
        self._survol = False

    def enterEvent(self, _e) -> None:
        self._survol = True
        self.update()

    def leaveEvent(self, _e) -> None:
        self._survol = False
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        accent = QColor(getattr(getattr(self.window(), "r", None), "accent", "#2ee6c8"))
        c = accent if self._survol else QColor("#9fb0c2")
        stylo = QPen(c, 2.6)
        stylo.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(stylo)
        p.drawLine(QPointF(12, 5), QPointF(12, 19))
        p.drawLine(QPointF(5, 12), QPointF(19, 12))


class BoutonFirefox(QPushButton):
    """Bouton compact orange pour lancer une recherche Google dans Firefox."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(24, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Rechercher sur Google avec Firefox (Ctrl+Entrée)")
        self._survol = False

    def enterEvent(self, _e) -> None:
        self._survol = True
        self.update()

    def leaveEvent(self, _e) -> None:
        self._survol = False
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor("#ff9466") if self._survol else QColor("#ff7139")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(12, 12), 9, 9)
        p.setPen(QPen(QColor("#0b1016"), 2.0))
        p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "G")


class VerificateurMaj(QThread):
    """Verifie la disponibilite d'une mise a jour en arriere-plan."""

    resultat = Signal(bool, str, str, bool, str)  # dispo, version, lien, est_inst, erreur

    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url

    def run(self) -> None:
        try:
            dispo, ver, lien, est_inst = core.verifier_mise_a_jour(self.url)
            self.resultat.emit(dispo, ver, lien, est_inst, "")
        except Exception as exc:
            self.resultat.emit(False, core.VERSION, "", False, str(exc))


class TelechargeurMaj(QThread):
    """Telecharge et lance l'installateur de mise a jour sans bloquer l'interface."""

    termine = Signal(str)

    def __init__(self, lien: str, est_inst: bool) -> None:
        super().__init__()
        self.lien = lien
        self.est_inst = est_inst

    def run(self) -> None:
        try:
            core.telecharger_et_lancer_maj(self.lien, self.est_inst)
            self.termine.emit("")
        except Exception as exc:
            self.termine.emit(str(exc))


class FiltreRaccourciGlobal(QAbstractNativeEventFilter):
    """Intercepte Alt+Espace sous Windows pour ouvrir/fermer la barre."""

    WM_HOTKEY = 0x0312
    HOTKEY_ID = 0xA2C1

    def __init__(self, rappel) -> None:
        super().__init__()
        self.rappel = rappel
        self.actif = False

    def activer(self, oui: bool) -> None:
        user32 = getattr(ctypes, "windll", None) and ctypes.windll.user32
        if not user32:
            return
        if oui and not self.actif:
            # MOD_ALT = 0x0001, VK_SPACE = 0x20
            self.actif = bool(user32.RegisterHotKey(None, self.HOTKEY_ID, 0x0001, 0x20))
        elif not oui and self.actif:
            user32.UnregisterHotKey(None, self.HOTKEY_ID)
            self.actif = False

    def nativeEventFilter(self, eventType, message):
        if eventType == b"windows_generic_MSG" or eventType == "windows_generic_MSG":
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if msg.message == self.WM_HOTKEY and msg.wParam == self.HOTKEY_ID:
                self.rappel()
                return True, 0
        return False, 0


class PanneauParametres(QWidget):
    """Fenetre flottante sobre et deplacable des parametres, ouverte au centre de l'ecran."""

    def __init__(self, barre: "Barre") -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.barre = barre
        self._decalage: QPoint | None = None
        self._construire()

    def _construire(self) -> None:
        a = self.barre.r.accent
        self.setStyleSheet(f"""
            QWidget#Carte {{ background: rgba(15, 19, 28, 242); border: 1px solid {a}; border-radius: 14px; }}
            QLabel {{ color: #dfe7ef; font-family: 'Segoe UI'; font-size: 9pt; background: transparent; }}
            QLabel#Titre {{ color: {a}; font-weight: 700; font-size: 9.5pt; }}
            QLabel#Section {{ color: #8fa3b8; font-size: 8pt; font-weight: 600; text-transform: uppercase; }}
            QCheckBox {{ color: #dfe7ef; font-family: 'Segoe UI'; font-size: 9pt; spacing: 6px; }}
            QPushButton {{ background: #182030; color: #dfe7ef; border: 1px solid #2a3644; border-radius: 7px;
                           padding: 5px 9px; font-family: 'Segoe UI'; font-size: 8.5pt; }}
            QPushButton:hover {{ border-color: {a}; color: {a}; }}
            QPushButton:checked {{ background: {a}; color: #0b1016; border-color: {a}; font-weight: 700; }}
            QPushButton#Danger {{ color: #fca5a5; border-color: rgba(248, 113, 113, 80); }}
            QPushButton#Danger:hover {{ background: rgba(248, 113, 113, 35); border-color: #f87171; color: #fee2e2; }}
            QComboBox {{ background: #141b26; color: #dfe7ef; border: 1px solid #2a3644; border-radius: 6px; padding: 4px 8px; }}
        """)
        racine = QVBoxLayout(self)
        racine.setContentsMargins(0, 0, 0, 0)
        carte = QWidget()
        carte.setObjectName("Carte")
        racine.addWidget(carte)
        lay = QVBoxLayout(carte)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)

        entete = QHBoxLayout()
        titre = QLabel(f"Arcadia — Paramètres (v{core.VERSION})")
        titre.setObjectName("Titre")
        titre.setCursor(Qt.CursorShape.SizeAllCursor)
        entete.addWidget(titre)
        entete.addStretch(1)
        fermer = QPushButton("✕")
        fermer.setFixedSize(22, 22)
        fermer.setStyleSheet("padding: 0px; border-radius: 6px; font-weight: 700;")
        fermer.setCursor(Qt.CursorShape.PointingHandCursor)
        fermer.clicked.connect(self.close)
        entete.addWidget(fermer)
        lay.addLayout(entete)

        lbl_pos = QLabel("Position")
        lbl_pos.setObjectName("Section")
        lay.addWidget(lbl_pos)
        pos_row = QHBoxLayout()
        pos_row.setSpacing(5)
        for bord, txt in (("haut", "Haut"), ("bas", "Bas"), ("gauche", "Gauche"), ("droite", "Droite")):
            b = QPushButton(txt)
            b.setCheckable(True)
            b.setChecked(self.barre.r.bord == bord)
            b.clicked.connect(lambda _=False, bd=bord: (self.barre._changer(bord=bd), self.close()))
            pos_row.addWidget(b)
        lay.addLayout(pos_row)

        ecrans = QApplication.screens()
        if len(ecrans) > 1:
            combo = QComboBox()
            combo.addItem("Écran principal", "")
            for i, e in enumerate(ecrans, 1):
                combo.addItem(f"Écran {i} ({e.name()})", e.name())
            combo.setCurrentIndex(max(0, combo.findData(self.barre.r.ecran)))
            combo.currentIndexChanged.connect(lambda _i: self.barre._changer(ecran=combo.currentData()))
            lay.addWidget(combo)

        lbl_opt = QLabel("Options")
        lbl_opt.setObjectName("Section")
        lay.addWidget(lbl_opt)
        for txt, checked, fn in (
            (f"Rétractable ({self.barre.r.delai:g} s)", self.barre.r.masquage, lambda v: self.barre._changer(masquage=v)),
            ("Afficher le nom sous les icônes", self.barre.r.afficher_noms, lambda v: self.barre._changer(afficher_noms=v)),
            ("Toutes les catégories en ligne", self.barre.r.affichage_en_ligne, lambda v: self.barre._changer(affichage_en_ligne=v)),
            ("Lancer avec Windows", core.demarrage_windows().exists(), lambda _v: self.barre._basculer_demarrage()),
            ("Raccourci global Alt+Espace", self.barre.r.raccourci_clavier, lambda _v: self.barre._basculer_raccourci()),
        ):
            cb = QCheckBox(txt)
            cb.setChecked(checked)
            cb.toggled.connect(fn)
            lay.addWidget(cb)

        lbl_act = QLabel("Outils & Mise à jour")
        lbl_act.setObjectName("Section")
        lay.addWidget(lbl_act)
        g1 = QHBoxLayout()
        g1.setSpacing(6)
        b_style = QPushButton("Style, couleurs…")
        b_style.clicked.connect(lambda: (self.close(), self.barre._ouvrir_style()))
        b_org = QPushButton("Organiser la barre…")
        b_org.clicked.connect(lambda: (self.close(), self.barre._ouvrir_organiser()))
        g1.addWidget(b_style)
        g1.addWidget(b_org)
        lay.addLayout(g1)

        g1b = QHBoxLayout()
        g1b.setSpacing(6)
        b_cat = QPushButton("Nouvelle catégorie…")
        b_cat.clicked.connect(lambda: (self.close(), self.barre._nouvelle_categorie()))
        b_act_ico = QPushButton("Actualiser icônes")
        b_act_ico.clicked.connect(lambda: (self.close(), self.barre._actualiser_icones()))
        g1b.addWidget(b_cat)
        g1b.addWidget(b_act_ico)
        lay.addLayout(g1b)

        g2 = QHBoxLayout()
        g2.setSpacing(6)
        b_ranger = QPushButton("Ranger bureau…")
        b_ranger.clicked.connect(lambda: (self.close(), self.barre._ranger_bureau()))
        b_nettoyer = QPushButton("Nettoyer doublons")
        b_nettoyer.clicked.connect(lambda: (self.close(), self.barre._nettoyer_doublons()))
        b_dossier = QPushButton("Dossier")
        b_dossier.clicked.connect(lambda: (self.close(), core.ouvrir_emplacement(core.dossier(self.barre.r.categorie))))
        g2.addWidget(b_ranger)
        g2.addWidget(b_nettoyer)
        g2.addWidget(b_dossier)
        lay.addLayout(g2)

        g3 = QHBoxLayout()
        g3.setSpacing(6)
        b_exp = QPushButton("Exporter")
        b_exp.clicked.connect(lambda: (self.close(), self.barre._exporter_config()))
        b_imp = QPushButton("Importer")
        b_imp.clicked.connect(lambda: (self.close(), self.barre._importer_config()))
        b_maj = QPushButton("Vérifier MAJ")
        b_maj.clicked.connect(lambda: (self.close(), self.barre._verifier_maj(silencieux=False)))
        g3.addWidget(b_exp)
        g3.addWidget(b_imp)
        g3.addWidget(b_maj)
        lay.addLayout(g3)

        if self.barre._maj_lien:
            b_inst = QPushButton(f"Installer la mise à jour v{self.barre._maj_version}…")
            b_inst.setChecked(True)
            b_inst.clicked.connect(lambda: (self.close(), self.barre._ouvrir_maj()))
            lay.addWidget(b_inst)

        b_quit = QPushButton("Quitter Arcadia")
        b_quit.setObjectName("Danger")
        b_quit.clicked.connect(QApplication.quit)
        lay.addWidget(b_quit)

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self._decalage = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            e.accept()

    def mouseMoveEvent(self, e) -> None:
        if self._decalage is not None and (e.buttons() & Qt.MouseButton.LeftButton):
            self.move(e.globalPosition().toPoint() - self._decalage)
            e.accept()

    def mouseReleaseEvent(self, _e) -> None:
        self._decalage = None
        self.barre._pos_parametres = self.frameGeometry().topLeft()

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.close()

    def ouvrir(self) -> None:
        self.adjustSize()
        pos = getattr(self.barre, "_pos_parametres", None)
        if pos is None:
            ecran = self.barre._ecran_cible()
            pos = QPoint(ecran.x() + (ecran.width() - self.width()) // 2,
                         ecran.y() + (ecran.height() - self.height()) // 2)
        self.move(pos)
        self.show()
        self.raise_()
        self.activateWindow()


class AvisBarre(QWidget):
    """Message NON bloquant, affiche juste sous la barre (au-dessus si elle est en bas).
    Une fenetre modale passait derriere la barre (toujours au premier plan) et bloquait tout."""

    def __init__(self, barre: "Barre") -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.barre = barre
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.est_question = False
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 12, 12, 12)
        lay.setSpacing(10)
        self.texte = QLabel()
        self.texte.setWordWrap(True)
        self.texte.setMinimumWidth(260)
        self.texte.setMaximumWidth(480)
        lay.addWidget(self.texte, 1)
        self.zone_boutons = QHBoxLayout()
        self.zone_boutons.setSpacing(6)
        lay.addLayout(self.zone_boutons)
        self.btn_fermer = QPushButton("✕")
        self.btn_fermer.setFixedSize(24, 24)
        self.btn_fermer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fermer.clicked.connect(self.hide)
        lay.addWidget(self.btn_fermer, 0, Qt.AlignmentFlag.AlignTop)
        self.minuteur = QTimer(self, singleShot=True)
        self.minuteur.timeout.connect(self.hide)
        self.garde = QTimer(self, interval=400)  # reste toujours AU-DESSUS de la barre
        self.garde.timeout.connect(self.raise_)

    def afficher(self, texte: str, boutons: tuple = (), duree_ms: int = 7000) -> None:
        """boutons : ((libelle, action, principal), ...). Sans bouton, le message s'efface seul."""
        while self.zone_boutons.count():
            w = self.zone_boutons.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        a = self.barre.r.accent
        for libelle, action, principal in boutons:
            b = QPushButton(libelle)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                f"QPushButton {{ background: {a if principal else 'rgba(255,255,255,18)'}; color: {'#0b1016' if principal else '#f2f5f8'};"
                f" border: 1px solid {a}; border-radius: 7px; padding: 5px 14px; font-weight: 600; }}"
                "QPushButton:hover { background: #f2f5f8; color: #0b1016; }"
            )
            b.clicked.connect(lambda _=False, act=action: (self.hide(), act()))
            self.zone_boutons.addWidget(b)
        self.btn_fermer.setStyleSheet(
            "QPushButton { background: transparent; color: #9fb0c2; border: none; font-size: 11pt; }"
            "QPushButton:hover { color: #f2f5f8; }"
        )
        self.texte.setStyleSheet("color: #f2f5f8; font-family: 'Segoe UI'; font-size: 10pt; background: transparent;")
        self.texte.setText(texte)
        self.est_question = bool(boutons)
        self.adjustSize()
        self._placer()
        self.show()
        self.raise_()
        self.garde.start()
        if boutons or not duree_ms:
            self.minuteur.stop()
        else:
            self.minuteur.start(duree_ms)

    def _placer(self) -> None:
        b = self.barre
        g, m = b.geometry(), b.marge_ombre
        ecran = b._ecran_cible()
        w, h = self.width(), self.height()
        visible = b.isVisible()
        bord = b.r.bord
        if bord == "haut":
            x, y = g.center().x() - w // 2, (g.bottom() - m + 8) if visible else ecran.top() + 8
        elif bord == "bas":
            x, y = g.center().x() - w // 2, (g.top() + m - 8 - h) if visible else ecran.bottom() - h - 8
        elif bord == "gauche":
            x, y = (g.right() - m + 8) if visible else ecran.left() + 8, g.center().y() - h // 2
        else:
            x, y = (g.left() + m - 8 - w) if visible else ecran.right() - w - 8, g.center().y() - h // 2
        x = max(ecran.left() + 4, min(x, ecran.right() - w - 4))
        y = max(ecran.top() + 4, min(y, ecran.bottom() - h - 4))
        self.move(x, y)

    def hideEvent(self, e) -> None:
        self.garde.stop()
        self.minuteur.stop()
        self.est_question = False
        super().hideEvent(e)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cadre = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(couleur(self.barre.r.accent), 1.4))
        p.setBrush(couleur(self.barre.r.fond, 245))
        p.drawRoundedRect(cadre, 12, 12)


class TravailleurEntretien(QThread):
    """En arriere-plan (la barre ne gele jamais) : vide le bureau dans la barre,
    puis repare ou repere les icones dont le logiciel a disparu."""

    fini = Signal(object, object, object)  # bilan du rangement, icones inactives (ou None), icones reparees

    def run(self) -> None:
        from barre import ranger
        try:
            bilan = ranger.ranger()
        except Exception:
            import traceback
            journal("ERREUR rangement\n" + traceback.format_exc())
            bilan = ranger.Bilan()
        try:
            inactifs, repares = core.verifier_et_reparer()
        except Exception:
            import traceback
            journal("ERREUR verification icones\n" + traceback.format_exc())
            inactifs, repares = None, []
        self.fini.emit(bilan, inactifs, repares)


class Barre(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.setAcceptDrops(True)
        self.setWindowTitle("Arcadia")
        self.r = core.Reglages.lire()
        self.repliee = self.r.masquage  # retractable : cachee au lancement
        self.marge_ombre = 10
        self._maj_lien = ""
        self._maj_version = ""
        self._maj_est_inst = False
        self._verif_thread: VerificateurMaj | None = None
        self._dl_thread: TelechargeurMaj | None = None
        self._construire()
        self.surveillant = QFileSystemWatcher([str(core.dossier(c)) for c in core.categories()], self)
        self.surveillant.directoryChanged.connect(lambda _d: QTimer.singleShot(200, self.remplir))
        self.minuteur = QTimer(self, interval=180)
        self.minuteur.timeout.connect(self._surveiller_souris)
        self.minuteur.start()
        self.filtre_hotkey = FiltreRaccourciGlobal(self._basculer_affichage_global)
        QApplication.instance().installNativeEventFilter(self.filtre_hotkey)
        self.filtre_hotkey.activer(self.r.raccourci_clavier)
        self.appliquer()
        QTimer.singleShot(1500, lambda: self._verifier_maj(silencieux=True))
        # Entretien automatique : bureau vide (tout va dans la barre) et icones cassees reparees.
        self.avis = AvisBarre(self)
        self._entretien_thread: TravailleurEntretien | None = None
        self._entretien_a_refaire = False
        self._entretien_bavard = False
        self._restes_signales: set[str] = set()
        self._attente_bureau = QTimer(self, singleShot=True, interval=2500)  # regroupe les changements
        self._attente_bureau.timeout.connect(self._entretien)
        from barre.ranger import bureau_public
        bureaux = [str(d) for d in (core.bureau(), bureau_public()) if d.is_dir()]
        self.surveillant_bureau = QFileSystemWatcher(bureaux, self)
        self.surveillant_bureau.directoryChanged.connect(lambda _d: self._attente_bureau.start())
        self._entretien_regulier = QTimer(self, interval=10 * 60 * 1000)  # logiciels installes/desinstalles
        self._entretien_regulier.timeout.connect(self._entretien)
        self._entretien_regulier.start()
        QTimer.singleShot(3000, self._entretien)

    # ------------------------------------------------------------ construction
    def _construire(self) -> None:
        self.onglets: dict[str, Onglet] = {}
        self.logo_btn = QPushButton()
        self.logo_btn.setFixedSize(32, 32)
        self.logo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.logo_btn.setToolTip(f"Arcadia v{core.VERSION} — Menu principal")
        logo_png = core.ICI / "arcadia.png"
        if logo_png.is_file():
            self.logo_btn.setIcon(QIcon(str(logo_png)))
            self.logo_btn.setIconSize(QSize(28, 28))
        self.logo_btn.setStyleSheet("background: transparent; border: none; padding: 0px;")
        self.logo_btn.clicked.connect(lambda: self._menu_principal(self.logo_btn.mapToGlobal(self.logo_btn.rect().bottomLeft())))

        self.bloc_logo = QWidget()
        self.bloc_logo.setStyleSheet("background: transparent;")
        bl = QVBoxLayout(self.bloc_logo)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(1)
        bl.addWidget(self.logo_btn, 0, Qt.AlignmentFlag.AlignCenter)
        self.lbl_version = QLabel(f"v{core.VERSION}")
        self.lbl_version.setStyleSheet("color: #9fb0c2; font-size: 6.5pt; font-weight: 600; background: transparent;")
        self.lbl_version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bl.addWidget(self.lbl_version, 0, Qt.AlignmentFlag.AlignCenter)

        self.zone = ZoneDefilante()
        self.zone.setWidgetResizable(True)
        self.zone.setFrameShape(QScrollArea.Shape.NoFrame)
        self.zone.setStyleSheet("background: transparent;")
        self.zone.viewport().setStyleSheet("background: transparent;")
        self.contenu = QWidget()
        self.contenu.setStyleSheet("background: transparent;")
        self.zone.setWidget(self.contenu)
        self.zone.viewport().installEventFilter(self)

        # Conteneur en ligne : chaque categorie a son titre fixe + sa propre zone defilante.
        self.conteneur_ligne = QWidget()
        self.conteneur_ligne.setStyleSheet("background: transparent;")
        self.layout_ligne = QBoxLayout(QBoxLayout.Direction.LeftToRight, self.conteneur_ligne)
        self.layout_ligne.setContentsMargins(0, 0, 0, 0)
        self.layout_ligne.setSpacing(8)

        # Dispositions creees UNE fois ; changer de bord = changer leur direction.
        self.tout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.tout.setSpacing(8)
        self.tetes = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self.tetes.setSpacing(4)
        self._reconstruire_onglets()

        self.roue = Roue()
        self.roue.setToolTip("Paramètres d'Arcadia")
        self.roue.clicked.connect(self._ouvrir_parametres)
        self.loupe = Loupe()
        self.loupe.setToolTip("Rechercher une application ou sur Google (Firefox)")
        self.loupe.clicked.connect(self._basculer_recherche)

        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText("Rechercher ou Google…")
        self.recherche.setClearButtonEnabled(True)
        self.recherche.setFixedWidth(155)
        self.recherche.textChanged.connect(lambda _t: self.remplir())
        self.recherche.returnPressed.connect(self._lancer_premier)
        self.recherche.installEventFilter(self)
        QShortcut(QKeySequence("Ctrl+Return"), self.recherche, activated=self._rechercher_firefox)

        self.btn_firefox = BoutonFirefox()
        self.btn_firefox.clicked.connect(self._rechercher_firefox)

        self.btn_maj = QPushButton("MAJ")
        self.btn_maj.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_maj.setObjectName("BoutonMaj")
        self.btn_maj.setToolTip("Une nouvelle version est disponible")
        self.btn_maj.clicked.connect(self._ouvrir_maj)
        self.btn_maj.hide()

        self.btn_ajouter = BoutonAjouter()
        self.btn_ajouter.clicked.connect(self._ouvrir_ajouter)

        self.bloc_outils = QWidget()
        self.layout_outils = QBoxLayout(QBoxLayout.Direction.LeftToRight, self.bloc_outils)
        self.layout_outils.setContentsMargins(0, 0, 0, 0)
        self.layout_outils.setSpacing(6)
        self.layout_outils.addWidget(self.recherche)
        self.layout_outils.addWidget(self.btn_maj)
        self.layout_outils.addWidget(self.loupe)
        self.layout_outils.addWidget(self.btn_ajouter)
        self.layout_outils.addWidget(self.roue)

        self.tout.addWidget(self.bloc_logo, 0, Qt.AlignmentFlag.AlignCenter)
        self.tout.addLayout(self.tetes)
        self.tout.addWidget(self.conteneur_ligne, 1)
        self.tout.addWidget(self.zone, 1)
        self.tout.addWidget(self.bloc_outils, 0, Qt.AlignmentFlag.AlignCenter)
        self.rangee = QBoxLayout(QBoxLayout.Direction.LeftToRight, self.contenu)
        self.rangee.setContentsMargins(0, 2, 0, 2)
        self.rangee.setSpacing(6)

    def _reconstruire_onglets(self) -> None:
        while self.tetes.count():
            item = self.tetes.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.onglets.clear()
        for cat in core.categories():
            bouton = Onglet(cat, self)
            bouton.clicked.connect(lambda _=False, c=cat: self.choisir(c))
            self.onglets[cat] = bouton
            self.tetes.addWidget(bouton)

    # ------------------------------------------------------------ recherche
    def _liste(self, categorie: str | None = None) -> list[Path]:
        texte = self.recherche.text().strip().lower() if self.recherche.isVisible() else ""
        if texte and categorie is None and not self.r.affichage_en_ligne:
            # Recherche globale dans toutes les categories quand l'utilisateur tape un nom.
            tous: list[Path] = []
            for cat in core.categories():
                tous.extend(c for c in core.elements(cat) if texte in core.nom(c).lower())
            return tous + self._installes_trouves(texte, tous)
        cat = categorie or self.r.categorie
        liste = core.elements(cat)
        return [c for c in liste if texte in core.nom(c).lower()] if texte else liste

    # Logiciels / jeux installes (Menu Demarrer), proposes dans la recherche en plus des icones de la barre.
    _cache_installes: list[Path] = []
    _cache_installes_t: float = 0.0

    def _programmes_installes(self) -> list[Path]:
        if time.monotonic() - self._cache_installes_t > 60 or not self._cache_installes:
            try:
                self._cache_installes = core.programmes_menu_demarrer()
            except OSError:
                self._cache_installes = []
            self._cache_installes_t = time.monotonic()
        return self._cache_installes

    def _installes_trouves(self, texte: str, deja: list[Path]) -> list[Path]:
        noms_barre = {core.nom(c).lower() for cat in core.categories() for c in core.elements(cat)}
        noms_barre.update(core.nom(c).lower() for c in deja)
        return [p for p in self._programmes_installes()
                if texte in core.nom(p).lower() and core.nom(p).lower() not in noms_barre][:40]

    @staticmethod
    def _est_installe_externe(chemin: Path) -> bool:
        """Vrai si l'icone vient du Menu Demarrer (pas d'un raccourci range dans la barre)."""
        try:
            chemin.resolve().relative_to(core.RACCOURCIS.resolve())
            return False
        except ValueError:
            return True

    def _basculer_recherche(self) -> None:
        if self.recherche.text().strip():
            self._lancer_premier()
            return
        self.activateWindow()
        self.recherche.setFocus()
        self.recherche.selectAll()

    def _lancer_premier(self) -> None:
        cats = core.categories() if self.r.affichage_en_ligne else [self.r.categorie]
        for cat in cats:
            liste = self._liste(cat)
            if liste:
                self._lancer(liste[0])
                return
        texte = self.recherche.text().strip().lower()
        if texte:
            # Rien dans la barre : essaie les autres categories puis les logiciels installes.
            trouves = self._liste() if not self.r.affichage_en_ligne else []
            trouves = trouves or self._installes_trouves(texte, [])
            if trouves:
                self._lancer(trouves[0])
                return
        # Aucun raccourci local trouve : lance Google dans Firefox automatiquement.
        self._rechercher_firefox()

    def _rechercher_firefox(self) -> None:
        q = self.recherche.text().strip() or "Google"
        core.rechercher_google_firefox(q)

    def wheelEvent(self, e) -> None:
        if not self.r.affichage_en_ligne:
            self.zone.wheelEvent(e)
            if e.isAccepted():
                return
        super().wheelEvent(e)

    def eventFilter(self, objet, e) -> bool:
        from PySide6.QtCore import QEvent
        if objet is self.recherche and e.type() == QEvent.Type.KeyPress and e.key() == Qt.Key.Key_Escape:
            if self.r.affichage_en_ligne:
                self.recherche.clear()
                self.recherche.clearFocus()
            else:
                self._basculer_recherche()
            return True
        return super().eventFilter(objet, e)

    def appliquer(self) -> None:
        """(Re)place tout selon le bord, le mode d'affichage et le style courants."""
        horiz = self.r.bord in HORIZONTAL
        sens_h, sens_v = QBoxLayout.Direction.LeftToRight, QBoxLayout.Direction.TopToBottom
        self.tout.setDirection(sens_h if horiz else sens_v)
        self.tetes.setDirection(sens_v)
        self.rangee.setDirection(sens_h if horiz else sens_v)
        self.layout_outils.setDirection(sens_h)
        m = self.marge_ombre + 6
        self.tout.setContentsMargins(m, m, m, m)

        en_ligne = self.r.affichage_en_ligne
        self.conteneur_ligne.setVisible(en_ligne)
        self.zone.setVisible(not en_ligne)
        for cat, bouton in self.onglets.items():
            bouton.setText(cat)
            bouton.setVisible(not en_ligne)
        self.recherche.setVisible(True)
        self.btn_firefox.setVisible(False)
        self.loupe.setVisible(True)
        self.btn_ajouter.setVisible(True)
        self.recherche.setFixedWidth(155 if horiz else 96)

        self.zone.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if horiz else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.zone.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff if horiz else Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._style_onglets()
        self.remplir()

    def _style_onglets(self) -> None:
        a = self.r.accent
        self.setStyleSheet(STYLE_MENUS + f"""
            QPushButton {{ background: rgba(235, 242, 250, 140); border: 1px solid rgba(15, 23, 42, 45);
                           border-radius: {max(4, self.r.arrondi // 2)}px;
                           padding: 2px 8px; color: #0f172a; font-size: 8.5pt; font-weight: 600; }}
            QPushButton:hover {{ color: #0b1016; border-color: {a}; background: rgba(235, 242, 250, 210); }}
            QPushButton:checked {{ color: #0b1016; background: {a}; border-color: {a}; font-weight: 700; }}
            QPushButton#BoutonMaj {{ background: rgba(46, 230, 200, 38); border: 1px solid {a}; color: {a};
                                     font-weight: 600; padding: 2px 7px; font-size: 8pt; }}
            QPushButton#BoutonMaj:hover {{ background: {a}; color: #0b1016; }}
            QLineEdit {{ background: rgba(0,0,0,90); color: #f2f5f8; border: 1px solid {a};
                         border-radius: {max(4, self.r.arrondi // 2)}px; padding: 3px 8px; font-size: 9pt; }}
            QScrollBar {{ background: transparent; height: 6px; width: 6px; }}
            QScrollBar::handle {{ background: {a}; border-radius: 3px; }}
            QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}""")

    def _vider_layout(self, layout: QBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w:
                w.setParent(None)
                w.deleteLater()

    def remplir(self) -> None:
        self._vider_layout(self.rangee)
        self._vider_layout(self.layout_ligne)
        cats = core.categories()
        if self.r.categorie not in cats and cats:
            self.r.categorie = cats[0]
        for cat, bouton in self.onglets.items():
            bouton.setChecked(cat == self.r.categorie)

        horiz = self.r.bord in HORIZONTAL
        total_icones = 0
        if self.r.affichage_en_ligne:
            a = self.r.accent
            premiere = True
            texte_recherche = self.recherche.text().strip()
            for cat in cats:
                liste = self._liste(cat)
                if not liste and texte_recherche:
                    continue
                if not premiere:
                    sep = QFrame()
                    sep.setStyleSheet("background: rgba(159, 176, 194, 75);")
                    if horiz:
                        sep.setFixedWidth(1)
                    else:
                        sep.setFixedHeight(1)
                    self.layout_ligne.addWidget(sep)
                premiere = False

                groupe = QWidget()
                groupe.setProperty("categorie", cat)
                groupe.setStyleSheet("background: transparent;")
                gl = QVBoxLayout(groupe)
                gl.setContentsMargins(2, 0, 2, 0)
                gl.setSpacing(3)

                lbl = QLabel(cat.upper())
                lbl.setFixedHeight(16)
                lbl.setStyleSheet(
                    f"color: {a}; font-size: 7.5pt; font-weight: 700; letter-spacing: 0.9px; background: transparent;"
                )
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter if horiz else Qt.AlignmentFlag.AlignLeft)
                gl.addWidget(lbl)

                scroll = ZoneDefilante()
                scroll.setWidgetResizable(True)
                scroll.setFrameShape(QScrollArea.Shape.NoFrame)
                scroll.setStyleSheet("background: transparent;")
                scroll.viewport().setStyleSheet("background: transparent;")
                scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if horiz else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff if horiz else Qt.ScrollBarPolicy.ScrollBarAsNeeded)
                scroll.viewport().installEventFilter(self)

                bloc_icones = QWidget()
                bloc_icones.setProperty("categorie", cat)
                bloc_icones.setStyleSheet("background: transparent;")
                flux = QBoxLayout(QBoxLayout.Direction.LeftToRight if horiz else QBoxLayout.Direction.TopToBottom, bloc_icones)
                flux.setContentsMargins(0, 0, 0, 0)
                flux.setSpacing(2)
                for chemin in liste:
                    icone = Icone(chemin, self.r)
                    icone.setProperty("categorie", cat)
                    icone.lancee.connect(self._lancer)
                    icone.menu.connect(self._menu_icone)
                    flux.addWidget(icone)
                    total_icones += 1
                if not liste:
                    vide = QLabel("Vide")
                    vide.setStyleSheet("color: #64748b; font-size: 8pt; padding: 6px;")
                    flux.addWidget(vide)
                flux.addStretch(1)
                scroll.setWidget(bloc_icones)
                gl.addWidget(scroll, 1)

                poids = max(1, min(len(liste), 16))
                self.layout_ligne.addWidget(groupe, poids)
        else:
            liste = self._liste()
            if horiz:
                for chemin in liste:
                    icone = Icone(chemin, self.r)
                    icone.setProperty("categorie", self.r.categorie)
                    icone.lancee.connect(self._lancer)
                    icone.menu.connect(self._menu_icone)
                    self.rangee.addWidget(icone)
                    total_icones += 1
            else:
                grille_w = QWidget()
                grille_w.setStyleSheet("background: transparent;")
                grille = QGridLayout(grille_w)
                grille.setContentsMargins(0, 2, 0, 2)
                grille.setHorizontalSpacing(6)
                grille.setVerticalSpacing(6)
                w_ic = max(int(self.r.taille * 1.45), 52) if self.r.afficher_noms else int(self.r.taille * 1.45)
                bords = 2 * (self.marge_ombre + 6)
                largeur_dispo = max(w_ic * 3 + 24, self.bloc_outils.sizeHint().width() + 8)
                cols = max(2, largeur_dispo // (w_ic + 6))
                for idx, chemin in enumerate(liste):
                    icone = Icone(chemin, self.r)
                    icone.setProperty("categorie", self.r.categorie)
                    icone.lancee.connect(self._lancer)
                    icone.menu.connect(self._menu_icone)
                    grille.addWidget(icone, idx // cols, idx % cols, Qt.AlignmentFlag.AlignCenter)
                    total_icones += 1
                for c in range(cols):
                    grille.setColumnStretch(c, 1)
                self.rangee.addWidget(grille_w)
            if not liste:
                vide = QLabel("Glisse ici des raccourcis")
                vide.setStyleSheet("color: #7f93a8;")
                self.rangee.addWidget(vide)
            self.rangee.addStretch(1)
        self._placer(total_icones)

    # ------------------------------------------------------------ position
    def _screen_cible(self):
        ecrans = QApplication.screens()
        if self.r.ecran:
            for e in ecrans:
                if e.name() == self.r.ecran:
                    return e
        return QApplication.primaryScreen()

    def _ecran_cible(self) -> QRect:
        return self._screen_cible().availableGeometry()

    def _placer(self, total_icones: int | None = None) -> None:
        scr = self._screen_cible()
        ecran = scr.availableGeometry()
        reel = scr.geometry()
        horiz = self.r.bord in HORIZONTAL
        bords = 2 * (self.marge_ombre + 6)
        h_icone = int(self.r.taille * 1.45) + (14 if self.r.afficher_noms else 0)
        w_icone = max(int(self.r.taille * 1.45), 52) if self.r.afficher_noms else h_icone
        extra_ligne = 32 if (horiz and self.r.affichage_en_ligne) else (16 if horiz else 0)
        cote = (h_icone if horiz else w_icone) + bords + extra_ligne
        onglets = self.tetes.sizeHint() if not self.r.affichage_en_ligne else QSize(0, 0)
        outils_sz = self.bloc_outils.sizeHint()
        if total_icones is None:
            total_icones = sum(len(core.elements(c)) for c in core.categories()) if self.r.affichage_en_ligne else len(core.elements(self.r.categorie))
        n = max(1, total_icones)
        nb_cats = len(core.categories()) if self.r.affichage_en_ligne else 1
        pas = (w_icone if horiz else h_icone) + 4
        if horiz:
            rangee = n * pas + max(0, nb_cats - 1) * 16
            longueur_voulue = self.bloc_logo.sizeHint().width() + onglets.width() + rangee + outils_sz.width() + self.tout.spacing() * 3 + bords + 16
            cote = max(cote, self.bloc_logo.sizeHint().height() + bords, onglets.height() + bords, outils_sz.height() + bords)
        else:
            largeur_dispo = max(w_icone * 3 + 24, outils_sz.width() + 8)
            cols = max(2, largeur_dispo // (w_icone + 6))
            lignes = math.ceil(n / cols) if not self.r.affichage_en_ligne else n
            rangee = lignes * (h_icone + 6) + max(0, nb_cats - 1) * 16
            cote = max(cote, largeur_dispo + bords, onglets.width() + bords, outils_sz.width() + bords)
            longueur_voulue = self.bloc_logo.sizeHint().height() + onglets.height() + rangee + outils_sz.height() + self.tout.spacing() * 3 + bords + 24 * nb_cats
        etendue = ecran.width() if horiz else ecran.height()
        if self.r.longueur:
            longueur_voulue = int(etendue * self.r.longueur / 100)
        longueur = min(longueur_voulue, etendue - 40)
        cote += max(0, int(self.r.epaisseur))
        if horiz:
            x = ecran.x() + (ecran.width() - longueur) // 2
            y = ecran.y() - self.marge_ombre if self.r.bord == "haut" else ecran.bottom() - cote + self.marge_ombre + 1
            geo = QRect(x, y, longueur, cote)
            if self.r.bord == "haut":
                bande = QRect(reel.x(), reel.y(), reel.width(), max(12, ecran.y() - reel.y() + 12))
            else:
                bande = QRect(reel.x(), ecran.bottom() - 12, reel.width(), max(12, reel.bottom() - ecran.bottom() + 13))
        else:
            y = ecran.y() + (ecran.height() - longueur) // 2
            x = ecran.x() - self.marge_ombre if self.r.bord == "gauche" else ecran.right() - cote + self.marge_ombre + 1
            geo = QRect(x, y, cote, longueur)
            if self.r.bord == "gauche":
                bande = QRect(reel.x() - 6, reel.y(), max(16, ecran.x() - reel.x() + 18), reel.height())
            else:
                bande = QRect(ecran.right() - 12, reel.y(), max(16, reel.right() - ecran.right() + 18), reel.height())
        self.zone_appel = bande
        self.setGeometry(geo)
        self.setVisible(not (self.r.masquage and self.repliee))

    def _surveiller_souris(self) -> None:
        # Journal de diagnostic (barre qui ne se retracte plus, 2026-11-23) : erreurs + changements d'etat.
        avant = self.repliee
        try:
            self._surveiller_souris_()
        except Exception:
            import traceback
            journal("ERREUR\n" + traceback.format_exc())
        if avant != self.repliee:
            journal(f"{'cachee' if self.repliee else 'ouverte'} souris={QCursor.pos().toTuple()} barre={self.geometry().getRect()}")

    def _surveiller_souris_(self) -> None:
        """Retractable : souris IMMOBILE dans la zone d'appel pendant `delai` s -> la barre sort ;
        souris hors de la barre -> elle rentre aussitot. Evite les apparitions intempestives."""
        if not self.r.masquage:
            if self.repliee:
                self.repliee = False
                self._placer()
            return
        panneau = getattr(self, "_panneau_params", None)
        if (QApplication.activePopupWidget() or QApplication.activeModalWidget()
                or (panneau is not None and panneau.isVisible())
                or (self.recherche.isVisible() and self.recherche.hasFocus())
                or (getattr(self, "avis", None) is not None and self.avis.est_question and self.avis.isVisible())):
            return  # menu, fenetre Style ou question sous la barre : on ne bouge pas
        pos = QCursor.pos()
        if not self.repliee:
            # Tolerance : marge de 40 px et `delai_sortie` s hors de la barre avant de la cacher
            # (un clic qui deborde un peu ne la fait plus disparaitre, user 2026-11-23).
            if self.geometry().adjusted(-40, -40, 40, 40).contains(pos):
                self._sortie_depuis = None
                self._garder_jusqua = 0  # la souris est arrivee : regle normale ensuite
                return
            if time.monotonic() < getattr(self, "_garder_jusqua", 0):
                return  # ouverte par le raccourci : on laisse le temps d'y aller
            if getattr(self, "_sortie_depuis", None) is None:
                self._sortie_depuis = time.monotonic()
            elif time.monotonic() - self._sortie_depuis >= self.r.delai_sortie:
                self._sortie_depuis = None
                self.repliee = True
                self._placer()
            return
        zone = getattr(self, "zone_appel", QRect())
        if not zone.contains(pos):
            self._immobile_depuis = None
            return
        dernier = getattr(self, "_derniere_pos", None)
        self._derniere_pos = pos
        if dernier is None or (pos - dernier).manhattanLength() > 3 or getattr(self, "_immobile_depuis", None) is None:
            self._immobile_depuis = time.monotonic()  # la souris a bouge : on recommence a compter
            return
        if time.monotonic() - self._immobile_depuis >= self.r.delai:
            self.repliee = False
            self._immobile_depuis = None
            self._placer()
            self.raise_()

    # ------------------------------------------------------------ dessin
    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        m = self.marge_ombre
        cadre = QRectF(self.rect()).adjusted(m, m, -m, -m)
        rayon = min(self.r.arrondi, cadre.height() / 2, cadre.width() / 2)
        if self.r.ombre:
            for i in range(m, 0, -2):
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(0, 0, 0, int(26 * (1 - i / m)) + 4))
                p.drawRoundedRect(cadre.adjusted(-i, -i + 2, i, i + 2), rayon + i, rayon + i)
        chemin = QPainterPath()
        chemin.addRoundedRect(cadre, rayon, rayon)
        alpha = int(255 * self.r.opacite / 100)
        p.fillPath(chemin, couleur(self.r.fond, alpha))
        if self.r.verre:
            verre = QLinearGradient(cadre.topLeft(), cadre.bottomLeft())
            verre.setColorAt(0.0, QColor(255, 255, 255, 38))
            verre.setColorAt(0.5, QColor(255, 255, 255, 8))
            verre.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillPath(chemin, verre)
        if self.r.bordure_lumineuse:
            for largeur, a in ((6, 40), (3, 90)):
                p.setPen(QPen(couleur(self.r.accent, a), largeur))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(chemin)
        p.setPen(QPen(couleur(self.r.accent if self.r.bordure_lumineuse else self.r.bordure, 220), 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(chemin)

    # ------------------------------------------------------------ actions
    def ouvrir_maintenant(self) -> None:
        """Raccourci du bureau : la barre sort tout de suite et reste 8 s, le temps d'y aller
        (ensuite elle se cache comme d'habitude quand la souris s'en va)."""
        self.repliee = False
        self._sortie_depuis = None
        self._garder_jusqua = time.monotonic() + 8
        journal("ouverte par le raccourci du bureau")
        self._placer()
        self.show()
        self.raise_()

    def choisir(self, categorie: str) -> None:
        self.r.categorie = categorie
        self.r.ecrire()
        self.remplir()

    def _basculer_affichage_global(self) -> None:
        if self.isVisible() and not self.repliee:
            if self.r.masquage:
                self.repliee = True
                self._placer()
            else:
                self.hide()
        else:
            self.ouvrir_maintenant()
            self.activateWindow()
            if self.recherche.isVisible():
                self.recherche.setFocus()

    def _ouvrir_parametres(self) -> None:
        panneau = getattr(self, "_panneau_params", None)
        if panneau is not None and panneau.isVisible():
            panneau.close()
            return
        self._panneau_params = PanneauParametres(self)
        self._panneau_params.ouvrir()

    def _lancer(self, chemin: Path) -> None:
        if self._icone_disparue(chemin):
            self._proposer_suppression(chemin)
            return
        try:
            core.lancer(chemin)
        except OSError as exc:
            self.avis.afficher(f"Impossible de lancer « {core.nom(chemin)} » :\n{exc}", (
                ("Supprimer l'icône", lambda: self._supprimer_inactive(chemin), False),
                ("Fermer", lambda: None, True),
            ))

    @staticmethod
    def _icone_disparue(chemin: Path) -> bool:
        if str(chemin) in INACTIFS or not chemin.exists():
            return True
        if chemin.suffix.lower() == ".lnk":  # verification immediate, sans attendre l'entretien
            return core._chemin_disparu(core.infos_raccourci(chemin)[0])
        return False

    def _proposer_suppression(self, chemin: Path) -> None:
        # Sans cela, Windows ouvre sa propre fenetre « Probleme de raccourci », cachee derriere la barre.
        self.avis.afficher(
            f"« {core.nom(chemin)} » est introuvable : le logiciel a été désinstallé ou déplacé.\n"
            "Voulez-vous supprimer l'icône inactive ?",
            (("Supprimer", lambda: self._supprimer_inactive(chemin), True),
             ("Garder", lambda: None, False)),
        )

    def _supprimer_inactive(self, chemin: Path) -> None:
        try:
            if chemin.exists():
                core.mettre_a_la_corbeille(chemin)
            INACTIFS.discard(str(chemin))
            self.remplir()
            self.avis.afficher(f"Icône « {core.nom(chemin)} » supprimée (récupérable dans la Corbeille).", duree_ms=4000)
        except OSError as exc:
            self.avis.afficher(f"Impossible de supprimer l'icône :\n{exc}")

    # ------------------------------------------------------------ entretien automatique
    def _entretien(self, bavard: bool = False) -> None:
        """Lance l'entretien en arriere-plan ; s'il tourne deja, il sera refait juste apres."""
        self._entretien_bavard = self._entretien_bavard or bavard
        if self._entretien_thread is not None and self._entretien_thread.isRunning():
            self._entretien_a_refaire = True
            return
        self._entretien_thread = TravailleurEntretien(self)
        self._entretien_thread.fini.connect(self._fin_entretien)
        self._entretien_thread.start()

    def _fin_entretien(self, bilan, inactifs, repares) -> None:
        if inactifs is not None:
            INACTIFS.clear()
            INACTIFS.update(str(f) for f in inactifs)
        if repares or bilan.repares:
            _CACHE_ICONES.clear()  # icones remplacees : recharger leur image
        self.remplir()
        nouveaux_restes = set(bilan.restes) - self._restes_signales
        self._restes_signales |= set(bilan.restes)
        morceaux = []
        if bilan.ranges or bilan.doublons or bilan.repares or nouveaux_restes:
            morceaux.append(bilan.texte())
        if repares:
            morceaux.append(f"{len(repares)} icône(s) réparée(s) : {', '.join(repares)}.")
        if self._entretien_bavard:
            if not morceaux:
                morceaux.append("Le bureau est déjà rangé.")
            if INACTIFS:
                morceaux.append(f"{len(INACTIFS)} icône(s) grisée(s) : logiciel introuvable "
                                "(cliquez dessus pour la supprimer).")
        self._entretien_bavard = False
        if morceaux:
            self.avis.afficher("\n".join(morceaux), duree_ms=9000)
        if self._entretien_a_refaire:
            self._entretien_a_refaire = False
            QTimer.singleShot(500, self._entretien)

    def _lancer_admin(self, chemin: Path) -> None:
        try:
            core.lancer_admin(chemin)
        except OSError as exc:
            QMessageBox.warning(self, "Arcadia", f"Impossible de lancer en administrateur :\n{exc}")

    def _renommer_icone(self, chemin: Path) -> None:
        nouveau, ok = QInputDialog.getText(self, "Renommer", "Nouveau nom :", text=chemin.stem)
        if ok and nouveau.strip():
            try:
                core.renommer(chemin, nouveau)
                self.remplir()
            except OSError as exc:
                QMessageBox.warning(self, "Arcadia", f"Impossible de renommer :\n{exc}")

    def _menu_icone(self, chemin: Path, pos: QPoint) -> None:
        menu = QMenu(self)
        menu.addAction("Lancer", lambda: self._lancer(chemin))
        menu.addAction("Lancer en administrateur", lambda: self._lancer_admin(chemin))
        if self._est_installe_externe(chemin):
            # Logiciel trouve dans le Menu Demarrer : on ne touche jamais au fichier d'origine.
            ajout = menu.addMenu("Ajouter à la barre")
            for c in core.categories():
                ajout.addAction(c, lambda dest=c: (core.ajouter(chemin, dest, deplacer=False), self.remplir()))
            menu.addAction("Ouvrir l'emplacement", lambda: core.ouvrir_emplacement(chemin))
            menu.exec(pos)
            return
        cat_actuelle = chemin.parent.name
        autres = [c for c in core.categories() if c != cat_actuelle]
        if len(autres) == 1:
            menu.addAction(f"Déplacer vers {autres[0]}", lambda: (core.changer_categorie(chemin, autres[0]), self.remplir()))
        elif autres:
            depl = menu.addMenu("Déplacer vers")
            for c in autres:
                depl.addAction(c, lambda dest=c: (core.changer_categorie(chemin, dest), self.remplir()))
        menu.addAction("Renommer…", lambda: self._renommer_icone(chemin))
        menu.addAction("Ouvrir l'emplacement", lambda: core.ouvrir_emplacement(chemin))
        menu.addSeparator()
        menu.addAction("Remettre sur le bureau", lambda: (core.remettre_sur_bureau(chemin), self.remplir()))
        menu.addAction("Mettre à la corbeille", lambda: self._supprimer_icone(chemin))
        menu.exec(pos)

    def _supprimer_icone(self, chemin: Path) -> None:
        try:
            core.mettre_a_la_corbeille(chemin)
            self.remplir()
        except OSError as exc:
            QMessageBox.warning(self._parent_dialogue(), "Arcadia", str(exc))

    def _nettoyer_doublons(self) -> None:
        bilan = core.nettoyer_et_reclasser()
        QMessageBox.information(self._parent_dialogue(), "Arcadia — Nettoyage", bilan)
        self.remplir()

    def contextMenuEvent(self, e) -> None:
        self._menu_principal(e.globalPos())

    def _menu_principal(self, pos: QPoint) -> None:
        menu = QMenu(self)
        position = menu.addMenu("Position")
        for bord, texte in (("haut", "En haut"), ("bas", "En bas"), ("gauche", "À gauche"), ("droite", "À droite")):
            a = position.addAction(texte, lambda b=bord: self._changer(bord=b))
            a.setCheckable(True)
            a.setChecked(self.r.bord == bord)

        ecrans = QApplication.screens()
        if len(ecrans) > 1:
            menu_ecran = menu.addMenu("Écran")
            principal = menu_ecran.addAction("Écran principal", lambda: self._changer(ecran=""))
            principal.setCheckable(True)
            principal.setChecked(not self.r.ecran)
            for i, e in enumerate(ecrans, 1):
                act = menu_ecran.addAction(f"Écran {i} ({e.name()})", lambda n=e.name(): self._changer(ecran=n))
                act.setCheckable(True)
                act.setChecked(self.r.ecran == e.name())

        en_ligne = menu.addAction("Afficher toutes les catégories en ligne",
                                  lambda: self._changer(affichage_en_ligne=not self.r.affichage_en_ligne))
        en_ligne.setCheckable(True)
        en_ligne.setChecked(self.r.affichage_en_ligne)
        noms_ico = menu.addAction("Afficher le nom sous les icônes",
                                  lambda: self._changer(afficher_noms=not self.r.afficher_noms))
        noms_ico.setCheckable(True)
        noms_ico.setChecked(self.r.afficher_noms)
        menu.addAction("Nouvelle catégorie…", self._nouvelle_categorie)
        menu.addAction("Style…", self._ouvrir_style)

        masquage = menu.addAction(f"Rétractable (sort après {self.r.delai:g} s immobile au bord)", lambda: self._changer(masquage=not self.r.masquage))
        masquage.setCheckable(True)
        masquage.setChecked(self.r.masquage)

        raccourci = menu.addAction("Raccourci clavier (Alt+Espace)", self._basculer_raccourci)
        raccourci.setCheckable(True)
        raccourci.setChecked(self.r.raccourci_clavier)

        demarrage = menu.addAction("Lancer avec Windows", self._basculer_demarrage)
        demarrage.setCheckable(True)
        demarrage.setChecked(core.demarrage_windows().exists())

        menu.addSeparator()
        maj_menu = menu.addMenu(f"Mises à jour (v{core.VERSION})")
        maj_menu.addAction("Vérifier les mises à jour…", lambda: self._verifier_maj(silencieux=False))
        maj_menu.addAction("Configurer l'URL de mise à jour…", self._configurer_url_maj)
        if self._maj_lien:
            maj_menu.addAction(f"Installer la v{self._maj_version}…", self._ouvrir_maj)

        sauv = menu.addMenu("Sauvegarde")
        sauv.addAction("Exporter les réglages…", self._exporter_config)
        sauv.addAction("Importer les réglages…", self._importer_config)

        menu.addSeparator()
        menu.addAction("Ranger le bureau dans la barre…", self._ranger_bureau)
        menu.addAction("Ouvrir le dossier des raccourcis", lambda: core.ouvrir_emplacement(core.dossier(self.r.categorie)))
        menu.addSeparator()
        menu.addAction("Quitter", QApplication.quit)
        menu.exec(pos)

    def _changer(self, **valeurs) -> None:
        self.r = replace(self.r, **valeurs)
        self.r.ecrire()
        self.appliquer()
        self.update()

    def _basculer_demarrage(self) -> None:
        core.lancer_avec_windows(not core.demarrage_windows().exists())

    def _basculer_raccourci(self) -> None:
        actif = not self.r.raccourci_clavier
        self.filtre_hotkey.activer(actif)
        self._changer(raccourci_clavier=actif)

    def _centre_sous_fenetre(self) -> QPoint:
        panneau = getattr(self, "_panneau_params", None)
        if panneau is not None:
            return panneau.geometry().center()
        ecran = self._ecran_cible()
        return ecran.center()

    def _centrer_dialogue(self, dlg: QWidget) -> None:
        dlg.adjustSize()
        c = self._centre_sous_fenetre()
        dlg.move(c.x() - dlg.width() // 2, c.y() - dlg.height() // 2)

    def _parent_dialogue(self) -> QWidget:
        panneau = getattr(self, "_panneau_params", None)
        return panneau if panneau is not None else self

    def _nouvelle_categorie(self) -> None:
        nom_cat, ok = QInputDialog.getText(self._parent_dialogue(), "Nouvelle catégorie", "Nom de la catégorie :")
        if ok and nom_cat.strip():
            try:
                dossier = core.creer_categorie(nom_cat)
                self.surveillant.addPath(str(dossier))
                self._reconstruire_onglets()
                self.appliquer()
            except ValueError as exc:
                QMessageBox.warning(self._parent_dialogue(), "Arcadia", str(exc))

    def _configurer_url_maj(self) -> None:
        url, ok = QInputDialog.getText(
            self._parent_dialogue(),
            "Source de mise à jour",
            "URL JSON ou API GitHub Releases (ex: https://api.github.com/repos/USER/Arcadia/releases/latest) :",
            text=self.r.url_maj,
        )
        if ok:
            self._changer(url_maj=url.strip())
            if self.r.url_maj:
                self._verifier_maj(silencieux=False)

    def _verifier_maj(self, silencieux: bool = False) -> None:
        url = self.r.url_maj.strip() or core.URL_MAJ_DEFAUT
        self._verif_thread = VerificateurMaj(url)
        self._verif_thread.resultat.connect(lambda d, v, l, inst, err: self._sur_resultat_maj(d, v, l, inst, err, silencieux))
        self._verif_thread.start()

    def _sur_resultat_maj(self, dispo: bool, version: str, lien: str, est_inst: bool, erreur: str, silencieux: bool) -> None:
        parent = self._parent_dialogue()
        if erreur:
            if not silencieux:
                QMessageBox.warning(parent, "Arcadia — Mise à jour", f"Vérification impossible :\n{erreur}")
            return
        if dispo:
            self._maj_version = version
            self._maj_lien = lien
            self._maj_est_inst = est_inst
            self.btn_maj.setText(f"MAJ {version}")
            self.btn_maj.setToolTip(f"Nouvelle version {version} disponible — cliquer pour installer")
            self.btn_maj.show()
            self._placer()
            if not silencieux:
                if QMessageBox.question(parent, "Arcadia — Mise à jour",
                                        f"La version {version} est disponible. Télécharger et installer maintenant ?") == QMessageBox.StandardButton.Yes:
                    self._ouvrir_maj()
        elif not silencieux:
            QMessageBox.information(parent, "Arcadia — Mise à jour", f"Arcadia v{core.VERSION} est à jour.")

    def _ouvrir_maj(self) -> None:
        if not self._maj_lien:
            self._verifier_maj(silencieux=False)
            return
        self.btn_maj.setEnabled(False)
        self.btn_maj.setText("Téléchargement…")
        self._dl_thread = TelechargeurMaj(self._maj_lien, self._maj_est_inst)
        self._dl_thread.termine.connect(self._sur_fin_maj)
        self._dl_thread.start()

    def _sur_fin_maj(self, erreur: str) -> None:
        self.btn_maj.setEnabled(True)
        self.btn_maj.setText(f"MAJ {self._maj_version}")
        if erreur:
            QMessageBox.warning(self._parent_dialogue(), "Arcadia — Mise à jour", f"Téléchargement impossible :\n{erreur}")
            return
        QApplication.quit()

    def _exporter_config(self) -> None:
        parent = self._parent_dialogue()
        chemin, _ = QFileDialog.getSaveFileName(parent, "Exporter la configuration", str(core.ICI / "arcadia_config.zip"), "Archive ZIP (*.zip)")
        if chemin:
            core.exporter_config(Path(chemin))
            QMessageBox.information(parent, "Arcadia", "Configuration exportée.")

    def _importer_config(self) -> None:
        parent = self._parent_dialogue()
        chemin, _ = QFileDialog.getOpenFileName(parent, "Importer la configuration", str(core.ICI), "Archive ZIP (*.zip)")
        if chemin:
            core.importer_config(Path(chemin))
            self.r = core.Reglages.lire()
            self.appliquer()
            QMessageBox.information(parent, "Arcadia", "Configuration restaurée.")

    def _actualiser_icones(self) -> None:
        _CACHE_ICONES.clear()
        core.indexer_raccourcis()
        self.remplir()

    def _ouvrir_ajouter(self) -> None:
        dlg = DialogueAjouterProgramme(self.r.categorie, self.r.accent, None)
        dlg.setWindowFlags(dlg.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self._centrer_dialogue(dlg)
        if dlg.exec():
            self.remplir()

    def _ouvrir_organiser(self) -> None:
        dlg = DialogueOrganiser(self.r.accent, None)
        dlg.setWindowFlags(dlg.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self._centrer_dialogue(dlg)
        dlg.exec()
        self.remplir()

    def _ouvrir_style(self) -> None:
        avant = replace(self.r)
        dialogue = Style(self.r, None)
        dialogue.setWindowFlags(dialogue.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self._centrer_dialogue(dialogue)
        dialogue.change.connect(self._apercu)
        if dialogue.exec():
            self.r.ecrire()
        else:
            self.r = avant
            self._apercu(self.r)

    def _apercu(self, r: core.Reglages) -> None:
        self.r = r
        self._style_onglets()
        self.remplir()
        self.update()

    def _ranger_bureau(self) -> None:
        # Plus de fenetre bloquante : le bilan s'affiche sous la barre quand le rangement est fini.
        self.avis.afficher("Rangement du bureau et vérification des icônes…", duree_ms=0)
        self._entretien(bavard=True)

    # ------------------------------------------------------------ glisser-deposer
    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls() or e.mimeData().hasFormat(MIME_ICONE):
            e.acceptProposedAction()

    def dragMoveEvent(self, e) -> None:
        if e.mimeData().hasUrls() or e.mimeData().hasFormat(MIME_ICONE):
            e.acceptProposedAction()

    def _categorie_au_point(self, pos: QPoint) -> str | None:
        w = self.childAt(pos)
        while w is not None and w is not self:
            cat = w.property("categorie")
            if cat:
                return str(cat)
            w = w.parentWidget()
        return None

    def dropEvent(self, e) -> None:
        pos = e.position().toPoint()
        cat_cible = self._categorie_au_point(pos) if self.r.affichage_en_ligne else self.r.categorie
        if e.mimeData().hasFormat(MIME_ICONE):
            nom = bytes(e.mimeData().data(MIME_ICONE)).decode("utf-8")
            cat_source = next((c for c in core.categories() if (core.dossier(c) / nom).exists()), self.r.categorie)
            noms = [c.name for c in core.elements(cat_source)]
            if nom in noms:
                zone_src = self.conteneur_ligne if self.r.affichage_en_ligne else self.contenu
                ici = zone_src.mapFrom(self, pos)
                horiz = self.r.bord in HORIZONTAL
                icones = [
                    w for w in zone_src.findChildren(Icone)
                    if w.chemin.name != nom and w.property("categorie") == cat_source
                ]
                rang = sum(
                    1 for w in icones
                    if (w.mapTo(zone_src, w.rect().center()).x() < ici.x()
                        if horiz else w.mapTo(zone_src, w.rect().center()).y() < ici.y())
                )
                noms.remove(nom)
                noms.insert(rang, nom)
                core.ecrire_ordre(cat_source, noms)
            e.acceptProposedAction()
            QTimer.singleShot(0, self.remplir)
            return
        for url in e.mimeData().urls():
            chemin = Path(url.toLocalFile())
            if chemin.is_file() and chemin.suffix.lower() in core.EXTENSIONS:
                core.ajouter(chemin, cat_cible)
        self.remplir()


class DialogueAjouterProgramme(QDialog):
    """Permet d'ajouter directement un logiciel du Menu Demarrer ou un .exe/.lnk a la barre."""

    def __init__(self, cat_defaut: str, accent: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Arcadia — Ajouter un logiciel")
        self.resize(520, 440)
        self.setStyleSheet(STYLE_MENUS + f"""
            QLineEdit {{ background: #141b26; color: #f2f5f8; border: 1px solid {accent}; border-radius: 7px; padding: 6px 10px; }}
            QListWidget {{ background: #141b26; color: #dfe7ef; border: 1px solid #2a3644; border-radius: 8px; padding: 4px; }}
            QListWidget::item {{ padding: 5px 8px; border-radius: 5px; }}
            QListWidget::item:selected {{ background: {accent}; color: #0b1016; font-weight: 600; }}
        """)
        lay = QVBoxLayout(self)
        haut = QHBoxLayout()
        self.filtre = QLineEdit()
        self.filtre.setPlaceholderText("Filtrer les logiciels installés (ex: Firefox, Steam)…")
        self.filtre.textChanged.connect(self._filtrer)
        self.combo_cat = QComboBox()
        for c in core.categories():
            self.combo_cat.addItem(c)
        self.combo_cat.setCurrentText(cat_defaut)
        haut.addWidget(self.filtre, 1)
        haut.addWidget(self.combo_cat)
        lay.addLayout(haut)

        self.liste = QListWidget()
        self.liste.setIconSize(QSize(22, 22))
        self.liste.itemDoubleClicked.connect(lambda _it: self._ajouter_selection())
        lay.addWidget(self.liste, 1)

        self._tous = core.programmes_menu_demarrer()
        self._filtrer("")

        bas = QHBoxLayout()
        b_parcourir = QPushButton("Parcourir un fichier (.exe, .lnk)…")
        b_parcourir.clicked.connect(self._parcourir)
        bas.addWidget(b_parcourir)
        bas.addStretch(1)
        b_add = QPushButton("Ajouter à la barre")
        b_add.clicked.connect(self._ajouter_selection)
        bas.addWidget(b_add)
        lay.addLayout(bas)

    def _filtrer(self, texte: str) -> None:
        q = texte.strip().lower()
        self.liste.clear()
        for p in self._tous:
            if q and q not in p.stem.lower():
                continue
            it = QListWidgetItem(icone_de(p), p.stem)
            it.setData(Qt.ItemDataRole.UserRole, str(p))
            self.liste.addItem(it)

    def _ajouter_selection(self) -> None:
        items = self.liste.selectedItems()
        if not items:
            return
        cat = self.combo_cat.currentText()
        for it in items:
            core.ajouter(Path(it.data(Qt.ItemDataRole.UserRole)), cat, deplacer=False)
        self.accept()

    def _parcourir(self) -> None:
        cat = self.combo_cat.currentText()
        chemin, _ = QFileDialog.getOpenFileName(
            self, "Choisir un logiciel ou raccourci", str(core.ICI),
            "Programmes & raccourcis (*.exe *.lnk *.url *.bat *.cmd *.vbs *.ps1)"
        )
        if chemin:
            core.ajouter(Path(chemin), cat, deplacer=False)
            self.accept()


class DialogueOrganiser(QDialog):
    """Fenetre d'organisation multi-categories : glisser-deposer entre listes, trier, supprimer."""

    def __init__(self, accent: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Arcadia — Organiser la barre")
        self.resize(760, 480)
        self.setStyleSheet(STYLE_MENUS + f"""
            QListWidget {{ background: #141b26; color: #dfe7ef; border: 1px solid #2a3644; border-radius: 8px; padding: 4px; }}
            QListWidget::item {{ padding: 4px 6px; border-radius: 5px; }}
            QListWidget::item:selected {{ background: {accent}; color: #0b1016; font-weight: 600; }}
        """)
        racine = QVBoxLayout(self)
        aide = QLabel("Glissez les icônes d'une catégorie à l'autre, ou sélectionnez et utilisez les boutons ci-dessous.")
        aide.setStyleSheet("color: #9fb0c2; font-size: 9pt;")
        racine.addWidget(aide)

        cols = QHBoxLayout()
        cols.setSpacing(10)
        self.listes: dict[str, QListWidget] = {}
        for cat in core.categories():
            col = QVBoxLayout()
            lbl = QLabel(cat)
            lbl.setStyleSheet(f"color: {accent}; font-weight: 700; font-size: 10pt;")
            col.addWidget(lbl)
            lw = QListWidget()
            lw.setDragDropMode(QListWidget.DragDropMode.DragDrop)
            lw.setDefaultDropAction(Qt.DropAction.MoveAction)
            lw.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
            lw.setIconSize(QSize(22, 22))
            for chemin in core.elements(cat):
                item = QListWidgetItem(icone_de(chemin), core.nom(chemin))
                item.setData(Qt.ItemDataRole.UserRole, str(chemin))
                lw.addItem(item)
            self.listes[cat] = lw
            col.addWidget(lw, 1)
            cols.addLayout(col, 1)
        racine.addLayout(cols, 1)

        actions = QHBoxLayout()
        for cat in core.categories():
            b = QPushButton(f"→ {cat}")
            b.clicked.connect(lambda _=False, c=cat: self._deplacer_selection(c))
            actions.addWidget(b)
        actions.addStretch(1)
        b_corb = QPushButton("Mettre à la corbeille")
        b_corb.setStyleSheet("color: #fca5a5; border-color: rgba(248, 113, 113, 80);")
        b_corb.clicked.connect(self._supprimer_selection)
        actions.addWidget(b_corb)
        b_ok = QPushButton("Appliquer et fermer")
        b_ok.clicked.connect(self._appliquer)
        actions.addWidget(b_ok)
        racine.addLayout(actions)

    def _deplacer_selection(self, cible: str) -> None:
        dest = self.listes[cible]
        for cat, lw in self.listes.items():
            if cat == cible:
                continue
            for item in lw.selectedItems():
                lw.takeItem(lw.row(item))
                dest.addItem(item)

    def _supprimer_selection(self) -> None:
        for lw in self.listes.values():
            for item in lw.selectedItems():
                p = Path(item.data(Qt.ItemDataRole.UserRole))
                if p.exists():
                    try:
                        core.mettre_a_la_corbeille(p)
                    except OSError:
                        pass
                lw.takeItem(lw.row(item))

    def _appliquer(self) -> None:
        for cat, lw in self.listes.items():
            noms: list[str] = []
            for i in range(lw.count()):
                p = Path(lw.item(i).data(Qt.ItemDataRole.UserRole))
                if p.exists() and p.parent.name != cat:
                    p = core.changer_categorie(p, cat)
                noms.append(p.name)
            core.ecrire_ordre(cat, noms)
        self.accept()


class Style(QDialog):
    """Menu « Style » : transparence, angles, couleurs, effets — apercu en direct sur la barre."""

    change = Signal(object)

    def __init__(self, reglages: core.Reglages, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Arcadia — Style")
        self.r = reglages
        form = QFormLayout(self)
        form.setSpacing(10)
        titre = QLabel("Arcadia — Style")
        titre.setStyleSheet("font-size: 14pt; font-weight: 600; color: #f2f5f8;")
        form.addRow(titre)
        self.opacite = self._curseur(20, 100, reglages.opacite, "%", lambda v: self._maj(opacite=v))
        form.addRow("Opacité", self.opacite[0])
        self.arrondi = self._curseur(0, 40, reglages.arrondi, " px", lambda v: self._maj(arrondi=v))
        form.addRow("Arrondi des angles", self.arrondi[0])
        self.taille = self._curseur(24, 72, reglages.taille, " px", lambda v: self._maj(taille=v))
        form.addRow("Taille des icônes", self.taille[0])
        # Delai d'apparition (barre retractable), au dixieme de seconde.
        ligne = QWidget(); h = QHBoxLayout(ligne); h.setContentsMargins(0, 0, 0, 0)
        delai = QSlider(Qt.Orientation.Horizontal); delai.setRange(5, 50); delai.setValue(int(reglages.delai * 10))
        lbl = QLabel(f"{reglages.delai:.1f} s"); lbl.setMinimumWidth(48)
        delai.valueChanged.connect(lambda v: (lbl.setText(f"{v / 10:.1f} s"), self._maj(delai=v / 10)))
        h.addWidget(delai); h.addWidget(lbl)
        form.addRow("Délai d'apparition", ligne)
        ligne2 = QWidget(); h2 = QHBoxLayout(ligne2); h2.setContentsMargins(0, 0, 0, 0)
        sortie = QSlider(Qt.Orientation.Horizontal); sortie.setRange(3, 50); sortie.setValue(int(reglages.delai_sortie * 10))
        lbl2 = QLabel(f"{reglages.delai_sortie:.1f} s"); lbl2.setMinimumWidth(48)
        sortie.valueChanged.connect(lambda v: (lbl2.setText(f"{v / 10:.1f} s"), self._maj(delai_sortie=v / 10)))
        h2.addWidget(sortie); h2.addWidget(lbl2)
        form.addRow("Délai de disparition", ligne2)
        # Dimensions : 0 = Auto (comme avant).
        for champ, texte, maxi, unite in (("longueur", "Longueur de la barre", 100, " %"),
                                           ("epaisseur", "Épaisseur en plus", 60, " px")):
            lg = QWidget(); hl = QHBoxLayout(lg); hl.setContentsMargins(0, 0, 0, 0)
            cur = QSlider(Qt.Orientation.Horizontal)
            cur.setRange(0 if champ == "epaisseur" else 19, maxi)  # longueur : 19 = Auto, puis 20..100 %
            valeur = getattr(reglages, champ)
            cur.setValue(valeur if valeur else cur.minimum())
            et = QLabel(); et.setMinimumWidth(48)

            def maj(v, c=champ, lab=et, s=cur, u=unite):
                auto = v == s.minimum()
                lab.setText("Auto" if auto else f"{v}{u}")
                self._maj(**{c: 0 if auto else v})
            cur.valueChanged.connect(maj)
            et.setText("Auto" if not valeur else f"{valeur}{unite}")
            hl.addWidget(cur); hl.addWidget(et)
            form.addRow(texte, lg)
        for champ, texte in (("fond", "Couleur du fond"), ("accent", "Couleur d'accent"), ("bordure", "Couleur de bordure")):
            form.addRow(texte, self._bouton_couleur(champ))
        self.effet = QComboBox()
        for cle, texte in EFFETS:
            self.effet.addItem(texte, cle)
        self.effet.setCurrentIndex(max(0, self.effet.findData(reglages.effet_survol)))
        self.effet.currentIndexChanged.connect(lambda _i: self._maj(effet_survol=self.effet.currentData()))
        form.addRow("Effet au survol", self.effet)
        for champ, texte in (("ombre", "Ombre portée"), ("verre", "Effet verre (reflet)"), ("bordure_lumineuse", "Bordure lumineuse")):
            case = QCheckBox(texte)
            case.setChecked(getattr(reglages, champ))
            case.toggled.connect(lambda v, c=champ: self._maj(**{c: v}))
            form.addRow("", case)
        themes = QHBoxLayout()
        for nom_theme, valeurs in THEMES.items():
            b = QPushButton(nom_theme)
            b.clicked.connect(lambda _=False, v=valeurs: self._theme(v))
            themes.addWidget(b)
        form.addRow("Thèmes", themes)
        boutons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        boutons.accepted.connect(self.accept)
        boutons.rejected.connect(self.reject)
        form.addRow(boutons)

    def _curseur(self, mini: int, maxi: int, valeur: int, unite: str, rappel):
        ligne = QWidget()
        h = QHBoxLayout(ligne)
        h.setContentsMargins(0, 0, 0, 0)
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(mini, maxi)
        s.setValue(valeur)
        s.setMinimumWidth(200)
        lbl = QLabel(f"{valeur}{unite}")
        lbl.setMinimumWidth(48)
        s.valueChanged.connect(lambda v: (lbl.setText(f"{v}{unite}"), rappel(v)))
        h.addWidget(s)
        h.addWidget(lbl)
        return ligne, s

    def _bouton_couleur(self, champ: str) -> QPushButton:
        b = QPushButton()
        b.setMinimumWidth(120)

        def peindre():
            c = getattr(self.r, champ)
            b.setText(c)
            b.setStyleSheet(f"background: {c}; color: {'#0b1016' if QColor(c).lightness() > 128 else '#f2f5f8'};")

        def choisir():
            c = QColorDialog.getColor(QColor(getattr(self.r, champ)), self, "Couleur")
            if c.isValid():
                self._maj(**{champ: c.name()})
                peindre()
        b.clicked.connect(choisir)
        peindre()
        setattr(self, f"_peindre_{champ}", peindre)
        return b

    def _theme(self, valeurs: dict) -> None:
        self._maj(**valeurs)
        for champ in ("fond", "accent", "bordure"):
            getattr(self, f"_peindre_{champ}")()
        self.opacite[1].setValue(self.r.opacite)
        self.arrondi[1].setValue(self.r.arrondi)

    def _maj(self, **valeurs) -> None:
        for k, v in valeurs.items():
            setattr(self.r, k, v)
        self.change.emit(self.r)


THEMES = {
    "Octarose": {"fond": "#151b23", "accent": "#2ee6c8", "bordure": "#2a3644", "opacite": 88, "arrondi": 16},
    "Or royal": {"fond": "#1a1408", "accent": "#f2c66d", "bordure": "#5a4318", "opacite": 90, "arrondi": 20},
    "Améthyste": {"fond": "#1b1026", "accent": "#b98cff", "bordure": "#3d2a5a", "opacite": 82, "arrondi": 24},
    "Verre clair": {"fond": "#e8eef5", "accent": "#2a7bff", "bordure": "#ffffff", "opacite": 45, "arrondi": 28},
}


CANAL = "Barre-Angelus-instance"


def principal() -> int:
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Arcadia")
    app.setQuitOnLastWindowClosed(False)
    ouvrir = "--ouvrir" in sys.argv  # raccourci du bureau : ouvrir la barre tout de suite
    # Une seule barre : si elle tourne deja, on lui demande de s'ouvrir et on s'arrete.
    autre = QLocalSocket()
    autre.connectToServer(CANAL)
    if autre.waitForConnected(300):
        autre.write(b"ouvrir" if ouvrir else b"rien")
        autre.flush()
        autre.waitForBytesWritten(300)
        return 0
    ico = core.ICI / "barre.ico"
    if ico.is_file():
        app.setWindowIcon(QIcon(str(ico)))
    barre = Barre()
    QLocalServer.removeServer(CANAL)
    serveur = QLocalServer(app)
    serveur.listen(CANAL)

    def message() -> None:
        client = serveur.nextPendingConnection()
        if client is not None:
            client.waitForReadyRead(300)
            if bytes(client.readAll()) == b"ouvrir":
                barre.ouvrir_maintenant()
    serveur.newConnection.connect(message)
    barre.ouvrir_maintenant()
    return app.exec()
