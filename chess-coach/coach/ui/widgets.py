"""Petits composants réutilisables (cartes, graphiques simples)."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QToolTip, QVBoxLayout, QWidget

from . import theme


def label(text: str, obj: str | None = None, wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if obj:
        lb.setObjectName(obj)
    lb.setWordWrap(wrap)
    return lb


class Card(QFrame):
    def __init__(self, title: str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(16, 14, 16, 14)
        self.lay.setSpacing(8)
        if title:
            self.lay.addWidget(label(title, "h2"))


class StatCard(Card):
    def __init__(self, caption: str, value: str = "—", sub: str = ""):
        super().__init__()
        self.value = label(value, "statValue")
        self.caption = label(caption, "statLabel")
        self.sub = label(sub, "muted", wrap=True)
        self.sub.setStyleSheet("font-size: 12px;")
        self.lay.addWidget(self.caption)
        self.lay.addWidget(self.value)
        self.lay.addWidget(self.sub)

    def set(self, value: str, sub: str = ""):
        self.value.setText(value)
        self.sub.setText(sub)


TREND_STYLE = {"up": ("↗", theme.GOOD, "ça progresse"), "down": ("↘", theme.BAD, "ça recule"),
               "flat": ("→", theme.MUTED, "stable"), "new": ("○", theme.MUTED, "pas assez de parties")}


class Sparkline(QWidget):
    """Mini-courbe sans axes (évolution d'une valeur 0-100 dans le temps)."""

    def __init__(self, points=None, color: str = theme.ACCENT2, width: int = 120, labels=None):
        super().__init__()
        self.points = list(points or [])
        self.labels = list(labels or [])
        self.color = color
        self.setFixedSize(width, 26)
        self.setMouseTracking(True)

    def set_points(self, points, color=None, labels=None):
        self.points = list(points or [])
        if color:
            self.color = color
        if labels is not None:
            self.labels = list(labels)
        self.update()

    def paintEvent(self, _):
        pts = [p for p in self.points if p is not None]
        if len(pts) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width() - 6, self.height() - 6
        p.setPen(QPen(QColor(theme.BORDER), 1, Qt.DotLine))
        p.drawLine(QPointF(3, 3 + h / 2), QPointF(3 + w, 3 + h / 2))
        path = QPainterPath()
        n = len(pts)
        coords = [QPointF(3 + w * i / (n - 1), 3 + h * (1 - max(0, min(100, v)) / 100)) for i, v in enumerate(pts)]
        path.moveTo(coords[0])
        for c in coords[1:]:
            path.lineTo(c)
        p.setPen(QPen(QColor(self.color), 2))
        p.drawPath(path)
        p.setBrush(QColor(self.color))
        p.drawEllipse(coords[-1], 2.5, 2.5)
        p.end()

    def mouseMoveEvent(self, e):
        pts = self.points
        if len(pts) < 2:
            return
        i = round((e.position().x() - 3) / max(1, self.width() - 6) * (len(pts) - 1))
        i = max(0, min(len(pts) - 1, i))
        lbl = self.labels[i] if i < len(self.labels) else ""
        QToolTip.showText(e.globalPosition().toPoint(), f"{lbl} : niveau {pts[i]}/100", self)


class MasteryRow(QWidget):
    STATUS_COLORS = {"maîtrisé": theme.GOOD, "en progrès": theme.WARN, "à travailler": theme.BAD, "à découvrir": theme.MUTED}

    def __init__(self, name: str, mastery: int, status: str, detail: str = "", history=None, trend: str | None = None,
                 labels=None):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        n = label(name)
        n.setMinimumWidth(230)
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(mastery)
        bar.setTextVisible(False)
        bar.setFixedHeight(10)
        col = self.STATUS_COLORS.get(status, theme.MUTED)
        bar.setStyleSheet(f"QProgressBar::chunk {{ background: {col}; border-radius: 5px; }}")
        icon = {"maîtrisé": "✔", "en progrès": "◐", "à travailler": "✖", "à découvrir": "○"}.get(status, "")
        st = label(f"{icon} {status}")
        st.setStyleSheet(f"color: {col}; font-size: 12px;")
        st.setMinimumWidth(110)
        lay.addWidget(n)
        lay.addWidget(bar, 1)
        lay.addWidget(st)
        if history is not None:
            arrow, tcol, txt = TREND_STYLE.get(trend or "new", TREND_STYLE["new"])
            sp = Sparkline(history, tcol, labels=labels)
            sp.setToolTip("Évolution dans tes parties (survole la courbe)")
            lay.addWidget(sp)
            tl = label(f"{arrow} {txt}")
            tl.setStyleSheet(f"color: {tcol}; font-size: 12px;")
            tl.setMinimumWidth(150)
            lay.addWidget(tl)
        if detail:
            self.setToolTip(detail)


class CompareCard(Card):
    """« Avant → maintenant » pour un chiffre clé, avec une flèche verte (mieux) ou rouge (moins bien)."""

    def __init__(self, name: str, before: float, now: float, suffix: str, trend: str, decimals: int = 0):
        super().__init__()
        arrow, col, _ = TREND_STYLE.get(trend, TREND_STYLE["flat"])
        word = {"up": "mieux", "down": "moins bien", "flat": "pareil"}.get(trend, "")
        self.lay.addWidget(label(name, "statLabel"))
        v = label(f"{now:.{decimals}f}{suffix}  <span style='color:{col}'>{arrow}</span>", "statValue")
        self.lay.addWidget(v)
        sub = label(f"avant : {before:.{decimals}f}{suffix} · <b style='color:{col}'>{word}</b>", "muted", wrap=True)
        sub.setStyleSheet("font-size: 12px;")
        self.lay.addWidget(sub)


class LineChart(QWidget):
    """Courbe simple (une seule série) avec ligne d'objectif optionnelle et info-bulle."""

    def __init__(self, title: str, color: str = theme.ACCENT2, y_suffix: str = "", parent=None):
        super().__init__(parent)
        self.title = title
        self.color = QColor(color)
        self.y_suffix = y_suffix
        self.points: list[float] = []
        self.labels: list[str] = []
        self.target: float | None = None
        self.target_label = ""
        self.y_range: tuple[float, float] | None = None
        self.setMinimumHeight(190)
        self.setMouseTracking(True)

    def set_data(self, points, labels=None, target=None, target_label="", y_range=None):
        self.points = list(points)
        self.labels = list(labels or [str(i + 1) for i in range(len(self.points))])
        self.target, self.target_label, self.y_range = target, target_label, y_range
        self.update()

    def _bounds(self):
        vals = self.points + ([self.target] if self.target is not None else [])
        if self.y_range:
            return self.y_range
        lo, hi = min(vals), max(vals)
        pad = max(5.0, (hi - lo) * 0.15)
        return lo - pad, hi + pad

    def _area(self):
        return QRectF(44, 30, self.width() - 60, self.height() - 52)

    def _pt(self, i, v, lo, hi, area):
        n = max(1, len(self.points) - 1)
        x = area.left() + area.width() * (i / n if len(self.points) > 1 else 0.5)
        y = area.bottom() - area.height() * (v - lo) / (hi - lo or 1)
        return QPointF(x, y)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont()
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(8, 4, self.width() - 16, 22), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        area = self._area()
        small = QFont()
        small.setPixelSize(11)
        p.setFont(small)
        if not self.points:
            p.setPen(QColor(theme.MUTED))
            p.drawText(area, Qt.AlignCenter, "Pas encore de données : analyse quelques parties.")
            p.end()
            return
        lo, hi = self._bounds()
        # grille discrète
        for k in range(4):
            v = lo + (hi - lo) * k / 3
            y = area.bottom() - area.height() * k / 3
            p.setPen(QPen(QColor(255, 255, 255, 22), 1))
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(0, y - 8, 40, 16), Qt.AlignRight | Qt.AlignVCenter, f"{v:.0f}")
        if self.target is not None and lo <= self.target <= hi:
            y = area.bottom() - area.height() * (self.target - lo) / (hi - lo)
            p.setPen(QPen(QColor(theme.MUTED), 1, Qt.DashLine))
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(area.right() - 160, y - 18, 160, 16), Qt.AlignRight, self.target_label)
        path = QPainterPath()
        for i, v in enumerate(self.points):
            pt = self._pt(i, v, lo, hi, area)
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        p.setPen(QPen(self.color, 2))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.setBrush(self.color)
        p.setPen(QPen(QColor(theme.PANEL), 2))
        if len(self.points) <= 40:
            for i, v in enumerate(self.points):
                p.drawEllipse(self._pt(i, v, lo, hi, area), 4, 4)
        # dernière valeur en étiquette directe
        last = self._pt(len(self.points) - 1, self.points[-1], lo, hi, area)
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(last.x() - 60, last.y() - 22, 56, 16), Qt.AlignRight, f"{self.points[-1]:.0f}{self.y_suffix}")
        p.end()

    def mouseMoveEvent(self, e):
        if not self.points:
            return
        area = self._area()
        n = len(self.points)
        i = round((e.position().x() - area.left()) / max(1, area.width()) * (n - 1)) if n > 1 else 0
        i = max(0, min(n - 1, i))
        QToolTip.showText(e.globalPosition().toPoint(), f"{self.labels[i]} : {self.points[i]:.0f}{self.y_suffix}", self)


