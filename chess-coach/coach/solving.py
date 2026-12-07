"""Résolution de problèmes : méthode guidée et explication détaillée de la solution.

Deux outils pour la page Entraînement :

- `guided_steps(board)` : la méthode « comme un joueur fort », appliquée à la position du problème.
  Chaque étape pose une question (« Qu'est-ce que ton adversaire menace ? », « Quels sont tes échecs ? »...)
  et donne la réponse calculée sur l'échiquier (aucune invention : on liste les vrais coups).
- `deep_solution(ex, engine, tried)` : pourquoi la solution est le meilleur coup, ce que l'adversaire
  peut répondre, ce que tu joues ensuite, la suite complète expliquée, et pourquoi tes essais ne marchaient pas.
  Toutes les variantes viennent de Stockfish.
"""
from __future__ import annotations

import html

import chess

from .chessutil import PIECE_FR, PIECE_FR_DEF, VALUES, hanging_pieces, see, win_percent
from .explain import REFLEXES, _line_commentary, chances_words, describe_move_idea, threats_of
from .motifs import THEMES
from .notation import fmt

MUTED = "#a3a6ad"
GOOD = "#5dbb63"
BAD = "#e0533d"


def _e(t: str) -> str:
    return html.escape(t)


# ---------------------------------------------------------------------------
# Méthode guidée
# ---------------------------------------------------------------------------
METHOD_INTRO = (
    "Les joueurs forts ne « voient » pas la solution par magie : ils suivent toujours la même liste de questions. "
    "Clique sur chaque étape dans l'ordre et réponds dans ta tête AVANT de regarder la réponse.")


def _checks(board: chess.Board) -> list[chess.Move]:
    return [m for m in board.legal_moves if board.gives_check(m)]


def _captures(board: chess.Board) -> list[tuple[chess.Move, int]]:
    out = [(m, see(board, m)) for m in board.legal_moves if board.is_capture(m)]
    return sorted(out, key=lambda x: -x[1])


def _attack_moves(board: chess.Board) -> list[tuple[chess.Move, list[str]]]:
    """Coups (non-échecs, non-captures) qui créent une attaque sur une pièce adverse importante ou mal protégée."""
    me = board.turn
    out = []
    for m in board.legal_moves:
        if board.is_capture(m) or board.gives_check(m):
            continue
        piece = board.piece_at(m.from_square)
        if not piece:
            continue
        after = board.copy(stack=False)
        after.push(m)
        # le coup ne doit pas laisser la pièce bougée en prise
        if any(sq == m.to_square for sq, _, _ in hanging_pieces(after, me, 1)):
            continue
        targets = []
        for t in after.attacks(m.to_square):
            tp = after.piece_at(t)
            if tp and tp.color != me and tp.piece_type not in (chess.PAWN,):
                if tp.piece_type == chess.KING:
                    continue
                if VALUES[tp.piece_type] > VALUES[piece.piece_type] or not after.attackers(not me, t):
                    targets.append(f"{PIECE_FR_DEF[tp.piece_type]} en {chess.square_name(t)}")
        if targets:
            out.append((m, targets))
    out.sort(key=lambda x: -len(x[1]))
    return out


