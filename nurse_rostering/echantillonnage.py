"""Échantillonnage et évaluation partagés par les métaheuristiques."""
from collections.abc import Iterator
from random import Random

from .evaluation import EtatRecherche
from .objets import Modele, Solution
from .suivi_recherche import ControleRecherche
from .voisinages import (
    FamilleVoisinage,
    Mouvement,
    candidat_faisable,
    familles_voisinages,
)


def _tirages_distincts(
    solution: Solution,
    modele: Modele,
    rng: Random,
    max_tentatives: int,
    familles: tuple[FamilleVoisinage, ...],
    k: int | None = None,
    controle: ControleRecherche | None = None,
) -> Iterator[Mouvement]:
    """Un seul chemin de génération, avec ou sans comptabilisation du budget."""
    if max_tentatives < 0 or not familles or (k is not None and not 0 <= k < len(familles)):
        raise ValueError('Échantillonnage invalide')
    vus = set()
    for _ in range(max_tentatives):
        if controle is not None and not controle.proposer():
            return
        famille = familles[rng.randrange(len(familles)) if k is None else k]
        mouvement = famille.tirer(solution, modele, rng)
        cle = frozenset(mouvement.changements) if mouvement is not None else None
        if not cle or cle in vus:
            if controle is not None:
                controle.stats.nuls_ou_doublons += 1
            continue
        vus.add(cle)
        yield mouvement


def echantillon_voisins(solution: Solution, modele: Modele, rng: Random,
                        max_tentatives: int, taille_bloc: int = 2,
                        k: int | None = None, *, etendus: bool = True) -> Iterator[tuple[Mouvement, Solution]]:
    """Évaluation de référence : retourne des copies faisables distinctes."""
    for m in _tirages_distincts(solution, modele, rng, max_tentatives,
                                familles_voisinages(taille_bloc, etendus=etendus), k):
        candidat = candidat_faisable(solution, modele, m)
        if candidat is not None:
            yield m, candidat


def echantillon_evalue(etat: EtatRecherche, rng: Random, controle: ControleRecherche,
                       max_tentatives: int, taille_bloc: int = 2, k: int | None = None,
                       *, familles: tuple[FamilleVoisinage, ...] | None = None
                       ) -> Iterator[tuple[Mouvement, int]]:
    """Chaque tirage consomme une proposition, même nul, dupliqué ou infaisable."""
    if familles is None:
        familles = familles_voisinages(taille_bloc)
    for m in _tirages_distincts(etat.solution, etat.modele, rng, max_tentatives,
                                familles, k, controle):
        cout = controle.evaluer(etat, m)
        if cout is not None:
            yield m, cout
