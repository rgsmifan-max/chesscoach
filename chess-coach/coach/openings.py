"""Reconnaissance des ouvertures et registre de TES ouvertures.

Données : coach/data/openings.json, construit depuis lichess-org/chess-openings (CC0)
par tools/build_openings.py. Les noms de familles sont traduits en français et les
grandes familles ont une fiche « idées et plans » pour débutant.
"""
from __future__ import annotations

import io
import json
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import chess
import chess.pgn

DATA = Path(__file__).resolve().parent / "data" / "openings.json"
# À incrémenter quand les traductions / fiches changent : les ouvertures des parties sont alors recalculées.
OPENINGS_VERSION = 2

# Traduction des familles d'ouvertures (nom anglais avant les deux-points)
FAMILY_FR = {
    "Sicilian Defense": "Défense sicilienne",
    "Ruy Lopez": "Partie espagnole",
    "French Defense": "Défense française",
    "Queen's Gambit Declined": "Gambit dame refusé",
    "Queen's Gambit Accepted": "Gambit dame accepté",
    "Queen's Gambit": "Gambit dame",
    "Italian Game": "Partie italienne",
    "English Opening": "Ouverture anglaise",
    "King's Gambit Accepted": "Gambit roi accepté",
    "King's Gambit Declined": "Gambit roi refusé",
    "King's Gambit": "Gambit roi",
    "King's Indian Defense": "Défense est-indienne",
    "King's Indian Attack": "Attaque est-indienne",
    "Caro-Kann Defense": "Défense Caro-Kann",
    "Nimzo-Indian Defense": "Défense nimzo-indienne",
    "Queen's Pawn Game": "Partie du pion dame",
    "Semi-Slav Defense": "Défense semi-slave",
    "Slav Defense": "Défense slave",
    "Dutch Defense": "Défense hollandaise",
    "Benoni Defense": "Défense Benoni",
    "Grünfeld Defense": "Défense Grünfeld",
    "Neo-Grünfeld Defense": "Défense néo-Grünfeld",
    "Queen's Indian Defense": "Défense ouest-indienne",
    "Alekhine Defense": "Défense Alekhine",
    "Scotch Game": "Partie écossaise",
    "Indian Defense": "Défense indienne",
    "Petrov's Defense": "Défense Petrov (russe)",
    "Four Knights Game": "Partie des quatre cavaliers",
    "Three Knights Opening": "Partie des trois cavaliers",
    "Zukertort Opening": "Ouverture Zukertort (1.Cf3)",
    "Scandinavian Defense": "Défense scandinave",
    "Philidor Defense": "Défense Philidor",
    "Réti Opening": "Ouverture Réti",
    "Nimzowitsch Defense": "Défense Nimzowitsch",
    "Vienna Game": "Partie viennoise",
    "Vienna Gambit, with Max Lange Defense": "Gambit viennois (défense Max Lange)",
    "Bishop's Opening": "Ouverture du fou",
    "Modern Defense": "Défense moderne",
    "King's Pawn Game": "Partie du pion roi",
    "King's Pawn Opening": "Ouverture du pion roi",
    "Van Geet Opening": "Ouverture Van Geet (1.Cc3)",
    "Pterodactyl Defense": "Défense Ptérodactyle",
    "Catalan Opening": "Ouverture catalane",
    "Pirc Defense": "Défense Pirc",
    "Bird Opening": "Ouverture Bird",
    "Tarrasch Defense": "Défense Tarrasch",
    "Polish Opening": "Ouverture polonaise",
    "Blackmar-Diemer Gambit": "Gambit Blackmar-Diemer",
    "Blackmar-Diemer Gambit Accepted": "Gambit Blackmar-Diemer accepté",
    "Blackmar-Diemer Gambit Declined": "Gambit Blackmar-Diemer refusé",
    "Bogo-Indian Defense": "Défense Bogo-indienne",
    "Hungarian Opening": "Ouverture hongroise",
    "Grob Opening": "Ouverture Grob",
    "Nimzo-Larsen Attack": "Attaque Nimzo-Larsen",
    "Center Game": "Partie du centre",
    "Center Game Accepted": "Partie du centre",
    "Latvian Gambit": "Gambit letton",
    "Latvian Gambit Accepted": "Gambit letton accepté",
    "Ponziani Opening": "Ouverture Ponziani",
    "Old Indian Defense": "Défense vieille-indienne",
    "Rat Defense": "Défense du rat",
    "Trompowsky Attack": "Attaque Trompowsky",
    "Benko Gambit": "Gambit Benko",
    "Benko Gambit Accepted": "Gambit Benko accepté",
    "Benko Gambit Declined": "Gambit Benko refusé",
    "Englund Gambit": "Gambit Englund",
    "Owen Defense": "Défense Owen",
    "Richter-Veresov Attack": "Attaque Richter-Veresov",
    "London System": "Système de Londres",
    "Colle System": "Système Colle",
    "Elephant Gambit": "Gambit de l'éléphant",
    "Englund Gambit Complex": "Gambit Englund",
    "Danish Gambit": "Gambit danois",
    "Danish Gambit Accepted": "Gambit danois accepté",
    "Elephant Gambit Accepted": "Gambit de l'éléphant",
    "Two Knights Defense": "Défense des deux cavaliers",
    "Giuoco Piano": "Giuoco Piano (italienne)",
    "Evans Gambit": "Gambit Evans",
    "Evans Gambit Accepted": "Gambit Evans accepté",
    "Hungarian Defense": "Défense hongroise",
    "Mieses Opening": "Ouverture Mieses",
    "Saragossa Opening": "Ouverture Saragosse",
    "Amar Opening": "Ouverture Amar",
    "Anderssen's Opening": "Ouverture Anderssen",
    "Clemenz Opening": "Ouverture Clemenz",
    "Barnes Opening": "Ouverture Barnes",
    "Ware Opening": "Ouverture Ware",
    "Sodium Attack": "Attaque Sodium",
    "Durkin Opening": "Ouverture Durkin",
    "Borg Defense": "Défense Borg",
    "St. George Defense": "Défense Saint-Georges",
    "Kádas Opening": "Ouverture Kádas",
    "Lion Defense": "Défense du lion",
    "Robatsch Defense": "Défense Robatsch",
    "Portuguese Opening": "Ouverture portugaise",
    "Duras Gambit": "Gambit Duras",
    "Englund": "Gambit Englund",
    "Horwitz Defense": "Défense Horwitz",
    "Kangaroo Defense": "Défense kangourou",
    "Englund Gambit Declined": "Gambit Englund refusé",
    "Goldsmith Defense": "Défense Goldsmith",
    "Wade Defense": "Défense Wade",
    "Mexican Defense": "Défense mexicaine",
    "Semi-Slav Defense Accepted": "Défense semi-slave acceptée",
    "Slav Indian": "Slave-indienne",
    "Rubinstein Opening": "Ouverture Rubinstein",
    "Torre Attack": "Attaque Torre",
    "Yusupov-Rubinstein System": "Système Yusupov-Rubinstein",
    "Zukertort Defense": "Défense Zukertort",
    "Carr Defense": "Défense Carr",
    "Fried Fox Defense": "Défense Fried Fox",
    "Gunderam Defense": "Défense Gunderam",
    "Lemming Defense": "Défense Lemming",
    "Busch-Gass Gambit": "Gambit Busch-Gass",
    "Scotch Gambit": "Gambit écossais",
    "Napoleon Attack": "Attaque Napoléon",
    "Bongcloud Attack": "Attaque Bongcloud",
    "King's Knight Opening": "Ouverture du cavalier roi",
    "English Defense": "Défense anglaise",
    "Van't Kruijs Opening": "Ouverture Van't Kruijs (1.e3)",
    "Mikenas Defense": "Défense Mikenas",
    "Rapport-Jobava System": "Système Rapport-Jobava",
    "Blumenfeld Countergambit": "Contre-gambit Blumenfeld",
    "Blumenfeld Countergambit Accepted": "Contre-gambit Blumenfeld accepté",
    "English Orangutan": "Orang-outan (1.b4)",
    "Polish Defense": "Défense polonaise",
    "Hippopotamus Defense": "Défense hippopotame",
    "Pseudo Queen's Indian Defense": "Pseudo-défense ouest-indienne",
    "Czech Defense": "Défense tchèque",
    "Danish Gambit Declined": "Gambit danois refusé",
    "East Indian Defense": "Défense est-indienne (précoce)",
    "Australian Defense": "Défense australienne",
    "Ware Defense": "Défense Ware",
}

