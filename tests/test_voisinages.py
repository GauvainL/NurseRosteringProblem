import unittest
from nurse_rostering.objets import Modele, Employe, Poste, Solution
from nurse_rostering.contraintes import est_solution_faisable, fonction_objective
from nurse_rostering.voisinages import (changements_simples, echanges_jour, echanges_bloc, voisins_faisables)
from nurse_rostering.recherche_locale import recherche_locale

class TestsVoisinages(unittest.TestCase):
    def setUp(self):
        self.m = Modele(7, list(range(7)), [0],
            [Employe([],0,3360,1,7,1,1,[7],{}, {}) for _ in range(2)],
            [Poste(480,[],[1]*7,[5]*7,[3]*7)])
        self.s = Solution.vide(self.m)

    def test_descente(self):
        r = recherche_locale(self.s,self.m)
        self.assertTrue(est_solution_faisable(r,self.m))
        self.assertEqual(fonction_objective(r,self.m),0)
        self.assertEqual(fonction_objective(self.s,self.m),35)

    def test_inverse(self):
        for m in changements_simples(self.s,self.m):
            r = m.appliquer(self.s,self.m)
            self.assertEqual(m.inverse().appliquer(r,self.m),self.s)

    def test_echanges(self):
        self.s.affectations[0][0] = 0
        for g in (echanges_jour, echanges_bloc):
            voisins = list(voisins_faisables(self.s,self.m,g))
            self.assertTrue(voisins)
            for m,r in voisins:
                self.assertEqual(r.calculer_couverture(self.m),self.s.calculer_couverture(self.m))
                self.assertEqual(m.inverse().appliquer(r,self.m),self.s)

    def test_repos_impose(self):
        self.m.E[0].R = [0]
        for _,r in voisins_faisables(self.s,self.m,changements_simples):
            self.assertIsNone(r.affectations[0][0])

    def test_budget(self):
        self.assertEqual(recherche_locale(self.s,self.m,max_evaluations=0),self.s)

if __name__ == '__main__': unittest.main()
