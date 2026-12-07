"""Explications pédagogiques en français, pour un joueur débutant (~400-1000 Elo).

Tout est construit à partir de faits vérifiés par Stockfish (coups, lignes, chances de
gain, matériel) et de l'analyse du plateau : le texte ne peut pas « inventer » de variante.
L'IA (optionnelle) reformule ensuite ces faits dans un style plus naturel (voir llm.py).

v2 : chaque coup est écrit en mots (« la dame prend le fou en d3 »), le meilleur coup est
expliqué en détail (ce qu'il fait, pourquoi il est meilleur, la suite coup par coup, ce
qu'il menace ensuite) et on montre les réponses possibles de l'adversaire.
"""
from __future__ import annotations

import html

import chess

from .analysis import CLASS_FR, MoveAnalysis
from .chessutil import PIECE_FR, PIECE_FR_DEF, VALUES, hanging_pieces, material_balance, san_fr, see
from .notation import fmt, fmt_san, line_steps, move_words

# ---------------------------------------------------------------------------
# Réflexes à retenir, par thème (la « règle d'or » associée à chaque erreur)
# ---------------------------------------------------------------------------
REFLEXES = {
    "piece_en_prise": "Avant de lâcher ta pièce, pose-toi deux questions : « Cette case est-elle attaquée ? » et « Est-elle protégée ? ». "
                      "Compte les attaquants et les défenseurs. S'il y a plus d'attaquants que de défenseurs, ta pièce tombe.",
    "capture_manquee": "À chaque coup, fais le tour des captures possibles. Une pièce adverse non protégée, c'est du matériel gratuit : "
                       "à notre niveau, la partie se gagne souvent juste en ramassant ce que l'adversaire laisse traîner.",
    "fourchette": "Repère les pièces qui ne sont pas protégées et celles qui sont alignées « à un saut de cavalier » de la même case. "
                  "Une fourchette, c'est toujours deux cibles en même temps : roi + dame, roi + tour, dame + tour...",
    "clouage": "Quand une pièce est devant une pièce plus importante (le roi, la dame), elle est « clouée » : elle ne peut pas bouger "
               "sans exposer ce qu'il y a derrière. Évite d'aligner ton roi et ta dame sur une même ligne ou diagonale ouverte.",
    "enfilade": "L'enfilade, c'est le clouage à l'envers : on attaque la grosse pièce, elle se pousse, et on prend celle de derrière. "
                "Méfie-toi quand ton roi ou ta dame est sur la même ligne qu'une autre de tes pièces non protégée.",
    "mat": "Échecs, captures, menaces : c'est la checklist à faire À CHAQUE COUP. Regarde d'abord tous les échecs possibles, "
           "les tiens et ceux de ton adversaire. Un roi avec peu de cases de fuite est toujours en danger.",
    "menaces": "Après chaque coup adverse, demande-toi : « Qu'est-ce qu'il veut faire ? Qu'est-ce qu'il attaque ? ». "
               "C'est LE réflexe qui fait passer de 400 à 1000 : ne jamais jouer ton plan sans avoir regardé sa menace.",
    "developpement": "Dans l'ouverture, chaque coup doit sortir une nouvelle pièce. Cavaliers et fous d'abord, puis roque. "
                     "Bouger deux fois la même pièce, c'est laisser l'adversaire prendre de l'avance en développement.",
    "centre": "Le centre (e4, d4, e5, d5), c'est comme le milieu d'un terrain de foot : celui qui le contrôle a plus de place "
              "et ses pièces vont partout plus vite. Commence par un pion central.",
    "securite_roi": "Roque tôt (idéalement dans les 10 premiers coups) et ne pousse pas les pions devant ton roi sans raison. "
                    "Un roi au centre avec des colonnes ouvertes, c'est une cible.",
    "ouverture": "Les 3 règles d'or de l'ouverture : 1) un pion au centre, 2) sors tes cavaliers et tes fous, 3) roque. "
                 "Ta dame sort APRÈS les pièces mineures, sinon elle se fait chasser et tu perds des temps.",
    "finale": "En finale, ton roi devient une pièce d'attaque : centralise-le. Pousse tes pions passés (ceux qu'aucun pion adverse "
              "ne peut arrêter) et rappelle-toi que les tours se placent derrière les pions passés.",
    "calcul": "Avant de jouer, imagine la meilleure réponse de ton adversaire, pas celle qui t'arrange. "
              "Joue le coup dans ta tête, puis regarde la position avec les yeux de ton adversaire.",
}

CCT = ("Méthode « Échecs – Captures – Menaces » : avant de jouer, regarde 1) tous les échecs, 2) toutes les captures, "
       "3) toutes les menaces — d'abord pour ton adversaire, puis pour toi.")


_FEM = {"dame", "tour"}


def poss(name: str, owner: str = "ton") -> str:
    """Possessif accordé : ton cavalier / ta dame / son fou / sa tour."""
    if name in _FEM:
        owner = {"ton": "ta", "son": "sa", "Ton": "Ta", "Son": "Sa"}.get(owner, owner)
    return f"{owner} {name}"


def _targets(f: dict, squares: list[str], owner: str) -> str:
    names = f.get("targets", [])
    sqs = squares[1:] if len(squares) > len(names) else squares
    parts = [f"{poss(n, owner)} ({sq})" if i < len(sqs) and (sq := sqs[i]) else poss(n, owner) for i, n in enumerate(names)]
    return " et ".join(parts) if len(parts) <= 2 else ", ".join(parts[:-1]) + " et " + parts[-1]


