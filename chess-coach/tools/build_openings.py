"""Construit coach/data/openings.json à partir des fichiers TSV de lichess-org/chess-openings (CC0).

Usage : python tools/build_openings.py dossier_contenant_a.tsv_a_e.tsv
Le fichier produit contient, pour chaque ouverture, son code ECO, son nom (anglais),
la suite de coups (UCI), et un index position (EPD) -> ouverture pour la reconnaissance.
"""
import csv
import io
import json
import sys
from pathlib import Path

import chess
import chess.pgn

src = Path(sys.argv[1])
lines, epd = [], {}
for f in "abcde":
    for row in csv.DictReader(open(src / f"{f}.tsv", encoding="utf-8"), delimiter="\t"):
        game = chess.pgn.read_game(io.StringIO(row["pgn"]))
        b = game.board()
        ucis = []
        for mv in game.mainline_moves():
            b.push(mv)
            ucis.append(mv.uci())
        idx = len(lines)
        lines.append([row["eco"], row["name"], " ".join(ucis)])
        key = b.epd()
        # en cas de doublon, on garde la ligne la plus courte (la plus « canonique »)
        if key not in epd or len(lines[epd[key]][2]) > len(lines[idx][2]):
            epd[key] = idx
out = Path(__file__).resolve().parent.parent / "coach" / "data" / "openings.json"
out.write_text(json.dumps({"source": "lichess-org/chess-openings (CC0)", "lines": lines, "epd": epd},
                          ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(len(lines), "ouvertures,", len(epd), "positions ->", out)
