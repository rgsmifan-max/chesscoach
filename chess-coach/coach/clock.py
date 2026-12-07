"""Gestion du temps : lit la pendule des PGN Chess.com ([%clk 0:09:57]) et relie le temps passé à tes erreurs.

Questions auxquelles on répond :
- Combien de temps passes-tu par coup (ouverture, milieu, finale) ?
- Tes gaffes viennent-elles de coups joués trop vite (moins de 5 s) ?
- Te trompes-tu davantage quand il te reste peu de temps (zeitnot) ?
- Combien de parties perds-tu au temps ?
"""
from __future__ import annotations

import io
import re

import chess.pgn

CLOCK_VERSION = 1
_CLK = re.compile(r"\[%clk\s+(\d+):(\d+):(\d+(?:\.\d+)?)\]")
ERRORS = ("mistake", "blunder", "miss")
FAST = 5          # secondes : coup « joué trop vite »
LOW_FRACTION = 0.10  # moins de 10 % du temps de départ = zeitnot


def parse_time_control(tc: str | None) -> tuple[int, int] | None:
    """« 600+5 » -> (600, 5) ; « 600 » -> (600, 0) ; parties par correspondance (« 1/86400 ») ou absentes -> None."""
    if not tc or "/" in tc or tc in ("-", "?"):
        return None
    try:
        base, _, inc = tc.partition("+")
        return int(float(base)), int(float(inc or 0))
    except ValueError:
        return None


def parse_clocks(pgn: str) -> tuple[list[float | None], tuple[int, int] | None]:
    """Temps restant (secondes) après chaque demi-coup, et la cadence (base, incrément)."""
    game = chess.pgn.read_game(io.StringIO(pgn or ""))
    if game is None:
        return [], None
    tc = parse_time_control(game.headers.get("TimeControl"))
    out: list[float | None] = []
    for node in game.mainline():
        out.append(_node_clock(node))
    return out, tc


def _node_clock(node) -> float | None:
    """Pendule d'un coup ; compatible avec toutes les versions de python-chess (comment / comments / clock())."""
    try:
        c = node.clock()
        if c is not None:
            return float(c)
    except Exception:  # noqa: BLE001
        pass
    texts = getattr(node, "comments", None)
    text = " ".join(texts) if isinstance(texts, (list, tuple)) else str(getattr(node, "comment", "") or "")
    m = _CLK.search(text)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None


def time_spent(clocks: list[float | None], tc: tuple[int, int] | None) -> list[float | None]:
    """Temps passé sur chaque demi-coup (pendule avant − pendule après + incrément)."""
    if not tc:
        return [None] * len(clocks)
    base, inc = tc
    out: list[float | None] = []
    for i, c in enumerate(clocks):
        prev = clocks[i - 2] if i >= 2 else float(base)
        if c is None or prev is None:
            out.append(None)
        else:
            out.append(max(0.0, prev - c + inc))
    return out


