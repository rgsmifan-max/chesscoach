"""Notation des coups en langage clair, pour débutant.

« Dxd3 » devient « la dame prend le fou en d3 », « O-O » devient « petit roque », etc.
Tout part d'un vrai plateau python-chess : le texte décrit exactement ce qui se passe
sur l'échiquier (quelle pièce bouge, ce qu'elle prend, échec, promotion...).

Modes d'affichage (paramètre `notation` dans Settings.extra) :
- "both"    : « Dxd3 (la dame prend le fou en d3) »  (par défaut)
- "words"   : « la dame prend le fou en d3 »
- "letters" : « Dxd3 »
"""
from __future__ import annotations

import chess

from .chessutil import PIECE_FR, san_fr

PIECE_DEF = {
    chess.PAWN: "le pion", chess.KNIGHT: "le cavalier", chess.BISHOP: "le fou",
    chess.ROOK: "la tour", chess.QUEEN: "la dame", chess.KING: "le roi",
}
PIECE_INDEF = {
    chess.PAWN: "un pion", chess.KNIGHT: "un cavalier", chess.BISHOP: "un fou",
    chess.ROOK: "une tour", chess.QUEEN: "une dame", chess.KING: "le roi",
}

MODES = ("both", "words", "letters")
MODE_LABELS = {
    "both": "Les deux : Dxd3 (la dame prend le fou en d3)",
    "words": "En mots : la dame prend le fou en d3",
    "letters": "Lettres seulement : Dxd3",
}

_mode = "both"


def set_mode(mode: str) -> None:
    """Choisit le mode d'affichage global (appelé au démarrage depuis les paramètres)."""
    global _mode
    _mode = mode if mode in MODES else "both"


def get_mode() -> str:
    return _mode


def _ambiguous(board: chess.Board, move: chess.Move) -> bool:
    piece = board.piece_at(move.from_square)
    if piece is None or piece.piece_type in (chess.PAWN, chess.KING):
        return False
    for mv in board.legal_moves:
        if mv != move and mv.to_square == move.to_square and mv.from_square != move.from_square:
            p = board.piece_at(mv.from_square)
            if p and p.piece_type == piece.piece_type:
                return True
    return False


def move_words(board: chess.Board, move: chess.Move, with_check: bool = True) -> str:
    """Décrit un coup en français courant. `board` = position AVANT le coup."""
    if move not in board.legal_moves:
        return move.uci()
    piece = board.piece_at(move.from_square)
    to = chess.square_name(move.to_square)
    frm = chess.square_name(move.from_square)
    if board.is_castling(move):
        txt = "petit roque — le roi se met à l'abri côté roi" if chess.square_file(move.to_square) == 6 \
            else "grand roque — le roi se met à l'abri côté dame"
    else:
        name = PIECE_DEF[piece.piece_type]
        if piece.piece_type == chess.PAWN and board.is_capture(move):
            name = f"le pion {frm[0]}"
        elif _ambiguous(board, move):
            name = f"{name} de {frm}"
        if board.is_en_passant(move):
            txt = f"{name} prend le pion en passant (il arrive en {to})"
        elif board.is_capture(move):
            cap = board.piece_at(move.to_square)
            txt = f"{name} prend {PIECE_DEF[cap.piece_type] if cap else 'la pièce'} en {to}"
        elif piece.piece_type == chess.PAWN:
            txt = f"{name} avance en {to}"
        else:
            txt = f"{name} va en {to}"
        if move.promotion:
            txt += f" et se transforme en {PIECE_FR[move.promotion]}"
    if with_check:
        after = board.copy(stack=False)
        after.push(move)
        if after.is_checkmate():
            txt += " — échec et mat !"
        elif after.is_check():
            txt += ", échec au roi"
    return txt


def fmt(board: chess.Board, move: chess.Move, mode: str | None = None) -> str:
    """Formate un coup selon le mode choisi (lettres, mots, ou les deux)."""
    mode = mode or _mode
    if move not in board.legal_moves:
        return move.uci()
    letters = san_fr(board.san(move))
    if mode == "letters":
        return letters
    words = move_words(board, move)
    if mode == "words":
        return words
    return f"{letters} ({words})"


def fmt_san(fen_or_board, san: str, mode: str | None = None) -> str:
    """Comme fmt, à partir d'une notation SAN anglaise (« Qxd3 ») et d'une position."""
    if not san:
        return ""
    board = fen_or_board if isinstance(fen_or_board, chess.Board) else chess.Board(fen_or_board)
    try:
        mv = board.parse_san(san)
    except ValueError:
        return san_fr(san)
    return fmt(board, mv, mode)


def fmt_uci(fen_or_board, uci: str, mode: str | None = None) -> str:
    if not uci:
        return ""
    board = fen_or_board if isinstance(fen_or_board, chess.Board) else chess.Board(fen_or_board)
    try:
        mv = chess.Move.from_uci(uci)
    except ValueError:
        return uci
    return fmt(board, mv, mode)


def words_san(fen_or_board, san: str) -> str:
    """Uniquement les mots (pour une info-bulle ou une liste)."""
    return fmt_san(fen_or_board, san, "words")


def move_label(board: chess.Board) -> str:
    """Numéro de coup à afficher avant un coup : « 12. » pour les Blancs, « 12... » pour les Noirs."""
    return f"{board.fullmove_number}{'.' if board.turn == chess.WHITE else '...'}"


def line_steps(board: chess.Board, sans: list[str], n: int = 6) -> list[dict]:
    """Découpe une suite de coups SAN en étapes lisibles.

    Chaque étape : {label, letters, words, color, board_before, move}.
    """
    b = board.copy()
    out = []
    for san in sans[:n]:
        try:
            mv = b.parse_san(san)
        except ValueError:
            break
        out.append({
            "label": move_label(b),
            "letters": san_fr(b.san(mv)),
            "words": move_words(b, mv),
            "color": "white" if b.turn == chess.WHITE else "black",
            "board_before": b.copy(stack=False),
            "move": mv,
        })
        b.push(mv)
    return out


def line_text(board: chess.Board, sans: list[str], n: int = 6, mode: str | None = None) -> str:
    """Une ligne de coups sur une seule ligne : « 12.Cf3 (le cavalier va en f3) 12...d5 (...) »."""
    mode = mode or _mode
    parts = []
    for st in line_steps(board, sans, n):
        if mode == "letters":
            parts.append(f"{st['label']}{st['letters']}")
        elif mode == "words":
            parts.append(f"{st['label']} {st['words']}")
        else:
            parts.append(f"{st['label']}{st['letters']} ({st['words']})")
    return " · ".join(parts) if mode != "letters" else " ".join(parts)
