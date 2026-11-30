"""Statistiques détaillées sur toutes les parties analysées.

Chaque partie est résumée une fois (mise en cache dans la table `cache`, type « gstats »),
puis les résumés sont agrégés : résultats par couleur / cadence / adversaire, précision par
phase, perte moyenne en centipions, erreurs par moment de la partie et par pièce, conversion
des positions gagnantes, retours, séries, évolution mois par mois, erreurs les plus coûteuses.
"""
from __future__ import annotations

import datetime as dt
import json
from collections import Counter, defaultdict

import chess

from .analysis import CLASS_ORDER

GSTATS_VERSION = 2
PHASE_ART = {"ouverture": "l'ouverture", "milieu": "le milieu de jeu", "finale": "la finale"}
PIECE_NAMES = {1: "Pion", 2: "Cavalier", 3: "Fou", 4: "Tour", 5: "Dame", 6: "Roi"}
MOVE_BUCKETS = [(1, 10, "coups 1-10"), (11, 20, "coups 11-20"), (21, 30, "coups 21-30"), (31, 40, "coups 31-40"),
                (41, 999, "coups 41+")]
HOUR_BUCKETS = [(6, 12, "Matin (6h-12h)"), (12, 18, "Après-midi (12h-18h)"), (18, 24, "Soir (18h-24h)"),
                (0, 6, "Nuit (0h-6h)")]
DIFF_BUCKETS = [(-9999, -101, "adversaire bien plus faible (−100 et moins)"),
                (-100, -26, "adversaire un peu plus faible"),
                (-25, 25, "même niveau (±25)"),
                (26, 100, "adversaire un peu plus fort"),
                (101, 9999, "adversaire bien plus fort (+100 et plus)")]
CLASS_FR_PLURAL = {"best": "Meilleurs coups", "excellent": "Excellents", "good": "Bons coups", "book": "Théorie",
                   "inaccuracy": "Imprécisions", "mistake": "Erreurs", "miss": "Occasions manquées", "blunder": "Gaffes"}


def _cp_mover(cp_white: int, mate_white: int | None, color: str) -> int:
    if mate_white is not None:
        v = 1000 if mate_white > 0 else -1000
    else:
        v = max(-1000, min(1000, cp_white))
    return v if color == "white" else -v


def game_stats(db, gid: int) -> dict | None:
    """Résumé statistique d'une partie (mis en cache)."""
    cached = db.cache_get(gid, "gstats", GSTATS_VERSION)
    if cached:
        return cached
    g = db.game(gid)
    if not g:
        return None
    rows = db.query("SELECT data FROM moves WHERE game_id=? ORDER BY ply", (gid,))
    moves = [json.loads(r["data"]) for r in rows]
    uc = g["user_color"] or "white"
    phase_acc = defaultdict(list)
    bucket_acc = defaultdict(list)
    bucket_err = Counter()
    piece_err = Counter()
    classes = Counter()
    cpl = []
    first_error = None
    costly = []
    wins = []
    for m in moves:
        mover = m["color"]
        cp_b = _cp_mover(m["eval_before"], m.get("mate_before"), mover)
        # éval après, du point de vue du joueur qui a joué
        cp_a = _cp_mover(m["eval_after"], m.get("mate_after"), mover)
        if mover == uc:
            wins.append(m["win_after"])
        if not m.get("is_user", mover == uc) or mover != uc:
            continue
        classes[m["classification"]] += 1
        phase_acc[m["phase"]].append(m["accuracy"])
        cpl.append(max(0, cp_b - cp_a) if m["classification"] not in ("best", "book") else 0)
        num = m["move_number"]
        label = next(lbl for lo, hi, lbl in MOVE_BUCKETS if lo <= num <= hi)
        bucket_acc[label].append(m["accuracy"])
        if m["classification"] in ("mistake", "blunder", "miss"):
            bucket_err[label] += 1
            try:
                b = chess.Board(m["fen_before"])
                p = b.piece_at(chess.Move.from_uci(m["uci"]).from_square)
                if p:
                    piece_err[PIECE_NAMES[p.piece_type]] += 1
            except ValueError:
                pass
            if first_error is None:
                first_error = num
            costly.append({"game_id": gid, "ply": m["ply"], "san": m["san"], "move_number": num, "color": mover,
                           "loss": m["wp_loss"], "cls": m["classification"], "fen": m["fen_before"], "best": m["best_san"]})
    opp_name = g["black"] if uc == "white" else g["white"]
    for c in costly:
        c["opp"] = opp_name
        c["date"] = g["played_at"] or 0
    user_rating, opp_rating = g["user_rating"], g["opp_rating"]
    s = {
        "id": gid,
        "date": g["played_at"] or 0,
        "color": uc,
        "result": g["user_result"] or "",
        "time_class": g["time_class"] or "inconnue",
        "rating": user_rating,
        "opp_rating": opp_rating,
        "diff": (opp_rating - user_rating) if (user_rating and opp_rating) else None,
        "accuracy": g["accuracy"] or 0,
        "phase_acc": {k: sum(v) / len(v) for k, v in phase_acc.items()},
        "bucket_acc": {k: sum(v) / len(v) for k, v in bucket_acc.items()},
        "bucket_err": dict(bucket_err),
        "piece_err": dict(piece_err),
        "classes": dict(classes),
        "acpl": round(sum(cpl) / len(cpl), 1) if cpl else 0,
        "user_moves": len(cpl),
        "length": (len(moves) + 1) // 2,
        "first_error": first_error,
        "costly": sorted(costly, key=lambda c: -c["loss"])[:3],
        "max_win": max(wins) if wins else 50,
        "min_win": min(wins) if wins else 50,
        "opening": g["opening_family"] or "",
    }
    db.cache_set(gid, "gstats", GSTATS_VERSION, s)
    return s