def game_clock_stats(db, gid: int) -> dict | None:
    """Résumé « temps » d'une partie (mis en cache). None si la partie n'a pas de pendule."""
    cached = db.cache_get(gid, "clock", CLOCK_VERSION)
    if cached is not None:
        return cached or None
    g = db.game(gid)
    res: dict = {}
    if g is not None:
        clocks, tc = parse_clocks(g["pgn"])
        if tc and any(c is not None for c in clocks):
            spent = time_spent(clocks, tc)
            moves = db.load_moves(gid)
            base = tc[0]
            rows = []
            for m in moves:
                if not m.is_user or m.ply >= len(clocks):
                    continue
                left_before = clocks[m.ply - 2] if m.ply >= 2 else float(base)
                rows.append({"ply": m.ply, "spent": spent[m.ply], "left": left_before, "phase": m.phase,
                             "cls": m.classification, "error": m.classification in ERRORS,
                             "blunder": m.classification == "blunder"})
            user_last = next((clocks[i] for i in range(len(clocks) - 1, -1, -1)
                              if clocks[i] is not None and rows and (i % 2) == (rows[0]["ply"] % 2)), None)
            lost_on_time = (g["user_result"] == "loss" and user_last is not None and user_last <= 1.0)
            res = {"base": base, "inc": tc[1], "time_class": g["time_class"] or "", "rows": rows,
                   "lost_on_time": bool(lost_on_time), "date": g["played_at"]}
    db.cache_set(gid, "clock", CLOCK_VERSION, res)
    return res or None


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def clock_stats(db) -> dict | None:
    """Agrégats sur toutes les parties avec pendule. None s'il n'y en a pas."""
    games = [gs for g in db.query("SELECT id FROM games ORDER BY played_at") if (gs := game_clock_stats(db, g["id"]))]
    if not games:
        return None
    rows = [r for gs in games for r in gs["rows"] if r["spent"] is not None]
    if not rows:
        return None
    fast = [r for r in rows if r["spent"] < FAST]
    slow = [r for r in rows if r["spent"] >= FAST]

    def err_rate(rs):
        return sum(r["error"] for r in rs) / len(rs) * 100 if rs else None

    low, normal = [], []
    for gs in games:
        for r in gs["rows"]:
            if r["left"] is None:
                continue
            (low if r["left"] < gs["base"] * LOW_FRACTION else normal).append(r)
    errors = [r for r in rows if r["error"]]
    by_phase = {p: _avg([r["spent"] for r in rows if r["phase"] == p]) for p in ("ouverture", "milieu", "finale")}
    out = {
        "games": len(games),
        "moves": len(rows),
        "avg_spent": _avg([r["spent"] for r in rows]),
        "by_phase": {k: v for k, v in by_phase.items() if v is not None},
        "fast_share": len(fast) / len(rows) * 100,
        "fast_error_rate": err_rate(fast),
        "slow_error_rate": err_rate(slow),
        "errors_fast_share": (sum(1 for r in errors if r["spent"] < FAST) / len(errors) * 100) if errors else None,
        "avg_spent_errors": _avg([r["spent"] for r in errors]),
        "avg_spent_good": _avg([r["spent"] for r in rows if not r["error"]]),
        "low_moves": len(low),
        "low_error_rate": err_rate(low),
        "normal_error_rate": err_rate(normal),
        "lost_on_time": sum(gs["lost_on_time"] for gs in games),
        "buckets": [],
    }
    for lo, hi, name in ((0, 2, "moins de 2 s"), (2, 5, "2 à 5 s"), (5, 15, "5 à 15 s"), (15, 45, "15 à 45 s"),
                         (45, 10 ** 9, "plus de 45 s")):
        rs = [r for r in rows if lo <= r["spent"] < hi]
        out["buckets"].append({"name": name, "moves": len(rs), "error_rate": err_rate(rs),
                               "blunders": sum(r["blunder"] for r in rs)})
    out["advice"] = clock_advice(out)
    return out


def clock_advice(s: dict) -> list[str]:
    """Phrases simples tirées des chiffres."""
    tips = []
    efs = s.get("errors_fast_share")
    if efs is not None and efs >= 35:
        tips.append(f"{efs:.0f} % de tes erreurs sont jouées en moins de {FAST} secondes. Avant chaque coup, prends "
                    "3 secondes pour te demander : « qu'est-ce que mon coup laisse en prise ? »")
    fr, sr = s.get("fast_error_rate"), s.get("slow_error_rate")
    if fr is not None and sr is not None and fr >= sr * 1.5 and fr - sr >= 3:
        ratio = f"{fr / max(sr, 0.1):.1f}".replace(".", ",")
        tips.append(f"Quand tu joues vite, tu te trompes {ratio} fois plus souvent "
                    f"({fr:.0f} % contre {sr:.0f} %).")
    lr, nr = s.get("low_error_rate"), s.get("normal_error_rate")
    if lr is not None and nr is not None and s.get("low_moves", 0) >= 10 and lr >= nr * 1.4:
        tips.append(f"Quand il te reste moins de 10 % de ton temps, tes erreurs passent de {nr:.0f} % à {lr:.0f} % "
                    "des coups. Garde une réserve de temps pour la fin de partie.")
    if s.get("lost_on_time"):
        tips.append(f"Tu as perdu {s['lost_on_time']} partie(s) au temps : joue plus vite les coups simples "
                    "(reprises évidentes, coups forcés) pour garder du temps.")
    ph = s.get("by_phase", {})
    if ph.get("ouverture") and ph.get("milieu") and ph["ouverture"] > ph["milieu"] * 1.3:
        tips.append("Tu passes plus de temps dans l'ouverture qu'au milieu de jeu : apprends les idées de tes "
                    "ouvertures (page Ouvertures) pour garder ton temps pour les moments compliqués.")
    if not tips:
        tips.append("Ta gestion du temps ne pose pas de problème particulier : continue !")
    return tips