def _sanfr(s: str) -> str:
    return san_fr(s) if s else s


def _mv(board: chess.Board, san: str) -> str:
    """Coup formaté (lettres + mots selon le mode) à partir d'un SAN sur `board`."""
    return html.escape(fmt_san(board, san)) if san else ""


def _b(text: str) -> str:
    return f"<b>{text}</b>"


def _line(moves: list[str], start_board: chess.Board | None = None, n: int = 5) -> str:
    """Formate une ligne de coups en notation française avec numéros (version compacte)."""
    if not moves:
        return ""
    out = []
    if start_board is None:
        return " ".join(_sanfr(m) for m in moves[:n])
    num = start_board.fullmove_number
    white = start_board.turn == chess.WHITE
    for i, mv in enumerate(moves[:n]):
        if white:
            out.append(f"{num}.{_sanfr(mv)}")
        else:
            out.append(f"{num}...{_sanfr(mv)}" if i == 0 else _sanfr(mv))
            num += 1
        white = not white
    return " ".join(out)


# ---------------------------------------------------------------------------
# Chances de gain et matériel en mots
# ---------------------------------------------------------------------------
def chances_words(w: float) -> str:
    if w >= 90:
        return "gagnante"
    if w >= 70:
        return "nettement meilleure"
    if w >= 56:
        return "un peu meilleure"
    if w > 44:
        return "équilibrée"
    if w > 30:
        return "un peu moins bonne"
    if w > 10:
        return "nettement moins bonne"
    return "perdante"


def material_words(board: chess.Board, color: chess.Color, you: bool = True) -> str:
    diff = material_balance(board, color)
    who = "tu as" if you else "il a"
    if diff == 0:
        return "Matériel : égalité (personne n'a pris plus que l'autre)."
    pts = abs(diff)
    eq = {1: "un pion", 2: "deux pions", 3: "l'équivalent d'un cavalier ou d'un fou", 4: "l'équivalent d'une pièce et un pion",
          5: "l'équivalent d'une tour", 6: "l'équivalent d'une tour et un pion"}.get(pts, "beaucoup de matériel")
    if diff > 0:
        return f"Matériel : {who} {pts} point{'s' if pts > 1 else ''} d'avance ({eq} de plus)."
    return f"Matériel : {who} {pts} point{'s' if pts > 1 else ''} de retard ({eq} de moins)."


# ---------------------------------------------------------------------------
# Ce que fait un coup / ce que menace une position
# ---------------------------------------------------------------------------
def describe_move_idea(board: chess.Board, move: chess.Move, you: bool = True) -> list[str]:
    """Décrit en mots simples ce que fait un coup (l'idée derrière).

    you=True : le coup est joué par l'utilisateur (« ton cavalier ») ; False : par l'adversaire (« son cavalier »).
    """
    if move not in board.legal_moves:
        return []
    own = "ton" if you else "son"
    win_verb = "tu gagnes" if you else "il gagne"
    me = board.turn
    piece = board.piece_at(move.from_square)
    ideas: list[str] = []
    after = board.copy(stack=False)
    after.push(move)
    if after.is_checkmate():
        return ["c'est échec et mat directement !"]
    if board.is_castling(move):
        ideas.append(f"il met {own} roi à l'abri et relie {'tes' if you else 'ses'} tours (le roque, c'est deux coups utiles en un)")
    if board.is_capture(move):
        cap = board.piece_at(move.to_square)
        name = PIECE_FR_DEF[cap.piece_type] if cap else "le pion"
        g = see(board, move)
        if g >= 2:
            ideas.append(f"il capture {name} gratuitement ({win_verb} {g} points de matériel)")
        elif g >= 0:
            ideas.append(f"il prend {name} et l'échange est équilibré ou avantageux")
        else:
            ideas.append(f"il prend {name} (c'est un sacrifice : la suite doit rapporter plus que ce qui est donné)")
    if move.promotion:
        ideas.append("il transforme un pion en " + PIECE_FR[move.promotion])
    if board.is_check():
        ideas.append("il pare l'échec")
    if after.is_check():
        ideas.append("il donne échec : ton adversaire est obligé de répondre à l'échec, ce qui te donne l'initiative" if you
                     else "il donne échec : tu es obligé de répondre à l'échec, ce qui lui donne l'initiative")
    # Pièces menacées avant, sauvées après
    hang_before = {sq for sq, _, _ in hanging_pieces(board, me, 2)}
    if hang_before and not after.is_check():
        hang_after = {sq for sq, _, _ in hanging_pieces(after, me, 2)}
        saved = [sq for sq in hang_before if sq not in hang_after and sq != move.from_square]
        if move.from_square in hang_before and move.to_square not in hang_after:
            ideas.append(f"il met {poss(PIECE_FR[piece.piece_type], own)} à l'abri (il y avait une menace dessus)")
        for sq in saved[:1]:
            p = board.piece_at(sq)
            if p:
                ideas.append(f"il protège {poss(PIECE_FR[p.piece_type], own)} en {chess.square_name(sq)}, qui était menacé(e)")
    back = 0 if me == chess.WHITE else 7
    if piece and piece.piece_type in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(move.from_square) == back and not board.is_capture(move):
        ideas.append(f"il développe {poss(PIECE_FR[piece.piece_type], own)} (il le sort de sa case de départ vers une case active)")
    if piece and piece.piece_type == chess.PAWN and move.to_square in (chess.D4, chess.E4, chess.D5, chess.E5):
        ideas.append("il occupe le centre avec un pion")
    # Nouvelles attaques créées
    if not after.is_checkmate():
        targets = []
        for t in after.attacks(move.to_square):
            tp = after.piece_at(t)
            if tp and tp.color != me and tp.piece_type != chess.KING and tp.piece_type != chess.PAWN:
                if VALUES[tp.piece_type] > VALUES[piece.piece_type] or not after.attackers(not me, t):
                    targets.append(f"{PIECE_FR_DEF[tp.piece_type]} en {chess.square_name(t)}")
        if targets and not board.is_capture(move):
            ideas.append("il attaque " + " et ".join(targets[:2]))
        before_thr = {sq for sq, _, _ in hanging_pieces(board, not me, 2)} if not board.is_check() else set()
        threats = [t for t in hanging_pieces(after, not me, 2) if t[0] not in before_thr]
        if threats and not targets:
            sq, g, _ = threats[0]
            tp = after.piece_at(sq)
            if tp:
                ideas.append(f"il crée une menace sur {PIECE_FR_DEF[tp.piece_type]} en {chess.square_name(sq)}")
    if piece and piece.piece_type == chess.KING and not board.is_castling(move):
        if board.fullmove_number > 25 or len(board.piece_map()) <= 12:
            ideas.append(f"il active {own} roi : en finale, le roi est une pièce forte qui doit aller au centre")
    if piece and piece.piece_type == chess.ROOK and not ideas:
        f = chess.square_file(move.to_square)
        if not any(chess.square_file(s) == f for s in board.pieces(chess.PAWN, me)):
            ideas.append(f"il place {poss('tour', own)} sur une colonne ouverte, là où elle est la plus active")
    if piece and piece.piece_type == chess.PAWN and not ideas:
        if _is_passed(board, move.from_square, me):
            ideas.append("il pousse un pion passé (aucun pion adverse ne peut plus l'arrêter) vers la promotion")
    if not ideas:
        if piece and piece.piece_type == chess.PAWN:
            ideas.append("il avance un pion pour gagner de l'espace ou préparer la sortie d'une pièce")
        else:
            ideas.append(f"il améliore la place {'de ta' if you else 'de sa'} {PIECE_FR[piece.piece_type]} sans rien laisser à l'adversaire"
                         if piece and piece.piece_type in (chess.QUEEN, chess.ROOK) else
                         f"il améliore la place {'de ton' if you else 'de son'} {PIECE_FR[piece.piece_type] if piece else 'pièce'} sans rien laisser à l'adversaire")
    return ideas


