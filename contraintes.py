from objets import Modele, Solution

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
    Chaque employé doit respecter la borne maximale pour toute séquence
    travaillée et la borne minimale pour les séquences entourées de repos.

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
                if consecutive_days > c_max:
                    return False
                if debut > 0 and j < nb_jours and consecutive_days < c_min:
                    return False
            else:
                j += 1
    return True

def contrainte_7(sol: Solution, modele: Modele, employe: int | None = None) -> bool:
    """
    Contrainte sur le nombre de jours consécutifs de repos :
    Les séquences de repos entourées de jours travaillés doivent
    respecter la borne minimale.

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
                if debut > 0 and j < nb_jours and consecutive_days < r_min:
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
            travaille_we = any(
                sol.x_ejp[p][j][e]
                for j in (samedi, dimanche)
                if j < modele.h
                for p in range(nb_postes)
            )
            weekend_count += travaille_we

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
    employes = [employe] if employe is not None else range(len(modele.E))
    for e in employes:
        for j in modele.E[e].R:
            for p in range(len(modele.P)):
                if sol.x_ejp[p][j][e]:
                    return False
    return True


def contrainte_10(sol: Solution, modele: Modele) -> bool:
    """Vérifie l'équation de couverture avec les écarts dérivés de x.

    Elle est satisfaite par construction pour toute affectation binaire valide.
    Un manque ou un excédent ne rend pas le planning infaisable.
    """
    if not sol.dimensions_valides(len(modele.P), modele.h, len(modele.E)) or not sol.valeurs_valides():
        return False
    manques, excedents = sol.calculer_couverture(modele)
    return all(sum(sol.x_ejp[p][j]) - excedents[p][j] + manques[p][j] == poste.u_j[j]
               for p, poste in enumerate(modele.P) for j in modele.J)


def fonction_objective(sol: Solution, modele: Modele) -> int:
    """
    Fonction objectif :
    Calcule les pénalités de préférences et de couverture du planning.

    Args:
        sol (Solution):
        modele (Modele):
    """

    if not sol.dimensions_valides(len(modele.P), modele.h, len(modele.E)) or not sol.valeurs_valides():
        raise ValueError("Affectations invalides")
    penalite_totale = 0
    nb_postes = len(modele.P)
    nb_jours = modele.h
    nb_employes = len(modele.E)

    # 1. Pénalité q_ejp : souhait d'affectation non honoré
    for e_idx, emp in enumerate(modele.E):
        for (j, p), poids in emp.s.items():
            if not sol.x_ejp[p][j][e_idx]:
                penalite_totale += poids

    # 2. Pénalité p_ejp : affectation non souhaitée réalisée
    for e_idx, emp in enumerate(modele.E):
        for (j, p), poids in emp.no_s.items():
            if sol.x_ejp[p][j][e_idx]:
                penalite_totale += poids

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
    Vérifie les contraintes dures (1 à 9) à partir des affectations.
    Les variables auxiliaires ne sont pas utilisées.
    Si employe est renseigné, seul cet employé est vérifié.
    """
    if not sol.dimensions_valides(len(modele.P), modele.h, len(modele.E)) or not sol.valeurs_valides():
        return False
    if employe is not None and not 0 <= employe < len(modele.E):
        raise IndexError("Indice employé invalide")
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