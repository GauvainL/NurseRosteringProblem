"""Descente à voisinages variables, avec budget d'évaluations optionnel."""
from contraintes import est_solution_faisable, fonction_objective
from voisinages import changements_simples, echanges_jour, echanges_bloc, voisins_faisables

VOISINAGES = (changements_simples, echanges_jour, echanges_bloc)


def recherche_locale(solution, modele, voisinages=VOISINAGES, max_evaluations=None):
    """Première amélioration stricte ; retourne une copie du meilleur planning.

    Le budget compte les voisins faisables évalués, pas les candidats rejetés.
    Sans budget, termine sur un optimum local pour les voisinages fournis.
    """
    if not est_solution_faisable(solution, modele):
        raise ValueError('Solution initiale infaisable')
    if max_evaluations is not None and max_evaluations < 0:
        raise ValueError('Budget négatif')
    courant = solution.copie()
    cout = fonction_objective(courant, modele)
    k = evaluations = 0
    while k < len(voisinages):
        if max_evaluations is not None and evaluations >= max_evaluations:
            break
        for _, candidate in voisins_faisables(courant, modele, voisinages[k]):
            if max_evaluations is not None and evaluations >= max_evaluations:
                return courant
            evaluations += 1
            valeur = fonction_objective(candidate, modele)
            if valeur < cout:
                courant, cout = candidate, valeur
                k = 0
                break
        else:
            k += 1
    return courant
