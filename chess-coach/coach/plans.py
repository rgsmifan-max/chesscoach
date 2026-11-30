"""Plans de jeu : ce que chaque camp essayait de faire, tranche par tranche, et comment ça a évolué.

Deux niveaux :
1. Des **indicateurs** calculés sur chaque position (matériel, développement, contrôle du centre,
   sécurité du roi, mobilité, espace) pour les deux camps → courbes « évolution dans le temps ».
2. Des **plans** déduits des coups joués : chaque coup reçoit une ou plusieurs étiquettes
   (développement, roque, centre, attaque du roi, tactique, échanges, défense, pion passé...).
   La partie est découpée en tranches de 5 coups ; pour chaque tranche on donne le plan dominant
   de chaque camp, l'évolution des chances de gain, et un verdict en mots simples.

Tout est déterministe (pas d'IA) : c'est calculé à partir des positions et des évaluations Stockfish.
"""
from __future__ import annotations

from collections import Counter

import chess

from .chessutil import VALUES, hanging_pieces, material, see, win_percent

PLANS_VERSION = 1

# clé -> (libellé, couleur, explication pour débutant)
PLANS = {
    "developpement": ("Développement", "#5aa9ff", "sortir cavaliers et fous de leur case de départ"),
    "roque": ("Mise à l'abri du roi", "#7cc576", "roquer ou mettre le roi en sécurité"),
    "centre": ("Lutte pour le centre", "#f0c15c", "occuper ou contrôler les cases centrales e4, d4, e5, d5"),
    "attaque_roi": ("Attaque contre le roi", "#e0533d", "rapprocher ses pièces et ses pions du roi adverse, donner des échecs"),
    "tactique": ("Tactique / gain de matériel", "#c77dff", "prendre une pièce non protégée, créer une menace directe"),
    "echanges": ("Échanges", "#a3a6ad", "échanger des pièces (simplifier la position)"),
    "defense": ("Défense", "#4fc1b0", "protéger une pièce attaquée, reculer, parer une menace"),
    "pion_passe": ("Pion passé", "#ffd166", "pousser un pion que plus aucun pion adverse ne peut arrêter"),
    "roi_actif": ("Roi actif (finale)", "#9ad06b", "en finale, amener le roi au centre pour qu'il participe"),
    "aile": ("Jeu sur une aile", "#e58f2a", "avancer des pions sur un côté de l'échiquier pour gagner de l'espace"),
    "manoeuvre": ("Manœuvres", "#6b7280", "replacer des pièces sans objectif immédiat clair"),
}

METRICS = {
    "material": ("Matériel (points)", "pions = 1, cavalier/fou = 3, tour = 5, dame = 9"),
    "development": ("Développement (pièces sorties)", "cavaliers et fous sortis + 1 si le roi a roqué"),
    "center": ("Contrôle du centre", "nombre d'attaques et d'occupations des cases e4, d4, e5, d5"),
    "king_safety": ("Sécurité du roi", "pions devant le roi moins pièces adverses qui visent la zone du roi"),
    "mobility": ("Mobilité (coups possibles)", "plus une armée a de coups possibles, plus elle est active"),
    "space": ("Espace", "cases du camp adverse contrôlées"),
}

CENTER = [chess.D4, chess.E4, chess.D5, chess.E5]


# ---------------------------------------------------------------------- indicateurs
def _king_zone(king: chess.Square) -> list[chess.Square]:
    f, r = chess.square_file(king), chess.square_rank(king)
    return [chess.square(ff, rr) for ff in range(max(0, f - 1), min(7, f + 1) + 1)
            for rr in range(max(0, r - 1), min(7, r + 1) + 1)]


def _castled(board: chess.Board, color: chess.Color) -> bool:
    k = board.king(color)
    if k is None:
        return False
    home = 0 if color == chess.WHITE else 7
    return chess.square_rank(k) == home and chess.square_file(k) in (0, 1, 2, 6, 7) and not board.has_castling_rights(color)