def guided_steps(board: chess.Board) -> list[dict]:
    """Les étapes de la méthode, appliquées à `board` (le camp au trait = toi).

    Chaque étape : {"title", "question", "answer" (HTML), "arrows": [(from, to, couleur)]}.
    """
    me = board.turn
    steps: list[dict] = []

    # 1. Ce que l'adversaire menace
    thr = threats_of(board, not me)
    mine_hanging = hanging_pieces(board, me, 2) if not board.is_check() else []
    arrows = []
    if board.is_check():
        ans = "Tu es <b>en échec</b> : ton premier devoir est de sortir de l'échec (bouger le roi, prendre la pièce qui donne échec, ou t'interposer)."
    elif thr:
        ans = "Oui ! S'il pouvait jouer maintenant, ton adversaire pourrait :<ul>" + "".join(
            f"<li>{_e(t)}</li>" for t in thr) + "</ul>Garde ça en tête : ton coup doit régler ce problème… sauf si tu as plus fort (un mat ou un gain plus gros)."
        for sq, _, cap in mine_hanging[:2]:
            arrows.append((cap.from_square, cap.to_square, "r"))
    else:
        ans = "Rien de grave : aucune de tes pièces n'est en prise et il ne menace pas de mat. Tu es libre d'attaquer !"
    steps.append({"title": "1. Que menace mon adversaire ?",
                  "question": "Avant de chercher ton coup, regarde le dernier coup adverse : qu'est-ce qu'il attaque ? "
                              "Une de tes pièces est-elle en prise ? Menace-t-il un mat ?",
                  "answer": ans, "arrows": arrows})

    # 2. Mes échecs
    checks = _checks(board)
    arrows = []
    if checks:
        items = []
        for m in checks[:6]:
            b = board.copy(stack=False)
            b.push(m)
            tag = ""
            if b.is_checkmate():
                tag = f" — <b style='color:{GOOD}'>c'est échec et mat !</b>"
            else:
                n = b.legal_moves.count()
                if see(board, m) < 0 and board.is_capture(m) or any(sq == m.to_square for sq, _, _ in hanging_pieces(b, me, 1)):
                    tag = f" — <span style='color:{MUTED}'>attention, la pièce peut être prise</span>"
                elif n <= 2:
                    tag = f" — <span style='color:{MUTED}'>il n'a que {n} réponse{'s' if n > 1 else ''} possible{'s' if n > 1 else ''}</span>"
            items.append(f"<li>{_e(fmt(board, m))}{tag}</li>")
            arrows.append((m.from_square, m.to_square, "y"))
        ans = (f"Tu as <b>{len(checks)} échec{'s' if len(checks) > 1 else ''}</b> possible{'s' if len(checks) > 1 else ''} :<ul>"
               + "".join(items) + "</ul>Pour chacun, demande-toi : que peut-il répondre ? Est-ce que je gagne quelque chose ?")
    else:
        ans = "Aucun échec possible ici. On passe aux captures."
    steps.append({"title": "2. Quels sont mes échecs ?",
                  "question": "Liste TOUS les coups qui donnent échec, même ceux qui semblent bêtes. Un échec force "
                              "l'adversaire à répondre : c'est le coup le plus forçant.",
                  "answer": ans, "arrows": arrows})

    # 3. Mes captures
    caps = _captures(board)
    arrows = []
    if caps:
        items = []
        for m, g in caps[:6]:
            cap = board.piece_at(m.to_square)
            name = PIECE_FR[cap.piece_type] if cap else "pion"
            if g >= 2:
                verdict = f"<b style='color:{GOOD}'>gagne du matériel (+{g})</b>"
            elif g >= 0:
                verdict = "échange équilibré"
            else:
                verdict = f"<span style='color:{BAD}'>perd du matériel ({g}) : il reprend avec une pièce moins chère</span>"
            items.append(f"<li>{_e(fmt(board, m))} — prend le {name} : {verdict}</li>")
            arrows.append((m.from_square, m.to_square, "g" if g >= 2 else "y"))
        ans = (f"Tu as <b>{len(caps)} capture{'s' if len(caps) > 1 else ''}</b> possible{'s' if len(caps) > 1 else ''} :<ul>"
               + "".join(items) + "</ul>Pour savoir si une prise est bonne, compte qui attaque et qui défend la case.")
    else:
        ans = "Aucune capture possible. On passe aux menaces."
    steps.append({"title": "3. Quelles sont mes captures ?",
                  "question": "Liste toutes les prises. Pour chacune : la pièce est-elle protégée ? Combien de fois ? "
                              "Est-ce que je gagne au change ?",
                  "answer": ans, "arrows": arrows})

    # 4. Mes menaces (attaques)
    atts = _attack_moves(board)
    arrows = []
    if atts:
        items = []
        for m, targets in atts[:5]:
            double = " — <b>attaque double !</b>" if len(targets) >= 2 else ""
            items.append(f"<li>{_e(fmt(board, m))} — attaque {_e(' et '.join(targets[:2]))}{double}</li>")
            arrows.append((m.from_square, m.to_square, "b"))
        ans = ("Coups qui attaquent une pièce importante ou mal protégée (sans laisser ta pièce en prise) :<ul>"
               + "".join(items) + "</ul>Le plus fort : un coup qui attaque <b>deux choses à la fois</b> (il ne pourra en sauver qu'une).")
    else:
        ans = "Pas de coup qui crée une attaque directe intéressante. Cherche à améliorer ta pièce la moins active."
    steps.append({"title": "4. Quelles menaces puis-je créer ?",
                  "question": "Quels coups attaquent une pièce adverse (surtout une pièce plus chère que la tienne, ou non "
                              "protégée) ? Y a-t-il une fourchette, un clouage, une enfilade ?",
                  "answer": ans, "arrows": arrows})

    # 5. Vérification
    steps.append({"title": "5. Je vérifie avant de jouer",
                  "question": "Tu as choisi un coup ? Mets-toi à la place de ton adversaire : quelle est SA meilleure "
                              "réponse ? Après ton coup, une de tes pièces est-elle en prise ? Peut-il te faire échec ?",
                  "answer": "Si ton coup résiste à sa meilleure réponse, joue-le sur l'échiquier ! "
                            "Sinon, reprends la liste à l'étape 2.",
                  "arrows": []})
    return steps


