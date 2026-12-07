# Journal des versions — Chess Coach

## 2.3.0 — 07/12/2026

### Ta gestion du temps (Statistiques)
- Nouvelle carte « ⏱ Ma gestion du temps », calculée avec la pendule des parties Chess.com (`[%clk]`) :
  temps moyen par coup (par phase), part de coups joués en moins de 5 s, erreurs sur coups rapides contre coups
  réfléchis, parties perdues au temps, graphique « part d'erreurs selon le temps passé », et des conseils simples
  (« 67 % de tes erreurs sont jouées en moins de 5 secondes… »). Les erreurs en zeitnot (moins de 10 % du temps)
  sont aussi comparées.
- Fonctionne aussi sur les parties déjà analysées (rien à réanalyser). Technique : `clock.py` (`parse_clocks`,
  `time_spent`, `game_clock_stats` en cache `clock` v1, `clock_stats`, `clock_advice`), 2 tests (46 au total).

## 2.2.0 — 07/12/2026

### Jouer contre un bot (nouvelle page « ♞ Jouer contre le bot »)
- Tu choisis le niveau du bot de **250 à 2400 Elo** (curseur, ou boutons « Mon niveau », « Un peu plus fort »,
  « Objectif 1000 »), ta couleur (ou au hasard) et la pendule (sans, 10 min, 15+10, 5+3).
- Sous 1320 Elo, Stockfish ne sait pas jouer aussi faible : le bot imite un joueur humain de ce niveau (il choisit
  parmi ses meilleurs coups avec une part de hasard, joue des coups de théorie en ouverture, développe ses pièces,
  et fait des gaffes de débutant d'autant plus souvent que son niveau est bas). Au-dessus, c'est la force limitée
  officielle de Stockfish.
- Le coach t'accompagne : **il te prévient avant une gaffe** (tes chances avant/après et ce que le bot pourrait
  gagner) et tu peux reprendre ton coup ; indice (meilleur coup avec flèche et explication) ; ce que le bot menace
  après chaque coup (flèches rouges) ; tes chances de gagner (barre d'évaluation, optionnelle) ; reprendre un coup ;
  proposer nulle ; abandonner.
- Les coups de la partie sont écrits en mots. À la fin : « Analyser cette partie » (elle rejoint Mes parties et tes
  statistiques, cadence « bot »), « Revanche ».
- Tes résultats contre le bot par niveau, ta plus belle victoire, et un conseil de niveau (« tu as marqué 4/5 :
  passe à 700 ! »).
- Depuis l'analyse d'une partie : bouton « ♞ Continuer contre le bot » pour rejouer n'importe quelle position.
- Banque d'exercices : 306 exercices (au lieu de 123), toutes les solutions vérifiées.
- Technique : `bot.py` (BotPlayer, profils par Elo, fin de partie, PGN, contrôle des gaffes), `ui/play_page.py`,
  table `bot_games` (migration 3), réglages `bot_*` mémorisés, `Engine.configure / play`. 5 nouveaux tests (44 au total).

## 2.1.0 — 07/12/2026

### Évolution de tes notions dans le temps
- Tableau de bord : à côté de chaque notion (fourchettes, clouages, sécurité du roi...), une petite courbe montre son
  évolution dans tes parties, avec une flèche ↗ « ça progresse », ↘ « ça recule » ou → « stable ».
- Le niveau dans le temps ne tombe plus à 0 : passer de 4 à 2 erreurs par partie se voit
  (100 = aucune erreur, 50 = une par partie, 25 = deux).

### Statistiques simplifiées
- La page commence par l'essentiel : « Est-ce que je progresse ? » (tes premières parties contre les dernières :
  précision, gaffes, score, Elo, flèche verte ou rouge), « Mes notions dans le temps » (ça progresse / ça recule /
  stable, en erreurs par partie, et la courbe de la notion de ton choix), ta précision et 3 phrases à retenir avec des
  boutons pour t'entraîner tout de suite.
- Toutes les statistiques détaillées de la v2 restent disponibles derrière le bouton « Voir toutes les statistiques détaillées ».

### Exercices beaucoup plus expliqués
- Après chaque exercice (réussi ou solution demandée), l'explication détaillée calculée par Stockfish :
  la solution en mots ; ce que fait le coup ; **pourquoi c'est le meilleur** (comparé aux autres coups, avec tes chances) ;
  **pourquoi tes essais ne marchaient pas** (la réponse adverse qui les réfute) ; **ce que ton adversaire peut répondre**
  (ses 3 meilleures défenses) ; **ce que tu joues ensuite** et ce que tu menaces ; la suite expliquée coup par coup.