def _developed(board: chess.Board, color: chess.Color) -> int:
    home = [chess.B1, chess.G1, chess.C1, chess.F1] if color == chess.WHITE else [chess.B8, chess.G8, chess.C8, chess.F8]
    minors = len(board.pieces(chess.KNIGHT, color)) + len(board.pieces(chess.BISHOP, color))
    at_home = sum(1 for sq in home if (p := board.piece_at(sq)) and p.color == color and p.piece_type in (chess.KNIGHT, chess.BISHOP))
    return max(0, minors - at_home) + (1 if _castled(board, color) else 0)


def _mobility(board: chess.Board, color: chess.Color) -> int:
    b = board.copy(stack=False)
    if b.turn != color:
        if b.is_check():
            return sum(len(b.attacks(sq)) for sq, p in b.piece_map().items() if p.color == color)
        b.push(chess.Move.null())
    return b.legal_moves.count()


def _king_safety(board: chess.Board, color: chess.Color) -> int:
    k = board.king(color)
    if k is None:
        return 0
    zone = _king_zone(k)
    direction = 1 if color == chess.WHITE else -1
    shield = 0
    f, r = chess.square_file(k), chess.square_rank(k)
    for ff in range(max(0, f - 1), min(7, f + 1) + 1):
        for dr in (1, 2):
            rr = r + direction * dr
            if 0 <= rr <= 7:
                p = board.piece_at(chess.square(ff, rr))
                if p and p.color == color and p.piece_type == chess.PAWN:
                    shield += 1
                    break
    attackers = set()
    for sq in zone:
        for a in board.attackers(not color, sq):
            pa = board.piece_at(a)
            if pa and pa.piece_type != chess.PAWN:
                attackers.add(a)
    return shield * 2 - len(attackers) * 2 + (2 if _castled(board, color) else 0)


def _space(board: chess.Board, color: chess.Color) -> int:
    ranks = range(4, 8) if color == chess.WHITE else range(0, 4)
    n = 0
    for sq in chess.SQUARES:
        if chess.square_rank(sq) in ranks and board.attackers(color, sq):
            n += 1
    return n


def features(board: chess.Board, color: chess.Color) -> dict:
    return {
        "material": material(board, color),
        "development": _developed(board, color),
        "center": sum(len(board.attackers(color, sq)) for sq in CENTER)
        + sum(2 for sq in CENTER if (p := board.piece_at(sq)) and p.color == color),
        "king_safety": _king_safety(board, color),
        "mobility": _mobility(board, color),
        "space": _space(board, color),
    }


# ---------------------------------------------------------------------- étiquettes de coups
def _is_passed(board: chess.Board, sq: chess.Square, color: chess.Color) -> bool:
    f, r = chess.square_file(sq), chess.square_rank(sq)
    for s in board.pieces(chess.PAWN, not color):
        sf, sr = chess.square_file(s), chess.square_rank(s)
        if abs(sf - f) <= 1 and ((sr > r) if color == chess.WHITE else (sr < r)):
            return False
    return True


