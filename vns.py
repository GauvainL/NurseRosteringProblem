"""VNS générale : perturbation aléatoire, VND, changement de voisinage."""
from random import Random
from objets import Modele, Solution
from contraintes import est_solution_faisable, fonction_objective
from recherche_locale import recherche_locale
from metaheuristiques import voisinages, echantillon_voisins


def vns(solution: Solution, modele: Modele, *, max_iterations: int = 100,
        max_evaluations_locales: int | None = 500, max_tentatives: int = 100,
        taille_bloc: int = 2, graine: int | None = None) -> Solution:
    """Retourne le meilleur planning rencontré, sans modifier l'entrée.

    Une itération correspond à une tentative de perturbation dans N_k,
    suivie d'une VND si un voisin faisable est trouvé. Après amélioration,
    revient à N1 ; sinon passe à N_{k+1}, cycliquement.
    La VND initiale est incluse sauf si max_iterations vaut zéro.
    max_evaluations_locales borne chaque VND (voisins faisables évalués).
    """
    if max_iterations < 0 or max_tentatives < 1:
        raise ValueError('Budget invalide')
    if max_evaluations_locales is not None and max_evaluations_locales < 0:
        raise ValueError('Budget local négatif')
    familles = voisinages(taille_bloc)
    if not est_solution_faisable(solution, modele):
        raise ValueError('Solution initiale infaisable')
    meilleur = solution.copie()
    if max_iterations == 0:
        return meilleur
    rng = Random(graine)
    meilleur = recherche_locale(meilleur, modele, familles, max_evaluations_locales)
    cout = fonction_objective(meilleur, modele)
    k = 0
    for _ in range(max_iterations):
        if cout == 0:
            break
        tirage = next(echantillon_voisins(meilleur, modele, rng, max_tentatives,
                                          taille_bloc, k), None)
        if tirage is not None:
            _, perturbe = tirage
            candidat = recherche_locale(perturbe, modele, familles, max_evaluations_locales)
            valeur = fonction_objective(candidat, modele)
            if valeur < cout:
                meilleur, cout = candidat, valeur
                k = 0
                continue
        k = (k + 1) % len(familles)
    return meilleur