# ---------------------------------------------------------------------------
# Explication détaillée de la solution
# ---------------------------------------------------------------------------
def _my_win(line, pov_is_me: bool) -> float:
    w = win_percent(line.score_cp)
    return w if pov_is_me else 100 - w


def _result_words(line, pov_is_me: bool) -> str:
    """Résultat d'une ligne moteur en mots, du point de vue du joueur (toi)."""
    if line.mate is not None:
        mine = (line.mate > 0) == pov_is_me
        n = abs(line.mate)
        if n == 0:
            return "échec et mat" if not pov_is_me else "tu es maté"
        return f"<b style='color:{GOOD}'>tu as un mat en {n}</b>" if mine else f"<b style='color:{BAD}'>il a un mat en {n} !</b>"
    w = _my_win(line, pov_is_me)
    col = GOOD if w >= 56 else BAD if w <= 44 else MUTED
    cp = line.score_cp if pov_is_me else -line.score_cp
    extra = ""
    if abs(cp) >= 150:
        pts = round(abs(cp) / 100)
        extra = (f", avec environ {pts} point{'s' if pts > 1 else ''} d'avance" if cp > 0 else
                 f", avec environ {pts} point{'s' if pts > 1 else ''} de retard")
    return f"tes chances : <b style='color:{col}'>{w:.0f}%</b> (position {chances_words(w)}{extra})"


def _sans(board: chess.Board, moves: list[chess.Move]) -> list[str]:
    b = board.copy(stack=False)
    out = []
    for m in moves:
        if m not in b.legal_moves:
            break
        out.append(b.san(m))
        b.push(m)
    return out


def _section(title: str, body: str) -> str:
    return f"<h3 style='margin-bottom:4px'>{title}</h3>{body}"


