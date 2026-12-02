"""Recherche tabou à mémoire d'attributs et critère d'aspiration."""
from random import Random
from objets import Modele, Solution
from contraintes import est_solution_faisable, fonction_objective
from voisinages import Mouvement
from metaheuristiques import voisinages, echantillon_voisins

Attribut = tuple[int, int, int | None]  # (employé, jour, poste à rétablir)


def est_tabou(mouvement: Mouvement, memoire: dict[Attribut, int], iteration: int) -> bool:
    """Un mouvement est tabou s'il rétablit au moins un attribut interdit."""
    return any(memoire.get((c.employe, c.jour, c.apres), 0) > iteration
               for c in mouvement.changements)


def memoriser(mouvement: Mouvement, memoire: dict[Attribut, int],
              iteration: int, duree: int) -> None:
    """Interdit le retour aux anciennes affectations durant les duree tours suivants."""
    for c in mouvement.changements:
        memoire[c.employe, c.jour, c.avant] = iteration + duree + 1


def admissible(mouvement: Mouvement, memoire: dict[Attribut, int], iteration: int,
               cout: int, meilleur_cout: int) -> bool:
    """Aspiration : autoriser un mouvement tabou s'il bat le record global."""
    return cout < meilleur_cout or not est_tabou(mouvement, memoire, iteration)


def recherche_tabou(solution: Solution, modele: Modele, *, max_iterations: int = 100,
                    duree_tabou: int = 7, max_tentatives: int = 300,
                    taille_bloc: int = 2, graine: int | None = None) -> Solution:
    """Choisit le meilleur voisin admissible de chaque échantillon.

    Accepte aussi des mouvements dégradants. Conserve séparément le record.
    Si aucun voisin admissible n'est échantillonné, le tour est consommé
    sans déplacement, laissant expirer les interdictions.
    """
    if max_iterations < 0 or duree_tabou < 1 or max_tentatives < 1:
        raise ValueError('Budget ou durée tabou invalide')
    voisinages(taille_bloc)  # validation commune
    if not est_solution_faisable(solution, modele):
        raise ValueError('Solution initiale infaisable')
    rng = Random(graine)
    courant = solution.copie()
    meilleur = courant
    meilleur_cout = fonction_objective(courant, modele)
    memoire: dict[Attribut, int] = {}
    for iteration in range(max_iterations):
        if meilleur_cout == 0:
            break
        memoire = {a: fin for a, fin in memoire.items() if fin > iteration}
        choix = None
        for m, candidat in echantillon_voisins(courant, modele, rng, max_tentatives,
                                                taille_bloc):
            cout = fonction_objective(candidat, modele)
            if admissible(m, memoire, iteration, cout, meilleur_cout):
                if choix is None or cout < choix[0]:
                    choix = (cout, m, candidat)
        if choix is None:
            continue
        cout, m, courant = choix
        memoriser(m, memoire, iteration, duree_tabou)
        if cout < meilleur_cout:
            meilleur, meilleur_cout = courant, cout
    return meilleur
