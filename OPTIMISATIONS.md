# Évaluation incrémentale et budgets de recherche

À la racine du dépôt, ajouter `evaluation.py`, `suivi_recherche.py` et
`test_evaluation.py`, et remplacer `metaheuristiques.py`, `recherche_locale.py`,
`vns.py` et `tabou.py`. Les autres fichiers ne changent pas.

## Utilisation

```python
from vns import vns
from tabou import recherche_tabou
from suivi_recherche import StatistiquesRecherche

# modele et solution_initiale : objets du socle existant.
for algo in (vns, recherche_tabou):
    stats = StatistiquesRecherche()
    resultat = algo(solution_initiale, modele, graine=42,
                    max_iterations=100_000, duree_max=5.0,
                    max_propositions=100_000, statistiques=stats)
    print(algo.__name__, stats.cout_initial, stats.cout_final,
          stats.duree_secondes, stats.propositions, stats.arret)
    print(stats.convergence)
```

Les algorithmes renvoient toujours une `Solution` indépendante de l'entrée.
Les paramètres précédents restent disponibles. `duree_max` est en secondes ;
`max_propositions` limite le nombre total de propositions effectivement prises
en compte, y compris les rejets et tirages nuls/dupliqués. Pour la VNS, ces
limites incluent la VND initiale, les perturbations et toutes les VND suivantes.
Le budget `max_evaluations_locales` continue à borner chaque VND séparément,
en nombre de voisins faisables évalués. Le délai est coopératif et peut être
dépassé par une opération indivisible, notamment l'initialisation ou la recherche
du prochain mouvement non trivial dans un générateur exhaustif. Il n'inclut pas
la construction initiale par PyChoco, réalisée avant l'appel.

`statistiques` est facultatif. Il est réinitialisé à chaque appel et contient :
- le nombre de propositions, de voisins faisables évalués, de rejets et de
  tirages nuls ou dupliqués ;
- le nombre d'itérations externes (pour VNS/tabou) ;
- les coûts initial et final, le temps écoulé et la raison de l'arrêt ;
- `convergence`, une liste de triplets (secondes, propositions, meilleur coût),
  avec un point initial suivi des améliorations strictes du record global.

## Invariants

`EtatRecherche` possède une copie de la solution. Son cache de couverture
contient les nombres d'employés affectés par poste et par jour. Pour évaluer un
mouvement, on calcule le delta des préférences et de la couverture, on modifie
provisoirement les cellules touchées, on vérifie les contraintes des employés
concernés, puis on restaure ces cellules même en cas d'exception. Le cache ne
change qu'à l'acceptation d'un mouvement. Ne pas modifier directement la solution
interne ou le modèle pendant la recherche ; cet état n'est pas thread-safe.

Les règles de faisabilité restent celles de `contraintes.py`. Les vérifications
structurelles globales sont effectuées à la création de l'état, pas à chaque
proposition. Les mouvements acceptés sont vérifiés une seconde fois pour
sécuriser l'interface d'application. Les échantillonneurs historiques et
`Mouvement.appliquer` restent disponibles comme références et pour les tests.

## Tests

```bash
python -m unittest -v
```

Les tests comparent notamment l'évaluation incrémentale aux fonctions de
référence sur une suite de 2 400 tirages de mouvements. Les tirages sans
mouvement sont ignorés dans ce test. Les tests précédents, dont celui sur
Instance1, sont inchangés. La validation de PyChoco reste à faire.
