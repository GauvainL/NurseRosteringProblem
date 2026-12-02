# Nurse Rostering Problem

Projet de planification du personnel infirmier. Le [sujet](sujet.pdf) demande de
construire un planning faisable et de minimiser les pénalités de préférences et de
couverture à l'aide de la VNS et de la recherche tabou. Une méthode hybride les
combine ; elle constitue une extension facultative.

## Installation

Depuis la racine du dépôt, avec **Python 3.12 64 bits** (recommandé pour PyChoco 0.4.0) :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

Sous Linux, activer l'environnement avec `source .venv/bin/activate`. Les dépendances
PyChoco et Matplotlib sont installées par défaut. Si un environnement existe déjà,
il suffit de l'activer et de lancer la dernière commande.

## Utilisation

Une seule interface, trois sous-commandes. `python main.py` et
`python -m nurse_rostering` sont des points d'entrée équivalents à `nrp`.

```bash
# Résoudre Instance1 avec l'hybride (10 secondes par défaut, graine 42)
nrp resoudre 1
# Comparer les trois méthodes, 5 graines par instance
nrp comparer 1-10 -t 30 -o Resultats/pilote --graphiques
# Analyser une campagne existante
nrp analyser Resultats/pilote --graphiques
```

Une sélection d'instances accepte un numéro, une plage inclusive (`1-10`),
plusieurs numéros (`1 4 8`), une liste (`1,4,8-10`), un chemin `.txt` ou `toutes`
(les 24 instances). Les graines acceptent aussi les numéros et plages.

### Paramètres utiles

| Option | Rôle |
| --- | --- |
| `-a`, `--algorithme` | `vns`, `tabou`, `hybride`, `tous` ou liste séparée par virgules |
| `-t`, `--duree` | Secondes par recherche (10 par défaut sans `-p`) |
| `-p`, `--propositions` | Nombre maximal de propositions par recherche |
| `-g`, `--graines` | Graines (42 pour `resoudre`, 0-4 pour `comparer`) |
| `-o`, `--sortie` | Nouveau dossier de résultats (horodaté par défaut) |
| `--duree-initialisation` | Limite de construction par instance (60 s par défaut) |
| `--graphiques` | Produire les graphiques en plus de la synthèse CSV |
| `--sans-ros` | Ne pas exporter les plannings, utile pour des essais préliminaires |

Si les deux budgets sont indiqués, la recherche s'arrête au premier atteint.
Les limites temporelles sont coopératives. Pour afficher l'aide : `nrp --help`
ou `nrp comparer --help`.

### Campagne pour le rapport

```bash
# Validation rapide
nrp comparer 1-3 -g 0-2 -t 5 -o Resultats/validation --graphiques
# Comparaison des méthodes demandées par le sujet, sur 24 instances
nrp comparer toutes -a vns,tabou -g 0-4 -t 30 -o Resultats/rapport --graphiques
# Comparaison avec l'extension hybride, mêmes budgets par recherche
nrp comparer toutes -t 30 -g 0-4 -o Resultats/hybride --graphiques
```

La deuxième commande lance 240 recherches, soit un budget nominal cumulé de 2 h
(hors initialisations et opérations annexes). La troisième en lance 360 (3 h).
Ce sont des exemples de protocole ; adapter les durées aux moyens disponibles.

La campagne construit **une solution initiale par instance**, commune aux graines
et méthodes. Elle exécute les recherches séquentiellement, avec rotation de l'ordre
des méthodes. L'hybride répartit son budget entre ses phases ; il ne reçoit pas
un budget supplémentaire. Le budget de propositions rend les recherches
reproductibles à initiale et paramètres identiques. Comparer à temps égal pour
mesurer les performances en pratique. Ne pas sélectionner uniquement les graines
favorables pour la comparaison scientifique.

## Résultats

Chaque campagne possède son propre dossier. L'analyse statistique est automatique.
Les campagnes interrompues ne reprennent pas automatiquement ; les résultats déjà
écrits restent exploitables par `nrp analyser`.