# Fiches « idées et plans » pour les familles les plus jouées à 400-1000 Elo
FAMILY_IDEAS = {
    "Partie italienne": (
        "1.e4 e5 2.Cf3 Cc6 3.Fc4. Le fou blanc vise f7, la case la plus faible des Noirs (défendue seulement par le roi). "
        "Plan blanc : roquer vite, jouer c3 puis d4 pour prendre le centre, ou d3 pour une partie calme. "
        "Plan noir : sortir le fou en c5 ou le cavalier en f6, roquer, et ne JAMAIS oublier la case f7 "
        "(attention à Cg5 et au Coup du Berger)."),
    "Défense des deux cavaliers": (
        "1.e4 e5 2.Cf3 Cc6 3.Fc4 Cf6. Les Noirs contre-attaquent e4 au lieu de défendre. Piège classique : 4.Cg5 "
        "attaque f7 ; la réponse saine est 4...d5 ! Pour les Noirs, l'idée est l'activité des pièces plutôt que le matériel."),
    "Partie espagnole": (
        "1.e4 e5 2.Cf3 Cc6 3.Fb5. Le fou attaque le cavalier qui défend e5 : pression indirecte sur le centre. "
        "Plan blanc : roque, Te1, c3 et d4. Plan noir : a6 pour poser la question au fou, Cf6, Fe7 et roque. "
        "Ouverture riche : on gagne surtout en développant bien et en gardant le centre solide."),
    "Partie écossaise": (
        "1.e4 e5 2.Cf3 Cc6 3.d4. Les Blancs ouvrent le centre tout de suite. Après 3...exd4 4.Cxd4, ils ont un beau "
        "centre et des pièces actives. Les Noirs répondent par Fc5 ou Cf6 en attaquant e4."),
    "Partie des quatre cavaliers": (
        "1.e4 e5 2.Cf3 Cc6 3.Cc3 Cf6. Tout le monde sort ses cavaliers : partie calme et saine, idéale pour apprendre "
        "le développement. La suite naturelle : fous, roque, puis d4 ou d3."),
    "Défense Petrov (russe)": (
        "1.e4 e5 2.Cf3 Cf6. Les Noirs attaquent e4 au lieu de défendre e5. Piège : après 3.Cxe5, NE PAS reprendre "
        "tout de suite 3...Cxe4 ?? à cause de 4.De2 ! Il faut jouer 3...d6 d'abord."),
    "Défense Philidor": (
        "1.e4 e5 2.Cf3 d6. Solide mais un peu passive : les Noirs défendent e5 avec un pion. Leur fou f8 est enfermé, "
        "il faut le sortir par e7. Les Blancs jouent d4 et prennent de l'espace."),
    "Partie viennoise": (
        "1.e4 e5 2.Cc3. Les Blancs préparent f4 (comme dans le gambit roi) avec plus de sécurité. "
        "Plan noir : Cf6 et d5 pour libérer le jeu au centre."),
    "Gambit roi accepté": (
        "1.e4 e5 2.f4 exf4. Les Blancs donnent un pion pour ouvrir la colonne f et attaquer f7. Ouverture très tactique : "
        "le roi blanc est exposé, les deux camps doivent calculer."),
    "Gambit roi refusé": ("1.e4 e5 2.f4 sans prendre : les Noirs gardent un jeu simple, souvent avec Fc5 qui empêche le roque blanc."),
    "Ouverture du fou": ("1.e4 e5 2.Fc4. Le fou vise f7 dès le 2e coup. Les Noirs répondent Cf6 en attaquant e4."),
    "Partie du centre": ("1.e4 e5 2.d4 exd4 3.Dxd4. La dame blanche sort tôt et se fait chasser par Cc6 : les Noirs gagnent du temps."),
    "Défense sicilienne": (
        "1.e4 c5. Les Noirs contestent le centre de côté, avec un pion c. Position déséquilibrée : les Blancs attaquent "
        "souvent sur l'aile roi, les Noirs contre-attaquent sur l'aile dame avec la colonne c semi-ouverte. "
        "Ouverture très théorique : à petit niveau, retiens surtout « développement + roque + attention aux tactiques »."),
    "Défense française": (
        "1.e4 e6 2.d4 d5. Les Noirs attaquent le centre blanc avec d5. Point faible : le fou c8 enfermé derrière e6. "
        "Plan noir : c5 pour attaquer la chaîne de pions blancs. Plan blanc : espace et attaque sur l'aile roi."),
    "Défense Caro-Kann": (
        "1.e4 c6 2.d4 d5. Comme la française, mais le fou c8 peut sortir AVANT e6 (en f5 ou g4). Très solide : "
        "les Noirs ont une structure saine et peu de faiblesses."),
    "Défense scandinave": (
        "1.e4 d5. Les Noirs attaquent e4 tout de suite. Après 2.exd5 Dxd5 3.Cc3, la dame doit bouger (Da5 ou Dd6). "
        "Simple à jouer, mais attention à ne pas perdre trop de temps avec la dame."),
    "Défense Alekhine": ("1.e4 Cf6. Les Noirs provoquent les pions blancs pour qu'ils avancent, puis les attaquent. Plan risqué mais instructif."),
    "Défense Pirc": ("1.e4 d6 2.d4 Cf6 3.Cc3 g6. Les Noirs laissent le centre aux Blancs pour l'attaquer plus tard, avec le fou en g7."),
    "Défense moderne": ("1.e4 g6. Comme la Pirc : fou en g7 et attaque du centre plus tard. Les Blancs prennent de l'espace."),
    "Défense Nimzowitsch": ("1.e4 Cc6. Ouverture rare : les Noirs développent un cavalier et attaquent le centre ensuite."),
    "Défense Owen": ("1.e4 b6. Le fou noir va en b7 viser e4. Les Blancs prennent le centre avec d4 et développent normalement."),
    "Gambit dame": ("1.d4 d5 2.c4. Les Blancs offrent le pion c pour détourner le pion d5 du centre."),
    "Gambit dame refusé": (
        "1.d4 d5 2.c4 e6. Les Noirs gardent leur pion central. Position solide ; le problème des Noirs est souvent "
        "le fou c8. Plan blanc : développement, pression sur d5, parfois attaque de minorité (b4-b5)."),
    "Gambit dame accepté": ("1.d4 d5 2.c4 dxc4. Les Noirs prennent le pion mais ne doivent pas s'accrocher : ils le rendent et développent."),
    "Défense slave": ("1.d4 d5 2.c4 c6. Le pion c6 soutient d5 et laisse le fou c8 libre de sortir. Très solide."),
    "Défense semi-slave": ("1.d4 d5 2.c4 c6 avec e6 : mélange de slave et de gambit dame refusé. Très solide, parfois explosif."),
    "Partie du pion dame": (
        "1.d4 sans c4 tout de suite. Les Blancs jouent souvent des systèmes simples (Londres, Colle) : Ff4 ou e3, Cf3, "
        "Fd3, roque. Idéal pour apprendre une structure fixe."),
    "Système de Londres": (
        "1.d4, Ff4, e3, Cf3, Fd3, c3, Cbd2 puis roque. Les Blancs jouent toujours le même schéma : facile à apprendre. "
        "Point d'attention : la case b2 quand le fou c1 est parti (Db6 des Noirs)."),
    "Défense indienne": ("1.d4 Cf6. Les Noirs contrôlent e4 avec un cavalier avant de choisir leur structure."),
    "Défense est-indienne": (
        "1.d4 Cf6 2.c4 g6 3.Cc3 Fg7. Les Noirs laissent le centre aux Blancs puis l'attaquent avec e5 ou c5. "
        "Souvent : les Blancs attaquent sur l'aile dame, les Noirs sur l'aile roi."),
    "Défense nimzo-indienne": ("1.d4 Cf6 2.c4 e6 3.Cc3 Fb4. Le fou cloue le cavalier c3 pour contrôler e4. Très stratégique."),
    "Défense ouest-indienne": ("1.d4 Cf6 2.c4 e6 3.Cf3 b6. Le fou va en b7 contrôler e4 de loin."),
    "Défense Grünfeld": ("1.d4 Cf6 2.c4 g6 3.Cc3 d5. Les Noirs laissent les Blancs bâtir un centre pour mieux l'attaquer."),
    "Défense hollandaise": ("1.d4 f5. Les Noirs contrôlent e4 avec un pion f : jeu agressif sur l'aile roi, mais le roi noir s'affaiblit."),
    "Défense Benoni": ("1.d4 Cf6 2.c4 c5 3.d5. Structure déséquilibrée : majorité noire à l'aile dame, blanche au centre."),
    "Ouverture anglaise": ("1.c4. Les Blancs contrôlent d5 de côté. Jeu souvent lent et stratégique, avec un fou en g2."),
    "Ouverture Réti": ("1.Cf3 puis c4 et g3 : les Blancs contrôlent le centre de loin avec leurs pièces."),
    "Ouverture Zukertort (1.Cf3)": ("1.Cf3 : coup souple qui développe et contrôle e5 et d4 sans s'engager."),
    "Ouverture Bird": ("1.f4. Les Blancs contrôlent e5 et visent une attaque sur l'aile roi. Ça affaiblit un peu leur roi."),
    "Ouverture Van Geet (1.Cc3)": ("1.Cc3 : développe et contrôle e4/d5. Peu courant mais sain."),
    "Partie du pion roi": ("1.e4 avec une réponse noire peu fréquente : applique simplement les principes (centre, développement, roque)."),
    "Ouverture du pion roi": ("1.e4 avec une suite peu fréquente : applique les principes (centre, développement, roque)."),
}

