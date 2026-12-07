"""Tests v2.2 : bot à niveau Elo réglable, fin de partie, PGN, avertissement de gaffe, suivi des résultats."""
import io

import chess
import chess.pgn


def test_profiles_and_levels():
    from coach.bot import ELO_MAX, ELO_MIN, level_info, profile
    p1, p2, p3 = profile(ELO_MIN), profile(800), profile(1300)
    assert p1.blunder > p2.blunder > p3.blunder
    assert p1.temperature > p2.temperature > p3.temperature
    assert p1.depth <= p2.depth <= p3.depth
    assert level_info(400)[0] == "Débutant" and level_info(1000)[0] == "Ton objectif"
    assert level_info(ELO_MAX)[0] == "Expert"


def test_bot_plays_legal_moves(engine):
    from coach.bot import BotPlayer
    from coach.engine import Engine
    from tests.conftest import SF
    for elo in (300, 900, 1600):
        eng = Engine(SF, threads=1)
        try:
            bot = BotPlayer(eng, elo, seed=4)
            assert bot.native == (elo >= 1320)
            b = chess.Board()
            for _ in range(16):
                if b.is_game_over():
                    break
                mv = bot.choose(b)
                assert mv in b.legal_moves
                b.push(mv)
            # Le bot voit un mat en 1 (presque toujours, même faible) : on vérifie au moins qu'il joue légalement
            mb = chess.Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")
            assert bot.choose(mb) in mb.legal_moves
        finally:
            eng.close()


def test_outcome_and_pgn():
    from coach.bot import game_outcome, make_pgn, result_string
    b = chess.Board()
    for san in ("f3", "e5", "g4", "Qh4#"):
        b.push_san(san)
    assert game_outcome(b, chess.BLACK) == ("win", "échec et mat")
    assert game_outcome(b, chess.WHITE)[0] == "loss"
    assert game_outcome(chess.Board(), chess.WHITE) is None
    assert result_string("win", chess.BLACK) == "0-1" and result_string("draw", chess.WHITE) == "1/2-1/2"
    pgn = make_pgn(b, chess.BLACK, "MonPseudo", 600, "win", "échec et mat", "2026.12.07")
    g = chess.pgn.read_game(io.StringIO(pgn))
    assert g.headers["Black"] == "MonPseudo" and g.headers["White"] == "Bot 600" and g.headers["Result"] == "0-1"
    assert len(list(g.mainline_moves())) == 4
    # Partie commencée depuis une position
    b2 = chess.Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")
    b2.push_san("Rd8#")
    g2 = chess.pgn.read_game(io.StringIO(make_pgn(b2, chess.WHITE, "Moi", 800, "win", "échec et mat")))
    assert g2.headers.get("FEN") and g2.end().board().is_checkmate()


def test_check_user_move(engine):
    from coach.bot import check_user_move
    # Après 1.e4 e6, Dg4 est jouable (le pion e6 bloque le fou c8)
    b = chess.Board("rnbqkbnr/pppp1ppp/4p3/8/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2")
    r = check_user_move(engine, b, chess.Move.from_uci("d1g4"))
    assert r["loss"] < 18
    # Après 1.e4 d5, Dg4?? laisse la dame au fou c8
    b3 = chess.Board("rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 2")
    r = check_user_move(engine, b3, chess.Move.from_uci("d1g4"))
    assert r["loss"] >= 18 and r["threats"] and "dame" in r["threats"][0]


def test_bot_results_and_suggestion(db):
    from coach.bot import suggest_level
    from coach.db import SCHEMA_VERSION
    assert db.schema_version() == SCHEMA_VERSION == 3
    for res in ("win", "win", "win", "draw"):
        db.add_bot_game(600, "white", res, "échec et mat", 30, "")
    rows = [dict(r) for r in db.bot_games()]
    assert len(rows) == 4 and rows[0]["elo"] == 600
    elo, txt = suggest_level(rows, 600)
    assert elo == 700 and "700" in txt
    assert suggest_level(rows, 1200)[0] == 1200  # pas assez de parties à ce niveau
    bid = rows[0]["id"]
    db.set_bot_game_analysis(bid, 42)
    assert db.bot_games()[0]["game_id"] == 42


CLOCK_PGN = """[Event "Live Chess"]
[White "MonPseudo"]
[Black "Adversaire"]
[Result "0-1"]
[TimeControl "180+2"]

1. e4 {[%clk 0:03:01]} 1... e5 {[%clk 0:03:00]} 2. Nf3 {[%clk 0:02:58]} 2... Nc6 {[%clk 0:02:59]}
3. Bc4 {[%clk 0:02:50]} 3... Nd4 {[%clk 0:02:55]} 4. Nxe5 {[%clk 0:02:49.5]} 4... Qg5 {[%clk 0:02:40]}
5. Nxf7 {[%clk 0:02:50]} 5... Qxg2 {[%clk 0:02:35]} 6. Rf1 {[%clk 0:02:30]} 6... Qxe4+ {[%clk 0:02:30]}
7. Be2 {[%clk 0:02:31]} 7... Nf3# {[%clk 0:02:20]} 0-1"""


def test_parse_clocks():
    from coach.clock import parse_clocks, parse_time_control, time_spent
    assert parse_time_control("600+5") == (600, 5) and parse_time_control("1/86400") is None
    clocks, tc = parse_clocks(CLOCK_PGN)
    assert tc == (180, 2) and len(clocks) == 14 and clocks[0] == 181 and clocks[6] == 169.5
    spent = time_spent(clocks, tc)
    assert spent[0] == 1 and spent[2] == 5  # 181 - 178 + 2
    assert abs(spent[6] - 2.5) < 1e-6  # Cxe5 : 170 - 169.5 + 2 = joué vite


def test_clock_stats(db, tmp_path):
    from coach.clock import clock_stats, game_clock_stats
    from coach.config import Settings
    from coach.service import analyse_and_store
    s = Settings(chesscom_username="MonPseudo", analysis_depth=8, analysis_time=0.05, engine_threads=1)
    assert clock_stats(db) is None
    gid = analyse_and_store(db, s, CLOCK_PGN, played_at=1)
    gs = game_clock_stats(db, gid)
    assert gs and gs["base"] == 180 and len(gs["rows"]) == 7 and all(r["spent"] is not None for r in gs["rows"])
    st = clock_stats(db)
    assert st["games"] == 1 and st["moves"] == 7 and st["advice"]
    assert sum(b["moves"] for b in st["buckets"]) == 7
    assert db.cache_get(gid, "clock", 1) is not None