class HBarList(QWidget):
    """Liste de barres horizontales (une seule couleur), valeur en étiquette."""

    def __init__(self, color: str = theme.BAD):
        super().__init__()
        self.items: list[tuple[str, float]] = []
        self.color = QColor(color)
        self.setMinimumHeight(60)

    def set_items(self, items):
        self.items = list(items)
        self.setMinimumHeight(max(60, 30 * len(self.items) + 6))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont()
        f.setPixelSize(12)
        p.setFont(f)
        if not self.items:
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.rect(), Qt.AlignCenter, "Aucune erreur enregistrée pour l'instant.")
            p.end()
            return
        mx = max(v for _, v in self.items) or 1
        lw = 230
        for i, (name, v) in enumerate(self.items):
            y = 4 + i * 30
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRectF(0, y, lw - 8, 22), Qt.AlignLeft | Qt.AlignVCenter, name)
            w = (self.width() - lw - 50) * v / mx
            p.setPen(Qt.NoPen)
            p.setBrush(self.color)
            p.drawRoundedRect(QRectF(lw, y + 5, max(4, w), 12), 4, 4)
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(lw + w + 6, y, 44, 22), Qt.AlignLeft | Qt.AlignVCenter, f"{v:.0f}")
        p.end()


# ---------------------------------------------------------------------- v2 : graphiques détaillés
SERIES_COLORS = ["#5aa9ff", "#e0533d", "#81b64c", "#f0c15c", "#c77dff", "#4fc1b0"]