GENERIC_IDEAS = ("Pas de fiche détaillée pour cette ouverture. Les principes restent les mêmes : 1) un pion au centre, "
                 "2) sortir cavaliers et fous, 3) roquer, 4) ne pas sortir la dame trop tôt ni jouer deux fois la même pièce.")


@dataclass
class Opening:
    eco: str
    name: str            # nom complet anglais (Lichess)
    family_en: str
    family: str          # famille en français
    variation: str       # variante (anglais, après « : »)
    uci: list[str] = field(default_factory=list)
    book_plies: int = 0  # nombre de demi-coups de la partie restés dans la théorie

    @property
    def name_fr(self) -> str:
        return self.family + (f" — {self.variation}" if self.variation else "")

    @property
    def ideas(self) -> str:
        return family_ideas(self.family)


def family_ideas(family_fr: str) -> str:
    return FAMILY_IDEAS.get(family_fr, GENERIC_IDEAS)


def _split(name: str) -> tuple[str, str]:
    fam, _, var = name.partition(":")
    return fam.strip(), var.strip()


def translate_family(family_en: str) -> str:
    if family_en in FAMILY_FR:
        return FAMILY_FR[family_en]
    base, sep, rest = family_en.partition(",")
    if sep and base.strip() in FAMILY_FR:  # « London System, with Be2 » -> « Système de Londres, with Be2 »
        return FAMILY_FR[base.strip()] + "," + rest
    return family_en


