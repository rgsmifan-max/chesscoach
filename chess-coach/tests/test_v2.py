"""Tests des fonctionnalités v2 : notation en mots, ouvertures, migration, explications détaillées,
plans de jeu, statistiques, leçons personnalisées, problèmes."""
import json
import sqlite3

import chess
import pytest

from coach.notation import fmt, fmt_san, line_text, move_words, set_mode
from coach.openings import book_set, identify_pgn, identify_ucis, theory_line, translate_family

QUEEN_BLUNDER = """[Event "Test"]
[White "MonPseudo"]
[Black "Adversaire"]
[Result "1-0"]
[WhiteElo "450"]
[BlackElo "470"]

1. e4 e5 2. Nf3 Qh4 3. Nxh4 Nc6 4. Nf3 d6 5. Bc4 Bg4 6. O-O Nf6 7. d3 Be7 8. Nc3 O-O 1-0"""


# ---------------------------------------------------------------------- notation
def test_move_words_basic():
    b = chess.Board()
    assert move_words(b, chess.Move.from_uci("g1f3")) == "le cavalier va en f3"
    assert move_words(b, chess.Move.from_uci("e2e4")) == "le pion avance en e4"
    # La dame prend en d3
    b = chess.Board("4k3/8/8/8/8/3b4/8/3QK3 w - - 0 1")
    assert move_words(b, chess.Move.from_uci("d1d3")) == "la dame prend le fou en d3"
    set_mode("both")
    assert fmt(b, chess.Move.from_uci("d1d3")) == "Dxd3 (la dame prend le fou en d3)"
    assert fmt(b, chess.Move.from_uci("d1d3"), "letters") == "Dxd3"
    assert fmt(b, chess.Move.from_uci("d1d3"), "words") == "la dame prend le fou en d3"


def test_move_words_special():
    b = chess.Board("r3k2r/pppppppp/8/8/8/8/PPPPPPPP/R3K2R w KQkq - 0 1")
    assert move_words(b, chess.Move.from_uci("e1g1")).startswith("petit roque")
    assert move_words(b, chess.Move.from_uci("e1c1")).startswith("grand roque")
    b = chess.Board("8/4P3/8/8/8/8/k7/4K3 w - - 0 1")
    assert "se transforme en dame" in move_words(b, chess.Move.from_uci("e7e8q"))
    b = chess.Board("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1")
    assert "en passant" in move_words(b, chess.Move.from_uci("e5d6"))
    b = chess.Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")
    assert move_words(b, chess.Move.from_uci("d1d8")).endswith("échec et mat !")
    # Ambiguïté : deux cavaliers peuvent aller en d2
    b = chess.Board("4k3/8/8/8/8/8/8/1N2KN2 w - - 0 1")
    assert "de b1" in move_words(b, chess.Move.from_uci("b1d2"))
    # Prise de pion : on précise la colonne
    b = chess.Board("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1")
    assert move_words(b, chess.Move.from_uci("e4d5")) == "le pion e prend le pion en d5"


def test_line_text_and_san():
    b = chess.Board()
    assert fmt_san(b, "Nf3", "words") == "le cavalier va en f3"
    txt = line_text(b, ["e4", "e5", "Nf3"], mode="letters")
    assert txt == "1.e4 1...e5 2.Cf3"


# ---------------------------------------------------------------------- ouvertures
def test_identify_openings():
    op = identify_ucis(["e2e4", "e7e5", "g1f3", "b8c6", "f1c4"])
    assert op and op.family == "Partie italienne" and op.book_plies == 5
    op = identify_ucis(["e2e4", "c7c5"])
    assert op.family == "Défense sicilienne" and op.eco.startswith("B")
    assert translate_family("Caro-Kann Defense") == "Défense Caro-Kann"
    assert book_set(["e2e4", "e7e5", "a2a3", "h7h5", "a3a4"]) >= {0, 1}
    assert theory_line("Partie italienne")[:5] == ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4"]
    op = identify_pgn(QUEEN_BLUNDER)
    assert op is not None and op.ideas


