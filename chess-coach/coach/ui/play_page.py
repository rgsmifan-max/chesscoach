"""Page « Jouer » : une partie contre un bot dont tu choisis le niveau Elo, avec un coach à tes côtés."""
from __future__ import annotations

import datetime as dt
import html
import random
import time

import chess
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QListWidget, QPushButton, QScrollArea,
                               QSlider, QSpinBox, QVBoxLayout, QWidget)

from ..bot import (ELO_MAX, ELO_MIN, BotPlayer, accepts_draw, check_user_move, game_outcome, level_info, make_pgn,
                   result_string, suggest_level)
from ..chessutil import hanging_pieces, material_balance, win_percent
from ..engine import Engine
from ..explain import describe_move_idea, threats_of
from ..notation import fmt
from . import theme
from .board import ChessBoardWidget, EvalBar
from .widgets import Card, label
from .workers import run_task

CLOCKS = [("none", "Sans pendule"), ("10+0", "10 minutes"), ("15+10", "15 min + 10 s par coup"), ("5+3", "5 min + 3 s par coup")]
RESULT_FR = {"win": "✅ Victoire", "loss": "❌ Défaite", "draw": "½ Nulle"}


def _clock_txt(s: float) -> str:
    s = max(0, int(s + 0.999))
    return f"{s // 60}:{s % 60:02d}"


class PlayPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.setObjectName("page")
        self.ctx = ctx
        self.board = chess.Board()
        self.start_fen = chess.STARTING_FEN
        self.user_color = chess.WHITE
        self.bot: BotPlayer | None = None
        self.bot_engine: Engine | None = None
        self.active = False
        self.token = 0
        self.takebacks = 0
        self.hints = 0
        self.user_w: float | None = None
        self.clock = {chess.WHITE: 0.0, chess.BLACK: 0.0}
        self.increment = 0
        self.use_clock = False
        self._tick_at = time.monotonic()
        self.last_bot_id: int | None = None
        self.last_pgn = ""
        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self._tick)
        self._build()
        self._load_settings()

    # ------------------------------------------------------------------ interface
    def _build(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(18)
        left = QVBoxLayout()
        self.top_lbl = label("🤖 Bot", "h2")
        self.top_clock = label("", "h2")
        row = QHBoxLayout()
        row.addWidget(self.top_lbl, 1)
        row.addWidget(self.top_clock)
        left.addLayout(row)
        brow = QHBoxLayout()
        self.evalbar = EvalBar()
        self.evalbar.setVisible(False)
        brow.addWidget(self.evalbar)
        self.boardw = ChessBoardWidget(interactive=False)
        self.boardw.moveMade.connect(self.on_user_move)
        brow.addWidget(self.boardw, 1)
        left.addLayout(brow, 1)
        row = QHBoxLayout()
        self.bot_lbl = label("🙂 Toi", "h2")
        self.bot_clock = label("", "h2")
        row.addWidget(self.bot_lbl, 1)
        row.addWidget(self.bot_clock)
        left.addLayout(row)
        self.feedback = label("Choisis le niveau du bot à droite puis clique sur « Jouer ».", wrap=True)
        self.feedback.setMinimumHeight(48)
        self._fb()
        left.addWidget(self.feedback)
        # Avertissement de gaffe
        self.warn = QFrame()
        self.warn.setStyleSheet("QFrame { background:#3b2523; border-radius:10px; }")
        wl = QVBoxLayout(self.warn)
        self.warn_lbl = label("", wrap=True)
        wl.addWidget(self.warn_lbl)
        wr = QHBoxLayout()
        b = QPushButton("↩ Reprendre mon coup")
        b.setObjectName("primary")
        b.clicked.connect(self._warn_takeback)
        wr.addWidget(b)
        b = QPushButton("Jouer quand même")
        b.clicked.connect(self._warn_continue)
        wr.addWidget(b)
        wr.addStretch()
        wl.addLayout(wr)
        self.warn.setVisible(False)
        left.addWidget(self.warn)
        root.addLayout(left, 3)

        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setMinimumWidth(400)
        body = QWidget()
        body.setObjectName("page")
        rv = QVBoxLayout(body)
        rv.setContentsMargins(0, 0, 6, 0)
        sc.setWidget(body)
        root.addWidget(sc, 2)

        c = Card("🤖 Nouvelle partie contre le bot")
        er = QHBoxLayout()
        er.addWidget(label("Niveau :"))
        self.elo_slider = QSlider(Qt.Horizontal)
        self.elo_slider.setRange(ELO_MIN // 50, ELO_MAX // 50)
        self.elo_spin = QSpinBox()
        self.elo_spin.setRange(ELO_MIN, ELO_MAX)
        self.elo_spin.setSingleStep(50)
        self.elo_spin.setSuffix(" Elo")
        self.elo_slider.valueChanged.connect(lambda v: self.elo_spin.setValue(v * 50))
        self.elo_spin.valueChanged.connect(self._elo_changed)
        er.addWidget(self.elo_slider, 1)
        er.addWidget(self.elo_spin)
        c.lay.addLayout(er)
        self.level_lbl = label("", "muted", wrap=True)
        c.lay.addWidget(self.level_lbl)
        pr = QGridLayout()
        self.btn_mine = QPushButton("Mon niveau")
        self.btn_mine.clicked.connect(lambda: self.elo_spin.setValue(self._my_rating()))
        b_plus = QPushButton("Un peu plus fort")
        b_plus.clicked.connect(lambda: self.elo_spin.setValue(self._my_rating() + 150))
        b_goal = QPushButton("Objectif 1000")
        b_goal.clicked.connect(lambda: self.elo_spin.setValue(1000))
        pr.addWidget(self.btn_mine, 0, 0, 1, 2)
        pr.addWidget(b_plus, 1, 0)
        pr.addWidget(b_goal, 1, 1)
        c.lay.addLayout(pr)
        orow = QVBoxLayout()
        self.color_box = QComboBox()
        self.color_box.addItem("⚪ Je joue les Blancs", "white")
        self.color_box.addItem("⚫ Je joue les Noirs", "black")
        self.color_box.addItem("🎲 Au hasard", "random")
        self.clock_box = QComboBox()
        for k, v in CLOCKS:
            self.clock_box.addItem(v, k)
        orow.addWidget(self.color_box)
        orow.addWidget(self.clock_box)
        c.lay.addLayout(orow)
        self.cb_warn = QCheckBox("🛟 Me prévenir avant une gaffe")
        self.cb_warn.setToolTip("Le coach vérifie chacun de tes coups : si c'est une gaffe, tu peux le reprendre")
        self.cb_eval = QCheckBox("📊 Afficher mes chances de gagner")
        self.cb_threats = QCheckBox("👀 Me montrer les menaces du bot")
        self.cb_threats.setToolTip("Après chaque coup du bot : ce qu'il menace (avec des flèches rouges)")
        for cb in (self.cb_warn, self.cb_eval, self.cb_threats):
            c.lay.addWidget(cb)
        self.cb_eval.toggled.connect(self._show_eval_toggled)
        self.btn_start = QPushButton("▶ Jouer")
        self.btn_start.setObjectName("primary")
        self.btn_start.clicked.connect(lambda: self.new_game())
        c.lay.addWidget(self.btn_start)
        self.suggest_lbl = label("", wrap=True)
        c.lay.addWidget(self.suggest_lbl)
        rv.addWidget(c)

        g = Card("♟ Pendant la partie")
        gr = QGridLayout()
        self.btn_hint = QPushButton("💡 Indice")
        self.btn_hint.clicked.connect(self.hint)
        self.btn_back = QPushButton("↩ Reprendre")
        self.btn_back.clicked.connect(self.takeback)
        self.btn_draw = QPushButton("½ Proposer nulle")
        self.btn_draw.clicked.connect(self.offer_draw)
        self.btn_resign = QPushButton("🏳 Abandonner")
        self.btn_resign.clicked.connect(lambda: self.finish("loss", "abandon"))
        for i, b in enumerate((self.btn_hint, self.btn_back, self.btn_draw, self.btn_resign)):
            gr.addWidget(b, i // 2, i % 2)
        g.lay.addLayout(gr)
        self.moves = QListWidget()
        self.moves.setWordWrap(True)
        self.moves.setMinimumHeight(180)
        g.lay.addWidget(self.moves)
        er2 = QHBoxLayout()
        self.btn_analyse = QPushButton("🔍 Analyser cette partie")
        self.btn_analyse.setObjectName("primary")
        self.btn_analyse.clicked.connect(self.analyse_game)
        self.btn_again = QPushButton("↻ Revanche")
        self.btn_again.clicked.connect(lambda: self.new_game())
        er2.addWidget(self.btn_analyse)
        er2.addWidget(self.btn_again)
        g.lay.addLayout(er2)
        rv.addWidget(g)

        r = Card("🏆 Mes résultats contre le bot")
        self.results_lbl = label("", wrap=True)
        r.lay.addWidget(self.results_lbl)
        rv.addWidget(r)
        rv.addStretch()
        self._buttons()

    def _fb(self, kind: str = "", text: str | None = None):
        bg = {"bad": "#3b2523", "good": "#24351f", "warn": "#3a3220"}.get(kind, theme.PANEL)
        self.feedback.setStyleSheet(f"background:{bg}; border-radius:10px; padding:10px; font-size:15px; color:{theme.TEXT};")
        if text is not None:
            self.feedback.setText(text)

    def _buttons(self):
        a = self.active
        for b in (self.btn_hint, self.btn_back, self.btn_draw, self.btn_resign):
            b.setEnabled(a)
        self.btn_back.setEnabled(a and len(self.board.move_stack) > 0)
        self.btn_analyse.setEnabled(not a and bool(self.last_pgn) and len(self.board.move_stack) >= 4)
        self.btn_again.setEnabled(not a)
        for w in (self.elo_slider, self.elo_spin, self.color_box, self.clock_box, self.btn_start, self.btn_mine):
            w.setEnabled(not a)

    # ------------------------------------------------------------------ réglages
    def _my_rating(self) -> int:
        rows = self.ctx.db.query("SELECT user_rating FROM games WHERE user_rating IS NOT NULL ORDER BY played_at DESC LIMIT 1")
        r = rows[0]["user_rating"] if rows else self.ctx.settings.current_elo
        return int(round((r or 430) / 50) * 50)

    def _load_settings(self):
        s = self.ctx.settings
        self.elo_spin.setValue(int(s.bot_elo))
        self._elo_changed(int(s.bot_elo))
        i = self.color_box.findData(s.bot_color)
        self.color_box.setCurrentIndex(max(0, i))
        i = self.clock_box.findData(s.bot_clock)
        self.clock_box.setCurrentIndex(max(0, i))
        self.cb_warn.setChecked(bool(s.bot_warn))
        self.cb_eval.setChecked(bool(s.bot_show_eval))
        self.cb_threats.setChecked(bool(s.bot_show_threats))
        self.btn_mine.setText(f"Mon niveau ({self._my_rating()})")
        self._refresh_results()

    def _save_settings(self):
        s = self.ctx.settings
        s.bot_elo = self.elo_spin.value()
        s.bot_color = self.color_box.currentData()
        s.bot_clock = self.clock_box.currentData()
        s.bot_warn = self.cb_warn.isChecked()
        s.bot_show_eval = self.cb_eval.isChecked()
        s.bot_show_threats = self.cb_threats.isChecked()
        try:
            s.save()
        except Exception:  # noqa: BLE001
            pass

    def _elo_changed(self, v: int):
        v = int(round(v / 50) * 50)
        self.elo_slider.blockSignals(True)
        self.elo_slider.setValue(v // 50)
        self.elo_slider.blockSignals(False)
        name, desc = level_info(v)
        self.level_lbl.setText(f"<b>{name}</b> — {desc}.")
        rows = [dict(r) for r in self.ctx.db.bot_games(50)]
        _, txt = suggest_level(rows, v)
        self.suggest_lbl.setText(f"💬 {txt}")

    def _show_eval_toggled(self, on: bool):
        self.evalbar.setVisible(on)
        if on and self.active:
            self._eval_position()

    def showEvent(self, e):
        super().showEvent(e)
        self.btn_mine.setText(f"Mon niveau ({self._my_rating()})")
        self._refresh_results()

    # ------------------------------------------------------------------ partie
    def new_game(self, fen: str | None = None):
        path = self.ctx.stockfish_path()
        if not path:
            self._fb("bad", "Stockfish est introuvable : va dans Paramètres pour le télécharger.")
            return
        self._close_engine()
        try:
            self.bot_engine = Engine(path, threads=1, hash_mb=32)
        except Exception as exc:  # noqa: BLE001
            self._fb("bad", f"Impossible de lancer le bot : {exc}")
            return
        elo = self.elo_spin.value()
        self.bot = BotPlayer(self.bot_engine, elo)
        self._save_settings()
        col = self.color_box.currentData()
        if col == "random":
            col = random.choice(["white", "black"])
        self.start_fen = fen or chess.STARTING_FEN
        self.board = chess.Board(self.start_fen)
        if fen:
            self.user_color = self.board.turn  # depuis une position : tu joues le camp au trait
        else:
            self.user_color = chess.WHITE if col == "white" else chess.BLACK
        self.token += 1
        self.takebacks = self.hints = 0
        self.user_w = None
        self.last_pgn = ""
        self.last_bot_id = None
        self.active = True
        ck = self.clock_box.currentData()
        self.use_clock = ck != "none"
        if self.use_clock:
            base, inc = ck.split("+")
            self.clock = {chess.WHITE: int(base) * 60.0, chess.BLACK: int(base) * 60.0}
            self.increment = int(inc)
            self._tick_at = time.monotonic()
            self.timer.start()
        else:
            self.timer.stop()
        self.moves.clear()
        self.warn.setVisible(False)
        name, _ = level_info(elo)
        self.top_lbl.setText(f"🤖 Bot {elo} · {name}")
        me = self.ctx.settings.chesscom_username or "Toi"
        self.bot_lbl.setText(f"🙂 {me} ({'Blancs' if self.user_color == chess.WHITE else 'Noirs'})")
        self.boardw.set_flipped(self.user_color == chess.BLACK)
        self.boardw.set_arrows([])
        self.boardw.set_highlights({})
        self._render(None)
        self._buttons()
        if self.board.turn == self.user_color:
            self._user_turn()
        else:
            self._bot_turn()

    def start_from(self, fen: str):
        """Continue une position (depuis l'analyse) contre le bot."""
        self.new_game(fen)

    def _render(self, last):
        self.boardw.set_board(self.board, last_move=last)
        if last is None:
            self.boardw.last_move = None
        self._update_clocks()

    def _add_move_row(self, board_before: chess.Board, mv: chess.Move, mine: bool):
        num = f"{board_before.fullmove_number}{'.' if board_before.turn == chess.WHITE else '...'}"
        who = "Toi" if mine else "Bot"
        self.moves.addItem(f"{num} {who} : {fmt(board_before, mv)}")
        self.moves.scrollToBottom()

    def _user_turn(self):
        if not self.active:
            return
        self.boardw.interactive = True
        self._buttons()
        if self.cb_eval.isChecked() or self.cb_warn.isChecked():
            self._eval_position()

    def _eval_position(self):
        eng = self.ctx.quick_engine()
        if eng is None:
            return
        tok = self.token
        fen = self.board.fen()

        def done(lines):
            if tok != self.token or not lines:
                return
            line = lines[0]
            b = chess.Board(fen)
            w = win_percent(line.score_cp)
            self.user_w = w if b.turn == self.user_color else 100 - w
            white_cp = line.score_cp if b.turn == chess.WHITE else -line.score_cp
            mate = line.mate if b.turn == chess.WHITE else (-line.mate if line.mate is not None else None)
            self.evalbar.flipped = self.user_color == chess.BLACK
            self.evalbar.set_eval(white_cp, mate)
            if self.cb_eval.isChecked():
                self.evalbar.setToolTip(f"Tes chances de gagner : {self.user_w:.0f}%")
        run_task(eng.analyse, chess.Board(fen), 10, 0.25, on_done=done)

    def on_user_move(self, mv: chess.Move):
        if not self.active or self.board.turn != self.user_color:
            return
        before = self.board.copy()
        self.boardw.set_arrows([])
        self.boardw.set_highlights({})
        self.board.push(mv)
        if self.use_clock:
            self.clock[self.user_color] += self.increment
        self._add_move_row(before, mv, True)
        self._render(mv)
        self.boardw.interactive = False
        self._buttons()
        end = game_outcome(self.board, self.user_color)
        if end:
            self.finish(*end)
            return
        eng = self.ctx.quick_engine()
        if self.cb_warn.isChecked() and eng is not None:
            self._fb("", "🧐 Le coach regarde ton coup…")
            tok = self.token
            run_task(check_user_move, eng, before, mv,
                     on_done=lambda r: self._after_check(r, tok, before, mv),
                     on_error=lambda _m: self._after_check(None, tok, before, mv))
        else:
            self._bot_turn()

    def _after_check(self, r, tok, before: chess.Board, mv: chess.Move):
        if tok != self.token or not self.active:
            return
        if r and r["loss"] >= 18 and r["w_before"] >= 20:
            reason = ""
            if r.get("mate_against"):
                reason = f"Le bot aurait un <b>mat en {r['mate_against']}</b> !"
            elif r["threats"]:
                reason = "Le bot pourrait : " + " ; ".join(html.escape(t) for t in r["threats"][:2]) + "."
            self.warn_lbl.setText(
                f"⚠ <b>Attention, ce coup est une gaffe.</b> Tes chances passeraient de {r['w_before']:.0f}% à "
                f"{r['w_after']:.0f}%. {reason}<br>Veux-tu reprendre ton coup et chercher mieux ?")
            self.warn.setVisible(True)
            self._fb("warn", "Le coach t'a arrêté : lis l'avertissement ci-dessous.")
            return
        if r and r["loss"] >= 8 and r["w_before"] >= 20:
            self._fb("warn", f"🤔 Coup moyen : tes chances passent de {r['w_before']:.0f}% à {r['w_after']:.0f}%. "
                             "La partie continue !")
        self._bot_turn()

    def _warn_takeback(self):
        self.warn.setVisible(False)
        self.takebacks += 1
        if self.board.move_stack and self.board.turn != self.user_color:
            self.board.pop()
            self.moves.takeItem(self.moves.count() - 1)
        self._render(self.board.peek() if self.board.move_stack else None)
        self._fb("", "Coup repris. Refais le tour : échecs, captures, menaces… puis choisis un coup plus sûr.")
        self._user_turn()

    def _warn_continue(self):
        self.warn.setVisible(False)
        self._bot_turn()

    def _bot_turn(self):
        if not self.active or self.bot is None:
            return
        self.boardw.interactive = False
        tok = self.token
        t0 = time.monotonic()
        if not self.feedback.text().startswith("🤔"):
            self._fb("", "🤖 Le bot réfléchit…")

        def done(mv):
            if tok != self.token or not self.active:
                return
            wait = max(0, int((0.7 + random.random() * 0.6 - (time.monotonic() - t0)) * 1000))
            QTimer.singleShot(wait, lambda: self._apply_bot(mv, tok))
        def failed(m):
            if tok == self.token and self.active:
                self._fb("bad", f"Le bot a eu un problème : {m}")
        run_task(self.bot.choose, self.board.copy(), on_done=done, on_error=failed)

    def _apply_bot(self, mv: chess.Move, tok: int):
        if tok != self.token or not self.active or mv not in self.board.legal_moves:
            return
        before = self.board.copy()
        self.board.push(mv)
        if self.use_clock:
            self.clock[not self.user_color] += self.increment
        self._add_move_row(before, mv, False)
        self._render(mv)
        end = game_outcome(self.board, self.user_color)
        if end:
            self.finish(*end)
            return
        txt = f"🤖 Le bot joue <b>{html.escape(fmt(before, mv))}</b>."
        if self.cb_threats.isChecked():
            ideas = describe_move_idea(before, mv, you=False)
            if ideas:
                txt += f" <span style='color:{theme.MUTED}'>({html.escape(ideas[0])})</span>"
            thr = threats_of(self.board, not self.user_color)
            if self.board.is_check():
                txt += "<br>⚠ <b>Tu es en échec !</b>"
            elif thr:
                txt += "<br>⚠ <b>Il menace :</b> " + " ; ".join(html.escape(t) for t in thr[:2]) + "."
                self.boardw.set_arrows([(cap.from_square, cap.to_square, "r")
                                        for _, _, cap in hanging_pieces(self.board, self.user_color, 2)[:2]])
            else:
                txt += "<br>Pas de menace directe : à toi de jouer !"
        self._fb("", txt)
        self._user_turn()

    # ------------------------------------------------------------------ aides
    def hint(self):
        eng = self.ctx.quick_engine()
        if not self.active or eng is None or self.board.turn != self.user_color:
            return
        self.hints += 1
        tok = self.token
        fen = self.board.fen()

        def done(lines):
            if tok != self.token or not lines or not lines[0].best:
                return
            b = chess.Board(fen)
            mv = lines[0].best
            ideas = describe_move_idea(b, mv)
            self.boardw.set_arrows([(mv.from_square, mv.to_square, "g")])
            self._fb("good", f"💡 Le coach te propose <b>{html.escape(fmt(b, mv))}</b> : "
                             + html.escape(", ".join(ideas[:2])) + ".")
        self._fb("", "💡 Le coach cherche…")
        run_task(eng.analyse, chess.Board(fen), 14, 0.5, on_done=done)

    def takeback(self):
        if not self.active or not self.board.move_stack:
            return
        self.token += 1  # ignore une réflexion du bot en cours
        self.warn.setVisible(False)
        self.takebacks += 1
        popped = 0
        while self.board.move_stack and (self.board.turn != self.user_color or popped == 0):
            self.board.pop()
            self.moves.takeItem(self.moves.count() - 1)
            popped += 1
            if self.board.turn == self.user_color:
                break
        if self.board.turn != self.user_color:  # on est remonté avant le premier coup du bot
            self._render(None)
            self._bot_turn()
            return
        self._render(self.board.peek() if self.board.move_stack else None)
        self._fb("", "↩ Coup repris. À toi de jouer !")
        self._user_turn()

    def offer_draw(self):
        if not self.active or self.bot_engine is None:
            return
        tok = self.token
        bot_color = not self.user_color

        def done(ok):
            if tok != self.token or not self.active:
                return
            if ok:
                self.finish("draw", "nulle acceptée")
            else:
                self._fb("", "🤖 Le bot refuse la nulle : il pense pouvoir encore gagner (ou c'est trop tôt dans la partie).")
        run_task(accepts_draw, self.bot_engine, self.board.copy(), bot_color, on_done=done)

    # ------------------------------------------------------------------ pendule
    def _tick(self):
        now = time.monotonic()
        dtm, self._tick_at = now - self._tick_at, now
        if not self.active or not self.use_clock:
            return
        side = self.board.turn
        self.clock[side] -= dtm
        if self.clock[side] <= 0:
            self.clock[side] = 0
            self._update_clocks()
            self.finish("loss" if side == self.user_color else "win", "temps écoulé")
            return
        self._update_clocks()

    def _update_clocks(self):
        if not self.use_clock:
            self.top_clock.setText("")
            self.bot_clock.setText("")
            return
        me, bot = self.clock[self.user_color], self.clock[not self.user_color]
        low = f"color:{theme.BAD}" if me < 30 else ""
        self.bot_clock.setText(f"<span style='{low}'>⏱ {_clock_txt(me)}</span>")
        self.top_clock.setText(f"⏱ {_clock_txt(bot)}")

    # ------------------------------------------------------------------ fin de partie
    def finish(self, result: str, reason: str):
        if not self.active:
            return
        self.active = False
        self.token += 1
        self.timer.stop()
        self.warn.setVisible(False)
        self.boardw.interactive = False
        elo = self.bot.elo if self.bot else self.elo_spin.value()
        me = self.ctx.settings.chesscom_username or "Moi"
        self.last_pgn = make_pgn(self.board, self.user_color, me, elo, result, reason,
                                 dt.date.today().strftime("%Y.%m.%d"))
        self.last_bot_id = self.ctx.db.add_bot_game(elo, "white" if self.user_color == chess.WHITE else "black", result,
                                                    reason, len(self.board.move_stack), self.last_pgn, self.takebacks,
                                                    self.hints)
        mat = material_balance(self.board, self.user_color)
        extra = ""
        if result == "win":
            extra = " Bravo ! 🎉"
        elif result == "loss" and reason == "temps écoulé":
            extra = " Pense à garder du temps pour les moments importants."
        elif result == "loss":
            extra = " Analyse la partie pour trouver le moment où tout a basculé."
        self._fb("good" if result == "win" else "bad" if result == "loss" else "",
                 f"<b>{RESULT_FR[result]}</b> ({html.escape(reason)}) contre le bot {elo} — "
                 f"{result_string(result, self.user_color)}. Matériel à la fin : {mat:+d}.{extra}<br>"
                 "Clique sur « 🔍 Analyser cette partie » pour que le coach t'explique tes erreurs.")
        self._close_engine()
        self._buttons()
        self._refresh_results()
        self._elo_changed(self.elo_spin.value())

    def analyse_game(self):
        if not self.last_pgn:
            return
        from ..service import analyse_and_store
        pgn, bot_id = self.last_pgn, self.last_bot_id
        res = self.ctx.db.query("SELECT result, elo, color FROM bot_games WHERE id=?", (bot_id,))
        user_result = res[0]["result"] if res else ""
        opp = res[0]["elo"] if res else None
        color = res[0]["color"] if res else None
        self.btn_analyse.setEnabled(False)
        self._fb("", "🔍 Analyse en cours… (environ une minute)")

        def done(gid):
            if bot_id:
                self.ctx.db.set_bot_game_analysis(bot_id, gid)
            self._fb("good", "Analyse terminée ! Elle est aussi dans « Mes parties » et tes statistiques.")
            self.ctx.dataChanged.emit()
            self.ctx.openGame.emit(gid)

        def progress(a, b):
            self.feedback.setText(f"🔍 Analyse en cours… {a}/{b} coups")

        run_task(analyse_and_store, self.ctx.db, self.ctx.settings, pgn, source="bot", user_color=color,
                 opp_rating=opp, time_class="bot", played_at=int(time.time()), user_result=user_result,
                 on_done=done, on_error=lambda m: self._fb("bad", f"Analyse impossible : {m}"), on_progress=progress)

    def _refresh_results(self):
        rows = [dict(r) for r in self.ctx.db.bot_games(200)]
        if not rows:
            self.results_lbl.setText("Pas encore de partie contre le bot. Commence par un niveau proche du tien !")
            return
        by: dict[int, list] = {}
        for r in rows:
            by.setdefault(int(r["elo"] // 100 * 100), []).append(r)
        lines = []
        for lvl in sorted(by):
            rs = by[lvl]
            w = sum(r["result"] == "win" for r in rs)
            d = sum(r["result"] == "draw" for r in rs)
            lo = sum(r["result"] == "loss" for r in rs)
            col = theme.GOOD if w > lo else theme.BAD if lo > w else theme.TEXT
            lines.append(f"<tr><td>Bot {lvl}-{lvl + 99}</td><td align=center>{len(rs)}</td>"
                         f"<td align=center style='color:{col}'>{w} / {d} / {lo}</td></tr>")
        best_win = max((r["elo"] for r in rows if r["result"] == "win"), default=None)
        last = rows[0]
        self.results_lbl.setText(
            "<table width='100%' cellspacing=4><tr><th align=left>Niveau</th><th>Parties</th><th>V / N / D</th></tr>"
            + "".join(lines) + "</table>"
            + (f"<p>🏅 Ta plus belle victoire : contre le bot <b>{best_win}</b>.</p>" if best_win else "")
            + f"<p style='color:{theme.MUTED}'>Dernière partie : {RESULT_FR.get(last['result'], '')} contre le bot "
              f"{last['elo']} ({html.escape(last['reason'] or '')}).</p>")

    def _close_engine(self):
        if self.bot_engine is not None:
            eng = self.bot_engine
            self.bot_engine = None
            self.bot = None
            # fermé dans un fil : close() attend la fin d'une réflexion éventuellement en cours
            run_task(eng.close)

    def shutdown(self):
        self.timer.stop()
        if self.bot_engine is not None:
            self.bot_engine.close()
            self.bot_engine = None
