"""Recherche tabou à mémoire d'attributs et critère d'aspiration."""
from random import Random
from .objets import Modele, Solution
from .evaluation import EtatRecherche
from .suivi_recherche import ControleRecherche, StatistiquesRecherche
from .voisinages import Mouvement, familles_voisinages
from .echantillonnage import echantillon_evalue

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
                    taille_bloc: int = 2, graine: int | None = None,
                    max_propositions: int | None = None, duree_max: float | None = None,
                    statistiques: StatistiquesRecherche | None = None, voisinages_etendus: bool = True) -> Solution:
    """Meilleur voisin admissible, sans copie pour chaque proposition."""
    if max_iterations < 0 or duree_tabou < 1 or max_tentatives < 1:
        raise ValueError('Budget ou durée tabou invalide')
    familles = familles_voisinages(taille_bloc, etendus=voisinages_etendus)
    controle = ControleRecherche(max_propositions, duree_max, statistiques)
    rng = Random(graine)
    courant = EtatRecherche(solution, modele)
    meilleur = courant.solution.copie()
    meilleur_cout = courant.cout
    controle.initialiser(meilleur_cout)
    memoire: dict[Attribut, int] = {}
    for iteration in range(max_iterations):
        if meilleur_cout == 0 or controle.arrete():
            break
        controle.stats.iterations += 1
        memoire = {a: fin for a, fin in memoire.items() if fin > iteration}
        choix = None
        for m, cout in echantillon_evalue(courant, rng, controle, max_tentatives, taille_bloc, familles=familles):
            if admissible(m, memoire, iteration, cout, meilleur_cout):
                if choix is None or cout < choix[0]:
                    choix = (cout, m)
        if choix is None:
            continue
        cout, m = choix
        courant.accepter(m)
        memoriser(m, memoire, iteration, duree_tabou)
        if cout < meilleur_cout:
            meilleur, meilleur_cout = courant.solution.copie(), cout
            controle.observer(cout)
    controle.terminer(meilleur_cout, 'iterations')
    return meilleur
