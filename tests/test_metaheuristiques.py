import unittest
from pathlib import Path
from itertools import combinations
from nurse_rostering.lecture_ecriture import lire_donnees
from random import Random
from nurse_rostering.objets import Modele, Employe, Poste, Solution
from nurse_rostering.contraintes import est_solution_faisable, fonction_objective
from nurse_rostering.voisinages import Changement, Mouvement
from nurse_rostering.recherche_locale import recherche_locale
from nurse_rostering.metaheuristiques import (voisinages, mouvement_aleatoire, echantillon_voisins,
                               echanges_jours_employe)
from nurse_rostering.vns import vns
from nurse_rostering.tabou import recherche_tabou, memoriser, est_tabou, admissible


class TestsMetaheuristiques(unittest.TestCase):
    def setUp(self):
        self.m = Modele(7, list(range(7)), [0],
                        [Employe([], 0, 3360, 1, 7, 1, 1, [7], {}, {}) for _ in range(2)],
                        [Poste(480, [], [1]*7, [5]*7, [3]*7)])
        self.s = Solution.vide(self.m)

    def test_optimisation_et_reproductibilite(self):
        for algo in (vns, recherche_tabou):
            with self.subTest(algo=algo.__name__):
                original = self.s.copie()
                r = algo(self.s, self.m, max_iterations=30, graine=42)
                self.assertEqual(self.s, original)
                self.assertTrue(est_solution_faisable(r, self.m))
                self.assertEqual(fonction_objective(r, self.m), 0)
                self.assertEqual(r, algo(self.s, self.m, max_iterations=30, graine=42))
                self.assertIsNot(r, self.s)

    def test_budget_nul(self):
        for algo in (vns, recherche_tabou):
            r = algo(self.s, self.m, max_iterations=0)
            self.assertEqual(r, self.s)
            self.assertIsNot(r, self.s)
            r.affectations[0][0] = 0
            self.assertIsNone(self.s.affectations[0][0])

    def test_entree_invalide(self):
        self.m.E[0].t_min = 480
        for algo in (vns, recherche_tabou):
            with self.assertRaises(ValueError):
                algo(self.s, self.m)

    def test_aucun_voisin(self):
        for e in self.m.E:
            e.t_max = 0
        for algo in (vns, recherche_tabou):
            self.assertEqual(algo(self.s, self.m, max_iterations=5,
                                  max_tentatives=20, graine=42), self.s)

    def test_attributs_tabou_et_aspiration(self):
        m = Mouvement((Changement(0, 2, None, 0),))
        inverse = m.inverse()
        memoire = {}
        memoriser(m, memoire, iteration=3, duree=2)
        self.assertTrue(est_tabou(inverse, memoire, 4))
        self.assertTrue(est_tabou(inverse, memoire, 5))
        self.assertFalse(est_tabou(inverse, memoire, 6))
        self.assertFalse(admissible(inverse, memoire, 4, 10, 10))
        self.assertTrue(admissible(inverse, memoire, 4, 9, 10))
        autre = Mouvement((Changement(1, 2, 0, None),))
        self.assertFalse(est_tabou(autre, memoire, 4))

    def test_voisinage_n4_temps_fixe(self):
        self.m.E = self.m.E[:1]
        self.m.E[0].t_min = self.m.E[0].t_max = 480
        self.m.P[0].u_j = [0, 1, 0, 0, 0, 0, 0]
        s = Solution([[0 if j == 0 else None for j in range(7)]])
        self.assertTrue(est_solution_faisable(s, self.m))
        # Les trois voisinages initiaux ne permettent aucun mouvement faisable.
        self.assertEqual(recherche_locale(s, self.m), s)
        self.assertEqual(fonction_objective(recherche_locale(s, self.m, voisinages()), self.m), 0)
        for m in echanges_jours_employe(s, self.m):
            r = m.appliquer(s, self.m)
            self.assertEqual(sum(p is not None for p in r.affectations[0]), 1)

    def test_echantillonnage_coherent_et_sans_doublons(self):
        self.s.affectations[0][0] = 0
        self.s.affectations[1][1] = 0
        rng = Random(23)
        for k, generateur in enumerate(voisinages()):
            possible = {frozenset(m.changements) for m in generateur(self.s, self.m)}
            for _ in range(100):
                m = mouvement_aleatoire(self.s, self.m, k, rng)
                if m is not None:
                    self.assertIn(frozenset(m.changements), possible)
        vus = set()
        for m, r in echantillon_voisins(self.s, self.m, rng, 300):
            self.assertTrue(est_solution_faisable(r, self.m))
            cle = frozenset(m.changements)
            self.assertNotIn(cle, vus)
            vus.add(cle)
        self.assertTrue(vus)

    def test_parametres(self):
        for algo in (vns, recherche_tabou):
            for kwargs in ({'max_iterations': -1}, {'max_tentatives': 0}, {'taille_bloc': 1}):
                with self.assertRaises(ValueError):
                    algo(self.s, self.m, **kwargs)


    def test_instance1(self):
        chemin = Path(__file__).resolve().parents[1] / 'Instances' / 'Instance1.txt'
        if not chemin.is_file():
            self.skipTest('Instance1.txt absente')
        modele, _, _ = lire_donnees(str(chemin))
        # Construction indépendante de PyChoco, réservée à cette petite instance.
        self.assertEqual(len(modele.P), 1)
        initiale = Solution.vide(modele)
        for e, emp in enumerate(modele.E):
            for jours in combinations([j for j in modele.J if j not in emp.R],
                                      emp.t_min // modele.P[0].d_min):
                for j in modele.J:
                    initiale.affectations[e][j] = 0 if j in jours else None
                if est_solution_faisable(initiale, modele, e):
                    break
            else:
                self.fail(f'Aucun planning initial pour employé {e}')
        self.assertTrue(est_solution_faisable(initiale, modele))
        cout_initial = fonction_objective(initiale, modele)
        for algo in (vns, recherche_tabou):
            with self.subTest(algo=algo.__name__):
                r = algo(initiale, modele, max_iterations=20, max_tentatives=100, graine=42)
                self.assertTrue(est_solution_faisable(r, modele))
                self.assertLess(fonction_objective(r, modele), cout_initial)


if __name__ == '__main__':
    unittest.main()
