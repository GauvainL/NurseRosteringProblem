"""Données du problème et planning compact."""

from dataclasses import dataclass

Affectation = int | None

@dataclass
class Poste:
    d_min  : int       # durée en minutes
    I      : list[int] # les IDs de poste ne pouvant pas être affectés juste après ce poste
    u_j    : list[int] # le nombre d'employés requis pour chaque journée
    v_min_j: list[int] # la pénalité pour pas assez d'employés pour chaque journée
    v_max_j: list[int] # la pénalité pour trop d'employés pour chaque journée

@dataclass
class Employe:
    R      : list[int]          # les jours où l'employé ne travaille pas
    t_min  : int                # le temps total minimum de travail à faire
    t_max  : int                # le temps total maximum de travail à faire
    c_min  : int                # le nombre de jours consécutifs minimum à travailler
    c_max  : int                # le nombre de jours consécutifs maximum à travailler
    r_min  : int                # le nombre de jours de repos consécutifs à affecter
    w_max  : int                # le nombre maximum de week-ends pouvant être travaillés
    m_max_p: list[int]          # le nombre maximum de jours à travailler par ID de poste
    s      : dict[tuple[int, int], int] # le souhait de travailler un poste tel jour
    no_s   : dict[tuple[int, int], int] # le non-souhait de travailler un poste tel jour

@dataclass
class Modele:
    h: int           # le nombre de jours de planification
    J: list[int]     # la liste des jours de planification
    W: list[int]     # les weekends de planification
    E: list[Employe] # la liste des employés
    P: list[Poste]   # la liste des postes



@dataclass
class Solution:
    """Planning [employé][jour] : None = repos, entier = indice du poste.

    Une affectation multiple est impossible par construction. Les indices
    de poste doivent être validés par rapport au modèle avant la recherche.
    """
    affectations: list[list[Affectation]]

    @classmethod
    def vide(cls, modele: Modele) -> "Solution":
        """Planning entièrement au repos (pas nécessairement faisable)."""
        return cls([[None] * modele.h for _ in modele.E])

    def copie(self) -> "Solution":
        return Solution([ligne.copy() for ligne in self.affectations])

    def dimensions_valides(self, h: int, n_e: int) -> bool:
        return len(self.affectations) == n_e and all(
            len(ligne) == h for ligne in self.affectations)

    def valeurs_valides(self, n_p: int) -> bool:
        return all(p is None or (type(p) is int and 0 <= p < n_p)
                   for ligne in self.affectations for p in ligne)

    def valide(self, modele: Modele) -> bool:
        """Validité structurelle, indépendante des contraintes métier."""
        return (self.dimensions_valides(modele.h, len(modele.E))
                and self.valeurs_valides(len(modele.P)))

    def calculer_t_ew(self, modele: Modele) -> list[list[bool]]:
        return [[any(ligne[j] is not None for j in (7*w+5, 7*w+6))
                 for ligne in self.affectations] for w in modele.W]

    def effectifs(self, modele: Modele) -> list[list[int]]:
        """Nombre d'affectations par poste et jour, indexé [poste][jour]."""
        effectifs = [[0] * modele.h for _ in modele.P]
        for ligne in self.affectations:
            for j, p in enumerate(ligne):
                if p is not None:
                    effectifs[p][j] += 1
        return effectifs

    def calculer_couverture(self, modele: Modele) -> tuple[list[list[int]], list[list[int]]]:
        """Retourne (manques, excédents), indexés [poste][jour]."""
        effectifs = self.effectifs(modele)
        ecarts = [[effectifs[p][j] - poste.u_j[j] for j in modele.J]
                  for p, poste in enumerate(modele.P)]
        return ([[max(-d, 0) for d in ligne] for ligne in ecarts],
                [[max(d, 0) for d in ligne] for ligne in ecarts])
