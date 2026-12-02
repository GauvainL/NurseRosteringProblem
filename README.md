# Nurse Rostering Problem

Projet de résolution du problème de planification du personnel infirmier (sujet dans
[`sujet.pdf`](sujet.pdf)). Le moteur construit un planning faisable à l'aide de
PyChoco, puis minimise les pénalités de préférences et de couverture avec la **Variable Neighborhood Search (VNS)**, la **recherche tabou** et leur
combinaison **hybride**.

## Installation

Python 3.11 ou supérieur pour le moteur Python ; **Python 3.12 64 bits est recommandé**
pour le solveur natif (version ciblée : PyChoco 0.4.0). La disponibilité de PyChoco dépend
également du système et de l'architecture. Les commandes suivantes s'exécutent à la
racine du dépôt, après avoir activé un environnement virtuel (`python -m venv .venv`).

```bash
python -m pip install -e ".[solveur,graphiques,dev]"
```

Les extras sont indépendants : `solveur` est nécessaire pour construire une solution
avec le programme principal, `graphiques` pour les figures Matplotlib et `dev` pour
Ruff. `python -m pip install -e .` installe le moteur seul, sans le solveur natif.
La version 0.4.0 est une cible explicite pour les tests d'intégration, et non une
version déjà validée dans tous les environnements.

## Interface unifiée

Après l'installation (ou après mise à jour des points d'entrée, relancer
`python -m pip install -e .`), une seule commande est à retenir : `nrp`.
Sans installation du package, les mêmes sous-commandes fonctionnent avec
`python main.py` ou `python -m nurse_rostering` (les dépendances restent nécessaires).

```bash
nrp --help
nrp resoudre 1
nrp comparer 1-10 --duree 30
nrp analyser Resultats/pilote --graphiques
```

| Sous-commande | Algorithme par défaut | Graines par défaut |
| --- | --- | --- |
| `resoudre` | hybride | 42 |
| `comparer` | vns, tabou, hybride | 0 à 4 |
| `analyser` | résultats existants | — |

Les deux commandes de recherche acceptent une ou plusieurs instances. Elles
lancent une même campagne avec des valeurs par défaut adaptées à l'objectif.
Chaque méthode et chaque graine reçoit son propre budget de recherche. Une
solution initiale commune est construite une seule fois par instance.
Le budget d'initialisation par défaut de la nouvelle interface est 60 secondes,
et celui de recherche 10 secondes. Ces délais sont coopératifs.

### Sélection des instances et des graines

```bash
nrp resoudre 1-10
nrp resoudre 1 4 8
nrp comparer "1-3,7,10" --graines 0-9
nrp comparer toutes --graines 0-4
nrp resoudre Instances/Instance1.txt
```

Les plages sont inclusives, et `toutes` sélectionne explicitement les 24 instances.
Les doublons et les fichiers manquants sont rejetés avant la campagne. Les
numéros de graines de la nouvelle interface sont des entiers non négatifs.

### Options courantes

| Option | Effet |
| --- | --- |
| `-a`, `--algorithme` | `vns`, `tabou`, `hybride`, `tous`, `les-deux` ou liste séparée par virgules |
| `-t`, `--duree` | Secondes par recherche |
| `-p`, `--propositions` | Nombre maximal de propositions par recherche |
| `-g`, `--graines` | Graine, plage ou liste ; `--graine` est aussi accepté |
| `-o`, `--sortie` | Nouveau dossier de résultats |
| `--graphiques` | Ajoute les figures à l'analyse automatique |
| `--sans-ros` | Désactive les exports de plannings |
| `--duree-initialisation` | Budget coopératif par instance (60 s par défaut) |

```bash
nrp resoudre 1 -a vns -p 10000 -g 42
nrp resoudre 1-10 -a hybride -t 120
nrp comparer 1-10 -t 30 -g 0-4 -o Resultats/pilote --graphiques
```