def deep_solution(ex, engine=None, tried: list[str] | None = None, depth: int = 14, time: float = 0.4) -> str:
    """Explication complète de la solution d'un exercice (HTML)."""
    from .training import solution_explanation
    if engine is None:
        return solution_explanation(ex)
    start = ex.board
    me = start.turn
    sol = []
    b = start.copy(stack=False)
    for u in ex.solution:
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        sol.append(mv)
        b.push(mv)
    if not sol:
        return solution_explanation(ex)
    first = sol[0]
    parts: list[str] = []

    # --- La solution
    if len(sol) == 1:
        body = f"<p style='font-size:16px'><b>{_e(fmt(start, first))}</b></p>"
    else:
        bb = start.copy(stack=False)
        rows = []
        for i, mv in enumerate(sol):
            who = "Toi" if i % 2 == 0 else "Lui"
            rows.append(f"<li><b>{who}</b> : {_e(fmt(bb, mv))}</li>")
            bb.push(mv)
        body = "<ol>" + "".join(rows) + "</ol>"
    if ex.kind == "quiz" and ex.explanation:
        body += f"<p>{_e(ex.explanation.split(chr(10), 1)[-1])}</p>"
    elif ex.explanation:
        body += f"<p style='color:{MUTED}'>{_e(ex.explanation)}</p>"
    parts.append(_section("✅ La solution", body))

    # --- Ce que fait le coup
    ideas = describe_move_idea(start, first)
    parts.append(_section("🗣 Ce que fait ce coup", "<ul>" + "".join(f"<li>{_e(i)}</li>" for i in ideas) + "</ul>"))

    # --- Pourquoi c'est le meilleur : comparaison avec les autres coups
    try:
        cands = engine.analyse(start, depth=depth, time=time, multipv=4)
    except Exception:  # noqa: BLE001
        cands = []
    best_line = next((l for l in cands if l.best == first), None)
    why = []
    if best_line is not None:
        why.append(f"<p>Après ce coup, {_result_words(best_line, True)}.</p>")
    others = [l for l in cands if l.best and l.best != first][:3]
    if others:
        best_w = _my_win(best_line, True) if best_line is not None else _my_win(cands[0], True)
        items, close = [], []
        for l in others:
            reply = ""
            if len(l.pv) > 1:
                ab = start.copy(stack=False)
                ab.push(l.best)
                if l.pv[1] in ab.legal_moves:
                    reply = f" — il répondrait {_e(fmt(ab, l.pv[1]))}"
            slower_mate = best_line is not None and best_line.mate and l.mate and l.mate > 0
            if best_w - _my_win(l, True) < 3 and not slower_mate:
                close.append(_e(fmt(start, l.best)))
                continue
            items.append(f"<li>{_e(fmt(start, l.best))} : {_result_words(l, True)}{reply}</li>")
        if items:
            why.append("<p>Les autres coups possibles font moins bien (calculé par Stockfish) :</p><ul>" + "".join(items) + "</ul>")
        if close:
            why.append("<p>Presque aussi bon (accepté aussi) : " + ", ".join(close) + ".</p>")
    after_first = start.copy(stack=False)
    after_first.push(first)
    if after_first.is_check() and not after_first.is_checkmate():
        n = after_first.legal_moves.count()
        why.append(f"<p>C'est un échec : ton adversaire n'a pas le temps de faire ce qu'il veut, il doit sauver son roi "
                   f"({n} réponse{'s' if n > 1 else ''} possible{'s' if n > 1 else ''}).</p>")
    thr_before = threats_of(start, not me) if not start.is_check() else []
    if thr_before:
        thr_after = threats_of(after_first, not me) if not after_first.is_check() else []
        if not thr_after:
            why.append("<p>Ton adversaire avait une menace (" + _e(thr_before[0]) + ") : ce coup la règle.</p>")
    parts.append(_section("⚖ Pourquoi c'est le meilleur coup", "".join(why) or "<p>C'est le coup choisi par Stockfish.</p>"))

    # --- Tes essais
    tried = [u for u in (tried or []) if u not in ex.solution[:1]]
    if tried:
        items = []
        for u in tried[:3]:
            try:
                mv = chess.Move.from_uci(u)
            except ValueError:
                continue
            if mv not in start.legal_moves:
                continue
            tb = start.copy(stack=False)
            tb.push(mv)
            try:
                ls = engine.analyse(tb, depth=depth, time=time, multipv=1)
            except Exception:  # noqa: BLE001
                ls = []
            if not ls or not ls[0].best:
                continue
            l = ls[0]
            rep = l.best
            idea = describe_move_idea(tb, rep, you=False)
            items.append(f"<li>Tu as essayé {_e(fmt(start, mv))}. Ton adversaire répondrait <b>{_e(fmt(tb, rep))}</b>"
                         f" ({_e(idea[0]) if idea else ''}) → {_result_words(l, False)}.</li>")
        if items:
            parts.append(_section("❌ Pourquoi tes essais ne marchaient pas", "<ul>" + "".join(items) + "</ul>"))

    # --- Ce que l'adversaire peut répondre, et toi ensuite
    if not after_first.is_game_over():
        try:
            reps = engine.analyse(after_first, depth=depth, time=time, multipv=3)
        except Exception:  # noqa: BLE001
            reps = []
        nlegal = after_first.legal_moves.count()
        items = []
        for i, l in enumerate(reps):
            if not l.best:
                continue
            idea = describe_move_idea(after_first, l.best, you=False)
            tag = " <i>(sa meilleure défense)</i>" if i == 0 else ""
            items.append(f"<li><b>{_e(fmt(after_first, l.best))}</b>{tag} — {_e(', '.join(idea[:2]))}. → "
                         f"{_result_words(l, False)}</li>")
        intro = ("C'est son <b>seul coup possible</b> :" if nlegal == 1 else
                 f"Il a {nlegal} coups possibles. Les plus solides, selon Stockfish :")
        if len(sol) > 1 and nlegal > 1:
            intro = (f"Dans le problème, il répond {_e(fmt(after_first, sol[1], 'letters'))}. Mais il avait {nlegal} coups "
                     "possibles ; voici les plus solides, selon Stockfish :")
        body = f"<p>{intro}</p><ol>{''.join(items)}</ol>"
        if len(reps) > 1 and reps[0].best and _my_win(reps[0], False) >= 60:
            body += ("<p>Ses autres réponses sont encore moins bonnes pour lui : quoi qu'il fasse, ton coup "
                     "garde l'avantage.</p>")
        parts.append(_section("👀 Ce que ton adversaire peut répondre", body))

        # Toi ensuite : après sa meilleure réponse
        if reps and len(reps[0].pv) >= 2:
            rb = after_first.copy(stack=False)
            rb.push(reps[0].pv[0])
            nxt = reps[0].pv[1]
            if nxt in rb.legal_moves:
                ideas2 = describe_move_idea(rb, nxt)
                body = (f"<p>S'il joue {_e(fmt(after_first, reps[0].pv[0], 'letters'))}, ton meilleur coup ensuite est "
                        f"<b>{_e(fmt(rb, nxt))}</b> :</p><ul>" + "".join(f"<li>{_e(i)}</li>" for i in ideas2[:3]) + "</ul>")
                ab = rb.copy(stack=False)
                ab.push(nxt)
                if not ab.is_game_over():
                    thr = threats_of(ab, me)
                    if thr:
                        body += "<p>🎯 Et après, tu menaces : " + _e(" ; ".join(thr)) + ".</p>"
                parts.append(_section("➡ Et toi ensuite ?", body))

    # --- La suite complète expliquée (solution + continuation Stockfish)
    end = start.copy(stack=False)
    for mv in sol:
        end.push(mv)
    cont: list[chess.Move] = []
    if not end.is_game_over():
        try:
            ls = engine.analyse(end, depth=depth, time=time, multipv=1)
            cont = ls[0].pv[:6] if ls else []
        except Exception:  # noqa: BLE001
            cont = []
    sans = _sans(start, sol + cont)
    if len(sans) >= 2:
        parts.append(_section("▶ La suite expliquée coup par coup", _line_commentary(start, sans, me, 8)))

    # --- À retenir
    reflex = REFLEXES.get(ex.theme)
    tail = f"<p><b>Thème :</b> {_e(THEMES.get(ex.theme, ex.theme))}.</p>"
    if reflex:
        tail += f"<p><b>À retenir :</b> {_e(reflex)}</p>"
    parts.append(_section("🧠 À retenir", tail))
    return "".join(parts)
