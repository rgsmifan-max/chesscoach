# Chess Coach — notes pour reprendre le projet

Application Windows (Python + PySide6) d'entraînement aux échecs pour un joueur débutant (≈430 → 1000 Elo).
Tout le code est dans `chess-coach/`. L'interface et tous les textes sont **en français, pour débutant, en tutoyant**.

À lire avant de modifier : `CHANGELOG.md` (ce qui a été fait, version par version) et la section « Idées pour la suite » ci-dessous.

## Lancer / tester

```bash
cd chess-coach
pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen python -m pytest -q tests     # 46 tests, ~70 s, Stockfish requis
python main.py                                           # lancer l'application
```

Environnement Linux (cloud / CI) :
- Stockfish : `apt-get install -y stockfish` (→ `/usr/games/stockfish`, détecté automatiquement).
- Qt hors écran : `apt-get install -y libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3`.
- Python 3.13 : si `pip install chess` échoue à construire la roue, `pip install --use-pep517 chess==1.11.2`.
- Captures d'écran de vérification : construire une `MainWindow` en `QT_QPA_PLATFORM=offscreen` et faire
  `win.grab().save(...)` (voir `tests/test_ui.py` pour monter une fenêtre avec des parties analysées).

Le workflow `.github/workflows/chess-coach-windows.yml` lance les tests sur Windows, construit `ChessCoach.exe`
(PyInstaller, Stockfish inclus) et publie l'artefact **ChessCoach-Windows** à chaque push touchant `chess-coach/`.

## Architecture (chess-coach/coach/)