@lru_cache(maxsize=1)
def _db() -> dict:
    if not DATA.exists():
        return {"lines": [], "epd": {}}
    return json.loads(DATA.read_text(encoding="utf-8"))


def _make(idx: int, book_plies: int = 0) -> Opening:
    eco, name, ucis = _db()["lines"][idx]
    fam, var = _split(name)
    return Opening(eco, name, fam, translate_family(fam), var, ucis.split() if ucis else [], book_plies)


def identify_moves(board: chess.Board, moves: list[chess.Move]) -> Opening | None:
    """Ouverture la plus précise atteinte par la suite de coups (et profondeur de théorie)."""
    index = _db()["epd"]
    b = board.copy()
    best, depth = None, 0
    misses = 0
    for i, mv in enumerate(moves[:40]):
        b.push(mv)
        idx = index.get(b.epd())
        if idx is not None:
            best, depth, misses = idx, i + 1, 0
        else:
            misses += 1
            if misses > 6:
                break
    return _make(best, depth) if best is not None else None


def identify_pgn(pgn: str) -> Opening | None:
    game = chess.pgn.read_game(io.StringIO(pgn))
    if game is None:
        return None
    return identify_moves(game.board(), list(game.mainline_moves()))


def identify_ucis(ucis: list[str], start_fen: str | None = None) -> Opening | None:
    b = chess.Board(start_fen) if start_fen else chess.Board()
    return identify_moves(b, [chess.Move.from_uci(u) for u in ucis])


