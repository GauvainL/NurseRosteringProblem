"""Évaluation incrémentale : seules les affectations touchées sont examinées.

L'état possède sa copie du planning. Ne pas modifier directement sa solution
ou son modèle pendant la recherche ; accepter les mouvements via accepter().
"""
from collections import Counter
from contraintes import (est_solution_faisable, fonction_objective, contrainte_1,
    contrainte_2, contrainte_3, contrainte_4, contrainte_5_6, contrainte_7,
    contrainte_8, contrainte_9)
from voisinages import Mouvement, poste
from objets import Modele, Solution


def _faisable_employe(sol, modele, e):
    # Même logique que le vérificateur de référence, sans revalider la matrice
    # entière : les dimensions et le domaine ont été validés à l'initialisation.
    return (contrainte_1(sol, e) and contrainte_2(sol, modele, e)
            and contrainte_3(sol, modele, e) and contrainte_4(sol, modele, e)
            and contrainte_5_6(sol, modele, e) and contrainte_7(sol, modele, e)
            and contrainte_8(sol, modele, e) and contrainte_9(sol, modele, e))


class EtatRecherche:
    def __init__(self, solution: Solution, modele: Modele):
        if not est_solution_faisable(solution, modele):
            raise ValueError('Solution initiale infaisable')
        self.modele = modele
        self.solution = solution.copie()
        self.cout = fonction_objective(solution, modele)
        self._couverture = [[sum(jour) for jour in p] for p in solution.x_ejp]

    def copie(self):
        """Copie indépendante sans réévaluation d'un état déjà validé."""
        autre = object.__new__(EtatRecherche)
        autre.modele = self.modele
        autre.solution = self.solution.copie()
        autre.cout = self.cout
        autre._couverture = [ligne.copy() for ligne in self._couverture]
        return autre

    def _variations(self, mouvement):
        """Retourne les variations de couverture et les employés concernés."""
        variations = Counter()
        touches = set()
        vus = set()
        m = self.modele
        for c in mouvement.changements:
            if not (0 <= c.employe < len(m.E) and 0 <= c.jour < m.h):
                raise IndexError('Coordonnées invalides')
            if c.apres is not None and not 0 <= c.apres < len(m.P):
                raise IndexError('Poste invalide')
            cle = c.employe, c.jour
            if cle in vus or poste(self.solution, *cle) != c.avant:
                raise ValueError('Mouvement incompatible avec la solution')
            vus.add(cle)
            touches.add(c.employe)
            if c.avant is not None:
                variations[c.avant, c.jour] -= 1
            if c.apres is not None:
                variations[c.apres, c.jour] += 1
        return variations, touches

    def _delta(self, mouvement, variations):
        delta = 0
        for c in mouvement.changements:
            emp = self.modele.E[c.employe]
            # Ajouter une affectation supprime q et ajoute p ; l'enlever inverse ces effets.
            if c.avant is not None:
                cle = c.jour, c.avant
                delta += emp.s.get(cle, 0) - emp.no_s.get(cle, 0)
            if c.apres is not None:
                cle = c.jour, c.apres
                delta += emp.no_s.get(cle, 0) - emp.s.get(cle, 0)
        for (p, j), variation in variations.items():
            if not variation:
                continue
            poste_ = self.modele.P[p]
            avant = self._couverture[p][j] - poste_.u_j[j]
            apres = avant + variation
            def penalite(ecart):
                return max(-ecart, 0)*poste_.v_min_j[j] + max(ecart, 0)*poste_.v_max_j[j]
            delta += penalite(apres) - penalite(avant)
        return delta

    def _modifier(self, mouvement):
        """Écrit uniquement les cellules nécessaires ; retourne leur état original."""
        sauvegarde = []
        for c in mouvement.changements:
            for p in (c.avant, c.apres):
                if p is None or c.avant == c.apres:
                    continue
                ligne = self.solution.x_ejp[p][c.jour]
                sauvegarde.append((ligne, c.employe, ligne[c.employe]))
                ligne[c.employe] = p == c.apres
        return sauvegarde

    def evaluer(self, mouvement: Mouvement) -> int | None:
        """Coût du voisin faisable, ou None. Aucun changement persistant."""
        variations, touches = self._variations(mouvement)
        delta = self._delta(mouvement, variations)
        sauvegarde = self._modifier(mouvement)
        try:
            if all(_faisable_employe(self.solution, self.modele, e) for e in touches):
                return self.cout + delta
            return None
        finally:
            for ligne, e, valeur in reversed(sauvegarde):
                ligne[e] = valeur

    def accepter(self, mouvement: Mouvement) -> int:
        """Valide de nouveau puis applique un mouvement ; met à jour le cache."""
        cout = self.evaluer(mouvement)
        if cout is None:
            raise ValueError('Mouvement infaisable')
        variations, _ = self._variations(mouvement)
        self._modifier(mouvement)
        for (p, j), variation in variations.items():
            self._couverture[p][j] += variation
        self.cout = cout
        return cout