def _score(games: list[dict]) -> dict:
    n = len(games)
    w = sum(g["result"] == "win" for g in games)
    d = sum(g["result"] == "draw" for g in games)
    l = sum(g["result"] == "loss" for g in games)
    acc = sum(g["accuracy"] for g in games) / n if n else 0
    return {"games": n, "wins": w, "draws": d, "losses": l, "score": (w + 0.5 * d) / n * 100 if n else 0, "accuracy": acc}


def compute_stats(db) -> dict:
    rows = db.query("SELECT id FROM games ORDER BY played_at ASC")
    games = [s for r in rows if (s := game_stats(db, r["id"]))]
    out: dict = {"n": len(games)}
    if not games:
        return out
    out["overall"] = _score(games)
    out["by_color"] = {c: _score([g for g in games if g["color"] == c]) for c in ("white", "black")}
    tcs = sorted({g["time_class"] for g in games})
    out["by_time_class"] = {t: _score([g for g in games if g["time_class"] == t]) for t in tcs}
    out["by_diff"] = [(lbl, _score([g for g in games if g["diff"] is not None and lo <= g["diff"] <= hi]))
                      for lo, hi, lbl in DIFF_BUCKETS]

    def hour(g):
        return dt.datetime.fromtimestamp(g["date"]).hour if g["date"] else None
    out["by_hour"] = [(lbl, _score([g for g in games if (h := hour(g)) is not None and lo <= h < hi]))
                      for lo, hi, lbl in HOUR_BUCKETS]
    out["by_length"] = [(lbl, _score([g for g in games if lo <= g["length"] <= hi]))
                        for lo, hi, lbl in ((0, 24, "Courtes (moins de 25 coups)"), (25, 40, "Moyennes (25-40 coups)"),
                                            (41, 999, "Longues (plus de 40 coups)"))]
    # Précision par phase
    phase = defaultdict(list)
    for g in games:
        for k, v in g["phase_acc"].items():
            phase[k].append(v)
    out["phase_acc"] = {k: sum(phase[k]) / len(phase[k]) for k in ("ouverture", "milieu", "finale") if phase[k]}
    # Erreurs par moment de la partie
    berr, bacc, bcount = Counter(), defaultdict(list), Counter()
    for g in games:
        for k, v in g["bucket_err"].items():
            berr[k] += v
        for k, v in g["bucket_acc"].items():
            bacc[k].append(v)
            bcount[k] += 1
    out["moments"] = [(lbl, berr[lbl], (sum(bacc[lbl]) / len(bacc[lbl])) if bacc[lbl] else None, bcount[lbl])
                      for _, _, lbl in MOVE_BUCKETS]
    # Erreurs par pièce
    perr = Counter()
    for g in games:
        perr.update(g["piece_err"])
    out["piece_err"] = perr.most_common()
    # Classification
    cls = Counter()
    for g in games:
        cls.update(g["classes"])
    total_moves = sum(cls.values()) or 1
    out["classes"] = [(CLASS_FR_PLURAL[c], cls[c], cls[c] / len(games), cls[c] / total_moves * 100) for c in CLASS_ORDER]
    out["acpl"] = sum(g["acpl"] for g in games) / len(games)
    fe = [g["first_error"] for g in games if g["first_error"]]
    out["first_error_avg"] = sum(fe) / len(fe) if fe else None
    out["clean_games"] = sum(1 for g in games if not g["first_error"])
    # Conversion et retours
    winning = [g for g in games if g["max_win"] >= 80]
    losing = [g for g in games if g["min_win"] <= 20]
    out["conversion"] = {"winning_games": len(winning), "converted": sum(g["result"] == "win" for g in winning),
                         "drawn": sum(g["result"] == "draw" for g in winning),
                         "thrown": sum(g["result"] == "loss" for g in winning)}
    out["comebacks"] = {"losing_games": len(losing), "saved": sum(g["result"] in ("win", "draw") for g in losing),
                        "won": sum(g["result"] == "win" for g in losing)}
    # Séries
    cur, cur_type, best_win = 0, "", 0
    run = 0
    for g in games:
        if g["result"] == "win":
            run += 1
            best_win = max(best_win, run)
        else:
            run = 0
    for g in reversed(games):
        if not cur_type:
            cur_type = g["result"]
            cur = 1 if cur_type else 0
        elif g["result"] == cur_type:
            cur += 1
        else:
            break
    out["streak"] = {"current": cur, "type": cur_type, "best_win": best_win}
    # Évolution mois par mois
    months = defaultdict(list)
    for g in games:
        key = dt.datetime.fromtimestamp(g["date"]).strftime("%Y-%m") if g["date"] else "inconnu"
        months[key].append(g)
    out["months"] = []
    for k in sorted(months):
        gs = months[k]
        sc = _score(gs)
        sc["month"] = k
        sc["blunders"] = sum(g["classes"].get("blunder", 0) for g in gs) / len(gs)
        sc["acpl"] = sum(g["acpl"] for g in gs) / len(gs)
        ph = defaultdict(list)
        for g in gs:
            for p, v in g["phase_acc"].items():
                ph[p].append(v)
        sc["phase_acc"] = {p: sum(v) / len(v) for p, v in ph.items()}
        out["months"].append(sc)
    # Séries temporelles (par partie)
    out["series"] = [{"id": g["id"], "date": g["date"], "accuracy": g["accuracy"], "acpl": g["acpl"],
                      "open": g["phase_acc"].get("ouverture"), "mid": g["phase_acc"].get("milieu"),
                      "end": g["phase_acc"].get("finale"), "blunders": g["classes"].get("blunder", 0),
                      "rating": g["rating"], "result": g["result"]} for g in games]
    # Erreurs les plus coûteuses
    costly = [c for g in games for c in g["costly"]]
    out["costly"] = sorted(costly, key=lambda c: -c["loss"])[:8]
    out["insights"] = insights(out)
    return out


