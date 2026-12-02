"""Exécution commune : mêmes conditions de départ et contrôles pour les deux méthodes."""
from dataclasses import dataclass
from math import isfinite
from time import perf_counter
from .objets import Modele, Solution
from .contraintes import est_solution_faisable, fonction_objective
from .suivi_recherche import StatistiquesRecherche
from .vns import vns
from .tabou import recherche_tabou
from .hybride import STRATEGIES_HYBRIDES, recherche_hybride


ALGORITHMES = ("vns", "tabou", "hybride")
GROUPES_ALGORITHMES = {"les-deux": ALGORITHMES[:2], "tous": ALGORITHMES}


@dataclass(frozen=True)
class ConfigurationRecherche:
    duree_max: float | None = 10.0
    max_propositions: int | None = None
    max_iterations: int = 1_000_000
    max_evaluations_locales: int = 500
    tentatives_vns: int = 100
    tentatives_tabou: int = 300
    duree_tabou: int = 7
    taille_bloc: int = 2
    voisinages_etendus: bool = True
    ordre_vnd_fixe: bool = False
    strategie_hybride: str = "alternance"
    cycles_hybrides: int = 2

    def __post_init__(self) -> None:
        if self.strategie_hybride not in STRATEGIES_HYBRIDES or type(self.cycles_hybrides) is not int or self.cycles_hybrides < 1:
            raise ValueError("Configuration hybride invalide")
        if self.duree_max is not None and (not isfinite(self.duree_max) or self.duree_max < 0):
            raise ValueError('Durée maximale invalide')
        if self.max_propositions is not None and self.max_propositions < 0:
            raise ValueError('Budget de propositions négatif')
        if min(self.max_iterations, self.max_evaluations_locales) < 0:
            raise ValueError('Budget d’itérations ou d’évaluations négatif')
        if min(self.tentatives_vns, self.tentatives_tabou, self.duree_tabou) < 1 or self.taille_bloc < 2:
            raise ValueError('Paramètres des voisinages ou de la mémoire invalides')


def construire_initiale(modele: Modele, *, duree_max: float | None = None) -> Solution | None:
    # Import différé : l’analyse et les tests sans solveur restent utilisables.
    from .choco import construire_solution_faisable
    return construire_solution_faisable(modele, duree_max=duree_max)


def executer_recherche(initiale: Solution, modele: Modele, algorithme: str,
                       graine: int, config: ConfigurationRecherche) -> tuple[Solution, StatistiquesRecherche, float]:
    """Retourne (solution, statistiques, temps total de recherche hors validation).

    La copie protège la solution commune, même si une future méthode la modifie.
    Le résultat est vérifié indépendamment des caches d’évaluation.
    """
    if algorithme not in ALGORITHMES:
        raise ValueError(f'Algorithme inconnu : {algorithme}')
    if not est_solution_faisable(initiale, modele):
        raise ValueError('Solution initiale infaisable')
    cout_initial = fonction_objective(initiale, modele)
    stats = StatistiquesRecherche()
    params = dict(max_iterations=config.max_iterations, taille_bloc=config.taille_bloc,
                  graine=graine, max_propositions=config.max_propositions,
                  duree_max=config.duree_max, statistiques=stats,
                  voisinages_etendus=config.voisinages_etendus)
    depart = initiale.copie()
    debut = perf_counter()
    if algorithme == 'vns':
        solution = vns(depart, modele, max_evaluations_locales=config.max_evaluations_locales,
                       max_tentatives=config.tentatives_vns, ordre_vnd_fixe=config.ordre_vnd_fixe, **params)
    elif algorithme == 'tabou':
        solution = recherche_tabou(depart, modele, duree_tabou=config.duree_tabou,
                                   max_tentatives=config.tentatives_tabou, **params)
    else:
        solution = recherche_hybride(
            depart, modele, strategie=config.strategie_hybride, cycles=config.cycles_hybrides,
            max_evaluations_locales=config.max_evaluations_locales,
            tentatives_vns=config.tentatives_vns, tentatives_tabou=config.tentatives_tabou,
            duree_tabou=config.duree_tabou, ordre_vnd_fixe=config.ordre_vnd_fixe, **params,
        )
    duree = perf_counter() - debut
    if not est_solution_faisable(solution, modele):
        raise RuntimeError('Solution finale infaisable')
    cout = fonction_objective(solution, modele)
    if cout > cout_initial or (stats.cout_initial, stats.cout_final) != (cout_initial, cout):
        raise RuntimeError('Coûts de recherche incohérents')
    if (not stats.convergence or stats.convergence[0][2] != cout_initial
            or stats.convergence[-1][2] != cout
            or any(t2 < t1 or n2 < n1 or c2 >= c1
                   for (t1,n1,c1),(t2,n2,c2) in zip(stats.convergence, stats.convergence[1:]))):
        raise RuntimeError('Historique de convergence incohérent')
    return solution, stats, duree
