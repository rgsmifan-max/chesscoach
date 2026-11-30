"""Leçons poussées construites à partir de TES erreurs.

Pour chaque thème où tu te trompes (pièces en prise, fourchettes, mats...), on fabrique une
leçon complète :
1. Le constat chiffré (combien d'erreurs de ce type, ce qu'elles t'ont coûté).
2. La théorie expliquée pas à pas, comme à un débutant.
3. Tes propres positions : d'abord une question (« cherche le meilleur coup »), puis la réponse
   avec flèches (rouge = ton coup, vert = le meilleur) et l'explication.
4. La méthode à appliquer et le lien vers les problèmes du même thème.
"""
from __future__ import annotations

import json
from collections import defaultdict

import chess

from .analysis import CLASS_FR, MoveAnalysis
from .explain import REFLEXES, _motif_sentences, describe_move_idea
from .lessons import Lesson, Step
from .motifs import THEMES
from .notation import fmt, move_words

# Théorie détaillée par thème : une liste de paragraphes (chacun devient une étape de la leçon).
THEORY = {
    "piece_en_prise": [
        "Une pièce « en prise », c'est une pièce que l'adversaire peut prendre sans rien perdre en échange. "
        "C'est de loin l'erreur n°1 entre 400 et 1000 Elo : la plupart des parties se décident là-dessus, pas sur de la stratégie.",
        "La règle du comptage : pour savoir si une pièce est en sécurité, compte combien de pièces adverses l'ATTAQUENT et "
        "combien de tes pièces la DÉFENDENT. Plus d'attaquants que de défenseurs = elle tombe. Attention aussi à la valeur : "
        "si ta dame (9) est attaquée par un pion (1), elle est en danger même si elle est défendue !",
        "Deux façons de laisser une pièce en prise : 1) tu la poses sur une case attaquée (le cas le plus fréquent), "
        "2) tu bouges la pièce qui la protégeait. Dans le deuxième cas, l'erreur est invisible si tu ne regardes que la pièce que tu bouges.",
        "La méthode : avant de lâcher ta pièce, regarde la case d'arrivée et demande-toi « qui l'attaque ? qui la défend ? », "
        "puis jette un œil aux pièces que ta pièce protégeait avant de bouger.",
    ],
    "menaces": [
        "Repérer les menaces, c'est te demander après CHAQUE coup adverse : « Pourquoi il a joué ça ? Qu'est-ce qu'il attaque ? "
        "Qu'est-ce qu'il prépare ? ». Un coup adverse n'est jamais « juste un coup ».",
        "Les menaces les plus fréquentes : une pièce attaquée par une pièce de moindre valeur, une pièce attaquée deux fois et "
        "défendue une seule fois, un échec qui va gagner quelque chose, un mat qui se prépare (dame + autre pièce près de ton roi).",
        "Face à une menace, tu as 5 réponses possibles : bouger la pièce, la protéger, bloquer la ligne d'attaque, prendre "
        "la pièce qui attaque, ou faire une menace encore plus grosse (contre-attaque). Choisis la plus simple qui marche.",
        "Le piège classique : tu as un plan en tête et tu le joues sans regarder ce que ton adversaire vient de faire. "
        "Ton plan peut attendre un coup ; une pièce perdue, non.",
    ],
    "capture_manquee": [
        "Le matériel gratuit, c'est une pièce adverse que tu peux prendre sans rien perdre. À ce niveau, ton adversaire en laisse "
        "souvent traîner — encore faut-il les voir !",
        "La routine « Captures » : à chaque coup, fais la liste de TOUTES les captures possibles, même celles qui ont l'air bizarres "
        "(une dame qui prend un pion défendu, par exemple). Pour chacune, compte attaquants et défenseurs.",
        "Pourquoi on les rate : on est concentré sur son propre plan, ou on a peur d'un piège. Le bon réflexe : vérifie la "
        "réponse adverse la plus forte après la capture. Si elle ne te fait rien perdre, prends !",
    ],
    "fourchette": [
        "Une fourchette, c'est une seule pièce qui attaque deux cibles en même temps. L'adversaire ne peut en sauver qu'une : "
        "tu gagnes l'autre.",
        "Le cavalier est le roi des fourchettes, car il saute et attaque des cases qui ne sont pas alignées. Mais les pions, "
        "la dame et même le roi peuvent faire des fourchettes.",
        "Les meilleures cibles : le roi (échec = obligé de répondre) + une autre pièce, ou deux pièces non protégées. "
        "Repère les pièces adverses situées « à un saut de cavalier » de la même case.",
        "Pour ne pas en subir : évite de laisser ton roi, ta dame et tes tours sur des cases qu'un même cavalier adverse peut "
        "attaquer, et protège tes pièces.",
    ],
    "clouage": [
        "Un clouage, c'est une pièce qui ne peut pas bouger parce qu'elle protège (ou cache) une pièce plus importante derrière elle, "
        "sur la même ligne, colonne ou diagonale.",
        "Clouage absolu : la pièce de derrière est le roi — la pièce clouée n'a carrément pas le droit de bouger. "
        "Clouage relatif : derrière, c'est la dame ou une tour — elle peut bouger, mais tu perds ce qu'il y a derrière.",
        "Exploiter un clouage : attaque la pièce clouée avec un pion ou une petite pièce. Elle ne peut pas s'enfuir !",
        "Se décrouer : mets la pièce de derrière ailleurs (souvent en roquant ou en bougeant la dame), ou place une pièce entre les deux.",
    ],
    "enfilade": [
        "L'enfilade, c'est l'inverse du clouage : on attaque d'abord la grosse pièce (roi, dame), elle est obligée de bouger, "
        "et on prend la pièce qui était cachée derrière.",
        "Elle marche avec les pièces à longue portée : fou, tour et dame. Cherche deux pièces adverses alignées, la plus "
        "précieuse devant.",
        "Pour l'éviter : ne laisse pas ton roi ou ta dame sur la même ligne qu'une de tes tours ou pièces non protégées, "
        "surtout en finale où les lignes sont ouvertes.",
    ],
    "mat": [
        "Le mat, c'est le seul « matériel » qui compte vraiment : peu importe combien de pièces tu as si ton roi est maté.",
        "Les échecs d'abord : avant de jouer, regarde tous les échecs possibles, pour toi ET pour ton adversaire. "
        "La plupart des mats ratés ou subis à ce niveau commencent par un échec que personne n'a regardé.",
        "Les schémas à connaître : le mat du couloir (roi enfermé derrière ses pions sur la dernière rangée), le mat de la dame "
        "protégée près du roi, le Coup du Berger (dame + fou sur f7/f2).",
        "La prévention : donne de l'air à ton roi (un « luft » : pousser le pion h ou g d'une case) quand les tours "
        "adverses peuvent atteindre ta dernière rangée.",
    ],
    "developpement": [
        "Développer, c'est sortir tes pièces (cavaliers et fous) de leur case de départ pour qu'elles participent à la partie. "
        "Une pièce à la maison ne sert à rien.",
        "Chaque coup d'ouverture devrait sortir une nouvelle pièce. Jouer deux fois la même pièce, c'est offrir un coup gratuit "
        "à l'adversaire.",
        "L'ordre conseillé : un pion central, les cavaliers (souvent avant les fous), les fous, le roque, puis on relie les tours.",
    ],
    "centre": [
        "Le centre (e4, d4, e5, d5) est la zone la plus importante : une pièce au centre contrôle beaucoup plus de cases qu'une "
        "pièce sur le bord.",
        "On contrôle le centre avec des pions (e4, d4) ET avec des pièces qui visent ces cases (Cf3, Cc3, Fc4...).",
        "Jouer sur le bord (a4, h4) dans l'ouverture laisse le centre à l'adversaire : ses pièces auront plus de place que les tiennes.",
    ],
    "securite_roi": [
        "Un roi en sécurité, c'est un roi roqué, derrière des pions intacts, avec des pièces défensives à côté.",
        "Les pions devant ton roi (f, g, h après le petit roque) sont un bouclier : chaque fois que tu en pousses un, tu crées "
        "un trou que les pièces adverses peuvent utiliser.",
        "Roque tôt (dans les 10 premiers coups) et méfie-toi quand plusieurs pièces adverses se rapprochent de ton roi : "
        "c'est le signal pour ramener un défenseur.",
    ],
    "ouverture": [
        "Les principes d'ouverture valent plus que la théorie par cœur : 1) un pion au centre, 2) sortir les cavaliers et les fous, "
        "3) roquer, 4) relier les tours.",
        "Les erreurs typiques : sortir la dame trop tôt (elle se fait chasser), jouer trop de coups de pions, rejouer la même pièce, "
        "oublier de roquer.",
        "Regarde le registre des ouvertures : il te montre dans quelles ouvertures tu te trompes le plus tôt.",
    ],
    "finale": [
        "En finale, il y a moins de pièces : le roi n'a plus peur et devient une pièce d'attaque. Amène-le au centre !",
        "Un pion passé (qu'aucun pion adverse ne peut arrêter) est une arme : pousse-le, accompagné du roi ou d'une tour derrière lui.",
        "Quand tu es devant en matériel, échange les pièces (pas les pions) : plus il reste peu de pièces, plus ton avantage compte.",
    ],
    "calcul": [
        "Calculer, c'est jouer les coups dans ta tête AVANT de les jouer sur l'échiquier : « je joue ça, il répond ça, je joue ça ».",
        "La règle d'or : imagine la MEILLEURE réponse de ton adversaire, pas celle qui t'arrange. Commence par ses coups forcés : "
        "échecs, captures, menaces.",
        "Prends l'habitude du « blunder check » : avant de lâcher ta pièce, 10 secondes pour regarder la position avec les yeux de l'adversaire.",
    ],
}


