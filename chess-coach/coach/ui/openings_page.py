"""Page « Ouvertures » : le registre de tes ouvertures, avec leurs idées et ta réussite."""
from __future__ import annotations

import datetime as dt

import chess
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QListWidget, QListWidgetItem,
                               QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)

from ..notation import move_words
from ..chessutil import san_fr
from ..openings import family_ideas, opening_registry, theory_line
from . import theme
from .board import ChessBoardWidget
from .widgets import label

REPERTOIRE = (
    "<h3>Un répertoire simple pour 400-1000 Elo</h3>"
    "<p><b>Avec les Blancs :</b> 1.e4 puis la <b>partie italienne</b> (Cf3, Fc4, c3, d4, roque) — des idées claires et "
    "des pièces actives. Alternative calme : le <b>système de Londres</b> avec 1.d4 (Ff4, e3, Cf3, Fd3, c3, roque).</p>"
    "<p><b>Avec les Noirs contre 1.e4 :</b> 1...e5 en sortant Cc6, Cf6, Fc5 ou Fe7 et roque. Plus solide : la "
    "<b>Caro-Kann</b> (1...c6 et 2...d5).</p>"
    "<p><b>Avec les Noirs contre 1.d4 :</b> 1...d5 puis Cf6, e6, Fe7, roque (gambit dame refusé).</p>"
    "<p>À ce niveau, inutile d'apprendre 20 coups par cœur : connaître les <b>idées</b> de 2-3 ouvertures et appliquer les "
    "principes (centre, développement, roque) suffit largement.</p>")


class OpeningsPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.setObjectName("page")
        self.ctx = ctx
        self.records = []
        self.theory: list[chess.Move] = []
        self.theory_idx = 0
        self.cur = None
        self._dirty = True
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        head = QHBoxLayout()
        head.addWidget(label("📖 Registre des ouvertures", "h1"), 1)
        self.group = QComboBox()
        self.group.addItem("Regrouper par famille", "family")
        self.group.addItem("Variante précise", "variation")
        self.group.currentIndexChanged.connect(self.refresh)
        self.color = QComboBox()
        self.color.addItem("Toutes les couleurs", None)
        self.color.addItem("Avec les Blancs", "white")
        self.color.addItem("Avec les Noirs", "black")
        self.color.currentIndexChanged.connect(self._fill)
        head.addWidget(self.group)
        head.addWidget(self.color)
        root.addLayout(head)
        root.addWidget(label("Chaque partie analysée est reconnue automatiquement (base Lichess, 3 800 ouvertures). "
                             "Clique sur une ouverture pour voir ses idées, la ligne théorique et tes parties.", "muted", wrap=True))
        split = QSplitter(Qt.Horizontal)
        root.addWidget(split, 1)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 8, 0)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(["Ouverture", "Avec", "Parties", "V/N/D", "Score", "Préc. ouv.",
                                              "Théorie", "1re erreur"])
        tips = ["Nom de l'ouverture", "Ta couleur", "Nombre de parties", "Victoires / nulles / défaites",
                "Score (victoire = 1, nulle = ½)", "Ta précision pendant l'ouverture",
                "Nombre moyen de coups de théorie joués", "Coup moyen de ta première grosse erreur"]
        for c, tip in enumerate(tips):
            self.table.horizontalHeaderItem(c).setToolTip(tip)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, 8):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._select)
        lv.addWidget(self.table, 1)
        self.summary = label("", "muted", wrap=True)
        lv.addWidget(self.summary)
        split.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(8, 0, 0, 0)
        self.title = label("", "h2", wrap=True)
        rv.addWidget(self.title)
        brow = QHBoxLayout()
        self.board = ChessBoardWidget()
        self.board.setMinimumSize(240, 240)
        self.board.setMaximumSize(380, 380)
        brow.addStretch()
        brow.addWidget(self.board, 1)
        brow.addStretch()
        rv.addLayout(brow, 1)
        nav = QHBoxLayout()
        for txt, d in (("⏮", -999), ("◀", -1), ("▶", 1), ("⏭", 999)):
            b = QPushButton(txt)
            b.setObjectName("icon")
            b.clicked.connect(lambda _=False, d=d: self._step(d))
            nav.addWidget(b)
        self.move_lbl = label("", "muted", wrap=True)
        nav.addWidget(self.move_lbl, 1)
        rv.addLayout(nav)
        self.info = QTextBrowser()
        rv.addWidget(self.info, 3)
        rv.addWidget(label("Tes parties avec cette ouverture (double-clic pour les revoir) :", "muted"))
        self.games = QListWidget()
        self.games.setMaximumHeight(150)
        self.games.itemDoubleClicked.connect(lambda it: self.ctx.openGame.emit(it.data(Qt.UserRole)))
        rv.addWidget(self.games)
        split.addWidget(right)
        split.setSizes([700, 480])

    def showEvent(self, e):
        super().showEvent(e)
        if self._dirty:
            self.refresh()

    def mark_dirty(self):
        self._dirty = True
        if self.isVisible():
            self.refresh()

    def refresh(self, *_):
        self._dirty = False
        self.records = opening_registry(self.ctx.db, self.group.currentData() or "family")
        self._fill()

    def _fill(self, *_):
        col = self.color.currentData()
        recs = [r for r in self.records if col is None or r.color == col]
        self.shown = recs
        self.table.setRowCount(len(recs))
        for i, r in enumerate(recs):
            fe = r.avg_first_error
            vals = [r.name_fr, "⚪ Blancs" if r.color == "white" else "⚫ Noirs", r.games, f"{r.wins} / {r.draws} / {r.losses}",
                    f"{r.score:.0f}%", f"{r.avg_opening_accuracy:.0f}%" if r.opening_acc_n else "—",
                    f"{r.avg_book_moves:.1f}", f"{fe:.0f}" if fe else "aucune"]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                if c == 4:
                    it.setForeground(QColor(theme.GOOD if r.score >= 55 else theme.BAD if r.score < 45 else theme.TEXT))
                if c:
                    it.setTextAlignment(Qt.AlignCenter)
                else:
                    it.setToolTip(r.name_fr)
                self.table.setItem(i, c, it)
        if recs:
            best = max(recs, key=lambda r: (r.games >= 2, r.score))
            worst = min(recs, key=lambda r: (r.games < 2, r.score))
            self.summary.setText(f"{len(recs)} ouverture(s). Ta meilleure : {best.name_fr} ({best.score:.0f}%). "
                                 f"À travailler : {worst.name_fr} ({worst.score:.0f}%).")
            self.table.selectRow(0)
        else:
            self.summary.setText("Aucune partie analysée pour l'instant.")
            self.info.setHtml(REPERTOIRE)

    def _select(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return
        r = self.shown[rows[0].row()]
        self.cur = r
        self.title.setText(f"{r.name_fr}  ·  {'avec les Blancs' if r.color == 'white' else 'avec les Noirs'}")
        line = theory_line(r.name_fr if self.group.currentData() == "family" else r.family)
        if self.group.currentData() != "family":
            # variante précise : on prend la ligne de la première partie (les coups de théorie joués)
            g = self.ctx.db.game(r.game_ids[-1])
            if g:
                from ..openings import identify_pgn
                op = identify_pgn(g["pgn"])
                if op:
                    line = op.uci
        b = chess.Board()
        self.theory = []
        for u in line:
            mv = chess.Move.from_uci(u)
            if mv not in b.legal_moves:
                break
            self.theory.append(mv)
            b.push(mv)
        self.theory_idx = len(self.theory)
        self.board.set_flipped(r.color == "black")
        self._render()
        fe = r.avg_first_error
        stats = (f"<p><b>Ton bilan :</b> {r.games} partie(s), {r.wins} victoire(s), {r.draws} nulle(s), {r.losses} défaite(s) "
                 f"— score {r.score:.0f}%. Précision globale {r.avg_accuracy:.0f}%"
                 + (f", précision dans l'ouverture {r.avg_opening_accuracy:.0f}%" if r.opening_acc_n else "") + ".<br>"
                 f"Tu restes en moyenne {r.avg_book_moves:.1f} coup(s) dans la théorie. "
                 + (f"Ta première grosse erreur arrive en moyenne au coup {fe:.0f}." if fe else "Pas de grosse erreur dans l'ouverture : bravo !")
                 + "</p>")
        advice = ""
        if r.games >= 2 and r.score < 45:
            advice = ("<p style='color:#f0c15c'><b>Conseil :</b> tu perds souvent avec cette ouverture. Relis ses idées ci-dessus, "
                      "rejoue la ligne théorique, puis revois tes parties pour trouver le moment où tu t'éloignes du plan.</p>")
        elif fe and fe <= 10:
            advice = ("<p style='color:#f0c15c'><b>Conseil :</b> tes erreurs arrivent tôt dans cette ouverture. Concentre-toi sur "
                      "les 10 premiers coups : centre, développement, roque, et vérifie les pièges.</p>")
        self.info.setHtml(f"<h3>Les idées de l'ouverture</h3><p>{family_ideas(r.family)}</p>{stats}{advice}<hr>{REPERTOIRE}")
        self.games.clear()
        for gid in reversed(r.game_ids):
            g = self.ctx.db.game(gid)
            if not g:
                continue
            opp = g["black"] if g["user_color"] == "white" else g["white"]
            date = dt.datetime.fromtimestamp(g["played_at"]).strftime("%d/%m/%Y") if g["played_at"] else ""
            res = {"win": "✅ victoire", "loss": "❌ défaite", "draw": "½ nulle"}.get(g["user_result"] or "", "")
            it = QListWidgetItem(f"{date} · contre {opp} · {res} · précision {g['accuracy'] or 0:.0f}%")
            it.setData(Qt.UserRole, gid)
            self.games.addItem(it)

    def _step(self, d: int):
        self.theory_idx = max(0, min(len(self.theory), self.theory_idx + d))
        self._render()

    def _render(self):
        b = chess.Board()
        txt = []
        last = None
        for i, mv in enumerate(self.theory[:self.theory_idx]):
            if i == self.theory_idx - 1:
                txt.append(f"<b>{b.fullmove_number}{'.' if b.turn else '...'}{san_fr(b.san(mv))}</b> = {move_words(b, mv)}")
            last = mv
            b.push(mv)
        self.board.set_board(b, last_move=last)
        if last is None:
            self.board.last_move = None
        bb = chess.Board()
        seq = []
        for mv in self.theory:
            seq.append(f"{bb.fullmove_number}.{san_fr(bb.san(mv))}" if bb.turn else san_fr(bb.san(mv)))
            bb.push(mv)
        self.move_lbl.setText(f"Ligne théorique : {' '.join(seq)}<br>" + (txt[0] if txt else "Position de départ")
                              + f"  ({self.theory_idx}/{len(self.theory)})")

