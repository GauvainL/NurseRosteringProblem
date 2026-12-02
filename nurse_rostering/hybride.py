"""Composition séquentielle des métaheuristiques avec un budget global."""

from random import Random

from .contraintes import est_solution_faisable, fonction_objective
from .objets import Modele, Solution
from .suivi_recherche import ControleRecherche, StatistiquesRecherche
from .tabou import recherche_tabou
from .vns import vns

STRATEGIES_HYBRIDES = ('vns-tabou', 'tabou-vns', 'alternance')


def _part(budget: int | None, phases: int) -> int | None:
    """Part entière arrondie vers le haut : aucun reliquat n'est perdu."""
    return None if budget is None else (max(0, budget) + phases - 1) // phases


def recherche_hybride(
    solution: Solution,
    modele: Modele,
    *,
    strategie: str = 'alternance',
    cycles: int = 2,
    max_iterations: int = 100,
    max_propositions: int | None = None,
    duree_max: float | None = None,
    graine: int | None = None,
    max_evaluations_locales: int | None = 500,
    tentatives_vns: int = 100,
    tentatives_tabou: int = 300,
    duree_tabou: int = 7,
    taille_bloc: int = 2,
    voisinages_etendus: bool = True,
    ordre_vnd_fixe: bool = False,
    statistiques: StatistiquesRecherche | None = None,
) -> Solution:
    """Chaque phase repart du meilleur planning de la phase précédente.

    Les budgets de temps, propositions et itérations sont globaux. Le reliquat
    d'une phase est réparti entre les suivantes. Le délai reste coopératif.
    Les états internes (mémoire tabou, indice VNS) sont réinitialisés à chaque
    phase. Les sous-graines sont déterministes pour une graine donnée.
    """
    if strategie not in STRATEGIES_HYBRIDES:
        raise ValueError('Stratégie hybride inconnue')
    if type(cycles) is not int or cycles < 1:
        raise ValueError('Nombre de cycles hybrides invalide')
    if type(max_iterations) is not int or max_iterations < 0:
        raise ValueError('Budget d’itérations invalide')
    if max_evaluations_locales is not None and max_evaluations_locales < 0:
        raise ValueError('Budget local négatif')
    if min(tentatives_vns, tentatives_tabou, duree_tabou) < 1 or taille_bloc < 2:
        raise ValueError('Paramètres des voisinages ou de la mémoire invalides')

    controle = ControleRecherche(max_propositions, duree_max, statistiques)
    if not est_solution_faisable(solution, modele):
        raise ValueError('Solution initiale infaisable')
    meilleur = solution.copie()
    stats = controle.stats
    controle.initialiser(fonction_objective(meilleur, modele))
    rng = Random(graine)
    if strategie == 'tabou-vns':
        phases = ('tabou', 'vns')
    else:
        phases = ('vns', 'tabou') * (cycles if strategie == 'alternance' else 1)

    for i, algo in enumerate(phases):
        if stats.cout_final == 0 or controle.arrete() or stats.iterations >= max_iterations:
            break
        restantes = len(phases) - i
        limite_iterations = _part(max_iterations - stats.iterations, restantes)
        limite_propositions = _part(
            None if max_propositions is None else max_propositions - stats.propositions,
            restantes,
        )
        sous_stats = StatistiquesRecherche()
        params = dict(
            max_iterations=limite_iterations,
            max_propositions=limite_propositions,
            graine=rng.getrandbits(64),
            taille_bloc=taille_bloc,
            voisinages_etendus=voisinages_etendus,
            statistiques=sous_stats,
        )
        # L'horloge globale inclut aussi l'orchestration et les copies.
        debut_phase = controle.temps()
        if duree_max is not None and debut_phase >= duree_max:
            break
        params['duree_max'] = (None if duree_max is None else
                               (duree_max - debut_phase) / restantes)
        if algo == 'vns':
            candidat = vns(
                meilleur, modele, max_evaluations_locales=max_evaluations_locales,
                max_tentatives=tentatives_vns, ordre_vnd_fixe=ordre_vnd_fixe, **params,
            )
        else:
            candidat = recherche_tabou(
                meilleur, modele, duree_tabou=duree_tabou,
                max_tentatives=tentatives_tabou, **params,
            )
        if sous_stats.cout_initial != stats.cout_final or sous_stats.cout_final > stats.cout_final:
            raise RuntimeError('Coûts de phase hybride incohérents')
        # Les compteurs de chaque phase repartent à zéro. Ne conserver que les
        # nouveaux records, en les ramenant sur les axes globaux.
        offset = stats.propositions
        for t, n, cout in sous_stats.convergence:
            if cout < stats.cout_final:
                stats.convergence.append((debut_phase + t, offset + n, cout))
                stats.cout_final = cout
        if stats.cout_final != sous_stats.cout_final:
            raise RuntimeError('Convergence de phase hybride incohérente')
        for champ in ('propositions', 'evaluations_faisables', 'rejets_infaisables',
                      'nuls_ou_doublons', 'iterations'):
            setattr(stats, champ, getattr(stats, champ) + getattr(sous_stats, champ))
        meilleur = candidat

    controle.terminer(stats.cout_final,
                       'iterations' if stats.iterations >= max_iterations else 'phases')
    return meilleur