`-p` seul désactive le budget temporel de recherche ; `-p` et `-t` peuvent
être combinés et le premier budget atteint arrête la recherche. Un budget de
propositions est reproductible pour une configuration et une initiale identiques.
`comparer` n'exécute pas les algorithmes en chaîne : ils partent de la même initiale.
`les-deux` sélectionne seulement les deux méthodes historiques. L'hybride, au contraire,
transmet son meilleur planning d'une phase à la suivante dans un budget partagé.

### Configuration avancée

Les réglages internes n'encombrent plus la ligne de commande. Copier
[`configuration.exemple.toml`](configuration.exemple.toml) si nécessaire et
modifier seulement les valeurs voulues, dans la table `[recherche]` :

```toml
[recherche]
strategie_hybride = "alternance"
cycles_hybrides = 5
duree_tabou = 10
taille_bloc = 3
```

```bash
nrp resoudre 1-10 -t 120 --config reglages.toml
```

Le fichier est facultatif et n'est jamais chargé implicitement. Les paramètres
non renseignés utilisent `ConfigurationRecherche`. Les clés inconnues et les
types incohérents sont refusés. `-t` ou `-p` sur la ligne de commande remplace
l'ensemble des budgets de temps/propositions du TOML (les autres paramètres
sont conservés). Dans le TOML, `max_propositions` seul désactive le temps par
défaut ; pour cumuler les deux limites, renseigner aussi `duree_max`.
Les trois stratégies hybrides sont `vns-tabou`, `tabou-vns` et `alternance`
(deux couples par défaut). Le manifeste contient les valeurs effectives.

Pour une étude d'ablation, utiliser `voisinages_etendus = false` pour les quatre
voisinages historiques ou `ordre_vnd_fixe = true` pour l'ordre déterministe.
L'hybride réinitialise ses états internes à chaque phase ; multiplier les cycles
peut pénaliser l'intensification.

### Exploiter les résultats

Les deux sous-commandes de recherche génèrent automatiquement une analyse CSV,
même si une partie des recherches échoue. Ajouter `--graphiques` pour les figures
Matplotlib. Un dossier de campagne doit être nouveau. Les résultats sont écrits
progressivement ; il n'y a pas encore de reprise automatique.

| Sortie | Contenu |
| --- | --- |
| `configuration.json` | Paramètres, environnement, graines et révision Git |
| `resultats.csv` | Coûts, durées, compteurs, motifs d'arrêt et erreurs |
| `convergence.csv` | Meilleurs coûts observés au fil de la recherche |
| `solutions/` | Plannings ROS de chaque recherche, sauf `--sans-ros` |
| `analyse/` | Synthèses, comparaisons appariées, graphiques facultatifs |

```bash
nrp analyser Resultats/pilote --graphiques
```

Si `analyse/` existe déjà, cette commande crée un nouveau dossier d'analyse
horodaté, sans écraser les résultats. `--sortie` permet de nommer ce dossier.
Les paires incomplètes sont exclues des comparaisons. Ne pas agréger les coûts
bruts de différentes instances. Pour comparer scientifiquement les méthodes,
utiliser des graines prédéfinies et un budget temporel commun ; les propositions
n'ont pas toutes le même coût. Les fichiers générés sous `Resultats/` restent ignorés par Git.

### Compatibilité

Les anciens scripts et leurs paramètres sont conservés :

```bash
python main.py Instances/Instance1.txt --algorithme les-deux --duree 5
python experimentations.py --instances 1 2 3 --graines 0 1 2 --duree 5
python analyse_resultats.py Resultats/pilote --graphiques --sortie Resultats/pilote/analyse_bis
```

Les anciens points d'entrée `nrp-experimentations` et `nrp-analyse` restent
également disponibles, mais les sous-commandes de `nrp` sont désormais recommandées.
Les anciennes commandes gardent leurs propres valeurs par défaut et n'analysent
pas automatiquement les résultats.

## Architecture

