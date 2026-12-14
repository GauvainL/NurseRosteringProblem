"""Construction et réparation faisables, par modèles PyChoco indépendants.

Encodage interne : 0 = repos, p+1 = poste p. La couverture et les
préférences restent souples et sont traitées par les métaheuristiques.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from math import ceil, gcd, isfinite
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
                          transitions: list[list[int]]) -> tuple[pychoco.Model, list[IntVar], list[IntVar], list[IntVar], list[IntVar]] | None:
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
        for j in range(h - 1):
            d, suivant = domaines_j[j:j+2]
            if d == [0] or suivant == [0]:
                continue
            if len(d) == len(suivant) == 1:
                if (d[0], suivant[0]) not in couples:
                    return None
            else:
                modele.table([a[j], a[j+1]], transitions).post()

    # (3)-(4) Une variable de comptage par poste autorisé.
    comptes, durees = [], []
    compte_par_poste: dict[int, IntVar] = {}
    for p, maximum in enumerate(emp.m_max_p):
        if maximum == 0:
            continue
        n = modele.intvar(0, min(h, maximum), name=f"nombre_{p}")
        modele.count(p + 1, a, n).post()
        comptes.append(n)
        durees.append(probleme.P[p].d_min)
        compte_par_poste[p] = n
    if durees:
        g = gcd(*durees, emp.t_min, emp.t_max)
        durees_reduites = [d // g for d in durees]
        modele.scalar(comptes, durees_reduites, ">=", emp.t_min // g).post()
        modele.scalar(comptes, durees_reduites, "<=", emp.t_max // g).post()
    elif emp.t_min > 0:
        return None

    # Cassage de symétrie sans perte de capacité entre postes équivalents
    interdits = [set(poste.I) for poste in probleme.P]
    predecesseurs = [{q for q in range(n_p) if p in interdits[q]} for p in range(n_p)]
    groupes_equiv: dict[tuple, list[int]] = {}
    for p in compte_par_poste:
        if p in interdits[p]:
            continue
        cle = (probleme.P[p].d_min, frozenset(interdits[p]), frozenset(predecesseurs[p]))
        groupes_equiv.setdefault(cle, []).append(p)
    for groupe in groupes_equiv.values():
        if len(groupe) > 1:
            groupe.sort(key=lambda p: (-emp.m_max_p[p], p))
            for p1, p2 in zip(groupe, groupe[1:]):
                modele.scalar([compte_par_poste[p1], compte_par_poste[p2]], [1, -1], ">=", 0).post()

    # Indicateurs travail/repos, partagés par les contraintes 5 à 8.
    travail = []
    for j, d in enumerate(domaines_j):
        if d == [0] or 0 not in d:
            w = modele.intvar(int(d != [0]), name=f"travail_{j}")
        else:
            w = modele.intvar(0, 1, name=f"travail_{j}")
            modele.element(w, [0] + [1]*n_p, a[j], 0).post()
        travail.append(w)

    # Renforcement redondant : bornes sur le nombre de jours travaillés.
    # Utile lorsque les durées des postes sont identiques ou proches.
    if durees:
        postes_actifs = [p for p, m in enumerate(emp.m_max_p) if m > 0]
        d_croiss = sorted((probleme.P[p].d_min, p) for p in postes_actifs)
        d_decroiss = list(reversed(d_croiss))
        jours_valides = [
            k for k in range(0, min(h, sum(emp.m_max_p)) + 1)
            if _bornes_minutes_restantes(k, emp.m_max_p, d_croiss, d_decroiss)[0] <= emp.t_max
            and _bornes_minutes_restantes(k, emp.m_max_p, d_croiss, d_decroiss)[1] >= emp.t_min
        ]
        if not jours_valides:
            return None
        nb_jours = modele.intvar(jours_valides[0], jours_valides[-1], name="nb_jours")
        modele.sum(travail, "=", nb_jours).post()
        modele.sum(comptes, "=", nb_jours).post()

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

    # Variables inversées (0 = travail, 1 = repos) pour guider le branchement
    repos_vars = []
    for j, w in enumerate(travail):
        r = modele.intvar(0, 1, name=f"repos_{j}")
        modele.sum([r, w], "=", 1).post()
        repos_vars.append(r)

    paires_comptes = sorted(zip(durees, comptes), key=lambda x: x[0])
    comptes_tries = [c for _, c in paires_comptes]

    return modele, a, travail, repos_vars, comptes_tries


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
    res = _creer_modele_employe(probleme, e, domaines, _transitions(probleme))
    return None if res is None else (res[0], res[1])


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


def _domaines_weekends_fixes(probleme: Modele, e: int) -> list[list[int]] | None:
    """Fixe (nb_weekends - w_max) week-ends complets en repos pour l'initialisation."""
    emp = probleme.E[e]
    a_reposer = len(probleme.W) - emp.w_max
    if a_reposer <= 0:
        return None
    repos = set(emp.R)
    ordre_we = sorted(
        probleme.W,
        key=lambda w: (-int(7 * w + 5 in repos) - int(7 * w + 6 in repos), w % 2, w),
    )
    we_repos = set(ordre_we[:a_reposer])
    base = [0] + [p + 1 for p, maximum in enumerate(emp.m_max_p) if maximum > 0]
    return [
        [0] if (j in repos or (j // 7 in we_repos and j % 7 in (5, 6))) else base
        for j in range(probleme.h)
    ]


def _tenter_resolution(
    probleme: Modele, e: int, domaines: Sequence[Sequence[int]] | None,
    transitions: list[list[int]], echeance: float | None,
    plafond_local: float | None = None,
    chronologique: bool = False,
) -> tuple[list[Affectation] | None, bool]:
    """Retourne (affectations, interrompu_par_temps)."""
    _restant(echeance)
    construit = _creer_modele_employe(probleme, e, domaines, transitions)
    restant = _restant(echeance)
    if construit is None:
        return None, False
    modele, variables, travail, repos_vars, comptes_tries = construit
    solveur = modele.get_solver()

    if chronologique and hasattr(solveur, "set_input_order_lb_search"):
        intercale = [v for paire in zip(repos_vars, variables) for v in paire]
        solveur.set_input_order_lb_search(*intercale)
    elif hasattr(solveur, "set_dom_over_w_deg"):
        solveur.set_dom_over_w_deg(repos_vars + variables)

    if hasattr(solveur, "set_geometrical_restart"):
        try:
            solveur.set_geometrical_restart(500, 1.3, 10000)
        except Exception:
            pass

    limite = restant
    if plafond_local is not None:
        limite = plafond_local if limite is None else min(limite, plafond_local)
    if limite is not None:
        solveur.limit_time(f"{max(1, ceil(limite))}s")
    if not solveur.solve():
        etat = solveur.get_search_state()
        if etat == 'TERMINATED':
            return None, False
        if etat == 'STOPPED':
            return None, True
        raise RuntimeError(f"Résolution interrompue pour l'employé {e} : {etat}")
    return _extraire_affectations(variables, len(probleme.P)), False

def _bornes_minutes_restantes(
    k: int,
    restants_p: list[int],
    durees_croiss: list[tuple[int, int]],
    durees_decroiss: list[tuple[int, int]],
) -> tuple[int, int]:
    """Calcule les bornes exactes [min_min, max_min] atteignables en k jours avec restants_p."""
    rem = k
    min_tot = 0
    for d, p in durees_croiss:
        take = min(rem, restants_p[p])
        min_tot += take * d
        rem -= take
        if rem == 0:
            break
    if rem > 0:
        return (10**18, -1)

    rem = k
    max_tot = 0
    for d, p in durees_decroiss:
        take = min(rem, restants_p[p])
        max_tot += take * d
        rem -= take
        if rem == 0:
            break
    return (min_tot, max_tot)


def _construire_couches_dp(
    probleme: Modele, e: int
) -> list[dict[tuple[int, int, int, int], int]]:
    """Construit la table DP des états faisables pour c5..c9."""
    h = probleme.h
    emp = probleme.E[e]
    c_min, c_max, r_min, w_max = emp.c_min, emp.c_max, emp.r_min, emp.w_max
    repos_set = set(emp.R)
    repos_force_j = [j in repos_set for j in range(h)]

    layers: list[dict[tuple[int, int, int, int], int]] = [{} for _ in range(h + 1)]
    layers[0][(0, 0, 0, 0)] = 1

    for j in range(h):
        dow = j % 7
        is_we = dow in (5, 6)
        is_sun = dow == 6
        repos_force = repos_force_j[j]
        cur = layers[j]
        nxt = layers[j + 1]
        for (ws, rs, wk, cw), mask in cur.items():
            # Repos
            if ws == 0 or ws >= c_min or j == ws:
                n_rs = (r_min if rs + 1 >= r_min else rs + 1) if r_min > 0 else 0
                n_wk = wk + 1 if (is_sun and cw) else wk
                n_cw = 0 if is_sun else cw
                if n_wk <= w_max:
                    st = (0, n_rs, n_wk, n_cw)
                    nxt[st] = nxt.get(st, 0) | mask

            # Travail
            if not repos_force and ws + 1 <= c_max:
                if rs == 0 or rs >= r_min or j == rs:
                    n_cw = 1 if (cw or is_we) else 0
                    n_wk = wk + 1 if (is_sun and n_cw) else wk
                    n_cw_end = 0 if is_sun else n_cw
                    if n_wk <= w_max:
                        st = (ws + 1, 0, n_wk, n_cw_end)
                        nxt[st] = nxt.get(st, 0) | (mask << 1)
    return layers


def _extraire_masque_dp(
    probleme: Modele,
    e: int,
    layers: list[dict[tuple[int, int, int, int], int]],
    min_jours: int,
    max_jours: int,
    ratio_cible: float = 0.5,
) -> list[int] | None:
    """Extrait un masque binaire w[0..h-1] depuis la table DP autour de ratio_cible."""
    h = probleme.h
    emp = probleme.E[e]
    c_min, c_max, r_min = emp.c_min, emp.c_max, emp.r_min
    repos_set = set(emp.R)

    cible = int(round(min_jours + ratio_cible * (max_jours - min_jours)))
    candidats_t = sorted(range(min_jours, max_jours + 1), key=lambda t: abs(t - cible))

    etat_final = None
    t_restant = 0
    for t in candidats_t:
        for st, mask in layers[h].items():
            if (mask >> t) & 1:
                etat_final = st
                t_restant = t
                break
        if etat_final is not None:
            break

    if etat_final is None:
        return None

    w = [0] * h
    ws, rs, wk, cw = etat_final
    for j in range(h - 1, -1, -1):
        dow = j % 7
        is_we = dow in (5, 6)
        is_sun = dow == 6
        trouve = False
        for (p_ws, p_rs, p_wk, p_cw), mask in layers[j].items():
            if ws == 0 and (p_ws == 0 or p_ws >= c_min or j == p_ws):
                n_rs = (r_min if p_rs + 1 >= r_min else p_rs + 1) if r_min > 0 else 0
                n_wk = p_wk + 1 if (is_sun and p_cw) else p_wk
                n_cw = 0 if is_sun else p_cw
                if (0, n_rs, n_wk, n_cw) == (ws, rs, wk, cw) and ((mask >> t_restant) & 1):
                    w[j] = 0
                    ws, rs, wk, cw = p_ws, p_rs, p_wk, p_cw
                    trouve = True
                    break

            if t_restant > 0 and j not in repos_set and p_ws + 1 == ws and ws <= c_max:
                if p_rs == 0 or p_rs >= r_min or j == p_rs:
                    n_cw = 1 if (p_cw or is_we) else 0
                    n_wk = p_wk + 1 if (is_sun and n_cw) else p_wk
                    n_cw_end = 0 if is_sun else n_cw
                    if (ws, 0, n_wk, n_cw_end) == (ws, rs, wk, cw) and ((mask >> (t_restant - 1)) & 1):
                        w[j] = 1
                        t_restant -= 1
                        ws, rs, wk, cw = p_ws, p_rs, p_wk, p_cw
                        trouve = True
                        break
        if not trouve:
            return None
    return w


def _construire_ligne_rapide(probleme: Modele, e: int) -> list[Affectation] | None:
    """Heuristique constructive rapide validée par contraintes_employe."""
    h = probleme.h
    emp = probleme.E[e]
    postes_autorises = [p for p, m in enumerate(emp.m_max_p) if m > 0]
    if not postes_autorises:
        return [None] * h if emp.t_min == 0 else None

    durees_croiss = sorted((probleme.P[p].d_min, p) for p in postes_autorises)
    durees_decroiss = list(reversed(durees_croiss))

    jours_possibles = [
        k for k in range(0, min(h, sum(emp.m_max_p)) + 1)
        if _bornes_minutes_restantes(k, emp.m_max_p, durees_croiss, durees_decroiss)[0] <= emp.t_max
        and _bornes_minutes_restantes(k, emp.m_max_p, durees_croiss, durees_decroiss)[1] >= emp.t_min
    ]
    if not jours_possibles:
        return None
    min_jours, max_jours = jours_possibles[0], jours_possibles[-1]

    layers = _construire_couches_dp(probleme, e)
    interdits = [set(poste.I) for poste in probleme.P]
    nb_succ = [
        sum(1 for q in postes_autorises if q not in interdits[p])
        for p in range(len(probleme.P))
    ]
    dernier_w: list[int] | None = None

    for ratio in (0.5, 0.85, 1.0, 0.15, 0.0):
        w = _extraire_masque_dp(probleme, e, layers, min_jours, max_jours, ratio_cible=ratio)
        if w is None:
            continue
        if dernier_w is None:
            dernier_w = w

        ligne: list[Affectation] = [None] * h
        restants_p = list(emp.m_max_p)
        minutes = 0
        jours_restants = sum(w)
        prev_p: int | None = None
        possible = True

        for j in range(h):
            if w[j] == 0:
                prev_p = None
                continue
            jours_restants -= 1
            candidats = [
                p for p in postes_autorises
                if restants_p[p] > 0 and (prev_p is None or p not in interdits[prev_p])
            ]
            if not candidats:
                possible = False
                break

            valides = []
            for p in candidats:
                restants_p[p] -= 1
                min_futur, max_futur = _bornes_minutes_restantes(
                    jours_restants, restants_p, durees_croiss, durees_decroiss
                )
                restants_p[p] += 1
                if (
                    minutes + probleme.P[p].d_min + max_futur >= emp.t_min
                    and minutes + probleme.P[p].d_min + min_futur <= emp.t_max
                ):
                    valides.append(p)
            if not valides:
                possible = False
                break

            travaille_demain = (j + 1 < h and w[j + 1] == 1)
            if travaille_demain:
                sans_blocage = [
                    p for p in valides
                    if any(
                        q not in interdits[p] and (restants_p[q] - int(q == p)) > 0
                        for q in postes_autorises
                    )
                ]
                if sans_blocage:
                    valides = sans_blocage

            ideal_d = ((emp.t_min + emp.t_max) / 2.0 - minutes) / (jours_restants + 1)
            choisi = min(
                valides,
                key=lambda p: (
                    abs(probleme.P[p].d_min - ideal_d),
                    -nb_succ[p] if travaille_demain else 0,
                    -restants_p[p],
                    p,
                ),
            )
            ligne[j] = choisi
            restants_p[choisi] -= 1
            minutes += probleme.P[choisi].d_min
            prev_p = choisi

        if possible and emp.t_min <= minutes <= emp.t_max:
            test_lignes: list[list[Affectation]] = [[None] * h for _ in probleme.E]
            test_lignes[e] = ligne
            if contraintes_employe(Solution(test_lignes), probleme, e):
                return ligne

    if dernier_w is None:
        return None

    # Secours CP avec le masque w fixé
    codes_travail = [p + 1 for p in postes_autorises]
    domaines_masque = [[0] if dernier_w[j] == 0 else codes_travail for j in range(h)]
    ligne_cp, _ = _tenter_resolution(
        probleme, e, domaines_masque, _transitions(probleme), None, plafond_local=1.0
    )
    return ligne_cp

def _resoudre_employe(
    probleme: Modele, e: int, domaines: Sequence[Sequence[int]] | None,
    transitions: list[list[int]], echeance: float | None,
) -> list[Affectation] | None:
    """Ne conserve aucun objet PyChoco entre deux employés."""
    if domaines is None:
        ligne_rapide = _construire_ligne_rapide(probleme, e)
        if ligne_rapide is not None:
            return ligne_rapide

        we_fixes = _domaines_weekends_fixes(probleme, e)
        if we_fixes is not None:
            ligne, _ = _tenter_resolution(
                probleme, e, we_fixes, transitions, echeance,
                plafond_local=1.0, chronologique=True,
            )
            if ligne is not None:
                return ligne

    ligne, interrompu = _tenter_resolution(probleme, e, domaines, transitions, echeance)
    if interrompu and echeance is not None:
        raise TimeoutError(f"Recherche interrompue pour l'employé {e}")
    if interrompu:
        raise RuntimeError(f"Résolution interrompue pour l'employé {e} : STOPPED")
    return ligne


def construire_solution_faisable(probleme: Modele, *,
                                  duree_max: float | None = None) -> Solution | None:
    """Assemble des plannings individuels faisables, sans optimiser leur coût.

    None signifie infaisabilité démontrée ; TimeoutError signale un budget
    épuisé. Le budget, facultatif, est partagé par tous les employés.
    """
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
        from .contraintes import (
            contrainte_1, contrainte_2, contrainte_3, contrainte_4,
            contrainte_5_6, contrainte_7, contrainte_8, contrainte_9,
        )
        if not solution.valide(probleme):
            raise RuntimeError("Planning initial PyChoco infaisable : structure invalide")
        for idx in range(len(probleme.E)):
            if not contraintes_employe(solution, probleme, idx):
                details = [
                    nom for nom, fn in [
                        ("c1", lambda: contrainte_1(solution, idx)),
                        ("c2", lambda: contrainte_2(solution, probleme, idx)),
                        ("c3", lambda: contrainte_3(solution, probleme, idx)),
                        ("c4", lambda: contrainte_4(solution, probleme, idx)),
                        ("c5_6", lambda: contrainte_5_6(solution, probleme, idx)),
                        ("c7", lambda: contrainte_7(solution, probleme, idx)),
                        ("c8", lambda: contrainte_8(solution, probleme, idx)),
                        ("c9", lambda: contrainte_9(solution, probleme, idx)),
                    ] if not fn()
                ]
                raise RuntimeError(f"Planning initial PyChoco infaisable pour l'employé {idx} ({details})")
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