def _error_examples(db, theme: str, limit: int = 4) -> list[tuple[MoveAnalysis, dict]]:
    rows = db.query(
        "SELECT DISTINCT e.game_id, e.ply FROM motif_events e JOIN moves m ON m.game_id=e.game_id AND m.ply=e.ply "
        "WHERE e.theme=? AND m.classification IN ('mistake','blunder','miss','inaccuracy') ORDER BY e.ts DESC LIMIT 60", (theme,))
    found = []
    for r in rows:
        mr = db.query("SELECT data FROM moves WHERE game_id=? AND ply=?", (r["game_id"], r["ply"]))
        if not mr:
            continue
        m = MoveAnalysis.from_dict(json.loads(mr[0]["data"]))
        g = db.game(r["game_id"])
        found.append((m, dict(g) if g else {}))
    found.sort(key=lambda t: -t[0].wp_loss)
    return found[:limit]


def theme_error_counts(db) -> dict[str, dict]:
    out: dict[str, dict] = defaultdict(lambda: {"count": 0, "loss": 0.0})
    for r in db.query("SELECT e.theme, m.data FROM motif_events e JOIN moves m ON m.game_id=e.game_id AND m.ply=e.ply "
                      "WHERE m.classification IN ('mistake','blunder','miss','inaccuracy')"):
        d = json.loads(r["data"])
        out[r["theme"]]["count"] += 1
        out[r["theme"]]["loss"] += d.get("wp_loss", 0)
    return dict(out)


