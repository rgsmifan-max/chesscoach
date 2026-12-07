"""Test de fumée de l'interface (mode hors-écran) : chaque page s'ouvre et réagit."""
import time

import chess
import pytest

pytest.importorskip("PySide6")


def _pump(app, n=10):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.01)


def test_main_window(engine, tmp_path, monkeypatch):
    from PySide6.QtCore import QThreadPool
    from PySide6.QtWidgets import QApplication

    from coach.config import Settings
    from coach.db import Database
    from coach.service import analyse_and_store
    from coach.ui.context import AppContext
    from coach.ui.main_window import MainWindow
    from coach.ui.theme import STYLESHEET
    from tests.test_analysis import _load

    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(STYLESHEET)
    s = Settings(chesscom_username="MonPseudo", analysis_depth=10, analysis_time=0.1, engine_threads=1)
    monkeypatch.setattr(Settings, "save", lambda self: None)
    db = Database(tmp_path / "ui.db")
    gid = analyse_and_store(db, s, _load("sample_game.pgn"), played_at=1, user_rating=431)
    ctx = AppContext(db=db, settings=s)
    win = MainWindow(ctx)
    win.show()
    _pump(app)
    for key in ("dashboard", "games", "review", "stats", "openings", "training", "problems", "lessons", "screen", "settings"):
        win.go(key)
        _pump(app, 3)
    # Analyse : navigation et variantes
    win._open_game(gid)
    rv = win.review
    assert rv.ply > 0 and rv._current_move().is_error
    rv.go_first()
    assert rv.ply == 0
    rv.go_last()
    assert rv.board.board.is_checkmate()
    rv.next_error()
    rv.show_best_line()
    assert rv.var_base is not None
    rv.go_next()
    rv.exit_variation()
    assert rv.var_base is None
    # Exploration libre : jouer un coup sur l'échiquier
    rv.go_to(0)
    rv._on_user_move(chess.Move.from_uci("d2d4"))
    assert rv.var_moves == [chess.Move.from_uci("d2d4")]
    # Entraînement : une série démarre et un indice s'affiche
    win._train("")
    tr = win.training
    assert tr.exercises and tr.ex is not None
    tr.hint()
    tr.hint()
    tr.show_solution()
    tr.next_exercise()
    # v2.1 : choix des thèmes, méthode guidée, explication détaillée
    tr.select_weak()
    tr._set_checked(["fourchette", "mat"])
    tr.start_session()
    assert tr.exercises and {e.theme for e in tr.exercises} <= {"fourchette", "mat", "clouage", "enfilade", "capture_manquee"}
    assert len(tr.guide) == 5
    tr._show_step(1)
    assert "échec" in tr.guide_answer.toHtml()
    tr.show_solution()
    QThreadPool.globalInstance().waitForDone(20000)
    _pump(app, 5)
    assert "Ce que ton adversaire peut répondre" in tr.explain.toHtml() or "La solution" in tr.explain.toHtml()
    win._train("mat")
    assert tr._chosen() == ["mat"]
    # v2 : plans de jeu, statistiques, ouvertures, problèmes
    win._open_game(gid)
    assert rv.plans and rv.plans["segments"]
    rv.tabs.setCurrentIndex(3)
    for i in range(rv.metric_box.count()):
        rv.metric_box.setCurrentIndex(i)
        _pump(app, 1)
    rv._segment_clicked(len(rv.plans["segments"]) - 1)
    assert rv.ply == rv.plans["segments"][-1]["start_ply"] + 1
    assert not rv.outdated.isVisible()
    assert "en mots" in rv.coach_view.toHtml()
    win.go("stats")
    win.stats.refresh()
    _pump(app, 3)
    assert not win.stats._show_adv
    win.stats.adv_btn.setChecked(True)
    assert win.stats._show_adv
    win.go("openings")
    assert win.openings.table.rowCount() >= 1 and win.openings.cur is not None
    win.openings._step(-999)
    win.openings._step(1)
    win.go("problems")
    assert win.problems.table.rowCount() >= 1
    win.problems.daily()
    assert win.stack.currentWidget() is win.training and win.training.ex is not None
    ctx.openGameAt.emit(gid, 2)
    assert win.stack.currentWidget() is win.review and rv.ply == 3
    # v2.2 : partie contre le bot
    pl = win.play
    win.go("play")
    pl.elo_spin.setValue(400)
    pl.color_box.setCurrentIndex(0)
    pl.clock_box.setCurrentIndex(1)
    pl.new_game()
    assert pl.active and pl.user_color == chess.WHITE and pl.boardw.interactive
    pl.on_user_move(chess.Move.from_uci("e2e4"))
    t0 = time.time()
    while pl.board.turn != chess.WHITE and time.time() - t0 < 20:
        _pump(app, 5)
    assert len(pl.board.move_stack) == 2 and pl.moves.count() == 2
    pl.takeback()
    assert len(pl.board.move_stack) == 0 and pl.board.turn == chess.WHITE
    pl.hint()
    QThreadPool.globalInstance().waitForDone(10000)
    _pump(app, 5)
    assert pl.boardw.arrows
    pl.finish("loss", "abandon")
    assert not pl.active and db.bot_games()[0]["result"] == "loss"
    rv.go_to(4)
    rv.btn_play_here.click()
    assert win.stack.currentWidget() is pl and pl.active and pl.start_fen == rv.board.board.fen()
    pl.finish("draw", "test")
    # Leçons (dont leçons personnalisées en tête de liste)
    win.go("lessons")
    assert win.lessons.ordered[0].id.startswith("perso_")
    win._lesson("fourchette")
    assert win.lessons.lesson.id == "fourchette"
    win.lessons._step(1)
    QThreadPool.globalInstance().waitForDone(5000)
    win.dashboard.refresh()
    win.close()
    _pump(app)