def _is_passed(board: chess.Board, sq: chess.Square, color: chess.Color) -> bool:
    f, r = chess.square_file(sq), chess.square_rank(sq)
    for s in board.pieces(chess.PAWN, not color):
        sf, sr = chess.square_file(s), chess.square_rank(s)
        if abs(sf - f) <= 1 and ((sr > r) if color == chess.WHITE else (sr < r)):
            return False
    return True


def threats_of(board: chess.Board, color: chess.Color) -> list[str]:
    """Ce que `color` menacerait s'il pouvait jouer maintenant (mat en 1, pièces à gagner).

    Les phrases sont écrites du point de vue de `color` (« mat avec ... », « gagner le fou en c4 »).
    """
    b = board.copy(stack=False)
    if b.turn != color:
        if b.is_check():
            return []
        b.push(chess.Move.null())
    out: list[str] = []
    for mv in b.legal_moves:
        if b.gives_check(mv):
            bb = b.copy(stack=False)
            bb.push(mv)
            if bb.is_checkmate():
                out.append(f"un échec et mat avec {fmt(b, mv)}")
                break
    for sq, gain, cap in hanging_pieces(b, not color, 2)[:2]:
        p = b.piece_at(sq)
        if p:
            out.append(f"gagner {PIECE_FR_DEF[p.piece_type]} en {chess.square_name(sq)} avec {fmt(b, cap)} "
                       f"({gain} point{'s' if gain > 1 else ''} de matériel)")
    return out


# ---------------------------------------------------------------------------
# Motifs (pourquoi c'est une erreur / ce que l'adversaire pouvait faire)
# ---------------------------------------------------------------------------
def _what_to_look_for(m: MoveAnalysis, themes: set[str]) -> str:
    if "mat" in themes:
        return ("Le roi adverse (ou le tien !) était fragile. Dans ce genre de position, la première chose à faire est de "
                "lister tous les échecs possibles. " + CCT)
    if themes & {"piece_en_prise", "menaces"}:
        return ("Ici, il fallait surtout vérifier la sécurité de tes pièces : lesquelles sont attaquées ? Lesquelles ne sont "
                "protégées par personne ? " + CCT)
    if themes & {"capture_manquee", "fourchette", "clouage", "enfilade"}:
        return ("Il y avait une opportunité tactique. Quand l'adversaire laisse des pièces non protégées ou alignées, "
                "cherche les coups qui attaquent DEUX choses à la fois. " + CCT)
    if m.phase == "ouverture":
        return ("On est dans l'ouverture : le plan, c'est centre, développement, roque. Avant chaque coup, demande-toi "
                "« Est-ce que ce coup sort une nouvelle pièce ou aide à contrôler le centre ? »")
    if m.phase == "finale":
        return ("En finale, le plan est simple : active ton roi, crée un pion passé et pousse-le. Les tactiques existent "
                "encore, donc garde le réflexe échecs-captures-menaces.")
    return ("Dans le milieu de jeu, cherche ta pièce la moins active et demande-toi comment l'améliorer, tout en gardant "
            "un œil sur ce que menace ton adversaire.")