| Fichier ou dossier | Contenu |
| --- | --- |
| `configuration.json` | Paramètres effectifs, graines, instances et environnement |
| `resultats.csv` | Coûts, temps, propositions, statut et chemin de chaque solution |
| `convergence.csv` | Meilleurs coûts observés au fil de la recherche |
| `solutions/` | Plannings `.ros`, sauf si `--sans-ros` |
| `analyse/synthese.csv` | Moyenne, médiane, min/max, écart-type, meilleure graine et solution par instance/méthode |
| `analyse/comparaisons_appariees.csv` | Comparaisons deux à deux sur même instance, initiale et graine |
| `analyse/bilan.txt` | Succès, échecs, paires complètes, victoires et égalités |
| `analyse/*.png` | Amélioration relative et convergence (avec `--graphiques`) |

Les comparaisons excluent les exécutions échouées ou non enregistrées. Les coûts
bruts ne sont pas agrégés entre instances de tailles différentes. Les meilleurs
résultats observés ne démontrent pas l'optimalité. Le visualiseur fourni avec le
sujet utilise les `.ros`, dont le chemin d'instance est relatif au fichier solution
quand c'est possible. Sous Windows, si l'instance et la solution sont sur des lecteurs
différents, un chemin absolu est utilisé ; il faudra le mettre à jour si les fichiers
sont déplacés.
Les données brutes des anciennes campagnes restent analysables ; les colonnes
et le contenu des CSV d'analyse ont été unifiés.

## Organisation du code

```text
NurseRosteringProblem/
├── Instances/                  # données texte et XML
├── Resultats/                  # résultats locaux, ignorés par Git
├── nurse_rostering/
│   ├── objets.py                # modèle et planning
│   ├── lecture_ecriture.py       # lecture et export ROS
│   ├── contraintes.py           # contraintes dures et coût de référence
│   ├── choco.py                 # construction (et réparation) par employé
│   ├── voisinages.py            # six familles de mouvements
│   ├── evaluation.py            # évaluation différentielle
│   ├── echantillonnage.py        # échantillonnage des mouvements
│   ├── suivi_recherche.py        # budgets et convergence
│   ├── recherche_locale.py       # VND
│   ├── vns.py                   # VNS
│   ├── tabou.py                 # recherche tabou
│   ├── hybride.py               # composition à budget partagé
│   ├── execution.py             # exécution et vérification finale
│   ├── experimentations.py       # campagnes et résultats bruts
│   ├── analyse_resultats.py      # synthèses et graphiques
│   └── cli.py                   # interface utilisateur unique
├── tests/
├── main.py
├── pyproject.toml
└── sujet.pdf
```

### Fonctions principales demandées

| Fonction | Module |
| --- | --- |
| `lire_donnees` | `lecture_ecriture.py` |
| `construire_solution_faisable` | `choco.py` |
| `fonction_objective`, `est_solution_faisable` | `contraintes.py` |
| `sauvegarder_solution_ros` | `lecture_ecriture.py` |
| `vns`, `recherche_tabou`, `recherche_hybride` | `vns.py`, `tabou.py`, `hybride.py` |

Une solution stocke `affectations[employe][jour]`, un indice de poste ou `None`
(repos). PyChoco construit un modèle entier par employé. Les contraintes dures
sont individuelles ; la couverture est souple. Les mouvements ne vérifient que
les employés touchés et mettent à jour le coût différentiellement. Une
vérification indépendante du coût et de la faisabilité précède l'export.

Les six voisinages sont : changement simple, échange entre employés, échange de
blocs entre employés, échange de jours d'un employé, ajout/retrait de bloc et
échange de blocs d'un employé. L'hybride utilise par défaut deux alternances
VNS/tabou et renouvelle les états internes à chaque phase.

Les hyperparamètres ne sont plus exposés par des fichiers de configuration ou
une CLI avancée. Ils sont définis dans `ConfigurationRecherche` (`execution.py`),
utilisable aussi depuis Python pour des expériences spécifiques. Le manifeste
`configuration.json` conserve les réglages réellement utilisés ; ce n'est pas
un fichier à éditer pour lancer une recherche.

## Tests et limites

```bash
python -m unittest discover -v
# Contrôle statique facultatif
python -m pip install -e ".[dev]"
ruff check .
```

GitHub Actions prévoit les tests sous Windows et Linux avec PyChoco et Matplotlib.
Les tests de référence vérifient le modèle et les coûts indépendamment des caches ;
les tests natifs sont ignorés sans PyChoco. La validation en conditions réelles sur
les 24 instances et la compatibilité avec le visualiseur restent à vérifier.