# ---------------------------------------------------------------------- migration
OLD_SCHEMA = """
CREATE TABLE games (id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, url TEXT UNIQUE, pgn TEXT, white TEXT, black TEXT,
 user_color TEXT, result TEXT, user_result TEXT, user_rating INTEGER, opp_rating INTEGER, time_class TEXT, played_at INTEGER,
 analyzed_at INTEGER, accuracy REAL, blunders INTEGER, mistakes INTEGER, inaccuracies INTEGER, misses INTEGER, summary TEXT, ai_review TEXT);
CREATE TABLE moves (game_id INTEGER, ply INTEGER, data TEXT, is_user INTEGER, classification TEXT, ai_explanation TEXT,
 PRIMARY KEY (game_id, ply));
"""


def test_migration_from_v1(tmp_path):
    from coach.db import Database
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.executescript(OLD_SCHEMA)
    con.execute("INSERT INTO games (url, pgn, white, black, user_color, played_at, accuracy) VALUES "
                "('x', ?, 'MonPseudo', 'B', 'white', 1, 50)", (QUEEN_BLUNDER,))
    old_move = {"ply": 0, "move_number": 1, "color": "white", "san": "e4", "uci": "e2e4",
                "fen_before": chess.STARTING_FEN, "fen_after": chess.Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1").fen(),
                "is_user": True, "eval_before": 20, "eval_after": 30, "mate_before": None, "mate_after": None,
                "best_uci": "e2e4", "best_san": "e4", "best_pv_san": ["e4"], "reply_pv_san": ["e5"], "win_before": 52,
                "win_after": 52, "wp_loss": 0, "accuracy": 100, "classification": "best", "phase": "ouverture",
                "motifs": [], "explanation": "", "champ_futur_inconnu": 1}
    con.execute("INSERT INTO moves (game_id, ply, data, is_user, classification) VALUES (1, 0, ?, 1, 'best')", (json.dumps(old_move),))
    con.commit()
    con.close()
    db = Database(path)
    from coach.db import SCHEMA_VERSION
    assert db.schema_version() == SCHEMA_VERSION
    assert db.query("SELECT COUNT(*) AS n FROM bot_games")[0]["n"] == 0
    cols = {r["name"] for r in db.query("PRAGMA table_info(games)")}
    assert {"eco", "opening", "opening_family", "book_plies", "engine_version"} <= cols
    m = db.load_moves(1)[0]
    assert m.alternatives == [] and m.opp_replies == [] and m.book is False
    assert db.outdated_games() == [1]
    from coach.explain import explanation_text
    assert "en mots" in explanation_text(m)
    db.close()
    Database(path).close()  # rouvrir ne rejoue pas la migration


# ---------------------------------------------------------------------- analyse + explications
@pytest.fixture
def analysed(engine, db):
    from coach.config import Settings
    from coach.service import analyse_and_store
    s = Settings(chesscom_username="MonPseudo", analysis_depth=10, analysis_time=0.1, engine_threads=1)
    gid = analyse_and_store(db, s, QUEEN_BLUNDER, played_at=1_700_000_000, user_rating=450, opp_rating=470, user_result="win")
    from tests.test_analysis import _load
    gid2 = analyse_and_store(db, s, _load("sample_game.pgn"), played_at=1_700_100_000, user_rating=455, opp_rating=445)
    return db, s, gid, gid2


def test_multipv_and_explanations(analysed):
    from coach.explain import explanation_text, opponent_move_text
    db, _, gid, gid2 = analysed
    ga = db.load_analysis(gid)
    qh4 = next(m for m in ga.moves if m.san == "Qh4")
    assert not qh4.is_user and qh4.classification == "blunder"
    assert qh4.opp_replies and qh4.opp_replies[0]["uci"] == "f3h4"
    # « win » des réponses = chances du joueur qui a joué Qh4 → très basses
    assert qh4.opp_replies[0]["win"] < 20
    txt = opponent_move_text(qh4)
    assert "Comment répondre" in txt and "le cavalier prend la dame en h4" in txt
    g = db.game(gid)
    assert g["opening_family"] and g["engine_version"] == 2
    ga2 = db.load_analysis(gid2)
    err = next(m for m in ga2.moves if m.is_user and m.classification == "blunder")
    assert err.alternatives and err.opp_replies
    html = explanation_text(err)
    for part in ("Ton coup en mots", "Ce que ton adversaire peut faire maintenant", "Le meilleur coup",
                 "Pourquoi il est meilleur", "La situation avant ton coup"):
        assert part in html, part