def _motif_sentences(m: MoveAnalysis, board: chess.Board) -> tuple[list[str], list[str]]:
    """Retourne (pourquoi, ce_que_l_adversaire_pouvait_faire)."""
    why: list[str] = []
    opp: list[str] = []
    after = chess.Board(m.fen_after)
    for mo in m.motifs:
        k, f = mo["kind"], mo.get("facts", {})
        if k in ("allowed_mate", "allowed_back_rank_mate"):
            n = f.get("mate_in", 1)
            why.append(f"Ce coup laisse un mat en {n} ! Ton roi n'a plus assez de défenseurs ni de cases de fuite.")
            if k == "allowed_back_rank_mate":
                why.append("C'est le fameux « mat du couloir » : ton roi est enfermé sur sa dernière rangée par ses propres pions. "
                           "Une petite case de sortie (un « luft », par exemple en poussant le pion h ou g d'une case) aurait tout changé.")
        elif k == "moved_piece_hanging":
            why.append(f"Tu as posé {poss(f['piece'], 'ton')} en {f['square']}, mais cette case est attaquée et pas assez protégée. "
                       f"Résultat : tu perds {f['gain']} point{'s' if f['gain'] > 1 else ''} de matériel.")
            opp.append(f"Il lui suffit de prendre : {_mv(after, f['capture'])}.")
        elif k == "left_hanging":
            why.append(f"En jouant ce coup, tu as laissé {poss(f['piece'], 'ton')} en {f['square']} sans protection suffisante "
                       f"(ou tu as enlevé la pièce qui le défendait).")
            opp.append(f"Il peut simplement le capturer : {_mv(after, f['capture'])}, et tu perds {f['gain']} points.")
        elif k == "ignored_threat":
            why.append(f"Il y avait DÉJÀ une menace sur {poss(f['piece'], 'ton')} en {f['square']} avant ton coup, et ton coup ne règle pas le problème. "
                       "Tu as joué ton idée sans regarder ce que voulait ton adversaire.")
            opp.append(f"Il n'a plus qu'à le prendre : {_mv(after, f['capture'])}.")
        elif k == "allowed_fork":
            tg = _targets(f, mo.get("squares", []), "ton")
            why.append(f"Ce coup permet une fourchette : une seule pièce adverse va attaquer {tg} en même temps.")
            opp.append(f"Avec {_mv(after, f['move'])}, {poss(f['piece'], 'son')} attaque {tg}. Tu ne peux pas tout sauver.")
        elif k == "allowed_pin":
            why.append(f"Ce coup te met sur une ligne dangereuse : {poss(f['front'], 'ton')} va se retrouver cloué(e) devant {poss(f['back'], 'ton')}.")
            opp.append(f"Avec {_mv(after, f['move'])}, il cloue {poss(f['front'], 'ton')} : s'il bouge, c'est {poss(f['back'], 'ton')} qui tombe.")
        elif k == "allowed_skewer":
            why.append(f"{poss(f['front'], 'Ton')} et {poss(f['back'], 'ton')} sont alignés : c'est une enfilade qui t'attend.")
            opp.append(f"Avec {_mv(after, f['move'])}, il attaque {poss(f['front'], 'ton')} ; quand il bouge, {poss(f['back'], 'ton')} tombe.")
        elif k in ("missed_mate", "missed_back_rank_mate"):
            why.append(f"Tu avais un mat en {f['mate_in']} ! Il commençait par {_mv(board, f['move'])}.")
            if k == "missed_back_rank_mate":
                why.append("C'était un mat du couloir : le roi adverse était coincé derrière ses pions sur sa dernière rangée.")
        elif k == "missed_free_piece":
            why.append(f"Il y avait {('un ' if f['piece'] in ('pion', 'cavalier', 'fou', 'roi') else 'une ')}{f['piece']} "
                       f"à prendre avec {_mv(board, f['move'])} : tu gagnais {f['gain']} points sans rien donner en échange.")
        elif k == "missed_fork":
            tg = _targets(f, mo.get("squares", []), "son")
            why.append(f"Tu pouvais faire une fourchette avec {_mv(board, f['move'])} : {poss(f['piece'], 'ton')} attaquait {tg} en même temps.")
        elif k == "missed_pin":
            why.append(f"Tu pouvais clouer {poss(f['front'], 'son')} devant {poss(f['back'], 'son')} avec {_mv(board, f['move'])}.")
        elif k == "missed_skewer":
            why.append(f"Tu pouvais faire une enfilade avec {_mv(board, f['move'])} : attaquer {poss(f['front'], 'son')} pour gagner {poss(f['back'], 'son')} derrière.")
        elif k == "missed_promotion":
            why.append(f"Ton pion était tout près de devenir une dame : {_mv(board, f['move'])} était la clé.")
        elif k == "material_swing":
            lost = f.get("lost") or []
            if lost:
                why.append("Ce coup a l'air normal, mais il a un défaut tactique : la suite te fait perdre du matériel ("
                           + ", ".join(_sanfr(x) for x in lost[:3]) + ").")
            else:
                why.append("Ce coup a un défaut tactique : la suite te fait perdre du matériel.")
        elif k == "early_queen":
            why.append("Tu sors ta dame très tôt. Elle va se faire chasser par les pièces adverses qui, elles, se développent "
                       "en l'attaquant : tu perds du temps.")
        elif k == "same_piece_twice":
            why.append(f"Tu rejoues {poss(f.get('piece', 'pièce'), 'ton')} alors que d'autres pièces dorment encore à la maison. "
                       "Dans l'ouverture, un coup = une nouvelle pièce.")
        elif k == "knight_on_rim":
            why.append("« Cavalier sur le bord, cavalier mort » : sur le bord, il contrôle moitié moins de cases qu'au centre.")
        elif k == "king_walk":
            why.append("Ton roi bouge sans roquer : il perd le droit de roquer et reste exposé au centre.")
        elif k == "weakening_pawn_move":
            why.append(f"Le coup {_mv(board, f.get('move', ''))} affaiblit les pions devant ton roi : la diagonale vers ton roi s'ouvre.")
        elif k == "neglected_center":
            why.append(f"Tu joues sur le côté alors que {_mv(board, f['move'])} prenait le centre.")
        elif k == "should_develop":
            why.append(f"Il fallait plutôt développer une pièce : {_mv(board, f['move'])}.")
        elif k == "should_castle":
            why.append(f"C'était le bon moment pour roquer : {_mv(board, f['move'])}.")
        elif k == "endgame_technique":
            why.append("C'est une erreur de technique de finale : il y avait une façon plus précise de convertir ou de tenir la position.")
        elif k == "positional":
            why.append("Ce n'est pas une erreur tactique évidente, mais ton coup est moins utile que le meilleur coup : "
                       "ton adversaire récupère de l'avantage.")
    return why, opp


