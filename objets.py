from dataclasses import dataclass
from copy import deepcopy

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
    h: int           # le nombre de jours de plannification
    J: list[int]     # la liste des jours de plannification
    W: list[int]     # les weekends de plannification
    E: list[Employe] # la liste des employés
    P: list[Poste]   # la liste des postes



@dataclass
class Solution:
    # Seules les affectations sont stockées : aucun cache à synchroniser.
    x_ejp: list[list[list[bool]]]

    def copie(self) -> "Solution":
        return Solution(deepcopy(self.x_ejp))

    def dimensions_valides(self, n_p: int, h: int, n_e: int) -> bool:
        return (len(self.x_ejp) == n_p and all(
            len(poste) == h and all(len(jour) == n_e for jour in poste)
            for poste in self.x_ejp))

    def valeurs_valides(self) -> bool:
        return all(type(x) in (bool, int) and x in (0, 1)
                   for poste in self.x_ejp for jour in poste for x in jour)

    def calculer_t_ew(self, modele: Modele) -> list[list[bool]]:
        return [[any(self.x_ejp[p][j][e]
                     for p in range(len(modele.P)) for j in (7*w+5, 7*w+6))
                 for e in range(len(modele.E))] for w in modele.W]

    def calculer_couverture(self, modele: Modele) -> tuple[list[list[int]], list[list[int]]]:
        """Retourne (manques, excédents), indexés [poste][jour]."""
        ecarts = [[sum(self.x_ejp[p][j]) - poste.u_j[j] for j in modele.J]
                  for p, poste in enumerate(modele.P)]
        return ([[max(-d, 0) for d in ligne] for ligne in ecarts],
                [[max(d, 0) for d in ligne] for ligne in ecarts])
