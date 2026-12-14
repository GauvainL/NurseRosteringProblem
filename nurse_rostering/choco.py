"""Construction et réparation faisables, par modèles PyChoco indépendants.

Encodage interne : 0 = repos, p+1 = poste p. La couverture et les
préférences restent souples et sont traitées par les métaheuristiques.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from math import ceil, isfinite
from time import perf_counter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pychoco.variables.intvar import IntVar

import pychoco

from .contraintes import contraintes_employe, est_solution_faisable
from .objets import Affectation, Modele, Solution


def _valider_modele(probleme: Modele) -> None:
    h, n_p = probleme.h, len(probleme.P)
    if h <= 0 or h % 7 or probleme.J != list(range(h)):
        raise ValueError("Horizon invalide : jours consécutifs, multiple positif de 7")
    if probleme.W != list(range(h // 7)) or not n_p or not probleme.E:
        raise ValueError("Week-ends, postes ou employés invalides")
    for poste in probleme.P:
        if poste.d_min <= 0 or any(not 0 <= p < n_p for p in poste.I):
            raise ValueError("Durée ou incompatibilité de poste invalide")
    for emp in probleme.E:
        if (len(emp.m_max_p) != n_p or any(m < 0 for m in emp.m_max_p)
                or not 0 <= emp.t_min <= emp.t_max
                or not 0 <= emp.c_min <= emp.c_max
                or emp.r_min < 0 or emp.w_max < 0
                or any(not 0 <= j < h for j in emp.R)):
            raise ValueError("Contrat employé invalide")


def _transitions(probleme: Modele) -> list[list[int]]:
    """Couples de codes autorisés ; le repos est compatible avec tout poste."""
    n_p = len(probleme.P)
    interdits = [set(p.I) for p in probleme.P]
    return [[a, b] for a in range(n_p + 1) for b in range(n_p + 1)
            if a == 0 or b == 0 or b - 1 not in interdits[a - 1]]


def _code(p: Affectation) -> int:
    return 0 if p is None else p + 1


def _extraire_affectations(variables: Sequence[IntVar], n_p: int) -> list[Affectation]:
    """Extrait uniquement les entiers Python, après une résolution réussie."""
    ligne = []
    for v in variables:
        if v.get_lb() != v.get_ub():
            raise ValueError("Variable d'affectation non instanciée")
        valeur = v.get_value()
        if type(valeur) is not int or not 0 <= valeur <= n_p:
            raise ValueError("Code d'affectation invalide")
        ligne.append(None if valeur == 0 else valeur - 1)
    return ligne


def _creer_modele_employe(probleme: Modele, e: int,
                          domaines: Sequence[Sequence[int]] | None,
                          transitions: list[list[int]]) -> tuple[pychoco.Model, list[IntVar]] | None:
    """Construit un modèle individuel ; None si un domaine est vide.

    domaines, si fourni, restreint les codes autorisés de chaque jour.
    Les contraintes 1 et 9 sont directement intégrées aux domaines.
    """
    h, n_p = probleme.h, len(probleme.P)
    emp = probleme.E[e]
    repos = set(emp.R)
    base = {0, *(p + 1 for p, maximum in enumerate(emp.m_max_p) if maximum > 0)}
    domaines_j = []
    for j in range(h):
        autorises = {0} if j in repos else base
        if domaines is not None:
            autorises = autorises.intersection(domaines[j])
        if not autorises:
            return None
        domaines_j.append(sorted(autorises))

    modele = pychoco.Model()
    a = [modele.intvar(d[0] if len(d) == 1 else d, name=f"a_{j}")
         for j, d in enumerate(domaines_j)]

    # (2) Une relation binaire par paire de jours, et non une contrainte
    # pour chaque couple de postes incompatibles.
    if len(transitions) < (n_p + 1) ** 2:
        couples = {tuple(t) for t in transitions}
        transitions_filtrees: dict[
            tuple[tuple[int, ...], tuple[int, ...]], list[list[int]]
        ] = {}
        for j in range(h - 1):
            d, suivant = domaines_j[j:j+2]
            if d == [0] or suivant == [0]:
                continue
            if len(d) == len(suivant) == 1:
                if (d[0], suivant[0]) not in couples:
                    return None
            else:
                cle = (tuple(d), tuple(suivant))
                autorises = transitions_filtrees.get(cle)
                if autorises is None:
                    domaine, domaine_suivant = set(d), set(suivant)
                    autorises = [t for t in transitions
                                 if t[0] in domaine and t[1] in domaine_suivant]
                    if not autorises:
                        return None
                    transitions_filtrees[cle] = autorises
                modele.table([a[j], a[j+1]], autorises).post()

    # (3)-(4) Une variable de comptage par poste autorisé.
    comptes, durees = [], []
    for p, maximum in enumerate(emp.m_max_p):
        if maximum == 0:
            continue
        n = modele.intvar(0, min(h, maximum), name=f"nombre_{p}")
        modele.count(p + 1, a, n).post()
        comptes.append(n)
        durees.append(probleme.P[p].d_min)
    if comptes:
        modele.scalar(comptes, durees, ">=", emp.t_min).post()
        modele.scalar(comptes, durees, "<=", emp.t_max).post()
    elif emp.t_min > 0:
        return None

    # Indicateurs travail/repos, partagés par les contraintes 5 à 8.
    travail = []
    for j, d in enumerate(domaines_j):
        if d == [0] or 0 not in d:
            w = modele.intvar(int(d != [0]), name=f"travail_{j}")
        else:
            w = modele.intvar(0, 1, name=f"travail_{j}")
            modele.element(w, [0] + [1]*n_p, a[j], 0).post()
        travail.append(w)

    # Borne sur les jours travaillés, renforcée par les quotas de chaque poste.
    if durees:
        capacites = sorted(
            (probleme.P[p].d_min
             for p, maximum_poste in enumerate(emp.m_max_p)
             for _ in range(min(h, maximum_poste))),
            reverse=True,
        )
        minimum = heures = 0
        for duree in capacites:
            if heures >= emp.t_min:
                break
            heures += duree
            minimum += 1
        if heures < emp.t_min:
            return None
        maximum = min(h, emp.t_max // min(durees), sum(emp.m_max_p))
        if minimum > maximum:
            return None
        modele.sum(travail, ">=", minimum).post()
        modele.sum(travail, "<=", maximum).post()

    # (5) Maximum de jours travaillés consécutifs, bords inclus.
    for d in range(h - emp.c_max):
        modele.sum(travail[d:d+emp.c_max+1], "<=", emp.c_max).post()

    # (6)-(7) Les minima ne s'appliquent qu'aux blocs intérieurs.
    for s in range(1, min(emp.c_min, h - 1)):
        for d in range(h - s - 1):
            modele.scalar(travail[d:d+s+2], [1]+[-1]*s+[1], ">=", 1-s).post()
    for s in range(1, min(emp.r_min, h - 1)):
        for d in range(h - s - 1):
            modele.scalar(travail[d:d+s+2], [-1]+[1]*s+[-1], ">=", -1).post()

    # (8) Week-end travaillé si samedi OU dimanche travaillé.
    weekends = []
    for w in probleme.W:
        t = modele.intvar(0, 1, name=f"weekend_{w}")
        modele.max(t, travail[7*w+5:7*w+7]).post()
        weekends.append(t)
    modele.sum(weekends, "<=", emp.w_max).post()
    return modele, a


def creer_modele_employe(probleme: Modele, e: int,
                         domaines: Sequence[Sequence[int]] | None = None) -> tuple[pychoco.Model, list[IntVar]] | None:
    """Retourne (modèle PyChoco, variables quotidiennes) ou None.

    Interface bas niveau : domaines optionnels en codes solveur 0..P.
    """
    _valider_modele(probleme)
    if type(e) is not int or not 0 <= e < len(probleme.E):
        raise IndexError("Indice employé invalide")
    if domaines is not None and (len(domaines) != probleme.h or
            any(type(v) is not int or not 0 <= v <= len(probleme.P)
                for d in domaines for v in d)):
        raise ValueError("Domaines d'affectation invalides")
    return _creer_modele_employe(probleme, e, domaines, _transitions(probleme))


def _echeance(duree_max: float | None) -> float | None:
    if duree_max is None:
        return None
    if not isfinite(duree_max) or duree_max < 0:
        raise ValueError("Durée maximale invalide")
    return perf_counter() + duree_max


def _restant(echeance: float | None) -> float | None:
    if echeance is None:
        return None
    restant = echeance - perf_counter()
    if restant <= 0:
        raise TimeoutError("Budget de construction ou de réparation épuisé")
    return restant


def _resoudre_employe(
    probleme: Modele, e: int, domaines: Sequence[Sequence[int]] | None,
    transitions: list[list[int]], echeance: float | None,
) -> list[Affectation] | None:
    """Ne conserve aucun objet PyChoco entre deux employés."""
    _restant(echeance)
    construit = _creer_modele_employe(probleme, e, domaines, transitions)
    restant = _restant(echeance)
    if construit is None:
        return None
    modele, variables = construit
    solveur = modele.get_solver()
    solveur.set_activity_based_search(*variables)
    print(f"Résolution employé {e} : {len(variables)} variables", flush=True)
    if restant is not None:
        # L'API documente une durée textuelle en secondes. Arrondi supérieur ;
        # la limite est coopérative et ne préempte pas la construction du modèle.
        solveur.limit_time(f"{ceil(restant)}s")
        print(f"  budget restant : {restant:.3f}s", flush=True)
    solution = solveur.find_solution()
    if solution is not None:
        print(f"  solution trouvée pour l'employé {e}", flush=True)
        return _extraire_affectations(variables, len(probleme.P))

    etat = solveur.get_search_state()
    print(f"  aucun planning faisable pour l'employé {e} (état : {etat})", flush=True)
    if etat == 'STOPPED' and echeance is not None:
        raise TimeoutError(f"Recherche interrompue pour l'employé {e}")
    if etat != 'TERMINATED':
        raise RuntimeError(f"Résolution interrompue pour l'employé {e} : {etat}")
    return None


def construire_solution_faisable(probleme: Modele, *,
                                  duree_max: float | None = None) -> Solution | None:
    """Assemble des plannings individuels faisables, sans optimiser leur coût.

    None signifie infaisabilité démontrée ; TimeoutError signale un budget
    épuisé. Le budget, facultatif, est partagé par tous les employés.
    """
    print("Résumé du problème :", flush=True)
    print(f"  horizon : {probleme.h} jours, {len(probleme.W)} week-ends", flush=True)
    print(f"  postes : {len(probleme.P)}", flush=True)
    print(f"  employés : {len(probleme.E)}", flush=True)
    print(f"  budget : {duree_max if duree_max is not None else 'infini'}s", flush=True)
    for e, emp in enumerate(probleme.E):
        print(f"    employé {e} : {emp.t_min}-{emp.t_max}h, "
              f"{emp.c_min}-{emp.c_max} jours consécutifs, "
              f"{emp.r_min} jours repos consécutifs, "
              f"{emp.w_max} week-ends, "
              f"{sum(emp.m_max_p)} jours de travail maximum", flush=True)
    for p, poste in enumerate(probleme.P):
        print(f"    poste {p} : {poste.d_min}h, "
              f"incompatible avec {len(poste.I)} autres postes", flush=True)
        
    echeance = _echeance(duree_max)
    _valider_modele(probleme)
    transitions = _transitions(probleme)
    lignes = []
    for e in range(len(probleme.E)):
        ligne = _resoudre_employe(probleme, e, None, transitions, echeance)
        if ligne is None:
            return None
        lignes.append(ligne)
    solution = Solution(lignes)
    if not est_solution_faisable(solution, probleme):
        raise RuntimeError("Planning initial PyChoco infaisable")
    return solution


def _reparer(probleme: Modele, solution: Solution,
             domaines: dict[int, list[list[int]]], echeance: float | None) -> Solution | None:
    candidat = solution.copie()
    transitions = _transitions(probleme)
    for e in range(len(probleme.E)):
        if e not in domaines:
            if not contraintes_employe(solution, probleme, e):
                return None  # Une ligne infaisable ne peut pas être modifiée.
            continue
        ligne = _resoudre_employe(probleme, e, domaines[e], transitions, echeance)
        if ligne is None:
            return None
        if any(_code(p) not in d for p, d in zip(ligne, domaines[e])):
            raise RuntimeError("Réparation hors domaine autorisé")
        candidat.affectations[e] = ligne
    if not est_solution_faisable(candidat, probleme):
        raise RuntimeError("Planning réparé PyChoco infaisable")
    return candidat


def reparer_jours(probleme: Modele, solution: Solution,
                   jours_modifiables: Iterable[tuple[int, int]], *,
                   duree_max: float | None = None) -> Solution | None:
    """Libère des cellules (employé, jour), tous postes ou repos autorisés."""
    echeance = _echeance(duree_max)
    _valider_modele(probleme)
    if not solution.valide(probleme):
        raise ValueError("Solution de départ invalide")
    domaines = {}
    for e, j in jours_modifiables:
        if (type(e) is not int or type(j) is not int
                or not 0 <= e < len(probleme.E) or not 0 <= j < probleme.h):
            raise IndexError(f"Cellule invalide : {(e, j)}")
        if e not in domaines:
            domaines[e] = [[_code(p)] for p in solution.affectations[e]]
        domaines[e][j] = list(range(len(probleme.P) + 1))
    return _reparer(probleme, solution, domaines, echeance)


def reparer_solution(probleme: Modele, solution: Solution,
                     coord_modifiables: Iterable[tuple[int, int, int]], *,
                     duree_max: float | None = None) -> Solution | None:
    """Compatibilité : libère les anciennes coordonnées binaires (p,j,e).

    Les bits non libérés doivent garder leur valeur. Par exemple, libérer
    seulement le bit d'un autre poste ne permet pas de retirer le poste actuel.
    Préférer reparer_jours() pour les nouveaux voisinages.
    """
    echeance = _echeance(duree_max)
    _valider_modele(probleme)
    if not solution.valide(probleme):
        raise ValueError("Solution de départ invalide")
    mobiles: dict[tuple[int, int], set[int]] = {}
    for p, j, e in coord_modifiables:
        if (any(type(v) is not int for v in (p, j, e)) or
                not 0 <= p < len(probleme.P) or not 0 <= j < probleme.h
                or not 0 <= e < len(probleme.E)):
            raise IndexError(f"Coordonnée invalide : {(p, j, e)}")
        mobiles.setdefault((e, j), set()).add(p)
    domaines = {}
    for (e, j), postes in mobiles.items():
        avant = solution.affectations[e][j]
        if avant is not None and avant not in postes:
            continue  # Le bit à 1 est fixé : tous les autres restent à 0.
        if e not in domaines:
            domaines[e] = [[_code(p)] for p in solution.affectations[e]]
        domaines[e][j] = [0] + sorted(p + 1 for p in postes)
    return _reparer(probleme, solution, domaines, echeance)