# ---------------------------------------------------------------------------
# Sections détaillées
# ---------------------------------------------------------------------------
def _num(m: MoveAnalysis) -> str:
    return f"{m.move_number}{'.' if m.color == 'white' else '...'}"


def _situation(m: MoveAnalysis, board: chess.Board) -> str:
    """Avant ton coup : matériel, chances, menaces adverses déjà présentes."""
    me = board.turn
    parts = [material_words(board, me)]
    parts.append(f"Avec le meilleur coup, ta position était {chances_words(m.win_before)} ({m.win_before:.0f}% de chances de gagner).")
    if board.is_check():
        parts.append("Tu étais en échec : il fallait d'abord t'en occuper.")
    thr = threats_of(board, not me)
    if thr:
        parts.append("⚠ Ton adversaire menaçait déjà : " + " ; ".join(html.escape(t) for t in thr) + ".")
    else:
        parts.append("Ton adversaire ne menaçait rien de direct : tu avais le temps de jouer ton plan.")
    return " ".join(parts)


def _opponent_options(m: MoveAnalysis, max_n: int = 3) -> str:
    """Les coups que l'adversaire peut jouer après ton coup, avec leurs conséquences."""
    after = chess.Board(m.fen_after)
    if after.is_game_over():
        return ""
    items = []
    for r in (m.opp_replies or [])[:max_n]:
        try:
            mv = chess.Move.from_uci(r["uci"])
        except (ValueError, KeyError):
            continue
        if mv not in after.legal_moves:
            continue
        idea = describe_move_idea(after, mv, you=False)
        conseq = f"tes chances deviennent {r['win']:.0f}% (position {chances_words(r['win'])})"
        if r.get("mate") is not None and r["mate"] < 0:
            conseq = f"il a un mat en {abs(r['mate'])} !"
        follow = ""
        if len(r.get("pv", [])) > 1:
            follow = f"<br><span style='color:#a3a6ad'>Suite probable : {html.escape(_line(r['pv'], after, 5))}</span>"
        items.append(f"<li>{_b(html.escape(fmt(after, mv)))} — {html.escape(', '.join(idea[:2]))}. → {conseq}.{follow}</li>")
    if not items:
        if m.reply_pv_san:
            return f"Sa meilleure réponse : {_mv(after, m.reply_pv_san[0])}."
        return ""
    intro = "Voici ce que ton adversaire peut jouer maintenant (du plus fort au moins fort) :"
    thr = threats_of(after, after.turn)
    tail = ""
    if thr:
        tail = "<p>⚠ <b>Ses menaces directes :</b> " + " ; ".join(html.escape(t) for t in thr) + ".</p>"
    return f"<p>{intro}</p><ol>{''.join(items)}</ol>{tail}"


def _line_commentary(board: chess.Board, sans: list[str], user_color: chess.Color, n: int = 6) -> str:
    """La suite expliquée coup par coup, avec qui joue et pourquoi."""
    steps = line_steps(board, sans, n)
    if not steps:
        return ""
    rows = []
    prev = None
    prev_capture = False
    for st in steps:
        mine = (st["color"] == "white") == (user_color == chess.WHITE)
        who = "Toi" if mine else "Lui"
        bb, mv = st["board_before"], st["move"]
        if prev is not None and bb.is_capture(mv) and prev.to_square == mv.to_square and prev_capture:
            idea = ["il reprend la pièce : c'est un échange, pièce contre pièce"]
        else:
            idea = describe_move_idea(bb, mv, you=mine)
        prev_capture = bb.is_capture(mv)
        prev = mv
        rows.append(f"<li><b>{st['label']}{html.escape(st['letters'])}</b> — {who} : {html.escape(st['words'])}. "
                    f"<span style='color:#a3a6ad'>{html.escape(idea[0]) if idea else ''}</span></li>")
    return "<ol style='margin-top:2px'>" + "".join(rows) + "</ol>"


