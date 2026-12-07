"""Page « Problèmes » : tous les problèmes à résoudre (tirés de tes parties + banque), avec filtres et suivi."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QGridLayout, QHBoxLayout, QHeaderView, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..motifs import THEMES
from ..training import PROBLEM_STATUS, daily_problem, list_problems, problem_stats
from .widgets import Card, MasteryRow, StatCard, label

SOURCE_FR = {"partie": "📌 Ma partie", "banque": "🧩 Banque"}


class ProblemsPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.setObjectName("page")
        self.ctx = ctx
        self.rows = []
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)
        root.addWidget(label("🧩 Problèmes à résoudre", "h1"))
        root.addWidget(label("Chaque erreur de tes parties devient un problème (« trouve mieux »), et chaque grosse erreur de ton "
                             "adversaire devient un problème « punis-le ! ». Les problèmes ratés reviennent jusqu'à ce que tu les réussisses.",
                             "muted", wrap=True))
        top = QHBoxLayout()
        self.s_total = StatCard("Problèmes")
        self.s_new = StatCard("Nouveaux")
        self.s_review = StatCard("À revoir")
        self.s_solved = StatCard("Réussis")
        for c in (self.s_total, self.s_new, self.s_review, self.s_solved):
            top.addWidget(c)
        root.addLayout(top)
        act = QHBoxLayout()
        b = QPushButton("☀ Problème du jour")
        b.setObjectName("primary")
        b.clicked.connect(self.daily)
        act.addWidget(b)
        b = QPushButton("📌 10 problèmes de mes parties")
        b.clicked.connect(lambda: self._series(source="partie", title="Problèmes tirés de tes parties"))
        act.addWidget(b)
        b = QPushButton("🔁 Revoir mes ratés")
        b.clicked.connect(lambda: self._series(status="review", title="Tes problèmes ratés"))
        act.addWidget(b)
        b = QPushButton("🎯 Choisir mes thèmes")
        b.setToolTip("Ouvre l'entraînement : coche les thèmes où tu as du mal, avec la méthode de résolution guidée")
        b.clicked.connect(lambda: self.ctx.navigate.emit("training"))
        act.addWidget(b)
        b = QPushButton("▶ Résoudre la liste filtrée")
        b.clicked.connect(lambda: self._series(filtered=True, title="Ta sélection de problèmes"))
        act.addWidget(b)
        act.addStretch()
        root.addLayout(act)
        filt = QHBoxLayout()
        self.f_theme = QComboBox()
        self.f_theme.addItem("Tous les thèmes", None)
        for k, v in THEMES.items():
            self.f_theme.addItem(v, k)
        self.f_source = QComboBox()
        self.f_source.addItem("Toutes les sources", None)
        self.f_source.addItem("De mes parties", "partie")
        self.f_source.addItem("Banque d'exercices", "banque")
        self.f_status = QComboBox()
        self.f_status.addItem("Tous les statuts", None)
        for k, v in PROBLEM_STATUS.items():
            self.f_status.addItem(v, k)
        for w in (self.f_theme, self.f_source, self.f_status):
            w.currentIndexChanged.connect(self.refresh)
            filt.addWidget(w)
        filt.addStretch()
        root.addLayout(filt)
        body = QHBoxLayout()
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Statut", "Problème", "Thème", "Source", "Essais", "Réussites"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        for c in (0, 2, 3, 4, 5):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.table.cellDoubleClicked.connect(self._open_row)
        body.addWidget(self.table, 3)
        self.theme_card = Card("Progression par thème")
        self.theme_box = QGridLayout()
        self.theme_card.lay.addLayout(self.theme_box)
        self.theme_card.lay.addStretch()
        body.addWidget(self.theme_card, 2)
        root.addLayout(body, 1)
        root.addWidget(label("Double-clic sur un problème pour le résoudre.", "muted"))

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def refresh(self, *_):
        st = problem_stats(self.ctx.db)
        self.s_total.set(str(st["total"]))
        self.s_new.set(str(st["by_status"]["new"]))
        self.s_review.set(str(st["by_status"]["review"] + st["by_status"]["due"]), "ratés ou à réviser")
        self.s_solved.set(str(st["by_status"]["solved"]))
        self.rows = list_problems(self.ctx.db, self.f_theme.currentData(), self.f_source.currentData(), self.f_status.currentData())
        self.table.setRowCount(len(self.rows))
        for i, (r, status) in enumerate(self.rows):
            vals = [PROBLEM_STATUS[status], r["title"] or "Problème", THEMES.get(r["theme"], r["theme"]),
                    SOURCE_FR.get(r["source"], r["source"]), r["attempts"], r["successes"]]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                it.setData(Qt.UserRole, r["id"])
                if c == 1:
                    it.setToolTip(str(v))
                self.table.setItem(i, c, it)
        while self.theme_box.count():
            it = self.theme_box.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()
        for row, (k, t) in enumerate(sorted(st["by_theme"].items(), key=lambda kv: -kv[1]["total"])):
            pct = int(t["solved"] / t["total"] * 100) if t["total"] else 0
            status = "maîtrisé" if pct >= 80 else "en progrès" if pct >= 40 else "à travailler" if t["attempts"] else "à découvrir"
            self.theme_box.addWidget(MasteryRow(f"{THEMES.get(k, k)} ({t['solved']}/{t['total']})", pct, status,
                                                f"{t['attempts']} essais, {t['successes']} réussites"), row, 0)

    def _open_row(self, r, _c):
        it = self.table.item(r, 0)
        if it:
            self.ctx.solveProblems.emit([int(it.data(Qt.UserRole))], "Problème choisi")

    def daily(self):
        ex = daily_problem(self.ctx.db)
        if ex:
            self.ctx.solveProblems.emit([ex.id], "☀ Le problème du jour")

    def _series(self, source=None, status=None, filtered=False, title=""):
        if filtered:
            ids = [r["id"] for r, _ in self.rows]
        else:
            rows = list_problems(self.ctx.db, None, source, status)
            if status is None:
                rows = [x for x in rows if x[1] != "solved"] or rows
            ids = [r["id"] for r, _ in rows]
        if ids:
            self.ctx.solveProblems.emit(ids[:10], title)