def move_tags(board: chess.Board, move: chess.Move, endgame: bool) -> list[str]:
    """Étiquettes « plan » d'un coup (position avant le coup)."""
    if move not in board.legal_moves:
        return ["manoeuvre"]
    me = board.turn
    piece = board.piece_at(move.from_square)
    after = board.copy(stack=False)
    after.push(move)
    tags: list[str] = []
    if board.is_castling(move):
        return ["roque"]
    enemy_king = board.king(not me)
    if board.is_capture(move):
        g = see(board, move)
        prev = board.peek() if board.move_stack else None
        if g >= 2:
            tags.append("tactique")
        elif prev is not None and prev.to_square == move.to_square:
            tags.append("echanges")
        elif g >= 0:
            tags.append("echanges" if g == 0 else "tactique")
    if after.is_check():
        tags.append("attaque_roi")
    # menace créée
    before_thr = {sq for sq, _, _ in hanging_pieces(board, not me, 2)} if not board.is_check() else set()
    new_thr = [t for t in hanging_pieces(after, not me, 2) if t[0] not in before_thr]
    if new_thr and "tactique" not in tags:
        tags.append("tactique")
    # défense : une pièce menacée est sauvée
    hang_before = {sq for sq, _, _ in hanging_pieces(board, me, 2)}
    if hang_before:
        hang_after = {sq for sq, _, _ in hanging_pieces(after, me, 2)}
        if len(hang_after) < len(hang_before):
            tags.append("defense")
    if board.is_check():
        tags.append("defense")
    back = 0 if me == chess.WHITE else 7
    if piece.piece_type in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(move.from_square) == back and not endgame:
        tags.append("developpement")
    if piece.piece_type == chess.PAWN:
        if _is_passed(board, move.from_square, me) and chess.square_rank(move.to_square) in ((4, 5, 6, 7) if me == chess.WHITE else (3, 2, 1, 0)):
            tags.append("pion_passe")
        elif move.to_square in CENTER or (chess.square_file(move.to_square) in (2, 3, 4, 5) and not endgame
                                           and chess.square_rank(move.to_square) in (2, 3, 4, 5)):
            tags.append("centre")
        elif enemy_king is not None and abs(chess.square_file(move.to_square) - chess.square_file(enemy_king)) <= 1 \
                and not endgame and chess.square_file(move.to_square) not in (2, 3, 4, 5):
            tags.append("attaque_roi")
        else:
            tags.append("aile")
    if piece.piece_type == chess.KING and endgame:
        tags.append("roi_actif")
    elif piece.piece_type == chess.KING and not board.is_check():
        tags.append("roque" if chess.square_file(move.to_square) in (0, 1, 6, 7) else "manoeuvre")
    if enemy_king is not None and piece.piece_type in (chess.QUEEN, chess.ROOK, chess.KNIGHT, chess.BISHOP) and "attaque_roi" not in tags:
        zone = set(_king_zone(enemy_king))
        before = len(board.attacks(move.from_square) & chess.SquareSet(zone))
        now = len(after.attacks(move.to_square) & chess.SquareSet(zone))
        if now >= 2 and now > before:
            tags.append("attaque_roi")
    if piece.piece_type in (chess.KNIGHT, chess.BISHOP, chess.QUEEN) and not tags:
        c_before = sum(1 for sq in CENTER if move.from_square in board.attackers(me, sq))
        c_after = sum(1 for sq in CENTER if move.to_square in after.attackers(me, sq))
        if c_after > c_before:
            tags.append("centre")
    if not tags:
        to_rank = chess.square_rank(move.to_square)
        retreat = (to_rank < chess.square_rank(move.from_square)) if me == chess.WHITE else (to_rank > chess.square_rank(move.from_square))
        tags.append("defense" if retreat and board.attackers(not me, move.from_square) else "manoeuvre")
    return tags


# ---------------------------------------------------------------------- analyse complète
def _white_win(cp: int, mate: int | None) -> float:
    if mate is not None:
        return 100.0 if mate > 0 else 0.0 if mate < 0 else (100.0 if cp > 0 else 0.0)
    return win_percent(cp)


def _top(counter: Counter, n: int = 2) -> list[tuple[str, int]]:
    items = [(k, c) for k, c in counter.most_common() if k != "manoeuvre"]
    if not items and counter:
        items = [("manoeuvre", counter["manoeuvre"])]
    return items[:n]


def _verdict(delta: float, user_plans: list[tuple[str, int]], opp_plans: list[tuple[str, int]], phase: str,
             user_dev: int, errors: list[str]) -> str:
    up = {k for k, _ in user_plans}
    op = {k for k, _ in opp_plans}
    out = []
    if delta >= 8:
        out.append(f"Très bonne tranche : tes chances ont augmenté de {delta:.0f} points.")
    elif delta >= 3:
        out.append(f"Tranche positive (+{delta:.0f} points).")
    elif delta > -3:
        out.append("Tranche équilibrée : rien de décisif ne s'est passé.")
    elif delta > -10:
        out.append(f"Tu as perdu un peu de terrain ({delta:.0f} points).")
    else:
        out.append(f"Tranche difficile : tes chances ont chuté de {abs(delta):.0f} points.")
    if errors:
        out.append("La raison principale : " + ", ".join(errors[:2]) + ".")
    if "attaque_roi" in up and phase == "ouverture" and user_dev < 3:
        out.append("Attention : tu as attaqué avant d'avoir fini de sortir tes pièces. Une attaque à 1 ou 2 pièces se repousse facilement.")
    if "attaque_roi" in op and not up & {"defense", "roque"} and delta < -3:
        out.append("Ton adversaire attaquait ton roi et tu n'as pas assez défendu : quand il amène ses pièces vers ton roi, "
                   "pense d'abord à la défense (ramener une pièce, roquer, ne pas avancer les pions du roi).")
    if "tactique" in op and delta < -5 and not errors:
        out.append("Il a trouvé une tactique : vérifie les pièces non protégées à chaque coup.")
    if phase == "ouverture" and "developpement" not in up and "roque" not in up and delta < 0:
        out.append("Dans l'ouverture, le meilleur plan reste : sortir les pièces et roquer.")
    if phase == "finale" and "roi_actif" not in up and "pion_passe" not in up and delta < 0:
        out.append("En finale, pense à activer ton roi et à pousser tes pions passés.")
    if "echanges" in up and delta < -3 and phase != "finale":
        out.append("Échanger quand on est moins bien placé n'est pas toujours mauvais, mais vérifie que l'échange ne t'enlève pas un bon défenseur.")
    return " ".join(out)


