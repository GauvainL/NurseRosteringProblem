"""VNS générale, avec budget global partagé entre perturbation et VND."""
from random import Random
from .objets import Modele, Solution
from .evaluation import EtatRecherche
from .suivi_recherche import ControleRecherche, StatistiquesRecherche
from .recherche_locale import descente
from .echantillonnage import echantillon_evalue
from .voisinages import familles_voisinages


def vns(solution: Solution, modele: Modele, *, max_iterations: int = 100,
        max_evaluations_locales: int | None = 500, max_tentatives: int = 100,
        taille_bloc: int = 2, graine: int | None = None,
        max_propositions: int | None = None, duree_max: float | None = None,
        statistiques: StatistiquesRecherche | None = None, voisinages_etendus: bool = True,
        ordre_vnd_fixe: bool = False) -> Solution:
    """Retourne le meilleur planning. Le budget global inclut la VND initiale."""
    if max_iterations < 0 or max_tentatives < 1:
        raise ValueError('Budget invalide')
    if max_evaluations_locales is not None and max_evaluations_locales < 0:
        raise ValueError('Budget local négatif')
    familles = familles_voisinages(taille_bloc, etendus=voisinages_etendus)
    controle = ControleRecherche(max_propositions, duree_max, statistiques)
    meilleur = EtatRecherche(solution, modele)
    controle.initialiser(meilleur.cout)
    rng = Random(graine)
    rng_vnd = None if ordre_vnd_fixe else rng
    if max_iterations:
        descente(meilleur, familles, controle, max_evaluations_locales, rng=rng_vnd)
    k = 0
    for _ in range(max_iterations):
        if meilleur.cout == 0 or controle.arrete():
            break
        controle.stats.iterations += 1
        tirage = next(echantillon_evalue(meilleur, rng, controle, max_tentatives,
                                          taille_bloc, k, familles=familles), None)
        if tirage is not None:
            mouvement, _ = tirage
            candidat = meilleur.copie()
            candidat.accepter(mouvement)
            controle.observer(candidat.cout)
            descente(candidat, familles, controle, max_evaluations_locales, rng=rng_vnd)
            if candidat.cout < meilleur.cout:
                meilleur = candidat
                k = 0
                continue
        k = (k + 1) % len(familles)
    controle.terminer(meilleur.cout, 'iterations')
    return meilleur.solution