def book_set(ucis: list[str], start_fen: str | None = None) -> set[int]:
    """Indices (ply) des coups qui mènent à une position connue de la théorie."""
    index = _db()["epd"]
    b = chess.Board(start_fen) if start_fen else chess.Board()
    out = set()
    for i, u in enumerate(ucis[:40]):
        b.push(chess.Move.from_uci(u))
        if b.epd() in index:
            out.add(i)
        elif i - max(out, default=-1) > 6:
            break
    return out


# ---------------------------------------------------------------------- registre
@dataclass
class OpeningRecord:
    family: str
    name_fr: str
    eco: str
    color: str
    games: int = 0
    wins: int = 0
    draws: int = 0
    losses: int = 0
    accuracy_sum: float = 0.0
    opening_acc_sum: float = 0.0
    opening_acc_n: int = 0
    book_sum: int = 0
    first_error_moves: list[int] = field(default_factory=list)
    game_ids: list[int] = field(default_factory=list)
    uci: list[str] = field(default_factory=list)
    last_played: int = 0

    @property
    def score(self) -> float:
        return (self.wins + 0.5 * self.draws) / self.games * 100 if self.games else 0.0

    @property
    def avg_accuracy(self) -> float:
        return self.accuracy_sum / self.games if self.games else 0.0

    @property
    def avg_opening_accuracy(self) -> float:
        return self.opening_acc_sum / self.opening_acc_n if self.opening_acc_n else 0.0

    @property
    def avg_book_moves(self) -> float:
        return self.book_sum / self.games / 2 if self.games else 0.0

    @property
    def avg_first_error(self) -> float | None:
        return sum(self.first_error_moves) / len(self.first_error_moves) if self.first_error_moves else None