class MultiLineChart(QWidget):
    """Plusieurs courbes avec légende, ligne repère optionnelle, info-bulle et clic (index)."""
    indexClicked = Signal(int)

    def __init__(self, title: str = "", y_suffix: str = "", parent=None):
        super().__init__(parent)
        self.title = title
        self.y_suffix = y_suffix
        self.series: list[tuple[str, list, QColor]] = []
        self.labels: list[str] = []
        self.y_range: tuple[float, float] | None = None
        self.marker: int | None = None
        self.bands: list[tuple[int, int, str]] = []    # (début, fin, couleur) en fond
        self.ref: float | None = None
        self.ref_label = ""
        self.setMinimumHeight(220)
        self.setMouseTracking(True)

    def set_data(self, series, labels=None, y_range=None, ref=None, ref_label=""):
        """series : [(nom, valeurs, couleur | None)] ; valeurs peut contenir None (trou)."""
        self.series = [(n, list(v), QColor(c or SERIES_COLORS[i % len(SERIES_COLORS)])) for i, (n, v, c) in enumerate(series)]
        n = max((len(v) for _, v, _ in self.series), default=0)
        self.labels = list(labels) if labels else [str(i + 1) for i in range(n)]
        self.y_range, self.ref, self.ref_label = y_range, ref, ref_label
        self.update()

    def set_marker(self, i: int | None):
        self.marker = i
        self.update()

    def set_bands(self, bands):
        self.bands = list(bands)
        self.update()

    def _n(self):
        return max((len(v) for _, v, _ in self.series), default=0)

    def _bounds(self):
        if self.y_range:
            return self.y_range
        vals = [x for _, v, _ in self.series for x in v if x is not None]
        if self.ref is not None:
            vals.append(self.ref)
        if not vals:
            return 0, 1
        lo, hi = min(vals), max(vals)
        pad = max(1.0, (hi - lo) * 0.12)
        lo2 = lo - pad
        if lo >= 0 > lo2:  # pas d'axe négatif pour des valeurs toujours positives
            lo2 = 0
        return lo2, hi + pad

    def _area(self):
        top = 30 if self.title else 10
        return QRectF(46, top + 20, max(10, self.width() - 60), max(10, self.height() - top - 46))

    def _x(self, i, area):
        n = max(1, self._n() - 1)
        return area.left() + area.width() * (i / n if self._n() > 1 else 0.5)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont()
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        if self.title:
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRectF(8, 4, self.width() - 16, 22), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        area = self._area()
        small = QFont()
        small.setPixelSize(11)
        p.setFont(small)
        # légende
        x = 46
        ly = (30 if self.title else 10) - 2
        for name, _, col in self.series:
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(x, ly + 5, 14, 4), 2, 2)
            p.setPen(QColor(theme.TEXT))
            w = p.fontMetrics().horizontalAdvance(name) + 30
            p.drawText(QRectF(x + 18, ly, w, 14), Qt.AlignLeft | Qt.AlignVCenter, name)
            x += w
        if not self._n():
            p.setPen(QColor(theme.MUTED))
            p.drawText(area, Qt.AlignCenter, "Pas encore de données.")
            p.end()
            return
        lo, hi = self._bounds()
        for a, b, col in self.bands:
            xa, xb = self._x(a, area), self._x(b, area)
            c = QColor(col)
            c.setAlpha(30)
            p.fillRect(QRectF(xa, area.top(), max(1, xb - xa), area.height()), c)
        for k in range(5):
            v = lo + (hi - lo) * k / 4
            y = area.bottom() - area.height() * k / 4
            p.setPen(QPen(QColor(255, 255, 255, 22), 1))
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(0, y - 8, 42, 16), Qt.AlignRight | Qt.AlignVCenter, f"{v:.0f}" if hi - lo >= 8 else f"{v:.1f}")
        if self.ref is not None and lo <= self.ref <= hi:
            y = area.bottom() - area.height() * (self.ref - lo) / (hi - lo or 1)
            p.setPen(QPen(QColor(theme.MUTED), 1, Qt.DashLine))
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            p.drawText(QRectF(area.right() - 200, y - 16, 200, 14), Qt.AlignRight, self.ref_label)
        # étiquettes x (quelques-unes)
        n = self._n()
        max_labels = max(2, int(area.width() // 80))
        step = max(1, -(-n // max_labels))
        p.setPen(QColor(theme.MUTED))
        for i in range(0, n, step):
            if i < len(self.labels):
                xx = self._x(i, area)
                p.drawText(QRectF(xx - 30, area.bottom() + 4, 60, 14), Qt.AlignCenter, self.labels[i])
        for name, vals, col in self.series:
            path = QPainterPath()
            started = False
            for i, v in enumerate(vals):
                if v is None:
                    started = False
                    continue
                pt = QPointF(self._x(i, area), area.bottom() - area.height() * (v - lo) / (hi - lo or 1))
                if not started:
                    path.moveTo(pt)
                    started = True
                else:
                    path.lineTo(pt)
            p.setPen(QPen(col, 2))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            if n <= 30:
                p.setBrush(col)
                p.setPen(QPen(QColor(theme.PANEL), 1.5))
                for i, v in enumerate(vals):
                    if v is not None:
                        p.drawEllipse(QPointF(self._x(i, area), area.bottom() - area.height() * (v - lo) / (hi - lo or 1)), 3, 3)
        if self.marker is not None and 0 <= self.marker < n:
            p.setPen(QPen(QColor(theme.ACCENT2), 1.5, Qt.DashLine))
            xx = self._x(self.marker, area)
            p.drawLine(QPointF(xx, area.top()), QPointF(xx, area.bottom()))
        p.end()

    def _index_at(self, x):
        area = self._area()
        n = self._n()
        if n <= 1:
            return 0
        return max(0, min(n - 1, round((x - area.left()) / max(1, area.width()) * (n - 1))))

    def mouseMoveEvent(self, e):
        if not self._n():
            return
        i = self._index_at(e.position().x())
        lines = [self.labels[i] if i < len(self.labels) else str(i)]
        for name, vals, _ in self.series:
            if i < len(vals) and vals[i] is not None:
                lines.append(f"{name} : {vals[i]:.1f}{self.y_suffix}")
        QToolTip.showText(e.globalPosition().toPoint(), "\n".join(lines), self)

    def mousePressEvent(self, e):
        if self._n():
            self.indexClicked.emit(self._index_at(e.position().x()))


class BarChart(QWidget):
    """Barres verticales étiquetées (une couleur, ou une couleur par barre)."""

    def __init__(self, title: str = "", suffix: str = "", parent=None):
        super().__init__(parent)
        self.title = title
        self.suffix = suffix
        self.items: list[tuple[str, float, str | None]] = []
        self.setMinimumHeight(200)

    def set_items(self, items):
        """items : [(étiquette, valeur, couleur | None)]"""
        self.items = [(t[0], t[1], t[2] if len(t) > 2 else None) for t in items]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont()
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        top = 6
        if self.title:
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRectF(8, 4, self.width() - 16, 22), Qt.AlignLeft | Qt.AlignVCenter, self.title)
            top = 32
        small = QFont()
        small.setPixelSize(11)
        p.setFont(small)
        if not self.items:
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.rect(), Qt.AlignCenter, "Pas encore de données.")
            p.end()
            return
        area = QRectF(10, top + 16, self.width() - 20, self.height() - top - 50)
        mx = max((v for _, v, _ in self.items), default=1) or 1
        n = len(self.items)
        slot = area.width() / n
        bw = min(56, slot * 0.6)
        for i, (lbl, v, col) in enumerate(self.items):
            h = area.height() * v / mx
            x = area.left() + slot * i + (slot - bw) / 2
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(col or theme.ACCENT2))
            p.drawRoundedRect(QRectF(x, area.bottom() - h, bw, max(1, h)), 4, 4)
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRectF(x - 20, area.bottom() - h - 16, bw + 40, 14), Qt.AlignCenter, f"{v:.0f}{self.suffix}")
            p.setPen(QColor(theme.MUTED))
            lf = QFont()
            lf.setPixelSize(10 if slot < 90 else 11)
            p.setFont(lf)
            p.drawText(QRectF(area.left() + slot * i - 4, area.bottom() + 4, slot + 8, 30),
                       Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, lbl)
            p.setFont(small)
        p.end()