def build_personal_lesson(db, theme: str, counts: dict | None = None) -> Lesson | None:
    examples = _error_examples(db, theme)
    if not examples:
        return None
    counts = counts or theme_error_counts(db)
    c = counts.get(theme, {"count": len(examples), "loss": 0})
    label = THEMES.get(theme, theme)
    steps: list[Step] = []
    avg = c["loss"] / c["count"] if c["count"] else 0
    steps.append(Step(
        f"<b>Ton constat :</b> tu as fait <b>{c['count']} erreur(s)</b> de type « {label.lower()} » dans tes parties analysées. "
        f"En moyenne, chacune t'a fait perdre <b>{avg:.0f} points</b> de chances de gain. "
        "Cette leçon reprend la théorie depuis le début, puis on regarde ensemble tes vraies positions."))
    for para in THEORY.get(theme, THEORY["calcul"]):
        steps.append(Step(para))
    for i, (m, g) in enumerate(examples, 1):
        board = chess.Board(m.fen_before)
        played = chess.Move.from_uci(m.uci)
        opp = (g.get("black") if g.get("user_color") == "white" else g.get("white")) or "ton adversaire"
        side = "Blancs" if board.turn == chess.WHITE else "Noirs"
        steps.append(Step(
            f"<b>Ta position n°{i}</b> (partie contre {opp}, coup {m.move_number}). Tu joues les {side}.<br><br>"
            f"🔎 <b>À toi de chercher</b> avant de cliquer sur « Suivant » : quel est le meilleur coup ici ? "
            f"Applique la méthode : échecs, captures, menaces — pour toi et pour ton adversaire.",
            fen=m.fen_before))
        why, _ = _motif_sentences(m, board)
        best = chess.Move.from_uci(m.best_uci) if m.best_uci else None
        ideas = describe_move_idea(board, best) if best and best in board.legal_moves else []
        hl = []
        for mo in m.motifs:
            if mo["theme"] == theme:
                hl.extend(mo.get("squares", []))
        arrows = [(chess.square_name(played.from_square), chess.square_name(played.to_square), "r")]
        if best and best != played:
            arrows.append((chess.square_name(best.from_square), chess.square_name(best.to_square), "g"))
        text = (f"<b>Réponse.</b> Dans la partie, tu as joué <b>{fmt(board, played)}</b> — "
                f"{CLASS_FR[m.classification].lower()} (tes chances : {m.win_before:.0f}% → {m.win_after:.0f}%).<br>")
        if why:
            text += "<b>Pourquoi :</b> " + " ".join(why) + "<br>"
        if best and best in board.legal_moves:
            text += f"<b>Le meilleur coup :</b> {fmt(board, best)} — " + ", ".join(ideas[:3]) + "."
        steps.append(Step(text, fen=m.fen_before, arrows=arrows, highlights=hl))
    steps.append(Step(
        "<b>La méthode à appliquer à partir de maintenant :</b><br>" + REFLEXES.get(theme, REFLEXES["calcul"]) +
        "<br><br>Passe à la pratique avec le bouton « M'entraîner sur ce thème » : les problèmes viennent en priorité de tes parties."))
    return Lesson(
        f"perso_{theme}", f"📌 Tes erreurs : {label}", "perso", theme,
        f"Leçon construite à partir de {len(examples)} de tes positions ({c['count']} erreurs de ce type au total).",
        steps,
        [REFLEXES.get(theme, REFLEXES["calcul"]),
         "Avant chaque coup : échecs, captures, menaces.",
         "Refais les problèmes de ce thème jusqu'à les réussir du premier coup."],
    )


def personal_lessons(db, max_lessons: int = 6) -> list[Lesson]:
    counts = theme_error_counts(db)
    order = sorted(counts, key=lambda t: -counts[t]["loss"])
    out = []
    for theme in order:
        if theme not in THEMES:
            continue
        les = build_personal_lesson(db, theme, counts)
        if les:
            out.append(les)
        if len(out) >= max_lessons:
            break
    return out


__all__ = ["THEORY", "personal_lessons", "build_personal_lesson", "theme_error_counts", "move_words"]
