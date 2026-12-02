"""VNS générale, avec budget global partagé entre perturbation et VND."""
from random import Random
from objets import Modele, Solution
from evaluation import EtatRecherche
from suivi_recherche import ControleRecherche
from recherche_locale import _descente
from metaheuristiques import voisinages, echantillon_evalue


def vns(solution: Solution, modele: Modele, *, max_iterations: int = 100,
        max_evaluations_locales: int | None = 500, max_tentatives: int = 100,
        taille_bloc: int = 2, graine: int | None = None,
        max_propositions: int | None = None, duree_max: float | None = None,
        statistiques=None) -> Solution:
    """Retourne le meilleur planning. Le budget global inclut la VND initiale."""
    if max_iterations < 0 or max_tentatives < 1:
        raise ValueError('Budget invalide')
    if max_evaluations_locales is not None and max_evaluations_locales < 0:
        raise ValueError('Budget local négatif')
    familles = voisinages(taille_bloc)
    controle = ControleRecherche(max_propositions, duree_max, statistiques)
    meilleur = EtatRecherche(solution, modele)
    controle.initialiser(meilleur.cout)
    rng = Random(graine)
    if max_iterations:
        _descente(meilleur, familles, controle, max_evaluations_locales)
    k = 0
    for _ in range(max_iterations):
        if meilleur.cout == 0 or controle.arrete():
            break
        controle.stats.iterations += 1
        tirage = next(echantillon_evalue(meilleur, rng, controle, max_tentatives,
                                          taille_bloc, k), None)
        if tirage is not None:
            mouvement, _ = tirage
            candidat = meilleur.copie()
            candidat.accepter(mouvement)
            controle.observer(candidat.cout)
            _descente(candidat, familles, controle, max_evaluations_locales)
            if candidat.cout < meilleur.cout:
                meilleur = candidat
                k = 0
                continue
        k = (k + 1) % len(familles)
    controle.terminer(meilleur.cout, 'iterations')
    return meilleur.solution
