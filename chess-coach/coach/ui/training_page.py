"""Page « Entraînement » : exercices au choix par thème, méthode de résolution guidée, explications détaillées."""
from __future__ import annotations

import chess
from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QGridLayout, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton,
                               QScrollArea, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from ..motifs import THEMES
from ..progress import compute_progress, weakest_themes
from ..solving import METHOD_INTRO, deep_solution, guided_steps
from ..training import THEME_HINTS, check_move, get_exercise, select_exercises, solution_explanation, theme_counts
from . import theme
from .board import ChessBoardWidget
from .widgets import Card, label
from .workers import run_task

SHORT = {"piece_en_prise": "Pièces en prise", "capture_manquee": "Matériel gratuit", "fourchette": "Fourchettes",
         "clouage": "Clouages", "enfilade": "Enfilades", "mat": "Mats", "menaces": "Menaces adverses",
         "developpement": "Développement", "centre": "Centre", "securite_roi": "Sécurité du roi",
         "ouverture": "Ouverture", "finale": "Finales", "calcul": "Calcul / tactique"}
STATUS_COL = {"maîtrisé": theme.GOOD, "en progrès": theme.WARN, "à travailler": theme.BAD, "à découvrir": theme.MUTED}


class TrainingPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.setObjectName("page")
        self.ctx = ctx
        self.exercises = []
        self.idx = -1
        self.step = 0
        self.cur_board: chess.Board | None = None
        self.failed = False
        self.hints = 0
        self.score = 0
        self.done_count = 0
        self.checking = False
        self._recorded = False
        self.tried: list[str] = []
        self.theme_btns: dict[str, QPushButton] = {}
        self.guide = []
        self._build()

    # ------------------------------------------------------------------ interface
    def _build(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(18)
        left = QVBoxLayout()
        self.title = label("Entraînement", "h1", wrap=True)
        left.addWidget(self.title)
        self.prompt = label("Choisis tes thèmes à droite puis clique sur « Commencer ».", "h2", wrap=True)
        left.addWidget(self.prompt)
        self.board = ChessBoardWidget(interactive=False)
        self.board.moveMade.connect(self.on_move)
        left.addWidget(self.board, 1)
        self.feedback = label("", wrap=True)
        self.feedback.setMinimumHeight(48)
        self._fb_style()
        left.addWidget(self.feedback)
        row = QHBoxLayout()
        self.btn_hint = QPushButton("💡 Indice")
        self.btn_hint.clicked.connect(self.hint)
        self.btn_sol = QPushButton("Voir la solution")
        self.btn_sol.clicked.connect(self.show_solution)
        self.btn_retry = QPushButton("↺ Réessayer")
        self.btn_retry.clicked.connect(self.retry)
        self.btn_next = QPushButton("Exercice suivant ▶")
        self.btn_next.setObjectName("primary")
        self.btn_next.clicked.connect(self.next_exercise)
        for b in (self.btn_hint, self.btn_sol, self.btn_retry, self.btn_next):
            row.addWidget(b)
        left.addLayout(row)
        root.addLayout(left, 3)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_choose(), "🎯 Choisir")
        self.tabs.addTab(self._build_guide(), "🧭 Méthode guidée")
        self.explain = QTextBrowser()
        self.explain.setOpenExternalLinks(False)
        self.tabs.addTab(self.explain, "📖 Explication")
        root.addWidget(self.tabs, 2)
        self._buttons(False)

    def _build_choose(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(4, 8, 4, 4)
        card = Card("Sur quels thèmes veux-tu t'entraîner ?")
        card.lay.addWidget(label("Clique sur un ou plusieurs thèmes. Les thèmes en rouge sont ceux où tu as le plus de mal. "
                                 "Le nombre indique combien d'exercices sont disponibles.", "muted", wrap=True))
        self.theme_grid = QGridLayout()
        self.theme_grid.setSpacing(6)
        for i, (k, v_) in enumerate(THEMES.items()):
            b = QPushButton(v_)
            b.setCheckable(True)
            b.setMinimumHeight(34)
            b.toggled.connect(self._update_choice)
            self.theme_btns[k] = b
            self.theme_grid.addWidget(b, i // 2, i % 2)
        card.lay.addLayout(self.theme_grid)
        quick = QHBoxLayout()
        b = QPushButton("⚠ Mes points faibles")
        b.clicked.connect(self.select_weak)
        quick.addWidget(b)
        b = QPushButton("Tout décocher")
        b.clicked.connect(lambda: self._set_checked([]))
        quick.addWidget(b)
        quick.addStretch()
        card.lay.addLayout(quick)
        opts = QHBoxLayout()
        self.source_box = QComboBox()
        self.source_box.addItem("Toutes les positions", None)
        self.source_box.addItem("📌 Seulement mes parties", "partie")
        self.source_box.addItem("🧩 Seulement la banque", "banque")
        self.source_box.currentIndexChanged.connect(self._refresh_counts)
        self.count_box = QComboBox()
        for n in (5, 10, 20):
            self.count_box.addItem(f"{n} exercices", n)
        self.count_box.setCurrentIndex(1)
        opts.addWidget(self.source_box)
        opts.addWidget(self.count_box)
        card.lay.addLayout(opts)
        self.choice_lbl = label("", "muted", wrap=True)
        card.lay.addWidget(self.choice_lbl)
        start = QPushButton("▶ Commencer")
        start.setObjectName("primary")
        start.clicked.connect(lambda: self.start_session())
        card.lay.addWidget(start)
        v.addWidget(card)
        self.session_lbl = label("", "h2")
        v.addWidget(self.session_lbl)
        self.queue_list = QListWidget()
        self.queue_list.setWordWrap(True)
        v.addWidget(self.queue_list, 1)
        return w

    def _build_guide(self) -> QWidget:
        w = QWidget()
        outer = QVBoxLayout(w)
        outer.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        outer.addWidget(sc)
        body = QWidget()
        body.setObjectName("page")
        v = QVBoxLayout(body)
        v.setContentsMargins(8, 8, 8, 8)
        v.addWidget(label("🧭 Résoudre un problème, étape par étape", "h2", wrap=True))
        v.addWidget(label(METHOD_INTRO, "muted", wrap=True))
        self.guide_box = QVBoxLayout()
        v.addLayout(self.guide_box)
        self.guide_answer = QTextBrowser()
        self.guide_answer.setMinimumHeight(220)
        v.addWidget(self.guide_answer, 1)
        sc.setWidget(body)
        return w

    def _fb_style(self, kind: str = ""):
        bg = {"bad": "#3b2523", "good": "#24351f"}.get(kind, theme.PANEL)
        self.feedback.setStyleSheet(f"background:{bg}; border-radius:10px; padding:10px; font-size:15px; color:{theme.TEXT};")

    def _buttons(self, active: bool, solved: bool = False):
        self.btn_hint.setEnabled(active and not solved)
        self.btn_sol.setEnabled(active and not solved)
        self.btn_retry.setEnabled(active and not solved)
        self.btn_next.setEnabled(bool(self.exercises))

    def showEvent(self, e):
        super().showEvent(e)
        self._refresh_counts()

    # ------------------------------------------------------------------ choix des thèmes
    def _chosen(self) -> list[str]:
        return [k for k, b in self.theme_btns.items() if b.isChecked()]

    def _set_checked(self, keys):
        for k, b in self.theme_btns.items():
            b.blockSignals(True)
            b.setChecked(k in keys)
            b.blockSignals(False)
        self._update_choice()

    def select_weak(self):
        self._set_checked(weakest_themes(self.ctx.db, 3))

    def _refresh_counts(self, *_):
        counts = theme_counts(self.ctx.db, self.source_box.currentData())
        try:
            prog = {t.theme: t for t in compute_progress(self.ctx.db).themes}
        except Exception:  # noqa: BLE001
            prog = {}
        weak = set(weakest_themes(self.ctx.db, 3))
        for k, b in self.theme_btns.items():
            c = counts.get(k, {"total": 0, "failed": 0})
            t = prog.get(k)
            mark = "⚠ " if k in weak else ""
            b.setText(f"{mark}{SHORT.get(k, THEMES[k])}  ({c['total']})")
            col = STATUS_COL.get(t.status, theme.MUTED) if t else theme.MUTED
            tip = f"{THEMES[k]}\n{c['total']} exercices · {c['failed']} ratés à revoir"
            if t:
                tip += f"\nTa maîtrise : {t.mastery}% ({t.status})"
            b.setToolTip(tip)
            b.setStyleSheet(f"QPushButton {{ border-left: 4px solid {col}; text-align: left; padding-left: 8px; }}"
                            f"QPushButton:checked {{ background: {theme.ACCENT}; color: #10130d; font-weight: 600; }}")
            b.setEnabled(c["total"] > 0)
        self._counts = counts
        self._update_choice()

    def _update_choice(self, *_):
        ch = self._chosen()
        counts = getattr(self, "_counts", {})
        if not ch:
            self.choice_lbl.setText("Aucun thème coché : le coach choisit pour toi (tes points faibles du moment : "
                                    + ", ".join(THEMES.get(t, t) for t in weakest_themes(self.ctx.db, 3)) + ").")
        else:
            n = sum(counts.get(k, {}).get("total", 0) for k in ch)
            self.choice_lbl.setText(f"{len(ch)} thème(s) choisi(s) · environ {n} exercices disponibles.")

    # ------------------------------------------------------------------ séance
    def start_session(self, theme_key: str | None = "__box__"):
        if theme_key != "__box__":
            self._set_checked([theme_key] if theme_key else [])
        chosen = self._chosen()
        count = self.count_box.currentData() or 10
        self.exercises = select_exercises(self.ctx.db, count, themes=chosen or None, source=self.source_box.currentData())
        self.idx = -1
        self.score = 0
        self.done_count = 0
        if not self.exercises:
            self.prompt.setText("Pas encore d'exercice pour ce choix. Analyse des parties pour en générer, ou choisis "
                                "« Toutes les positions » !")
            return
        self.queue_list.clear()
        for ex in self.exercises:
            self.queue_list.addItem(QListWidgetItem(("📌 " if ex.source == "partie" else "🧩 ") + ex.title))
        self.next_exercise()

    def start_with_ids(self, ids: list[int], title: str = ""):
        """Démarre une série avec des problèmes précis (page Problèmes, problème du jour)."""
        self.exercises = [ex for i in ids if (ex := get_exercise(self.ctx.db, i))]
        self.idx = -1
        self.score = 0
        self.done_count = 0
        if not self.exercises:
            return
        self.queue_list.clear()
        for ex in self.exercises:
            self.queue_list.addItem(QListWidgetItem(("📌 " if ex.source == "partie" else "🧩 ") + ex.title))
        self.next_exercise()
        if title:
            self.session_lbl.setText(f"{title} · {self.session_lbl.text()}")

    def next_exercise(self):
        if not self.exercises:
            self.start_session()
            return
        if self.idx >= 0 and self.ex and not self._recorded:
            self._record(False)
        self.idx += 1
        if self.idx >= len(self.exercises):
            self._end_session()
            return
        ex = self.ex
        self.step = 0
        self.failed = False
        self.hints = 0
        self.tried = []
        self._recorded = False
        self.cur_board = ex.board
        self.board.interactive = True
        self.board.set_flipped(self.cur_board.turn == chess.BLACK)
        self.board.set_board(self.cur_board, last_move=None)
        self.board.last_move = None
        self.board.set_arrows([])
        self.board.set_highlights({})
        self.board.set_badge(None)
        self.title.setText(ex.title)
        side = "Blancs" if self.cur_board.turn == chess.WHITE else "Noirs"
        if ex.theme == "mat":
            task = f"Les {side} jouent et font mat."
        elif ex.kind == "punish":
            task = f"Les {side} jouent. Ton adversaire vient de se tromper : trouve le coup qui le punit !"
        elif ex.kind == "quiz":
            task = f"Les {side} jouent : quel coup respecte les principes ?"
        elif ex.source == "partie":
            task = f"Les {side} jouent. Dans ta partie, tu t'es trompé ici : trouve le meilleur coup !"
        elif ex.theme == "securite_roi":
            task = f"Les {side} jouent. Attention à ton roi : trouve le bon coup !"
        else:
            task = f"Les {side} jouent et gagnent quelque chose. À toi !"
        self.prompt.setText(task)
        self.feedback.setText("Prends ton temps : échecs, captures, menaces. Bloqué ? Ouvre l'onglet « 🧭 Méthode guidée ».")
        self._fb_style()
        self.explain.setHtml(f"<p style='color:{theme.MUTED}'>Thème : {THEMES.get(ex.theme, ex.theme)}.<br>"
                             "L'explication détaillée apparaîtra ici quand tu auras trouvé (ou demandé) la solution.</p>")
        self._fill_guide()
        self.queue_list.setCurrentRow(self.idx)
        self.session_lbl.setText(f"Exercice {self.idx + 1}/{len(self.exercises)} · réussis : {self.score}")
        if self.tabs.currentIndex() == 2:
            self.tabs.setCurrentIndex(1)
        self._buttons(True)

    @property
    def ex(self):
        return self.exercises[self.idx] if 0 <= self.idx < len(self.exercises) else None

    def _end_session(self):
        n = len(self.exercises)
        self.board.interactive = False
        self.title.setText("Série terminée !")
        pct = self.score / n * 100 if n else 0
        msg = ("Excellent ! Ces notions commencent à être solides." if pct >= 80 else
               "Pas mal ! Refais une série demain : les exercices ratés reviendront." if pct >= 50 else
               "C'est en se trompant qu'on apprend : relis la leçon associée puis refais une série.")
        self.prompt.setText(f"Score : {self.score}/{n}. {msg}")
        self.feedback.setText("Clique sur « Commencer » pour une nouvelle série.")
        self.exercises = []
        self._buttons(False)
        self.tabs.setCurrentIndex(0)
        self._refresh_counts()
        self.ctx.dataChanged.emit()

    # ------------------------------------------------------------------ méthode guidée
    def _fill_guide(self):
        while self.guide_box.count():
            it = self.guide_box.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()
        self.guide = guided_steps(self.cur_board) if self.cur_board is not None else []
        self.guide_answer.setHtml(f"<p style='color:{theme.MUTED}'>Clique sur l'étape 1 pour commencer.</p>")
        for i, st in enumerate(self.guide):
            b = QPushButton(st["title"])
            b.setStyleSheet("text-align: left; padding: 8px 10px;")
            b.clicked.connect(lambda _=False, i=i: self._show_step(i))
            self.guide_box.addWidget(b)

    def _show_step(self, i: int):
        if not (0 <= i < len(self.guide)):
            return
        st = self.guide[i]
        self.guide_answer.setHtml(f"<h3>{st['title']}</h3><p><i>{st['question']}</i></p><hr><p>{st['answer']}</p>")
        if self.step == 0 and not self.checking:
            self.board.set_arrows(st["arrows"])

    # ------------------------------------------------------------------ coups
    def on_move(self, mv: chess.Move):
        ex = self.ex
        if not ex or self.checking:
            return
        self.checking = True
        board = self.cur_board.copy()
        tmp = board.copy()
        tmp.push(mv)
        self.board.set_board(tmp, last_move=mv)
        self.board.set_arrows([])
        self.board.interactive = False
        eng = self.ctx.quick_engine()
        step = self.step
        self.feedback.setText("Vérification…")
        run_task(check_move, ex, board, mv, step, eng, on_done=lambda r: self._checked(r, mv),
                 on_error=lambda m: self._checked(None, mv))

    def _checked(self, res, mv):
        self.checking = False
        ex = self.ex
        if res is None or not ex:
            self.board.interactive = True
            return
        if res.status == "wrong":
            self.failed = True
            if self.step == 0 and mv.uci() not in self.tried:
                self.tried.append(mv.uci())
            self.feedback.setText("✗ " + res.message)
            self._fb_style("bad")
            self.board.set_highlights({mv.to_square: QColor(224, 83, 61, 90)})
            QTimer.singleShot(1300, self.retry)
            return
        self.cur_board.push(mv)
        if res.status == "correct" and res.reply is not None:
            self.feedback.setText("✓ " + res.message)
            self._fb_style("good")
            self.step += 2

            def play_reply():
                self.cur_board.push(res.reply)
                self.board.set_board(self.cur_board, last_move=res.reply)
                self.board.interactive = True
            QTimer.singleShot(600, play_reply)
            return
        # Résolu
        self.feedback.setText("✓ Bravo ! " + ("(avec de l'aide, il reviendra bientôt pour t'entraîner)" if (self.failed or self.hints >= 2) else "")
                              + " Lis l'onglet « 📖 Explication » pour comprendre pourquoi c'est le meilleur coup.")
        self._fb_style("good")
        self._record(not self.failed and self.hints < 2)
        self._explain_solution()
        self._buttons(True, solved=True)

    def _explain_solution(self):
        """Affiche tout de suite l'explication simple, puis l'explication détaillée calculée par Stockfish."""
        ex = self.ex
        if not ex:
            return
        self.explain.setHtml(solution_explanation(ex) + f"<p style='color:{theme.MUTED}'><i>⏳ Explication détaillée en cours "
                             "(ce que ton adversaire peut répondre, ce que tu joues ensuite)…</i></p>")
        self.tabs.setCurrentIndex(2)
        eng = self.ctx.quick_engine()
        if eng is None:
            self.explain.setHtml(solution_explanation(ex))
            return
        ex_id = ex.id
        tried = list(self.tried)

        def done(html_txt):
            if self.ex and self.ex.id == ex_id:
                self.explain.setHtml(html_txt)

        run_task(deep_solution, ex, eng, tried, on_done=done,
                 on_error=lambda _m: done(solution_explanation(ex)))

    def retry(self):
        if not self.ex:
            return
        self.board.set_board(self.cur_board, last_move=self.cur_board.peek() if self.step else None)
        if not self.step:
            self.board.last_move = None
        self.board.set_highlights({})
        self.board.interactive = True
        self.feedback.setText("Essaie encore. Pose-toi la question : qu'est-ce qui n'est pas protégé ?")
        self._fb_style()

    def hint(self):
        ex = self.ex
        if not ex:
            return
        self.hints += 1
        sol = chess.Move.from_uci(ex.solution[self.step])
        if self.hints == 1:
            self.feedback.setText("💡 " + (ex.hint or THEME_HINTS.get(ex.theme, "Échecs, captures, menaces !")))
        elif self.hints == 2:
            p = self.cur_board.piece_at(sol.from_square)
            from ..chessutil import PIECE_FR
            self.feedback.setText(f"💡 Joue avec ton {PIECE_FR[p.piece_type] if p else 'pièce'} en surbrillance.")
            self.board.set_highlights({sol.from_square: QColor(240, 193, 92, 120)})
        else:
            self.show_solution()

    def show_solution(self):
        ex = self.ex
        if not ex:
            return
        self.failed = True
        sol = chess.Move.from_uci(ex.solution[self.step])
        self.board.set_board(self.cur_board, last_move=None)
        self.board.set_arrows([(sol.from_square, sol.to_square, "g")])
        self.feedback.setText("Voici la solution. Joue-la sur l'échiquier pour bien la retenir, et lis l'explication à droite.")
        self._explain_solution()
        self.board.interactive = True

    def _record(self, success: bool):
        ex = self.ex
        if not ex or getattr(self, "_recorded", False):
            return
        self._recorded = True
        self.ctx.db.record_attempt(ex.id, ex.theme, success, self.hints)
        self.done_count += 1
        if success:
            self.score += 1
            it = self.queue_list.item(self.idx)
            if it:
                it.setText("✔ " + it.text()[2:])
        else:
            it = self.queue_list.item(self.idx)
            if it:
                it.setText("✖ " + it.text()[2:])
        self.session_lbl.setText(f"Exercice {self.idx + 1}/{len(self.exercises)} · réussis : {self.score}")
