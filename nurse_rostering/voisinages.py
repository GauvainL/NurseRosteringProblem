"""Mouvements sur les affectations [employé][jour], repos = None.

Chaque famille possède une génération exhaustive et un tirage aléatoire
reposant sur la même construction de mouvement. Une proposition nulle est
visible pour le moteur de recherche, mais masquée par les générateurs publics.
"""
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from itertools import combinations
from random import Random

from .contraintes import contraintes_employe
from .objets import Affectation, Modele, Solution

Coordonnee = tuple[int, int]
ParametreAxe = int | tuple[int, int]


@dataclass(frozen=True, slots=True)
class Changement:
    employe: int
    jour: int
    avant: Affectation
    apres: Affectation


@dataclass(frozen=True, slots=True)
class Mouvement:
    changements: tuple[Changement, ...]

    def inverse(self) -> 'Mouvement':
        return Mouvement(tuple(Changement(c.employe, c.jour, c.apres, c.avant)
                               for c in self.changements))

    def verifier(self, solution: Solution, modele: Modele) -> set[int]:
        """Précondition : planning structurellement valide. Retourne les employés touchés."""
        vus = set()
        touches = set()
        for c in self.changements:
            if (type(c.employe) is not int or type(c.jour) is not int
                    or not 0 <= c.employe < len(modele.E) or not 0 <= c.jour < modele.h):
                raise IndexError('Coordonnées invalides')
            for p in (c.avant, c.apres):
                if p is not None and (type(p) is not int or not 0 <= p < len(modele.P)):
                    raise IndexError('Poste invalide')
            cle = c.employe, c.jour
            if cle in vus or poste(solution, *cle) != c.avant:
                raise ValueError('Mouvement incompatible avec la solution')
            if c.avant == c.apres:
                raise ValueError('Changement nul')
            vus.add(cle)
            touches.add(c.employe)
        if not vus:
            raise ValueError('Mouvement vide')
        return touches

    def appliquer(self, solution: Solution, modele: Modele) -> Solution:
        self.verifier(solution, modele)
        candidate = solution.copie()
        for c in self.changements:
            candidate.affectations[c.employe][c.jour] = c.apres
        return candidate


GenerateurVoisinage = Callable[[Solution, Modele], Iterator[Mouvement]]


def poste(solution: Solution, e: int, j: int) -> Affectation:
    return solution.affectations[e][j]


@dataclass(frozen=True, slots=True)
class _Axe:
    """Un indice ou un couple distinct, sans matérialiser tous les couples."""
    taille: int
    paire: bool = False

    def valeurs(self, rng: Random | None) -> Iterator[ParametreAxe]:
        indices = range(self.taille)
        if rng is not None:
            indices = list(indices)
            rng.shuffle(indices)
        if self.paire:
            for a, b in combinations(indices, 2):
                yield min(a, b), max(a, b)
        else:
            yield from indices

    def possible(self) -> bool:
        return self.taille >= (2 if self.paire else 1)

    def tirer(self, rng: Random) -> ParametreAxe:
        if self.paire:
            return tuple(sorted(rng.sample(range(self.taille), 2)))
        return rng.randrange(self.taille)


def _produit(
    axes: tuple[_Axe, ...],
    rng: Random | None,
    prefixe: tuple[ParametreAxe, ...] = (),
) -> Iterator[tuple[ParametreAxe, ...]]:
    """Produit paresseux, y compris pour les axes de couples."""
    if not axes:
        yield prefixe
        return
    for valeur in axes[0].valeurs(rng):
        yield from _produit(axes[1:], rng, (*prefixe, valeur))


def _mouvement(
    solution: Solution, affectations: Iterable[tuple[int, int, Affectation]]
) -> Mouvement | None:
    changements = tuple(Changement(e, j, poste(solution, e, j), p)
                         for e, j, p in affectations if poste(solution, e, j) != p)
    return Mouvement(changements) if changements else None


def _echanger(
    solution: Solution, couples: Iterable[tuple[Coordonnee, Coordonnee]]
) -> Mouvement | None:
    affectations = []
    for (e, j), (f, l) in couples:
        affectations.extend(((e, j, poste(solution, f, l)), (f, l, poste(solution, e, j))))
    return _mouvement(solution, affectations)


NOMS_VOISINAGES = ('modification', 'echange_employes', 'echange_blocs_employes',
                    'echange_jours', 'ajout_retrait_bloc', 'echange_blocs_jours')