def insights(s: dict) -> list[str]:
    """Phrases simples tirées des statistiques (ce qu'il faut retenir)."""
    out = []
    pa = s.get("phase_acc", {})
    if len(pa) >= 2:
        worst = min(pa, key=pa.get)
        best = max(pa, key=pa.get)
        out.append(f"Ta phase la plus faible est {PHASE_ART[worst]} ({pa[worst]:.0f}% de précision), "
                   f"la plus forte {PHASE_ART[best]} ({pa[best]:.0f}%).")
    mom = [m for m in s.get("moments", []) if m[3]]
    if mom:
        worst = max(mom, key=lambda m: m[1] / max(1, m[3]))
        if worst[1]:
            out.append(f"C'est pendant les {worst[0]} que tu fais le plus d'erreurs ({worst[1]} au total). "
                       "C'est le moment où il faut ralentir et vérifier les menaces.")
    pe = s.get("piece_err", [])
    if pe:
        out.append(f"La pièce avec laquelle tu te trompes le plus : {pe[0][0].lower()} ({pe[0][1]} erreurs). "
                   "Avant de la bouger, vérifie la case d'arrivée : est-elle attaquée ? protégée ?")
    c = s.get("conversion", {})
    if c.get("winning_games"):
        thrown = c["thrown"] + c["drawn"]
        if thrown:
            out.append(f"Tu as eu une position gagnante dans {c['winning_games']} parties mais tu n'en as gagné que "
                       f"{c['converted']}. Quand tu es devant : échange les pièces, protège tout, ne te précipite pas.")
        else:
            out.append("Quand tu as une position gagnante, tu la convertis : excellent réflexe !")
    bc = s.get("by_color", {})
    if bc.get("white", {}).get("games", 0) >= 3 and bc.get("black", {}).get("games", 0) >= 3:
        w, b = bc["white"]["score"], bc["black"]["score"]
        if abs(w - b) >= 15:
            out.append(f"Tu marques nettement mieux avec les {'Blancs' if w > b else 'Noirs'} "
                       f"({max(w, b):.0f}% contre {min(w, b):.0f}%). Travaille ton répertoire avec les "
                       f"{'Noirs' if w > b else 'Blancs'} (voir le registre des ouvertures).")
    if s.get("first_error_avg"):
        out.append(f"En moyenne, ta première grosse erreur arrive au coup {s['first_error_avg']:.0f}.")
    return out