def test_reanalyse_keeps_exercises(analysed):
    from coach.service import reanalyse
    db, s, gid, _ = analysed
    n_before = len(db.query("SELECT id FROM exercises WHERE source='partie'"))
    new = reanalyse(db, s, gid)
    assert db.game(gid) is None and db.game(new)
    rows = db.query("SELECT game_id FROM exercises WHERE source='partie'")
    assert len(rows) == n_before
    assert all(db.game(r["game_id"]) for r in rows)


# ---------------------------------------------------------------------- plans, stats, leçons, problèmes
def test_plans(analysed):
    from coach.plans import METRICS, PLANS, plan_history, plans_for_game
    db, _, gid, _ = analysed
    p = plans_for_game(db, gid)
    ga = db.load_analysis(gid)
    assert p["segments"] and p["segments"][0]["start_ply"] == 0 and p["segments"][-1]["end_ply"] == len(ga.moves)
    for k in METRICS:
        assert len(p["curves"][k]["user"]) == len(ga.moves) + 1
    assert all(k in PLANS for s in p["segments"] for k, _ in s["user_plans"])
    assert p["summary"]
    assert db.cache_get(gid, "plans", 1) is not None
    h = plan_history(db)
    assert len(h["timeline"]) == 2 and h["plans"]


def test_stats(analysed):
    from coach.stats import compute_stats
    db, *_ = analysed
    s = compute_stats(db)
    assert s["n"] == 2
    assert s["overall"]["games"] == 2 and s["overall"]["wins"] >= 1
    assert set(s["phase_acc"]) <= {"ouverture", "milieu", "finale"}
    assert len(s["moments"]) == 5 and len(s["series"]) == 2 and s["months"]
    assert s["insights"]
    assert s["costly"] and "game_id" in s["costly"][0]


def test_personal_lessons(analysed):
    from coach.personal_lessons import personal_lessons
    db, *_ = analysed
    ls = personal_lessons(db)
    assert ls
    les = ls[0]
    assert les.id.startswith("perso_") and les.level == "perso"
    assert any("À toi de chercher" in st.text for st in les.steps)
    assert any(st.arrows for st in les.steps)


def test_problems(analysed):
    from coach.training import daily_problem, list_problems, problem_stats, select_exercises
    db, _, gid, _ = analysed
    punish = db.query("SELECT * FROM exercises WHERE kind='punish'")
    assert punish, "l'erreur Dh4 de l'adversaire doit devenir un problème « punis-le »"
    assert any(json.loads(r["solution"]) == ["f3h4"] for r in punish)
    mine = list_problems(db, source="partie")
    assert mine and all(r["source"] == "partie" for r, _ in mine)
    assert all(st == "new" for _, st in mine)
    st = problem_stats(db)
    assert st["total"] >= len(mine) and st["by_status"]["new"] >= 1
    d1, d2 = daily_problem(db), daily_problem(db)
    assert d1 and d1.id == d2.id
    db.record_attempt(d1.id, d1.theme, False)
    assert any(s == "review" for _, s in list_problems(db, status="review"))
    assert select_exercises(db, 5)


def test_refresh_openings_and_ai_prompt(analysed, monkeypatch):
    from coach.llm import AICoach
    from coach.openings import OPENINGS_VERSION, refresh_openings
    db, _, gid, gid2 = analysed
    db.execute("UPDATE games SET opening_family='ancien nom'")
    assert refresh_openings(db) == 2
    assert db.game(gid)["opening_family"] != "ancien nom"
    assert refresh_openings(db) == 0  # déjà à jour
    assert db.query("SELECT value FROM meta WHERE key='openings_version'")[0]["value"] == str(OPENINGS_VERSION)
    # Le prompt IA contient les réponses adverses et les alternatives (sans appel réseau)
    sent = {}
    coach = AICoach.__new__(AICoach)
    monkeypatch.setattr(AICoach, "_call", lambda self, msgs, max_tokens=4000: sent.setdefault("p", msgs[0]["content"]) or "ok")
    err = next(m for m in db.load_analysis(gid2).moves if m.is_user and m.is_error)
    coach.explain_move(err)
    assert "Réponses possibles de l'adversaire" in sent["p"] and "<" not in sent["p"].split("Brouillon")[1]