class PlanTimeline(QWidget):
    """Frise des plans : une ligne pour toi, une pour l'adversaire, un bloc par tranche (clic = aller au coup)."""
    segmentClicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.segments: list[dict] = []
        self.total = 1
        self.current = -1
        self.setMinimumHeight(118)
        self.setMouseTracking(True)

    def set_segments(self, segments: list[dict], total_plies: int):
        self.segments = segments
        self.total = max(1, total_plies)
        self.update()

    def set_current(self, ply: int):
        self.current = ply
        self.update()

    def _x(self, ply):
        return 100 + (self.width() - 108) * ply / self.total

    def paintEvent(self, _):
        from ..plans import PLANS
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont()
        f.setPixelSize(11)
        p.setFont(f)
        rows = [("Toi", "user_plans", 8), ("Adversaire", "opp_plans", 48)]
        for name, _, y in rows:
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRectF(4, y, 92, 34), Qt.AlignLeft | Qt.AlignVCenter, name)
        for s in self.segments:
            x0, x1 = self._x(s["start_ply"]), self._x(s["end_ply"])
            for _, key, y in rows:
                plans = s.get(key) or []
                k = plans[0][0] if plans else "manoeuvre"
                lab, col, _ = PLANS.get(k, PLANS["manoeuvre"])
                p.setPen(QPen(QColor(theme.BG), 2))
                p.setBrush(QColor(col))
                r = QRectF(x0 + 1, y, max(4, x1 - x0 - 2), 34)
                p.drawRoundedRect(r, 6, 6)
                p.setPen(QColor("#111"))
                p.drawText(r.adjusted(4, 0, -4, 0), Qt.AlignCenter | Qt.TextWordWrap, lab)
            # évolution des chances
            d = s.get("delta", 0)
            col = theme.GOOD if d >= 3 else theme.BAD if d <= -3 else theme.MUTED
            p.setPen(QColor(col))
            p.drawText(QRectF(x0, 86, x1 - x0, 14), Qt.AlignCenter, f"{d:+.0f}")
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(x0, 100, x1 - x0, 14), Qt.AlignCenter, f"coups {s['start_move']}-{s['end_move']}")
        if 0 <= self.current <= self.total:
            p.setPen(QPen(QColor(theme.ACCENT2), 2))
            x = self._x(self.current)
            p.drawLine(QPointF(x, 4), QPointF(x, 86))
        p.end()

    def _seg_at(self, x):
        for i, s in enumerate(self.segments):
            if self._x(s["start_ply"]) <= x <= self._x(s["end_ply"]):
                return i
        return None

    def mouseMoveEvent(self, e):
        from ..plans import PLANS
        i = self._seg_at(e.position().x())
        if i is None:
            return
        s = self.segments[i]

        def fmt(pl):
            return ", ".join(f"{PLANS[k][0]} ({c} coup{'s' if c > 1 else ''})" for k, c in pl) or "—"
        QToolTip.showText(e.globalPosition().toPoint(),
                          f"Coups {s['start_move']} à {s['end_move']} ({s['phase']})\nToi : {fmt(s['user_plans'])}\n"
                          f"Adversaire : {fmt(s['opp_plans'])}\nTes chances : {s['win_start']:.0f}% → {s['win_end']:.0f}%", self)

    def mousePressEvent(self, e):
        i = self._seg_at(e.position().x())
        if i is not None:
            self.segmentClicked.emit(i)
