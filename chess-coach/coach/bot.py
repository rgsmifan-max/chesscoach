"""Bot d'entraînement : joue contre toi au niveau Elo de ton choix.

- À partir d'environ 1320 Elo, on utilise la force limitée officielle de Stockfish (UCI_LimitStrength / UCI_Elo).
- En dessous, Stockfish ne sait pas jouer aussi faible : on simule un joueur humain. Le bot regarde ses meilleurs
  coups (multipv), en choisit un au hasard en favorisant les meilleurs (plus le niveau est bas, plus il se contente
  d'un coup moyen), et fait de temps en temps un « coup de débutant » (une gaffe), comme un vrai joueur de ce niveau.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

import chess

from .chessutil import win_percent

ELO_MIN, ELO_MAX = 250, 2400

# (elo, nom, description)
LEVELS = [
    (250, "Grand débutant", "connaît les règles, laisse souvent des pièces en prise"),
    (400, "Débutant", "à peu près ton niveau de départ : beaucoup de gaffes"),
    (600, "Débutant motivé", "prend les pièces laissées en prise, rate encore des tactiques"),
    (800, "Joueur de club débutant", "moins de gaffes, voit les attaques simples"),
    (1000, "Ton objectif", "le niveau que tu vises : peu de pièces données"),
    (1200, "Joueur régulier", "voit les fourchettes et les mats simples"),
    (1500, "Joueur de club", "solide, punit presque toutes les erreurs"),
    (1800, "Bon joueur de club", "calcule bien, très peu d'erreurs"),
    (2100, "Expert", "très fort"),
]

# Profils du bot « humain » (sous 1320) : profondeur, nb de candidats, température (en points de chances),
# probabilité de coup de débutant.
_PROFILE = [
    (250, 2, 10, 24.0, 0.33),
    (400, 3, 8, 15.0, 0.22),
    (600, 4, 8, 10.0, 0.14),
    (800, 5, 6, 6.0, 0.09),
    (1000, 6, 6, 4.0, 0.05),
    (1200, 8, 5, 2.5, 0.025),
    (1400, 10, 4, 1.5, 0.01),
]


def level_info(elo: int) -> tuple[str, str]:
    name, desc = LEVELS[0][1], LEVELS[0][2]
    for e, n, d in LEVELS:
        if elo >= e:
            name, desc = n, d
    return name, desc


@dataclass
class Profile:
    depth: int
    multipv: int
    temperature: float
    blunder: float


def profile(elo: int) -> Profile:
    elo = max(ELO_MIN, min(ELO_MAX, elo))
    rows = _PROFILE
    if elo <= rows[0][0]:
        r = rows[0]
        return Profile(r[1], r[2], r[3], r[4])
    for a, b in zip(rows, rows[1:]):
        if elo <= b[0]:
            t = (elo - a[0]) / (b[0] - a[0])
            return Profile(round(a[1] + (b[1] - a[1]) * t), round(a[2] + (b[2] - a[2]) * t),
                           a[3] + (b[3] - a[3]) * t, a[4] + (b[4] - a[4]) * t)
    r = rows[-1]
    return Profile(r[1], r[2], r[3], r[4])


class BotPlayer:
    """Choisit les coups du bot. `engine` doit être un moteur réservé au bot (ses options sont modifiées)."""

    def __init__(self, engine, elo: int, seed: int | None = None):
        self.engine = engine
        self.elo = max(ELO_MIN, min(ELO_MAX, int(elo)))
        self.rng = random.Random(seed)
        self.native = False
        rng = engine.option_range("UCI_Elo") if engine.supports("UCI_LimitStrength") else None
        if rng and self.elo >= rng[0]:
            self.native = engine.configure({"UCI_LimitStrength": True, "UCI_Elo": min(self.elo, rng[1])})
        else:
            engine.configure({"UCI_LimitStrength": False}) if engine.supports("UCI_LimitStrength") else None
        self.prof = profile(self.elo)

    @property
    def name(self) -> str:
        return f"Bot {self.elo}"

    def choose(self, board: chess.Board) -> chess.Move:
        legal = list(board.legal_moves)
        if not legal:
            raise ValueError("aucun coup légal")
        if len(legal) == 1:
            return legal[0]
        if self.native:
            mv = self.engine.play(board, time=0.25)
            if mv in board.legal_moves:
                return mv
        p = self.prof
        lines = self.engine.analyse(board, depth=p.depth, time=0.2, multipv=min(p.multipv, len(legal)))
        cands = [(l.best, win_percent(l.score_cp)) for l in lines if l.best in board.legal_moves]
        if not cands:
            return self.rng.choice(legal)
        # Un mat en 1 se voit presque toujours, même à bas niveau
        if lines[0].mate == 1 and self.rng.random() < 0.6 + self.elo / 2000:
            return cands[0][0]
        book = self._book_moves(board)
        best_w = cands[0][1]
        if book and board.fullmove_number <= 8:
            ok = [m for m in book if any(m == c and best_w - w < 12 for c, w in cands)] or \
                 [m for m in book if self._safe(board, m)]
            ok = [m for m in ok if _natural(board, m) >= 1] or ok
            if ok and self.rng.random() < 0.85:
                return self.rng.choice(ok)
        if self.rng.random() < p.blunder and board.fullmove_number > 3:
            return self._beginner_move(board, legal, {m for m, _ in cands[:1]})
        weights = [math.exp(-(best_w - w) / p.temperature) * _natural(board, m) for m, w in cands]
        return self.rng.choices([m for m, _ in cands], weights=weights, k=1)[0]

    @staticmethod
    def _book_moves(board: chess.Board) -> list[chess.Move]:
        """Coups qui mènent à une position connue de la théorie (base d'ouvertures Lichess)."""
        try:
            from .openings import _db
            index = _db()["epd"]
        except Exception:  # noqa: BLE001
            return []
        out = []
        for m in board.legal_moves:
            board.push(m)
            if board.epd() in index:
                out.append(m)
            board.pop()
        return out

    @staticmethod
    def _safe(board: chess.Board, m: chess.Move) -> bool:
        from .chessutil import hanging_pieces
        b = board.copy(stack=False)
        b.push(m)
        return not hanging_pieces(b, board.turn, 2)

    def _beginner_move(self, board: chess.Board, legal: list[chess.Move], avoid: set) -> chess.Move:
        """Un coup « naturel » de débutant : il aime prendre, donner échec et sortir ses pièces, sans vérifier."""
        moves = [m for m in legal if m not in avoid] or legal
        weights = []
        for m in moves:
            w = 1.0
            if board.is_capture(m):
                w += 2.5
            if board.gives_check(m):
                w += 1.5
            pc = board.piece_at(m.from_square)
            if pc and pc.piece_type in (chess.KNIGHT, chess.BISHOP, chess.QUEEN):
                w += 0.8
            if pc and pc.piece_type == chess.KING and not board.is_castling(m):
                w *= 0.3
            weights.append(w)
        return self.rng.choices(moves, weights=weights, k=1)[0]


def _natural(board: chess.Board, m: chess.Move) -> float:
    """Préférences « humaines » en début de partie : développer, prendre le centre, roquer ; pas de marche du roi."""
    pc = board.piece_at(m.from_square)
    if pc is None:
        return 1.0
    n = board.fullmove_number
    f = 1.0
    if pc.piece_type == chess.KING and not board.is_castling(m) and len(board.piece_map()) > 14 and not board.is_check():
        f *= 0.12
    if board.is_castling(m):
        f *= 2.0
    if n <= 12:
        back = 0 if pc.color == chess.WHITE else 7
        if pc.piece_type in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(m.from_square) == back:
            f *= 1.8
        if pc.piece_type == chess.PAWN and chess.square_file(m.from_square) in (0, 1, 6, 7) and not board.is_capture(m):
            f *= 0.4
        if pc.piece_type == chess.ROOK and not board.is_capture(m):
            f *= 0.5
        if pc.piece_type == chess.QUEEN and n <= 6 and not board.is_capture(m):
            f *= 0.5
        if pc.piece_type == chess.PAWN and chess.square_file(m.from_square) in (3, 4) and n <= 5:
            f *= 1.6
    return f


def accepts_draw(engine, board: chess.Board, bot_color: chess.Color) -> bool:
    """Le bot accepte la nulle si la position est vraiment équilibrée (ou mauvaise pour lui) après 20 coups."""
    if board.fullmove_number < 20:
        return False
    try:
        line = engine.analyse(board, depth=10, time=0.3)[0]
    except Exception:  # noqa: BLE001
        return False
    cp = line.score_cp if board.turn == bot_color else -line.score_cp
    return cp <= 30


def suggest_level(results: list[dict], current: int) -> tuple[int, str]:
    """Conseille le prochain niveau d'après les dernières parties contre le bot à ce niveau (±50 Elo)."""
    near = [r for r in results if abs(r["elo"] - current) <= 50][:5]
    if len(near) < 3:
        return current, "Joue quelques parties à ce niveau : je te dirai quand monter."
    pts = sum({"win": 1, "draw": 0.5}.get(r["result"], 0) for r in near)
    if pts / len(near) >= 0.7:
        return min(ELO_MAX, current + 100), f"Tu as marqué {pts:g}/{len(near)} contre ce niveau : passe à {current + 100} !"
    if pts / len(near) <= 0.2:
        return max(ELO_MIN, current - 100), (f"Seulement {pts:g}/{len(near)} : descends à {current - 100} le temps de "
                                             "prendre confiance, puis remonte.")
    return current, f"{pts:g}/{len(near)} contre ce niveau : c'est le bon niveau pour progresser, continue !"


# ---------------------------------------------------------------------------
# Déroulement d'une partie (sans interface, testable)
# ---------------------------------------------------------------------------
REASONS = {
    chess.Termination.CHECKMATE: "échec et mat",
    chess.Termination.STALEMATE: "pat (le camp au trait ne peut plus bouger sans être en échec)",
    chess.Termination.INSUFFICIENT_MATERIAL: "matériel insuffisant pour mater",
    chess.Termination.SEVENTYFIVE_MOVES: "règle des 75 coups",
    chess.Termination.FIVEFOLD_REPETITION: "répétition de la position",
    chess.Termination.THREEFOLD_REPETITION: "répétition de la position",
    chess.Termination.FIFTY_MOVES: "règle des 50 coups",
}


def game_outcome(board: chess.Board, user_color: chess.Color) -> tuple[str, str] | None:
    """(résultat pour toi : win/loss/draw, raison) si la partie est finie, sinon None."""
    out = board.outcome(claim_draw=True)
    if out is None:
        return None
    reason = REASONS.get(out.termination, "fin de partie")
    if out.winner is None:
        return "draw", reason
    return ("win" if out.winner == user_color else "loss"), reason


def result_string(result: str, user_color: chess.Color) -> str:
    if result == "draw":
        return "1/2-1/2"
    white_wins = (result == "win") == (user_color == chess.WHITE)
    return "1-0" if white_wins else "0-1"


def make_pgn(board: chess.Board, user_color: chess.Color, user_name: str, elo: int, result: str, reason: str,
             date: str = "") -> str:
    import chess.pgn
    game = chess.pgn.Game.from_board(board)
    bot = f"Bot {elo}"
    game.headers["Event"] = "Partie contre le bot"
    game.headers["Site"] = "Chess Coach"
    game.headers["White"] = user_name if user_color == chess.WHITE else bot
    game.headers["Black"] = bot if user_color == chess.WHITE else user_name
    game.headers["WhiteElo" if user_color == chess.BLACK else "BlackElo"] = str(elo)
    game.headers["Result"] = result_string(result, user_color)
    game.headers["Termination"] = reason
    if date:
        game.headers["Date"] = date
    return str(game)


def check_user_move(engine, board: chess.Board, move: chess.Move, depth: int = 10, time: float = 0.25) -> dict:
    """Évalue ton coup avant que le bot réponde : perte de chances et, si c'est une gaffe, ce que le bot menace."""
    from .explain import threats_of
    me = board.turn
    before = engine.analyse(board, depth=depth, time=time)[0]
    after_b = board.copy()
    after_b.push(move)
    w_before = win_percent(before.score_cp)
    if after_b.is_game_over():
        return {"w_before": w_before, "w_after": w_before, "loss": 0.0, "threats": [], "best": None}
    after = engine.analyse(after_b, depth=depth, time=time)[0]
    w_after = 100 - win_percent(after.score_cp)
    threats = threats_of(after_b, not me)
    return {"w_before": w_before, "w_after": w_after, "loss": max(0.0, w_before - w_after), "threats": threats,
            "best": before.best, "mate_against": after.mate if after.mate is not None and after.mate > 0 else None}