def opening_registry(db, group: str = "family") -> list[OpeningRecord]:
    """Regroupe tes parties par ouverture (famille ou variante précise) et par couleur."""
    recs: dict[tuple, OpeningRecord] = {}
    rows = db.query("SELECT id, user_color, user_result, accuracy, played_at, eco, opening, opening_family, "
                    "book_plies, pgn FROM games ORDER BY played_at ASC")
    for g in rows:
        fam = g["opening_family"]
        name = g["opening"]
        if not fam:
            op = identify_pgn(g["pgn"])
            if op is None:
                fam, name, eco, book = "Ouverture inconnue", "Ouverture inconnue", "", 0
            else:
                fam, name, eco, book = op.family, op.name_fr, op.eco, op.book_plies
                db.set_opening(g["id"], op)
        else:
            eco, book = g["eco"] or "", g["book_plies"] or 0
        color = g["user_color"] or "white"
        key = (fam if group == "family" else name, color)
        r = recs.get(key)
        if r is None:
            r = recs[key] = OpeningRecord(fam, fam if group == "family" else name, eco, color)
        r.games += 1
        res = g["user_result"]
        r.wins += res == "win"
        r.draws += res == "draw"
        r.losses += res == "loss"
        r.accuracy_sum += g["accuracy"] or 0
        r.book_sum += book
        r.game_ids.append(g["id"])
        r.last_played = max(r.last_played, g["played_at"] or 0)
        # précision dans l'ouverture et premier écart
        mv = db.query("SELECT data FROM moves WHERE game_id=? AND is_user=1 ORDER BY ply LIMIT 12", (g["id"],))
        accs, first_err = [], None
        for row in mv:
            d = json.loads(row["data"])
            if d.get("phase") == "ouverture":
                accs.append(d.get("accuracy", 0))
            if first_err is None and d.get("classification") in ("mistake", "blunder", "miss"):
                first_err = d.get("move_number")
        if accs:
            r.opening_acc_sum += sum(accs) / len(accs)
            r.opening_acc_n += 1
        if first_err:
            r.first_error_moves.append(first_err)
    return sorted(recs.values(), key=lambda r: (-r.games, r.family))


def theory_line(name_or_family: str) -> list[str]:
    """Suite de coups (UCI) d'une ouverture (nom complet anglais, ou famille française / anglaise)."""
    best = None
    for eco, name, ucis in _db()["lines"]:
        fam, var = _split(name)
        if name == name_or_family or ((translate_family(fam) == name_or_family or fam == name_or_family) and not var):
            if best is None or len(ucis) < len(best):
                best = ucis
    if best is None:
        for eco, name, ucis in _db()["lines"]:
            fam, var = _split(name)
            if translate_family(fam) == name_or_family:
                best = ucis
                break
    return best.split() if best else []


def refresh_openings(db) -> int:
    """Recalcule l'ouverture de chaque partie si les données d'ouvertures ont changé depuis le dernier lancement."""
    rows = db.query("SELECT value FROM meta WHERE key='openings_version'")
    if rows and rows[0]["value"] == str(OPENINGS_VERSION):
        return 0
    n = 0
    for g in db.query("SELECT id, pgn FROM games"):
        op = identify_pgn(g["pgn"])
        if op:
            db.set_opening(g["id"], op)
            n += 1
    db.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('openings_version', ?)", (str(OPENINGS_VERSION),))
    return n