```text
NurseRosteringProblem/
├── Instances/                  # données texte et XML du sujet
├── nurse_rostering/             # package Python
│   ├── objets.py                # modèle et solution
│   ├── contraintes.py           # faisabilité et coût de référence
│   ├── lecture_ecriture.py       # lecture et export ROS
│   ├── choco.py                 # construction et réparation par employé
│   ├── voisinages.py            # six familles de mouvements
│   ├── evaluation.py            # coût différentiel et état de recherche
│   ├── suivi_recherche.py        # budgets et statistiques
│   ├── metaheuristiques.py       # échantillonnage commun
│   ├── recherche_locale.py       # VND
│   ├── vns.py / tabou.py         # métaheuristiques
│   ├── hybride.py               # composition à budget partagé
│   ├── execution.py             # exécution et vérifications indépendantes
│   ├── cli.py                   # interface unifiée
│   ├── main.py                  # CLI unitaire historique
│   ├── experimentations.py       # CLI de campagne
│   └── analyse_resultats.py      # synthèses et figures
├── tests/                      # tests unitaires et d'intégration
├── main.py                     # point d'entrée unifié
├── experimentations.py         # point d'entrée historique
├── analyse_resultats.py         # point d'entrée historique
├── .github/workflows/ci.yml
├── configuration.exemple.toml   # réglages avancés facultatifs
└── pyproject.toml
```

Une solution stocke `affectations[employe][jour]`, un indice de poste ou `None`
(repos). La contrainte 1 est garantie par cette représentation. Les contraintes dures
sont individuelles ; la couverture est souple. PyChoco construit un modèle entier
par employé (0 = repos, p+1 = poste p). Les mouvements modifient quelques affectations,
avec un coût différentiel mis à jour à l'acceptation et une vérification des employés
touchés. Le coût et la faisabilité sont recalculés indépendamment avant l'export.

Les six voisinages sont : changement d'une journée, échange entre deux employés,
échange de blocs entre employés, échange de journées d'un employé, ajout/retrait d'un
bloc et échange de blocs d'un même employé. La VND autonome historique utilise trois
voisinages par défaut ; la VNS transmet explicitement les familles configurées.

### Utiliser le moteur depuis Python

```python
from nurse_rostering.lecture_ecriture import lire_donnees
from nurse_rostering.choco import construire_solution_faisable
from nurse_rostering.contraintes import fonction_objective
from nurse_rostering.vns import vns

modele, staff, shifts = lire_donnees("Instances/Instance1.txt")
initiale = construire_solution_faisable(modele, duree_max=60)
if initiale is not None:
    meilleure = vns(initiale, modele, max_propositions=10_000, graine=42)
    print(fonction_objective(meilleure, modele))
```

## Tests et qualité

```bash
python -m unittest discover -v
python -m unittest -v tests.test_choco tests.test_representation
ruff check .
ruff format .
```

Les tests symboliques de Choco vérifient les relations mathématiques, indépendamment
de la propagation native. Les tests natifs sont ignorés si PyChoco n'est pas installé.
GitHub Actions prévoit les tests sous Windows et Linux avec PyChoco et Matplotlib,
puis une résolution et une analyse de bout en bout sur Instance1. Cette configuration
reste à valider sur GitHub.

Ruff est configuré pour un premier contrôle statique minimal. La première passe de
formatage complète et l'activation d'un contrôle de format bloquant restent à effectuer
avec Ruff installé. Les annotations ajoutées ne constituent pas une validation mypy.

## Limites actuelles

- La construction initiale ne minimise pas la couverture ; les métaheuristiques le font.
- La reconstruction partielle PyChoco est disponible, mais n'est pas encore un voisinage de la VNS.
- Les budgets temporels ne sont pas préemptifs et les campagnes ne reprennent pas automatiquement.
- Les tests natifs de PyChoco, le visualiseur ROS et le passage à l'échelle sur toutes les instances doivent encore être validés en conditions réelles.