| Fichier | Rôle |
|---|---|
| `engine.py` | Stockfish via UCI (python-chess), `analyse(board, multipv=N)` |
| `analysis.py` | Analyse d'une partie : 1 analyse multipv par position, classification (perte de chances de gain, formule Lichess), `MoveAnalysis` (avec `alternatives`, `opp_replies`, `book`) |
| `notation.py` | **Coups en mots** : `move_words`, `fmt` (mode both / words / letters), `line_steps`. Toujours passer par là pour afficher un coup à l'utilisateur. |
| `explain.py` | Explications pédagogiques (sans IA) : situation, pourquoi, réponses adverses, meilleur coup détaillé, suite commentée, réflexe. `explanation_text` (coup du joueur), `opponent_move_text` (coup adverse) |
| `motifs.py` | Détection des motifs (pièce en prise, fourchette, clouage, mat, principes d'ouverture...) |
| `plans.py` | Plans de jeu : indicateurs par position (matériel, développement, centre, sécurité du roi, mobilité, espace), étiquettes de plan par coup, tranches de 5 coups avec verdict, historique des plans |
| `stats.py` | Statistiques détaillées (résumé par partie mis en cache + agrégats + phrases « ce qu'il faut retenir ») |
| `openings.py` | Reconnaissance des ouvertures (données Lichess CC0 dans `data/openings.json`), traductions FR, fiches d'idées, registre de tes ouvertures |
| `personal_lessons.py` | Leçons construites à partir des erreurs du joueur (théorie détaillée par thème + ses positions en question/réponse) |
| `lessons.py` | Programme de leçons fixes (14 leçons) |
| `training.py` | Exercices (« trouve mieux », « punis-le », banque), répétition espacée, problème du jour, liste/filtre des problèmes, `select_exercises(themes=, source=)`, `theme_counts` |
| `bot.py` | Bot à niveau Elo : `BotPlayer` (≥ 1320 : UCI_LimitStrength ; dessous : multipv + température + gaffes de débutant + théorie d'ouverture + préférences « humaines »), `game_outcome`, `make_pgn`, `check_user_move` (gaffe ?), `suggest_level` |
| `clock.py` | Gestion du temps : pendule `[%clk]` des PGN, temps passé par coup, erreurs rapides / en zeitnot, pertes au temps (cache `clock`, `CLOCK_VERSION`) |
| `solving.py` | Résolution de problèmes : `guided_steps` (méthode en 5 questions appliquée à la position) et `deep_solution` (explication complète d'une solution via Stockfish : pourquoi c'est le meilleur, essais réfutés, réponses adverses, coup suivant, suite commentée) |
| `progress.py` | Maîtrise des notions, Elo estimé, `theme_history` (niveau de chaque notion dans le temps, non saturé : 100·e^(−0,7·erreurs/partie)), `before_after` (début vs maintenant) |
| `db.py` | SQLite (`%APPDATA%\ChessCoach\coach.db`), **migrations versionnées**, cache |
| `service.py` | `analyse_and_store`, `reanalyse` |
| `llm.py` | Coach IA optionnel (Claude) : ne reformule que des faits vérifiés par Stockfish |
| `ui/` | Pages Qt : `review` (onglets Coach / Coups / Bilan / Plans), `stats_page` (vue simple + détails repliés), `training_page` (onglets Choisir / Méthode guidée / Explication), `play_page` (partie contre le bot, moteur dédié fermé dans un fil), `openings_page`, `problems_page`, `training_page`, `lessons_page`, `dashboard`, `games`, `screen_page`, `settings_page`, `widgets` (graphiques : `LineChart`, `MultiLineChart`, `BarChart`, `PlanTimeline`, `HBarList`, `Sparkline`, `CompareCard`, `MasteryRow` avec tendance) |

Signaux globaux (`ui/context.py`) : `dataChanged`, `openGame(gid)`, `openGameAt(gid, ply)`, `trainTheme(theme)`,
`openLesson(id)`, `navigate(page)`, `solveProblems(ids, titre)`, `playFrom(fen)`.

## Règles du projet (à respecter)

- **Ne jamais inventer de variante** : tout texte vient des lignes Stockfish et de l'analyse du plateau. L'IA ne fait que reformuler.
- **Coups toujours affichés via `notation.fmt` / `fmt_san`** (le joueur choisit lettres / mots / les deux dans Paramètres).
- **Ne pas casser les données existantes** de l'utilisateur :
  - Nouveau champ dans `MoveAnalysis` → valeur par défaut obligatoire (les anciennes analyses sont relues avec `from_dict`).
  - Nouvelle colonne / table → ajouter une entrée à `MIGRATIONS` dans `db.py` et incrémenter `SCHEMA_VERSION`.
  - Changement du contenu de l'analyse → incrémenter `ANALYSIS_VERSION` (`db.py`) : les parties plus anciennes
    sont signalées « à réanalyser » (bouton dans Analyse et dans Mes parties).
  - Changement du calcul des plans / stats / ouvertures → incrémenter `PLANS_VERSION` (`plans.py`),
    `GSTATS_VERSION` (`stats.py`), `CLOCK_VERSION` (`clock.py`) ou `OPENINGS_VERSION` (`openings.py`) : les caches sont recalculés tout seuls.
- Chaque nouvelle fonctionnalité a un test dans `tests/` (voir `tests/test_v2.py`, `tests/test_v21.py`, `tests/test_v22.py`), et la page Qt est ajoutée au
  test de fumée `tests/test_ui.py`.
- Mettre à jour `CHANGELOG.md` et ce fichier à chaque version.

## Idées pour la suite (non faites)

- Bot : calibrer les niveaux bas avec de vraies parties (taux de gaffes mesuré), choix d'une ouverture imposée,
  mode « partie à thème » (finale à gagner contre le bot, position d'un exercice).

- Niveau de difficulté des exercices (facile / moyen / difficile) et filtre correspondant.
- Banque d'exercices plus grande : la base Lichess des puzzles (CC0) serait idéale mais `database.lichess.org` est bloqué
  dans l'environnement cloud ; `tools/generate_puzzles.py [stockfish] [minutes]` ajoute des exercices générés par Stockfish.

- Statistiques des ouvertures de l'adversaire (ce qu'on te joue le plus et comment tu y réponds).
- Répertoire d'ouvertures personnel : enregistrer « mes coups » et s'entraîner à les rejouer (quiz).
- Export PDF du bilan d'une partie / du bilan mensuel.
- Problèmes « à l'aveugle » / calcul : visualiser 2-3 coups sans bouger les pièces.
- Mode « partie commentée » : rejouer automatiquement la partie avec la voix du coach (lecture des explications).