### Résolution de problèmes guidée
- Nouvel onglet « 🧭 Méthode guidée » : les 5 questions des joueurs forts, appliquées à la position
  (que menace l'adversaire ? mes échecs ? mes captures, gagnantes ou perdantes ? mes attaques ? je vérifie), avec flèches.

### Choisir ses thèmes d'exercices
- Onglet « 🎯 Choisir » : coche un ou plusieurs thèmes (couleur = ton niveau, ⚠ = tes points faibles, nombre
  d'exercices disponibles), bouton « Mes points faibles », série de 5/10/20, tes parties ou la banque seulement.
  Une série sur plusieurs thèmes est répartie équitablement. Bouton « Choisir mes thèmes » aussi sur la page Problèmes.
- Générateur de la banque d'exercices amélioré (nouveau type « sécurité du roi » : parer une menace de mat).

### Technique
- `progress.theme_history`, `progress.before_after`, `training.theme_counts`, `select_exercises(themes=, source=)`,
  nouveau module `solving.py` (`guided_steps`, `deep_solution`). Aucune migration de base nécessaire.
- 4 nouveaux tests (`tests/test_v21.py`, 39 au total) et test de fumée de l'interface complété.


## 2.0.0 — 30/11/2026

### Explications pour débutant
- **Les coups sont écrits en mots** partout : « Dxd3 » devient « Dxd3 (la dame prend le fou en d3) », « O-O » devient
  « petit roque — le roi se met à l'abri côté roi ». Il y a aussi les promotions, la prise en passant, les échecs et mats, et
  la précision de la pièce quand deux pièces identiques peuvent aller sur la même case. Réglage dans Paramètres : lettres, mots ou les deux.
- **Explication d'une erreur, beaucoup plus détaillée** :
  la situation avant ton coup (matériel, chances, menaces adverses déjà présentes) ; pourquoi c'est une erreur ;
  **ce que ton adversaire peut jouer maintenant** (ses 3 meilleures réponses, leur idée, tes chances après chacune,
  la suite probable, ses menaces directes) ; **le meilleur coup en détail** (tout ce qu'il fait, pourquoi il est
  meilleur que ton coup, la suite expliquée coup par coup, ce qu'il menace ensuite, les autres bons coups) ;
  l'idée stratégique, ce qu'il fallait chercher, le réflexe à retenir.
- Les bons coups et les coups adverses sont aussi expliqués : ce que fait le coup, ce qu'il menace et comment répondre
  (tes 3 meilleures réponses).
- Coups de théorie reconnus (classement « Théorie »).
- Le coach IA (optionnel) reçoit aussi les réponses adverses et les alternatives, et écrit les coups en mots.

### Plans de jeu dans le temps
- Nouvel onglet **Plans** dans l'analyse : une frise montre, pour chaque tranche de 5 coups, le plan de chaque camp
  (développement, roque, centre, attaque du roi, tactique, échanges, défense, pion passé, roi actif, jeu sur une aile),
  l'évolution de tes chances et un verdict (« ton plan a marché / pourquoi il a échoué »).
- Des courbes au fil des coups (toi contre l'adversaire) : chances de gagner, matériel, développement, contrôle du centre,
  sécurité du roi, mobilité, espace.
- L'histoire de la partie, plan par plan, avec le moment où tout a basculé.

### Statistiques détaillées (nouvelle page)
- Score, V/N/D, précision, perte moyenne en centipions, parties sans grosse erreur, séries.
- Précision par phase (ouverture / milieu / finale) et son évolution, gaffes par partie, perte moyenne, Elo.
- Moment de la partie où tu te trompes, pièce avec laquelle tu te trompes, classement de tous tes coups.
- Résultats par couleur, cadence, niveau de l'adversaire, heure, longueur de partie.
- Conversion des positions gagnantes et retours, tableau mois par mois.
- Tes plans de jeu : fréquence, taux de réussite, répartition par phase, évolution au fil des parties.
- Tes erreurs les plus coûteuses (double-clic pour revoir la position).
- « Ce que disent tes statistiques » : conclusions en phrases simples.

### Registre des ouvertures (nouvelle page)
- Reconnaissance automatique de l'ouverture de chaque partie (base Lichess, 3 865 ouvertures, licence CC0), noms en français.
- Par ouverture et par couleur : parties, V/N/D, score, précision dans l'ouverture, coups de théorie, coup moyen de la 1re erreur.
- Fiche « idées et plans » pour les grandes ouvertures, ligne théorique à rejouer coup par coup (en mots), tes parties,
  conseils, et un répertoire simple conseillé pour 400-1000 Elo.

### Leçons poussées sur tes erreurs
- En tête de la page Leçons : une leçon par thème où tu te trompes. Tu y trouves le constat chiffré, la théorie
  expliquée pas à pas, puis tes vraies positions (question « cherche le meilleur coup », réponse avec flèches et
  explication) et la méthode à appliquer.

### Problèmes à résoudre (nouvelle page)
- Tous les problèmes avec filtres (thème, source, statut : nouveau, réussi, à revoir, à réviser) et progression par thème.
- Nouveaux problèmes « **punis-le !** » : chaque grosse erreur de ton adversaire devient un problème.
- Problème du jour (aussi sur le tableau de bord), séries « mes parties » et « mes ratés ».

### Technique
- Analyse multipv (3 coups candidats par position, réglable).
- Base de données versionnée avec migrations automatiques ; les anciennes parties restent lisibles et peuvent être
  réanalysées (bouton dans Analyse et dans Mes parties, exercices conservés).
- Caches versionnés (plans, statistiques, ouvertures).
- 12 nouveaux tests (35 au total) ; `CLAUDE.md` décrit l'architecture et les règles pour les prochaines mises à jour.

## 1.0.0
- Première version : import Chess.com / PGN / capture d'écran, analyse Stockfish, classification des coups, détection
  des motifs, explications du coach, coach IA optionnel, entraînement avec répétition espacée, 14 leçons, tableau de bord.
