"""Mouvements élémentaires sur des plannings faisables (repos = None)."""
from dataclasses import dataclass
from itertools import combinations
from objets import Modele, Solution
from contraintes import est_solution_faisable


@dataclass(frozen=True)
class Changement:
    employe: int
    jour: int
    avant: int | None
    apres: int | None


@dataclass(frozen=True)
class Mouvement:
    changements: tuple[Changement, ...]

    def inverse(self):
        return Mouvement(tuple(Changement(c.employe, c.jour, c.apres, c.avant)
                               for c in self.changements))

    def appliquer(self, solution: Solution, modele: Modele) -> Solution:
        candidate = solution.copie()
        vus = set()
        for c in self.changements:
            if not (0 <= c.employe < len(modele.E) and 0 <= c.jour < modele.h):
                raise IndexError('Coordonnées invalides')
            if c.apres is not None and not 0 <= c.apres < len(modele.P):
                raise IndexError('Poste invalide')
            cle = (c.employe, c.jour)
            if cle in vus or poste(solution, *cle) != c.avant:
                raise ValueError('Mouvement incompatible avec la solution')
            vus.add(cle)
            for p in range(len(modele.P)):
                candidate.x_ejp[p][c.jour][c.employe] = p == c.apres
        return candidate


def poste(solution, e, j):
    return next((p for p, jours in enumerate(solution.x_ejp) if jours[j][e]), None)


def changements_simples(solution, modele):
    for e in range(len(modele.E)):
        for j in modele.J:
            avant = poste(solution, e, j)
            for apres in (None, *range(len(modele.P))):
                if avant != apres:
                    yield Mouvement((Changement(e, j, avant, apres),))


def echanges_jour(solution, modele):
    for j in modele.J:
        for e, f in combinations(range(len(modele.E)), 2):
            a, b = poste(solution, e, j), poste(solution, f, j)
            if a != b:
                yield Mouvement((Changement(e, j, a, b), Changement(f, j, b, a)))


def echanges_bloc(solution, modele, taille=2):
    if taille < 1:
        raise ValueError('Taille de bloc invalide')
    for e, f in combinations(range(len(modele.E)), 2):
        for debut in range(modele.h - taille + 1):
            cs = []
            for j in range(debut, debut + taille):
                a, b = poste(solution, e, j), poste(solution, f, j)
                if a != b:
                    cs.extend((Changement(e, j, a, b), Changement(f, j, b, a)))
            if cs:
                yield Mouvement(tuple(cs))


def voisins_faisables(solution, modele, generateur):
    """Précondition : solution initiale faisable. Ne modifie jamais celle-ci."""
    for mouvement in generateur(solution, modele):
        candidate = mouvement.appliquer(solution, modele)
        if all(est_solution_faisable(candidate, modele, e)
               for e in {c.employe for c in mouvement.changements}):
            yield mouvement, candidate