def _best_move_deep(m: MoveAnalysis, board: chess.Board) -> dict:
    """Explication poussée du meilleur coup."""
    out: dict[str, str] = {}
    if not m.best_uci:
        return out
    best = chess.Move.from_uci(m.best_uci)
    if best not in board.legal_moves:
        return out
    ideas = describe_move_idea(board, best)
    out["meilleur"] = (f"Le meilleur coup était {_b(html.escape(fmt(board, best)))}.<br>"
                       f"<b>Ce qu'il fait :</b><ul>" + "".join(f"<li>{html.escape(i)}</li>" for i in ideas) + "</ul>")
    # Comparaison avec le coup joué
    played = chess.Move.from_uci(m.uci)
    diff = m.win_before - m.win_after
    comp = [f"Avec lui, tu gardais {m.win_before:.0f}% de chances de gagner ; avec {html.escape(fmt(board, played, 'letters'))}, "
            f"tu tombes à {m.win_after:.0f}% (−{diff:.0f} points)."]
    after_best = board.copy(stack=False)
    after_best.push(best)
    after_played = chess.Board(m.fen_after)
    me = board.turn
    hb = {sq for sq, _, _ in hanging_pieces(after_best, me, 2)}
    hp = hanging_pieces(after_played, me, 2)
    if hp and hp[0][0] not in hb:
        p = after_played.piece_at(hp[0][0])
        if p:
            comp.append(f"La grosse différence : après ton coup, {PIECE_FR_DEF[p.piece_type]} en {chess.square_name(hp[0][0])} "
                        f"peut être pris ; après le meilleur coup, non.")
    # Bilan matériel au bout des deux suites (après les échanges)
    mat_best = _material_after(board, m.best_pv_san, me)
    mat_played = _material_after(after_played, m.reply_pv_san, me)
    if after_best.is_check() and not after_played.is_check():
        comp.append("Le meilleur coup donnait échec : ton adversaire était forcé de répondre, tu gardais l'initiative.")
    if mat_best is not None and mat_played is not None and mat_best - mat_played >= 1:
        d = mat_best - mat_played
        comp.append(f"Au bout des deux suites (une fois les échanges terminés), le meilleur coup te laisse {d} point"
                    f"{'s' if d > 1 else ''} de matériel de plus que ton coup.")
    out["comparaison"] = " ".join(comp)
    # La suite coup par coup
    if len(m.best_pv_san) > 1:
        out["suite"] = _line_commentary(board, m.best_pv_san, me, 6)
    # Ce que le meilleur coup menace ensuite
    if not after_best.is_game_over():
        thr = threats_of(after_best, me)
        if thr:
            out["menace_ensuite"] = ("Après ce coup, tu menaces : " + " ; ".join(html.escape(t) for t in thr)
                                     + ". Ton adversaire doit trouver une défense, et c'est toi qui mènes la danse.")
    # Alternatives correctes
    alts = []
    for a in (m.alternatives or [])[1:3]:
        if a.get("uci") == m.uci:
            continue
        if m.win_before - a["win"] <= 8:
            alts.append(f"{_mv(board, a['san'])} ({a['win']:.0f}%)")
    if alts:
        out["alternatives"] = "D'autres coups étaient aussi corrects : " + ", ".join(alts) + "."
    return out


def _material_after(board: chess.Board, sans: list[str], color: chess.Color, n: int = 8) -> int | None:
    b = board.copy(stack=False)
    for san in sans[:n]:
        try:
            b.push_san(san)
        except ValueError:
            break
    return material_balance(b, color)


