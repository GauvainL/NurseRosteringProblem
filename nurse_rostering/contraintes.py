"""Contraintes du sujet, appliquées aux affectations directes [employé][jour]."""
from collections import Counter
from collections.abc import Iterator
from itertools import groupby
from .objets import Modele, Solution


def _employes(sol: Solution, employe: int | None) -> range | tuple[int, ...]:
    if employe is None:
        return range(len(sol.affectations))
    if not 0 <= employe < len(sol.affectations):
        raise IndexError("Indice employé invalide")
    return (employe,)


def contrainte_1(sol: Solution, employe: int | None = None) -> bool:
    """Un seul poste par jour : garanti par une cellule scalaire valide."""
    return all(p is None or (type(p) is int and p >= 0)
               for e in _employes(sol, employe) for p in sol.affectations[e])


def contrainte_2(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """Transitions interdites entre deux postes consécutifs."""
    for e in _employes(sol, employe):
        ligne = sol.affectations[e]
        if any(a is not None and b is not None and b in modele.P[a].I
               for a, b in zip(ligne, ligne[1:])):
            return False
    return True


def contrainte_3(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """Nombre maximal d'affectations par poste."""
    for e in _employes(sol, employe):
        comptes = Counter(sol.affectations[e])
        if any(comptes[p] > maximum for p, maximum in enumerate(modele.E[e].m_max_p)):
            return False
    return True


def contrainte_4(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """Bornes du temps de travail total."""
    for e in _employes(sol, employe):
        duree = sum(modele.P[p].d_min for p in sol.affectations[e] if p is not None)
        emp = modele.E[e]
        if not emp.t_min <= duree <= emp.t_max:
            return False
    return True


def _sequences(ligne: list[int | None]) -> Iterator[tuple[bool, int, int]]:
    """Produit (travail, début inclus, fin exclue) pour chaque bloc maximal."""
    debut = 0
    for travail, bloc in groupby(ligne, key=lambda p: p is not None):
        fin = debut + sum(1 for _ in bloc)
        yield travail, debut, fin
        debut = fin


def contrainte_5_6(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """Maximum partout, minimum seulement pour les blocs entourés de repos."""
    for e in _employes(sol, employe):
        emp = modele.E[e]
        for travail, debut, fin in _sequences(sol.affectations[e]):
            if travail and (fin-debut > emp.c_max or
                    (debut > 0 and fin < modele.h and fin-debut < emp.c_min)):
                return False
    return True


def contrainte_7(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """Minimum de repos pour les blocs entourés de travail."""
    for e in _employes(sol, employe):
        for travail, debut, fin in _sequences(sol.affectations[e]):
            if not travail and debut > 0 and fin < modele.h and fin-debut < modele.E[e].r_min:
                return False
    return True


def contrainte_8(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """Nombre maximal de week-ends travaillés (samedi ou dimanche)."""
    for e in _employes(sol, employe):
        ligne = sol.affectations[e]
        nombre = sum(ligne[7*w+5] is not None or ligne[7*w+6] is not None for w in modele.W)
        if nombre > modele.E[e].w_max:
            return False
    return True


def contrainte_9(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """Jours de repos imposés."""
    return all(sol.affectations[e][j] is None
               for e in _employes(sol, employe) for j in modele.E[e].R)


def contrainte_10(sol: Solution, modele: Modele) -> bool:
    """Couverture : les écarts dérivés satisfont l'équation par construction.

    Aucun niveau de couverture n'est imposé par une contrainte dure.
    """
    return sol.valide(modele)


def fonction_objective(sol: Solution, modele: Modele) -> int:
    """Somme des pénalités de préférences, de manque et d'excédent."""
    if not sol.valide(modele):
        raise ValueError("Affectations invalides")
    cout = 0
    for e, emp in enumerate(modele.E):
        ligne = sol.affectations[e]
        cout += sum(poids for (j,p), poids in emp.s.items() if ligne[j] != p)
        cout += sum(poids for (j,p), poids in emp.no_s.items() if ligne[j] == p)
    effectifs = sol.effectifs(modele)
    for p, poste in enumerate(modele.P):
        for j in modele.J:
            ecart = effectifs[p][j] - poste.u_j[j]
            cout += max(-ecart, 0)*poste.v_min_j[j] + max(ecart, 0)*poste.v_max_j[j]
    return cout


def contraintes_employe(sol: Solution, modele: Modele, e: int) -> bool:
    """Contraintes 2 à 9, pour un planning déjà validé structurellement.

    Un seul parcours de la ligne : compteurs de postes, temps, transitions,
    repos imposés, séquences maximales et week-ends. La contrainte 1 est
    garantie par la représentation. Les minima aux bords restent facultatifs.
    """
    emp = modele.E[e]
    ligne = sol.affectations[e]
    repos = set(emp.R)
    comptes = [0] * len(modele.P)
    duree = weekends = longueur = 0
    debut = 0
    precedent = None
    travaille = False
    for j, p in enumerate(ligne):
        actif = p is not None
        if j == 0 or actif != travaille:
            if j and debut > 0:
                minimum = emp.c_min if travaille else emp.r_min
                if longueur < minimum:
                    return False
            debut, longueur, travaille = j, 0, actif
        longueur += 1
        if actif:
            if longueur > emp.c_max or j in repos:
                return False
            if precedent is not None and p in modele.P[precedent].I:
                return False
            comptes[p] += 1
            if comptes[p] > emp.m_max_p[p]:
                return False
            duree += modele.P[p].d_min
            if duree > emp.t_max:
                return False
            # Samedi, ou dimanche si le samedi était au repos.
            if j % 7 == 5 or (j % 7 == 6 and precedent is None):
                weekends += 1
                if weekends > emp.w_max:
                    return False
        precedent = p
    return emp.t_min <= duree <= emp.t_max


def est_solution_faisable(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """Vérifie la structure, puis les contraintes dures 1 à 9."""
    if not sol.valide(modele):
        return False
    return all(contraintes_employe(sol, modele, e) for e in _employes(sol, employe))
