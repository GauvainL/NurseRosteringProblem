import re

from objets import Modele, Solution, Employe, Poste

def contrainte_1(sol: Solution, employe: int | None = None) -> bool:
    """
    Contrainte sur l'affectation des employés aux postes :
    Chaque employé ne peut être affecté qu’à un seul type de poste par jour, au plus.
    
    Returns:
        True si la contrainte est respectée, False sinon.
        
    Args:
        sol (Solution)
    """
    employes = [employe] if employe is not None else range(len(sol.x_ejp[0][0]))
    for e in employes:
        for j in range(len(sol.x_ejp[0])):
            somme_postes = sum(sol.x_ejp[p][j][e] for p in range(len(sol.x_ejp)))
            if somme_postes > 1:
                return False
    return True

def contrainte_2(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """
    Contrainte sur l'incapacité d'enchaîner certains types de postes :
    Certain types de poste ne peuvent pas être enchaînés.

    Returns:
        True si la contrainte est respectée, False sinon.
        
    Args:
        sol (Solution)
        modele (Modele)
    """
    employes = [employe] if employe is not None else range(len(sol.x_ejp[0][0]))
    for i in range(len(sol.x_ejp)):
        for j in range(len(sol.x_ejp[i])):
            for e in employes:
                if sol.x_ejp[i][j][e] == 1:
                    for poste_interdit in modele.P[i].I:
                        if j + 1 < len(sol.x_ejp[i]) and sol.x_ejp[poste_interdit][j + 1][e] == 1:
                            return False
    return True

def contrainte_3(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """ 
    Contrainte sur le nombre maximum d'affectations d'un employé à un poste :
    Chaque employé ne peut pas être affecté à un poste plus de m_max_p fois.

    Returns:
        True si la contrainte est respectée, False sinon.
        
    Args:
        sol (Solution):
        modele (Modele):
    """
    employes = [employe] if employe is not None else range(len(sol.x_ejp[0][0]))
    for e in employes:
        for p in range(len(sol.x_ejp)):
            count = sum(sol.x_ejp[p][j][e] for j in range(len(sol.x_ejp[p])))
            if count > modele.E[e].m_max_p[p]:
                return False
    return True

def contrainte_4(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """
    Contrainte sur le temps minimal et maximal de travail d'un employé :
    Chaque employé travaille un total total borné

    Returns:
        True si la contrainte est respectée, False sinon.
        
    Args:
        sol (Solution):
        modele (Modele):
    """
    employes = [employe] if employe is not None else range(len(sol.x_ejp[0][0]))
    for e in employes:
        total_work = 0
        for p in range(len(sol.x_ejp)):
            duree = modele.P[p].d_min
            total_work += sum(sol.x_ejp[p][j][e] for j in range(modele.h)) * duree

        if total_work < modele.E[e].t_min or total_work > modele.E[e].t_max:
            return False
    return True

def contrainte_5_6(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """
    Contrainte sur le nombre de jours consécutifs travaillés :
    Chaque employé doit travailler un nombre de jours consécutifs borné

    Returns:
        True si la contrainte est respectée, False sinon.

    Args:
        sol (Solution):
        modele (Modele):
    """
    nb_postes = len(sol.x_ejp)
    nb_jours = len(sol.x_ejp[0])
    employes = [employe] if employe is not None else range(len(sol.x_ejp[0][0]))

    for e in employes:
        c_min = modele.E[e].c_min
        c_max = modele.E[e].c_max
        travaille = [any(sol.x_ejp[p][j][e] == 1 for p in range(nb_postes)) for j in range(nb_jours)]
        j = 0
        while j < nb_jours:
            if travaille[j]:
                debut = j
                while j < nb_jours and travaille[j]:
                    j += 1
                consecutive_days = j - debut
                if consecutive_days < c_min or consecutive_days > c_max:
                    return False
            else:
                j += 1
    return True

def contrainte_7(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """
    Contrainte sur le nombre de jours consécutifs de repos :
    Chaque employé a un nombre minimum consécutifs de jour de repos :

    Returns:
        True si la contrainte est respectée, False sinon.
        
    Args:
        sol (Solution):
        modele (Modele):
    """
    
    nb_postes = len(sol.x_ejp)
    nb_jours = len(sol.x_ejp[0])
    employes = [employe] if employe is not None else range(len(sol.x_ejp[0][0]))

    for e in employes:
        r_min = modele.E[e].r_min
        repos = [not any(sol.x_ejp[p][j][e] == 1 for p in range(nb_postes)) for j in range(nb_jours)]
        j = 0
        while j < nb_jours:
            if repos[j]:
                debut = j
                while j < nb_jours and repos[j]:
                    j += 1
                consecutive_days = j - debut
                if consecutive_days < r_min:
                    return False
            else:
                j += 1
    return True

def contrainte_8(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """
    Contrainte sur le nombre maximum de week-ends travaillés :
    Chaque employé ne peut pas travailler plus de w_max week-ends.

    Returns:
        True si la contrainte est respectée, False sinon.

    Args:
        sol (Solution):
        modele (Modele):
    """
    
    nb_postes = len(modele.P)
    employes = [employe] if employe is not None else range(len(modele.E))
    
    for e in employes:
        weekend_count = 0
        for w in range(len(modele.W)):
            samedi = 7 * w + 5
            dimanche = 7 * w + 6
            travaille_we = False
            if samedi < modele.h and any(sol.x_ejp[p][samedi][e] for p in range(nb_postes)):
                travaille_we = True
            elif dimanche < modele.h and any(sol.x_ejp[p][dimanche][e] for p in range(nb_postes)):
                travaille_we = True
                
            if travaille_we:
                weekend_count += 1
                
        if weekend_count > modele.E[e].w_max:
            return False
    return True

def contrainte_9(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """
    Contrainte sur les jours de repos imposés :
    Chaque employé a des jours de repos imposés.
    
    Returns:
        True si la contrainte est respectée, False sinon.
        
    Args:
        sol (Solution):
        modele (Modele):
    """
    employes = [employe] if employe is not None else range(len(sol.x_ejp[0][0]))
    for e in employes:
        for j in range(len(sol.x_ejp[0])):
            for p in range(len(sol.x_ejp)):
                if sol.x_ejp[p][j][e] == 1 and j in modele.E[e].R:
                    return False
    return True

def contrainte_10(sol: Solution, modele: Modele) -> bool:
    """
    Contrainte sur la couvertures des postes :
    Chaque poste doit être couvert par un nombre d'employés approprié.
    
    Returns:
        True si la contrainte est respectée, False sinon.

    Args:
        sol (Solution):
        modele (Modele):
    """
    for p in range(len(sol.x_ejp)):
        for j in range(modele.h):
            total_affectes = sum(sol.x_ejp[p][j][e] for e in range(len(modele.E)))
            if total_affectes != modele.P[p].u_j[j]:
                return False
    return True


def fonction_objective(sol: Solution, modele: Modele) -> int:
    """
    Fonction objectif :
    Minimiser le nombre de pénalités pour manque ou excédent de personnel.

    Args:
        sol (Solution):
        modele (Modele):
    """

    penalite_totale = 0
    nb_postes = len(modele.P)
    nb_jours = modele.h
    nb_employes = len(modele.E)

    # 1. Pénalité q_ejp : souhait d'affectation non honoré
    for e_idx, emp in enumerate(modele.E):
        for j, req in emp.s.items():
            if j < nb_jours and not sol.x_ejp[req.poste][j][e_idx]:
                penalite_totale += req.poids

    # 2. Pénalité p_ejp : affectation non souhaitée réalisée
    for e_idx, emp in enumerate(modele.E):
        for j, req in emp.no_s.items():
            if j < nb_jours and sol.x_ejp[req.poste][j][e_idx]:
                penalite_totale += req.poids

    # 3 & 4. Pénalités de couverture : manque (v_min_j) et excédent (v_max_j)
    for p in range(nb_postes):
        for j in range(nb_jours):
            total_affectes = sum(sol.x_ejp[p][j][e] for e in range(nb_employes))
            besoin = modele.P[p].u_j[j]

            if total_affectes < besoin:
                penalite_totale += (besoin - total_affectes) * modele.P[p].v_min_j[j]
            elif total_affectes > besoin:
                penalite_totale += (total_affectes - besoin) * modele.P[p].v_max_j[j]

    return penalite_totale


def est_solution_faisable(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """
    Vérifie l'ensemble des contraintes dures (1 à 9).
    """
    return (
        contrainte_1(sol, employe) and
        contrainte_2(sol, modele, employe) and
        contrainte_3(sol, modele, employe) and
        contrainte_4(sol, modele, employe) and
        contrainte_5_6(sol, modele, employe) and
        contrainte_7(sol, modele, employe) and
        contrainte_8(sol, modele, employe) and
        contrainte_9(sol, modele, employe)
    )