def explain(m: MoveAnalysis) -> dict:
    """Construit l'explication structurée d'un coup analysé (pour l'utilisateur)."""
    board = chess.Board(m.fen_before)
    played = chess.Move.from_uci(m.uci)
    title = f"{_num(m)}{_sanfr(m.san)} — {CLASS_FR[m.classification]}"
    themes = {mo["theme"] for mo in m.motifs}
    sections: dict[str, str] = {"titre": title, "en_mots": html.escape(move_words(board, played))}

    if not m.is_error:
        ideas = describe_move_idea(board, played)
        if m.classification == "book":
            sections["resume"] = "Coup de théorie : c'est un coup connu de l'ouverture, joué par les bons joueurs. Parfait."
        elif m.classification == "best":
            sections["resume"] = "Exactement le coup de l'ordinateur. Bien joué !"
        elif m.best_san and m.best_uci != m.uci:
            sections["resume"] = (f"Bon coup ({m.win_after:.0f}% de chances de gagner). Le meilleur était "
                                  f"{_mv(board, m.best_san)}, mais la différence est minime.")
        else:
            sections["resume"] = "Bon coup."
        sections["ce_que_fait"] = "<ul>" + "".join(f"<li>{html.escape(i)}</li>" for i in ideas) + "</ul>"
        tips = [mo for mo in m.motifs if mo["side"] == "principle"]
        if tips:
            why, _ = _motif_sentences(m, board)
            sections["conseil"] = " ".join(why)
            sections["retenir"] = REFLEXES.get(tips[0]["theme"], "")
        sections["adversaire"] = _opponent_options(m)
        return sections

    severity = {"inaccuracy": "se dégrade un peu", "mistake": "se dégrade nettement", "miss": "",
                "blunder": "s'effondre"}[m.classification]
    if m.classification == "miss":
        sections["resume"] = (f"Ton adversaire venait de faire une erreur, et tu pouvais en profiter avec {_mv(board, m.best_san)}. "
                              f"Avec ton coup, tu laisses passer l'occasion "
                              f"(tes chances de gagner passent de {m.win_before:.0f}% à {m.win_after:.0f}%).")
    else:
        sections["resume"] = (f"Avec ce coup, ta position {severity} : tes chances de gagner passent de "
                              f"{m.win_before:.0f}% à {m.win_after:.0f}% (position {chances_words(m.win_after)}).")
    sections["situation"] = _situation(m, board)
    why, opp = _motif_sentences(m, board)
    sections["pourquoi"] = " ".join(why) if why else "Ce coup laisse l'initiative à ton adversaire."
    opts = _opponent_options(m)
    sections["adversaire"] = ((" ".join(opp) + " ") if opp else "") + opts
    deep = _best_move_deep(m, board)
    sections.update(deep)
    if "meilleur" not in sections and m.best_san:
        sections["meilleur"] = f"Le meilleur coup était {_mv(board, m.best_san)}."
    sections["idee"] = _strategic_idea(m, themes)
    sections["chercher"] = _what_to_look_for(m, themes)
    sections["retenir"] = REFLEXES.get(_main_theme(m), REFLEXES["calcul"])
    return sections


def _main_theme(m: MoveAnalysis) -> str:
    priority = ["mat", "menaces", "piece_en_prise", "fourchette", "clouage", "enfilade", "capture_manquee", "finale",
                "securite_roi", "ouverture", "developpement", "centre", "calcul"]
    themes = [mo["theme"] for mo in m.motifs]
    for t in priority:
        if t in themes:
            return t
    return "calcul"


def _strategic_idea(m: MoveAnalysis, themes: set[str], ideas: list[str] | None = None) -> str:
    if themes & {"mat"}:
        return "Ici tout tourne autour de la sécurité des rois : le roi le plus exposé décide de la partie."
    if themes & {"piece_en_prise", "menaces", "capture_manquee"}:
        return ("L'idée de fond est simple : le matériel. À ce niveau, celui qui garde ses pièces et ramasse celles de "
                "l'autre gagne presque toujours. Chaque pièce doit être protégée ou hors de portée.")
    if themes & {"fourchette", "clouage", "enfilade"}:
        return ("Les tactiques naissent de deux choses : des pièces non protégées et des pièces mal placées (alignées ou à "
                "portée de cavalier). Le meilleur coup exploite (ou évite) exactement ça.")
    if m.phase == "ouverture":
        return ("Dans l'ouverture, on fait la course au développement : la personne qui sort ses pièces et met son roi à "
                "l'abri le plus vite aura l'initiative au milieu de jeu.")
    if m.phase == "finale":
        return "En finale, l'activité du roi et les pions passés valent souvent plus qu'un petit gain de matériel."
    return ("Au milieu de jeu, un bon plan consiste à améliorer sa pire pièce, viser une faiblesse adverse (pion isolé, roi "
            "mal protégé) et ne jamais laisser de pièce sans protection.")


LABELS = [
    ("resume", None),
    ("en_mots", "🗣 Ton coup en mots"),
    ("ce_que_fait", "✅ Ce que fait ton coup"),
    ("situation", "📍 La situation avant ton coup"),
    ("pourquoi", "❌ Pourquoi c'est une erreur"),
    ("adversaire", "👀 Ce que ton adversaire peut faire maintenant"),
    ("meilleur", "⭐ Le meilleur coup"),
    ("comparaison", "⚖ Pourquoi il est meilleur que ton coup"),
    ("suite", "▶ La suite expliquée, coup par coup"),
    ("menace_ensuite", "🎯 Ce que le meilleur coup menace ensuite"),
    ("alternatives", "🔀 Autres bons coups"),
    ("idee", "🧭 L'idée stratégique"),
    ("chercher", "🔎 Ce que tu devais chercher"),
    ("conseil", "💡 Petit conseil"),
    ("retenir", "📌 Le réflexe à retenir"),
]


def _render(s: dict) -> str:
    parts = [f"<h3>{html.escape(s['titre'])}</h3>"]
    for key, label in LABELS:
        val = s.get(key)
        if not val:
            continue
        if label:
            parts.append(f"<p style='margin-bottom:2px'><b>{label}</b></p><div style='margin-left:6px'>{val}</div>")
        else:
            parts.append(f"<p>{val}</p>")
    return "\n".join(parts)


def explanation_text(m: MoveAnalysis) -> str:
    """Version HTML de l'explication d'un coup du joueur, pour l'interface."""
    return _render(explain(m))


