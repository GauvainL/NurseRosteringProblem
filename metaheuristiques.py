"""Outils partagés par la VNS et la recherche tabou."""
from random import Random
from objets import Modele, Solution
from contraintes import est_solution_faisable
from voisinages import (Changement, Mouvement, poste, changements_simples,
                         echanges_jour, echanges_bloc)
from itertools import combinations
from functools import partial


def echanges_jours_employe(solution: Solution, modele: Modele):
    """N4 : échange deux jours d'un même employé (temps de travail inchangé)."""
    for e in range(len(modele.E)):
        for j, k in combinations(modele.J, 2):
            a, b = poste(solution, e, j), poste(solution, e, k)
            if a != b:
                yield Mouvement((Changement(e, j, a, b), Changement(e, k, b, a)))


def voisinages(taille_bloc: int = 2):
    if taille_bloc < 2:
        raise ValueError('La taille de bloc doit être au moins 2')
    return (changements_simples, echanges_jour,
            partial(echanges_bloc, taille=taille_bloc), echanges_jours_employe)


def mouvement_aleatoire(solution: Solution, modele: Modele, k: int,
                        rng: Random, taille_bloc: int = 2) -> Mouvement | None:
    """Tire une proposition (éventuellement vide) dans N1, N2, N3 ou N4.

    k est indexé à partir de zéro. Aucun voisinage complet n'est matérialisé.
    Les contraintes dures sont vérifiées séparément.
    """
    n, h, p = len(modele.E), modele.h, len(modele.P)
    if k not in range(4) or taille_bloc < 2:
        raise ValueError('Voisinage ou taille de bloc invalide')
    if not n or not h or not p:
        return None
    if k == 0:
        e, j = rng.randrange(n), rng.randrange(h)
        a = poste(solution, e, j)
        b = rng.choice([v for v in (None, *range(p)) if v != a])
        return Mouvement((Changement(e, j, a, b),))
    if k == 3:
        if h < 2:
            return None
        e = rng.randrange(n)
        j, l = sorted(rng.sample(range(h), 2))
        a, b = poste(solution, e, j), poste(solution, e, l)
        return (Mouvement((Changement(e, j, a, b), Changement(e, l, b, a)))
                if a != b else None)
    taille = 1 if k == 1 else taille_bloc
    if n < 2 or taille > h:
        return None
    e, f = sorted(rng.sample(range(n), 2))
    debut = rng.randrange(h - taille + 1)
    changements = []
    for j in range(debut, debut + taille):
        a, b = poste(solution, e, j), poste(solution, f, j)
        if a != b:
            changements.extend((Changement(e, j, a, b), Changement(f, j, b, a)))
    return Mouvement(tuple(changements)) if changements else None


def candidat_faisable(solution: Solution, modele: Modele,
                      mouvement: Mouvement) -> Solution | None:
    """Précondition : solution faisable. Vérifie uniquement les employés touchés."""
    candidat = mouvement.appliquer(solution, modele)
    if all(est_solution_faisable(candidat, modele, e)
           for e in {c.employe for c in mouvement.changements}):
        return candidat
    return None


def echantillon_voisins(solution: Solution, modele: Modele, rng: Random,
                        max_tentatives: int, taille_bloc: int = 2,
                        k: int | None = None):
    """Voisins faisables distincts tirés avec un nombre borné de propositions.

    k=None mélange les quatre familles. Une absence de résultat ne prouve pas
    l'absence de voisin faisable. Les doublons et rejets consomment une tentative.
    """
    vus = set()
    for _ in range(max_tentatives):
        m = mouvement_aleatoire(solution, modele, rng.randrange(4) if k is None else k,
                                rng, taille_bloc)
        if m is None:
            continue
        cle = frozenset(m.changements)
        if cle in vus:
            continue
        vus.add(cle)
        candidat = candidat_faisable(solution, modele, m)
        if candidat is not None:
            yield m, candidat


def echantillon_evalue(etat, rng, controle, max_tentatives, taille_bloc=2, k=None):
    """Version incrémentale : produit (mouvement, coût), sans copier le planning.

    Chaque tirage compte, même s'il est vide, dupliqué ou infaisable.
    L'état ne doit pas être modifié pendant la consommation du générateur.
    """
    vus = set()
    for _ in range(max_tentatives):
        if not controle.proposer():
            return
        m = mouvement_aleatoire(etat.solution, etat.modele,
                                rng.randrange(4) if k is None else k, rng, taille_bloc)
        cle = frozenset(m.changements) if m is not None else None
        if not cle or cle in vus:
            controle.stats.nuls_ou_doublons += 1
            continue
        vus.add(cle)
        cout = controle.evaluer(etat, m)
        if cout is not None:
            yield m, cout
