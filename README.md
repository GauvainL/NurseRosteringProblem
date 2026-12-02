# Nurse Rostering Problem

Projet de résolution du problème de planification du personnel infirmier (sujet dans
[`sujet.pdf`](sujet.pdf)). Le moteur construit un planning faisable à l'aide de
PyChoco, puis minimise les pénalités de préférences et de couverture avec deux
métaheuristiques : **Variable Neighborhood Search (VNS)** et **recherche tabou**.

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

## Résoudre une instance

```bash
python main.py Instances/Instance1.txt --duree-initialisation 60 --duree 5
```

Le programme construit une solution initiale commune, puis lance chaque algorithme
avec cinq secondes de recherche. Le délai de construction initiale est partagé
par les sous-modèles individuels. Les limites de temps sont coopératives.

```bash
# Une seule méthode, avec un budget de propositions reproductible
python main.py Instances/Instance1.txt --algorithme vns --propositions 10000 --graine 42

# Autre point d'entrée, sans changement des arguments
python -m nurse_rostering Instances/Instance1.txt --duree 5
```

Après installation, `nrp`, `nrp-experimentations` et `nrp-analyse` donnent accès aux
mêmes interfaces que les trois scripts en racine. Consulter `--help` pour les options.

## Métaheuristique hybride

L'hybride transmet le meilleur planning de chaque phase à la suivante. Trois
stratégies sont disponibles : `vns-tabou`, `tabou-vns` et `alternance` (par défaut,
deux couples VNS/tabou, réglables par `--cycles-hybrides`). Les budgets de temps,
propositions et itérations sont partagés entre les phases, et le reliquat est
redistribué. Les états internes et les sous-graines sont renouvelés à chaque phase.

```bash
python main.py Instances/Instance1.txt --algorithme hybride --duree 30 --strategie-hybride vns-tabou
python main.py Instances/Instance1.txt --algorithme hybride --propositions 10000 --graine 42 --cycles-hybrides 3
python experimentations.py --instances 1 2 3 --algorithme tous --duree 10 --sortie Resultats/comparaison_hybride
python analyse_resultats.py Resultats/comparaison_hybride --graphiques
```

`les-deux` conserve son comportement historique (comparaison indépendante VNS et
tabou). `tous` ajoute l'hybride, avec le même budget par méthode. L'analyse conserve
le CSV VNS/tabou et produit `comparaisons_hybrides.csv` pour les paires réussies
hybride/VNS et hybride/tabou. La convergence est cumulée sur toutes les phases.
Les budgets temporels demeurent coopératifs. Une phase n'est pas reprise avec son
ancien état interne ; multiplier les cycles peut donc pénaliser l'intensification.

## Expérimentations

```bash
python experimentations.py --instances 1 2 3 --graines 0 1 2 --duree-initialisation 60 --duree 5 --sortie Resultats/pilote
python analyse_resultats.py Resultats/pilote --graphiques
```

Sans `--instances`, les 24 instances sont sélectionnées. Un dossier de campagne doit
être nouveau ; les résultats sont écrits progressivement et une campagne interrompue
n'est pas automatiquement reprise. Les fichiers générés sous `Resultats/` sont ignorés
par Git. Les instances et le sujet restent suivis à leurs emplacements d'origine.

| Sortie | Contenu |
| --- | --- |
| `configuration.json` | Paramètres, environnement, graines et révision Git |
| `resultats.csv` | Coûts, durées, compteurs, motifs d'arrêt et erreurs |
| `convergence.csv` | Meilleurs coûts observés au fil de la recherche |
| `solutions/` | Plannings ROS exportés, sauf `--sans-ros` |
| `analyse/` | Synthèses, comparaisons appariées, graphiques facultatifs |

Pour comparer les méthodes, réutiliser la même solution initiale, les mêmes graines
et des budgets temporels identiques. Les propositions ne coûtent pas toutes autant.
Pour une étude d'ablation, utiliser `--voisinages-classiques` (quatre voisinages) ou
`--ordre-vnd-fixe` (ordre de parcours déterministe). Les six voisinages sont activés
par défaut pour la VNS et la recherche tabou. Les paires incomplètes sont exclues des
comparaisons. Ne pas agréger les coûts bruts de différentes instances.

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
│   ├── main.py                  # CLI unitaire
│   ├── experimentations.py       # CLI de campagne
│   └── analyse_resultats.py      # synthèses et figures
├── tests/                      # tests unitaires et d'intégration
├── main.py                     # point d'entrée historique
├── experimentations.py         # point d'entrée historique
├── analyse_resultats.py         # point d'entrée historique
├── .github/workflows/ci.yml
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