def opponent_move_text(m: MoveAnalysis) -> str:
    """Explication d'un coup de l'adversaire : ce qu'il fait, ce qu'il menace, comment répondre."""
    board = chess.Board(m.fen_before)
    after = chess.Board(m.fen_after)
    played = chess.Move.from_uci(m.uci)
    s: dict[str, str] = {"titre": f"{_num(m)}{_sanfr(m.san)} — coup de ton adversaire ({CLASS_FR[m.classification].lower()})"}
    ideas = describe_move_idea(board, played, you=False)
    s["en_mots"] = html.escape(move_words(board, played))
    s["ce_que_fait"] = "<ul>" + "".join(f"<li>{html.escape(i)}</li>" for i in ideas) + "</ul>"
    if m.classification in ("mistake", "blunder", "miss"):
        s["resume"] = (f"<b>Ton adversaire vient de se tromper !</b> Ses chances passent de {m.win_before:.0f}% à "
                       f"{m.win_after:.0f}%. Demande-toi : « Qu'est-ce que ce coup a laissé ? Une pièce sans protection ? "
                       f"Un échec ? ».")
    elif m.classification == "inaccuracy":
        s["resume"] = "Petite imprécision de ton adversaire : rien de grave, mais il t'a laissé un peu plus de liberté."
    else:
        s["resume"] = "Bon coup de ton adversaire. Le réflexe : « Qu'est-ce qu'il menace maintenant ? »"
    thr = threats_of(after, board.turn)
    if not after.is_game_over():
        s["situation"] = ("⚠ <b>Ce qu'il menace maintenant :</b> " + " ; ".join(html.escape(t) for t in thr) + "."
                          if thr else "Il ne menace rien de direct : tu as le temps de jouer ton plan.")
    # Tes meilleures réponses (les réponses de l'adversaire de celui qui joue = toi)
    items = []
    for r in (m.opp_replies or [])[:3]:
        try:
            mv = chess.Move.from_uci(r["uci"])
        except (ValueError, KeyError):
            continue
        if mv not in after.legal_moves:
            continue
        your_win = 100 - r["win"]
        idea = describe_move_idea(after, mv, you=True)
        items.append(f"<li>{_b(html.escape(fmt(after, mv)))} — {html.escape(', '.join(idea[:2]))}. "
                     f"→ tes chances : {your_win:.0f}%.</li>")
    if items:
        s["meilleur"] = "Tes meilleures réponses (du plus fort au moins fort) :<ol>" + "".join(items) + "</ol>"
    elif m.reply_pv_san:
        s["meilleur"] = f"Ta meilleure réponse : {_mv(after, m.reply_pv_san[0])}."
    if m.reply_pv_san and len(m.reply_pv_san) > 1:
        s["suite"] = _line_commentary(after, m.reply_pv_san, after.turn, 5)
    labels_opp = dict(LABELS)
    labels_opp.update({"en_mots": "🗣 Son coup en mots", "ce_que_fait": "🔍 Ce que fait son coup",
                       "situation": "👀 Ses menaces", "meilleur": "⭐ Comment répondre", "suite": "▶ La meilleure suite pour toi"})
    parts = [f"<h3>{html.escape(s['titre'])}</h3>"]
    for key, _ in LABELS:
        val = s.get(key)
        if not val:
            continue
        label = labels_opp.get(key)
        parts.append(f"<p style='margin-bottom:2px'><b>{label}</b></p><div style='margin-left:6px'>{val}</div>" if label else f"<p>{val}</p>")
    return "\n".join(parts)


def game_summary(analysis) -> dict:
    """Bilan pédagogique d'une partie entière (pour l'utilisateur)."""
    from collections import Counter

    from .motifs import THEMES
    user = analysis.user_moves()
    errors = [m for m in user if m.is_error]
    counts = analysis.counts()
    acc = analysis.accuracy()
    themes = Counter(mo["theme"] for m in errors for mo in m.motifs)
    for m in user:
        for mo in m.motifs:
            if mo["side"] == "principle" and not m.is_error:
                themes[mo["theme"]] += 0.5
    top = [t for t, _ in themes.most_common(3)]
    lines = []
    lines.append(f"Précision : {acc:.0f}%. Gaffes : {counts['blunder']}, erreurs : {counts['mistake']}, "
                 f"occasions manquées : {counts['miss']}, imprécisions : {counts['inaccuracy']}.")
    if counts["blunder"] == 0 and counts["mistake"] == 0:
        lines.append("Aucune grosse erreur : c'est exactement comme ça qu'on monte au classement. Bravo !")
    elif counts["blunder"] >= 3:
        lines.append("Plusieurs gaffes dans cette partie : la priorité absolue, c'est de vérifier la sécurité de tes pièces "
                     "avant chaque coup (échecs, captures, menaces).")
    first_big = next((m for m in user if m.classification in ("blunder", "mistake", "miss")), None)
    if first_big:
        b = chess.Board(first_big.fen_before)
        lines.append(f"Le tournant : {_num(first_big)}{_sanfr(first_big.san)} "
                     f"({move_words(b, chess.Move.from_uci(first_big.uci))}) — {CLASS_FR[first_big.classification].lower()}.")
    if top:
        lines.append("Les thèmes à travailler d'après cette partie : " + ", ".join(THEMES.get(t, t) for t in top) + ".")
    castled = any(chess.Board(m.fen_before).is_castling(chess.Move.from_uci(m.uci)) for m in user)
    if not castled and len(user) >= 15:
        lines.append("Tu n'as pas roqué dans cette partie : pense à mettre ton roi à l'abri dans les 10 premiers coups.")
    return {"text": " ".join(lines), "top_themes": top, "accuracy": acc, "counts": counts}
