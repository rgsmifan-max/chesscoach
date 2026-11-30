# Journal des versions — Chess Coach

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
