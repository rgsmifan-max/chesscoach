"""Tests v2.1 : évolution des notions dans le temps, comparaison avant/maintenant, choix des thèmes,
méthode de résolution guidée et explication détaillée des exercices."""
import chess


def _fake_games(db, n=12):
    """n parties : les fourchettes ratées disparaissent avec le temps, les clouages apparaissent."""
    for i in range(n):
        cur = db.execute(
            "INSERT INTO games (url, pgn, user_color, user_result, user_rating, played_at, accuracy, blunders, mistakes) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (f"fake{i}", "", "white", "win" if i >= n // 2 else "loss", 400 + 10 * i, 1_700_000_000 + i * 86400,
             50 + 2 * i, 4 - i // 4, 2, ))
        gid = cur.lastrowid
        if i < n // 2:
            db.execute("INSERT INTO motif_events (game_id, ply, theme, kind, side, severity, ts) VALUES (?,?,?,?,?,?,?)",
                       (gid, 10, "fourchette", "fork", "user", 1.0, 0))
        else:
            db.execute("INSERT INTO motif_events (game_id, ply, theme, kind, side, severity, ts) VALUES (?,?,?,?,?,?,?)",
                       (gid, 10, "clouage", "pin", "user", 1.0, 0))


def test_theme_history_and_before_after(db):
    from coach.progress import before_after, theme_history
    assert before_after(db) is None
    h = theme_history(db)
    assert h["games"] == 0 and h["themes"]["fourchette"]["trend"] == "new"
    _fake_games(db, 12)
    h = theme_history(db)
    assert h["labels"] and all(len(t["points"]) == len(h["labels"]) for t in h["themes"].values())
    assert h["themes"]["fourchette"]["trend"] == "up"
    assert h["themes"]["clouage"]["trend"] == "down"
    assert h["themes"]["mat"]["trend"] == "flat" and h["themes"]["mat"]["now"] == 100
    ba = before_after(db)
    items = {it["key"]: it for it in ba["items"]}
    assert ba["k"] == 6
    assert items["accuracy"]["trend"] == "up" and items["accuracy"]["now"] > items["accuracy"]["before"]
    assert items["blunders"]["trend"] == "up"  # moins de gaffes = mieux
    assert items["score"]["trend"] == "up" and items["rating"]["trend"] == "up"


def test_select_by_themes(db):
    from coach.training import import_bank, select_exercises, theme_counts
    import_bank(db)
    counts = theme_counts(db)
    assert counts["fourchette"]["total"] > 0 and counts["clouage"]["total"] > 0
    assert theme_counts(db, "partie")["fourchette"]["total"] == 0
    sel = select_exercises(db, 10, themes=["fourchette", "clouage"], seed=3)
    assert len(sel) == 10
    got = {e.theme for e in sel}
    assert got <= {"fourchette", "clouage"} and got == {"fourchette", "clouage"}  # réparti entre les deux
    assert select_exercises(db, 5, themes=["mat"], source="partie") == []


def test_guided_steps():
    from coach.solving import guided_steps
    # Les Blancs ont un mat du couloir (De8#) et une capture gratuite (Txd4).
    b = chess.Board("6k1/5ppp/8/8/3q4/8/5PPP/3RQ1K1 w - - 0 1")
    steps = guided_steps(b)
    assert len(steps) == 5
    assert "De8#" in steps[1]["answer"] and "échec et mat" in steps[1]["answer"]
    assert steps[2]["arrows"]  # Txd4 : capture
    assert "gagne du matériel" in steps[2]["answer"]
    # En échec : l'étape 1 le signale
    assert "en échec" in guided_steps(chess.Board("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1"))[0]["answer"]


def test_deep_solution(engine, db):
    from coach.solving import deep_solution
    from coach.training import Exercise
    # Fourchette de cavalier : Cc7+ gagne la tour a8
    ex = Exercise(1, "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1", ["b5c7"], "fourchette", "fork", "banque", "t", "", "")
    html = deep_solution(ex, engine, tried=["e1e2"])
    for part in ("La solution", "Ce que fait ce coup", "Pourquoi c'est le meilleur coup", "Pourquoi tes essais",
                 "Ce que ton adversaire peut répondre", "Et toi ensuite", "La suite expliquée", "À retenir"):
        assert part in html, part
    assert "Cc7+" in html and "Re2" in html
    # Sans moteur : explication simple
    assert "La solution" in deep_solution(ex, None)
    # Mat du couloir : la solution est expliquée comme un mat
    ex2 = Exercise(2, "6k1/5ppp/8/8/8/8/5PPP/R3R1K1 w - - 0 1", ["e1e8"], "mat", "", "banque", "t", "", "")
    h2 = deep_solution(ex2, engine)
    assert "Te8#" in h2 and "échec et mat" in h2