def analyse_plans(ga, segment_moves: int = 5) -> dict:
    """Plans de jeu et indicateurs d'une partie analysée (GameAnalysis)."""
    if not ga.moves:
        return {"version": PLANS_VERSION, "segments": [], "curves": {}, "summary": "", "plan_stats": {}}
    user_color = chess.WHITE if (ga.user_color or "white") == "white" else chess.BLACK
    board = chess.Board(ga.moves[0].fen_before)
    boards = [board.copy()]
    for m in ga.moves:
        board.push(chess.Move.from_uci(m.uci))
        boards.append(board.copy())
    # Indicateurs pour chaque position
    curves = {k: {"user": [], "opp": []} for k in METRICS}
    for b in boards:
        fu, fo = features(b, user_color), features(b, not user_color)
        for k in METRICS:
            curves[k]["user"].append(fu[k])
            curves[k]["opp"].append(fo[k])
    # Chances de gain du joueur après chaque demi-coup
    win = [_white_win(ga.moves[0].eval_before, ga.moves[0].mate_before)]
    for m in ga.moves:
        win.append(_white_win(m.eval_after, m.mate_after))
    if user_color == chess.BLACK:
        win = [100 - w for w in win]
    curves["win"] = {"user": [round(w, 1) for w in win], "opp": [round(100 - w, 1) for w in win]}

    # Étiquettes de chaque coup
    tags_per_ply = []
    for i, m in enumerate(ga.moves):
        b = boards[i]
        tags_per_ply.append(move_tags(b, chess.Move.from_uci(m.uci), m.phase == "finale"))

    # Découpage en tranches
    seg_plies = segment_moves * 2
    segments = []
    plan_stats: dict[str, dict] = {}
    n = len(ga.moves)
    start = 0
    while start < n:
        end = min(n, start + seg_plies)
        if n - end < 4:  # on fusionne une dernière tranche trop courte
            end = n
        uc, oc = Counter(), Counter()
        errors = []
        for i in range(start, end):
            m = ga.moves[i]
            mine = m.color == ("white" if user_color == chess.WHITE else "black")
            for t in tags_per_ply[i]:
                (uc if mine else oc)[t] += 1
            if mine and m.classification in ("blunder", "mistake", "miss"):
                errors.append(f"{m.move_number}{'.' if m.color == 'white' else '...'}{_fr(m.san)} ({_cls_fr(m.classification)})")
        phases = Counter(ga.moves[i].phase for i in range(start, end))
        phase = phases.most_common(1)[0][0]
        w0, w1 = win[start], win[end]
        delta = w1 - w0
        up, op = _top(uc), _top(oc)
        user_dev = curves["development"]["user"][end]
        seg = {
            "start_ply": start, "end_ply": end,
            "start_move": ga.moves[start].move_number, "end_move": ga.moves[end - 1].move_number,
            "phase": phase,
            "user_plans": up, "opp_plans": op,
            "user_tags": dict(uc), "opp_tags": dict(oc),
            "win_start": round(w0, 1), "win_end": round(w1, 1), "delta": round(delta, 1),
            "text": _verdict(delta, up, op, phase, user_dev, errors),
        }
        segments.append(seg)
        for k, c in up:
            st = plan_stats.setdefault(k, {"segments": 0, "moves": 0, "delta_sum": 0.0})
            st["segments"] += 1
            st["moves"] += c
            st["delta_sum"] += delta
        start = end
    return {
        "version": PLANS_VERSION,
        "segments": segments,
        "curves": curves,
        "summary": _summary(segments),
        "plan_stats": plan_stats,
        "tags": tags_per_ply,
    }