@dataclass(frozen=True, slots=True)
class FamilleVoisinage:
    indice: int
    taille_bloc: int = 2

    def __post_init__(self) -> None:
        if not 0 <= self.indice < len(NOMS_VOISINAGES) or self.taille_bloc < 1:
            raise ValueError('Famille ou taille de bloc invalide')

    @property
    def nom(self) -> str:
        return NOMS_VOISINAGES[self.indice]

    def _axes(self, modele: Modele) -> tuple[_Axe, ...]:
        n, h, p = len(modele.E), modele.h, len(modele.P)
        blocs = max(0, h - self.taille_bloc + 1)
        e, j, b = _Axe(n), _Axe(h), _Axe(blocs)
        paire_e, paire_j = _Axe(n, True), _Axe(h, True)
        return (
            (e, j, _Axe(p)),
            (j, paire_e),
            (paire_e, b),
            (e, paire_j),
            (e, b, _Axe(p + 1)),
            (e, _Axe(blocs if h >= 2*self.taille_bloc else 0, True)),
        )[self.indice]

    def _construire(self, solution: Solution, params: tuple[ParametreAxe, ...]) -> Mouvement | None:
        k, t = self.indice, self.taille_bloc
        if k == 0:
            e, j, rang = params
            avant = poste(solution, e, j)
            code = 0 if avant is None else avant + 1
            # Choisir parmi les P autres valeurs, sans produire de changement nul.
            cible = rang + (rang >= code)
            return _mouvement(solution, [(e, j, cible - 1 if cible else None)])
        if k == 1:
            j, (e, f) = params
            return _echanger(solution, [((e, j), (f, j))])
        if k == 2:
            (e, f), debut = params
            return _echanger(solution, (((e, j), (f, j)) for j in range(debut, debut+t)))
        if k == 3:
            e, (j, l) = params
            return _echanger(solution, [((e, j), (e, l))])
        if k == 4:
            e, debut, code = params
            cible = code - 1 if code else None
            bloc = solution.affectations[e][debut:debut+t]
            # Ajouter un bloc homogène dans du repos, ou retirer un bloc travaillé.
            if cible is None:
                if any(p is None for p in bloc):
                    return None
            elif any(p is not None for p in bloc):
                return None
            return _mouvement(solution, ((e, j, cible) for j in range(debut, debut+t)))
        e, (j, l) = params
        if l - j < t:
            return None  # Les blocs doivent être disjoints.
        return _echanger(solution, (((e, j+i), (e, l+i)) for i in range(t)))

    def propositions(self, solution: Solution, modele: Modele,
                     rng: Random | None = None) -> Iterator[Mouvement | None]:
        """Énumération sans répétition des paramètres ; None compte comme tentative.

        Avec rng, les axes sont permutés (pas de liste de tous les mouvements).
        Le modèle et le planning ne doivent pas changer pendant l'énumération.
        """
        axes = self._axes(modele)
        if not all(a.possible() for a in axes):
            return
        for params in _produit(axes, rng):
            yield self._construire(solution, params)

    def tirer(self, solution: Solution, modele: Modele, rng: Random) -> Mouvement | None:
        axes = self._axes(modele)
        if not all(a.possible() for a in axes):
            return None
        return self._construire(solution, tuple(a.tirer(rng) for a in axes))

    def __call__(self, solution: Solution, modele: Modele) -> Iterator[Mouvement]:
        for mouvement in self.propositions(solution, modele):
            if mouvement is not None:
                yield mouvement


def familles_voisinages(taille_bloc: int = 2, *, etendus: bool = True) -> tuple[FamilleVoisinage, ...]:
    if taille_bloc < 2:
        raise ValueError('La taille de bloc doit être au moins 2')
    return tuple(FamilleVoisinage(k, taille_bloc) for k in range(6 if etendus else 4))


# Fonctions historiques : les appelants externes obtiennent uniquement les mouvements non nuls.
def changements_simples(solution: Solution, modele: Modele) -> Iterator[Mouvement]:
    yield from FamilleVoisinage(0)(solution, modele)


def echanges_jour(solution: Solution, modele: Modele) -> Iterator[Mouvement]:
    yield from FamilleVoisinage(1)(solution, modele)


def echanges_bloc(solution: Solution, modele: Modele, taille: int = 2) -> Iterator[Mouvement]:
    yield from FamilleVoisinage(2, taille)(solution, modele)


def echanges_jours_employe(solution: Solution, modele: Modele) -> Iterator[Mouvement]:
    yield from FamilleVoisinage(3)(solution, modele)


def ajouts_retraits_bloc(solution: Solution, modele: Modele, taille: int = 2) -> Iterator[Mouvement]:
    yield from FamilleVoisinage(4, taille)(solution, modele)


def echanges_blocs_jours(solution: Solution, modele: Modele, taille: int = 2) -> Iterator[Mouvement]:
    yield from FamilleVoisinage(5, taille)(solution, modele)


def candidat_faisable(solution: Solution, modele: Modele, mouvement: Mouvement) -> Solution | None:
    """Précondition : planning initial faisable."""
    candidat = mouvement.appliquer(solution, modele)
    if all(contraintes_employe(candidat, modele, e) for e in {c.employe for c in mouvement.changements}):
        return candidat
    return None


def voisins_faisables(
    solution: Solution, modele: Modele, generateur: GenerateurVoisinage
) -> Iterator[tuple[Mouvement, Solution]]:
    """Interface historique, sans modification de la solution initiale."""
    for mouvement in generateur(solution, modele):
        candidat = candidat_faisable(solution, modele, mouvement)
        if candidat is not None:
            yield mouvement, candidat