def _fr(san: str) -> str:
    from .chessutil import san_fr
    return san_fr(san)


def _cls_fr(c: str) -> str:
    from .analysis import CLASS_FR
    return CLASS_FR.get(c, c).lower()


def _summary(segments: list[dict]) -> str:
    if not segments:
        return ""
    best = max(segments, key=lambda s: s["delta"])
    worst = min(segments, key=lambda s: s["delta"])
    lines = []
    lines.append("L'histoire de la partie, plan par plan : " + " → ".join(
        f"coups {s['start_move']}-{s['end_move']} : {PLANS[s['user_plans'][0][0]][0].lower() if s['user_plans'] else '—'}"
        for s in segments) + ".")
    if best["delta"] >= 3:
        lab = PLANS[best["user_plans"][0][0]][0].lower() if best["user_plans"] else "ton jeu"
        lines.append(f"Ton meilleur moment : coups {best['start_move']} à {best['end_move']} ({lab}), +{best['delta']:.0f} points.")
    if worst["delta"] <= -3:
        lab = PLANS[worst["opp_plans"][0][0]][0].lower() if worst["opp_plans"] else "son jeu"
        lines.append(f"Le moment où tout a basculé : coups {worst['start_move']} à {worst['end_move']}, quand ton adversaire jouait "
                     f"« {lab} » ({worst['delta']:.0f} points).")
    return " ".join(lines)


def plans_for_game(db, gid: int) -> dict | None:
    """Plans d'une partie, avec mise en cache dans la base."""
    cached = db.cache_get(gid, "plans", PLANS_VERSION)
    if cached:
        return cached
    ga = db.load_analysis(gid)
    if not ga:
        return None
    data = analyse_plans(ga)
    db.cache_set(gid, "plans", PLANS_VERSION, data)
    return data


def plan_history(db) -> dict:
    """Statistiques des plans sur toutes les parties : fréquence, réussite, évolution."""
    rows = db.query("SELECT id, played_at FROM games ORDER BY played_at ASC")
    agg: dict[str, dict] = {}
    by_phase: dict[str, Counter] = {"ouverture": Counter(), "milieu": Counter(), "finale": Counter()}
    timeline = []   # par partie : plan principal + delta
    for r in rows:
        p = plans_for_game(db, r["id"])
        if not p:
            continue
        gtags = Counter()
        for s in p["segments"]:
            for k, c in s["user_tags"].items():
                gtags[k] += c
                by_phase.setdefault(s["phase"], Counter())[k] += c
            for k, _ in s["user_plans"][:1]:
                a = agg.setdefault(k, {"segments": 0, "success": 0, "delta_sum": 0.0})
                a["segments"] += 1
                a["delta_sum"] += s["delta"]
                a["success"] += s["delta"] > 0
        main = [k for k, _ in gtags.most_common() if k != "manoeuvre"][:1]
        timeline.append({"id": r["id"], "date": r["played_at"], "main": main[0] if main else "manoeuvre",
                         "tags": dict(gtags)})
    return {"plans": agg, "by_phase": {k: dict(v) for k, v in by_phase.items()}, "timeline": timeline}


def plan_success_text(agg: dict) -> list[str]:
    out = []
    for k, a in sorted(agg.items(), key=lambda kv: -kv[1]["segments"]):
        if a["segments"] == 0:
            continue
        rate = a["success"] / a["segments"] * 100
        avg = a["delta_sum"] / a["segments"]
        out.append(f"{PLANS[k][0]} : {a['segments']} tranches, réussi {rate:.0f}% du temps (moyenne {avg:+.1f} points)")
    return out


__all__ = ["PLANS", "METRICS", "analyse_plans", "plans_for_game", "plan_history", "features", "move_tags", "VALUES"]
