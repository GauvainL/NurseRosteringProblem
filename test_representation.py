"""Régression de la migration 2D : modèle mathématique, coût et adaptateur."""
import importlib.util
import sys
import tempfile
import unittest
from itertools import product
from pathlib import Path
from random import Random
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree as ET

from objets import Employe, Modele, Poste, Solution
from contraintes import (contrainte_1, contrainte_2, contrainte_3, contrainte_4,
                         contrainte_5_6, contrainte_7, contrainte_8, contrainte_9,
                         contrainte_10, est_solution_faisable, fonction_objective)
from lecture_ecriture import sauvegarder_solution_ros
from voisinages import Changement, Mouvement
from evaluation import EtatRecherche


def modele_test():
    return Modele(7, list(range(7)), [0], [
        Employe([3], 0, 3360, 2, 4, 2, 1, [5, 6],
                {(0, 0): 2, (0, 1): 3}, {(1, 0): 7}),
        Employe([], 0, 3360, 1, 7, 1, 1, [7, 7], {}, {})], [
        Poste(480, [1], [1]*7, [10]*7, [3]*7),
        Poste(360, [], [1]*7, [5]*7, [2]*7)])


def reference_binaire(sol, m, e):
    """Formules (2)-(9) sur x, indépendantes du parcours fusionné."""
    h, emp = m.h, m.E[e]
    x = [[int(p == q) for q in sol.affectations[e]] for p in range(len(m.P))]
    t = [sum(x[p][j] for p in range(len(m.P))) for j in m.J]
    return (
        all(x[p][j] + x[q][j+1] <= 1 for p, poste in enumerate(m.P)
            for q in poste.I for j in range(h-1)),
        all(sum(ligne) <= emp.m_max_p[p] for p, ligne in enumerate(x)),
        emp.t_min <= sum(sum(ligne)*m.P[p].d_min for p, ligne in enumerate(x)) <= emp.t_max,
        all(sum(t[d:d+emp.c_max+1]) <= emp.c_max for d in range(h-emp.c_max)) and
        all(t[d]+s-sum(t[d+1:d+s+1])+t[d+s+1] > 0
            for s in range(1, emp.c_min) for d in range(h-s-1)),
        all(2-t[d]+sum(t[d+1:d+s+1])-t[d+s+1] > 0
            for s in range(1, emp.r_min) for d in range(h-s-1)),
        sum(bool(t[7*w+5] or t[7*w+6]) for w in m.W) <= emp.w_max,
        all(t[j] == 0 for j in emp.R),
    )


class TestsRepresentation(unittest.TestCase):
    def test_structure_et_copie(self):
        m = modele_test()
        s = Solution.vide(m)
        self.assertTrue(s.valide(m))
        s.affectations[0][0] = 0
        self.assertIsNone(s.affectations[1][0])
        copie = s.copie()
        copie.affectations[0][0] = 1
        self.assertEqual(s.affectations[0][0], 0)
        for p in (False, True, -1, 2, 0.0, [0, 1]):
            copie.affectations[0][0] = p
            self.assertFalse(est_solution_faisable(copie, m))
            with self.assertRaises(ValueError):
                fonction_objective(copie, m)
        self.assertFalse(est_solution_faisable(Solution([[None]*6]*2), m))

    def test_equivalence_exhaustive_contraintes(self):
        m = modele_test()
        rng = Random(31)
        s = Solution.vide(m)
        fonctions = (contrainte_2, contrainte_3, contrainte_4, contrainte_5_6,
                     contrainte_7, contrainte_8, contrainte_9)
        # 3^7 = 2187 plannings, avec des bornes variées.
        for ligne in product((None, 0, 1), repeat=7):
            s.affectations[0] = list(ligne)
            emp = m.E[0]
            emp.c_min = rng.randrange(1, 4)
            emp.c_max = rng.randrange(emp.c_min, 8)
            emp.r_min = rng.randrange(1, 4)
            emp.w_max = rng.randrange(2)
            emp.t_min = rng.randrange(4)*360
            emp.t_max = emp.t_min + rng.randrange(1, 8)*480
            emp.m_max_p = [rng.randrange(8), rng.randrange(8)]
            attendu = reference_binaire(s, m, 0)
            self.assertTrue(contrainte_1(s, 0))
            self.assertEqual(tuple(f(s, m, 0) for f in fonctions), attendu)
            self.assertEqual(est_solution_faisable(s, m, 0), all(attendu))

    def test_weekends_et_couverture(self):
        m = modele_test()
        s = Solution([[0, 1, None, None, None, 1, None],
                      [1, None, None, None, None, 1, 0]])
        self.assertEqual(s.calculer_t_ew(m), [[True, True]])
        self.assertEqual(s.effectifs(m), [[1,0,0,0,0,0,1], [1,1,0,0,0,2,0]])
        manques, excedents = s.calculer_couverture(m)
        self.assertEqual(manques[0][1], 1)
        self.assertEqual(excedents[1][5], 1)
        self.assertTrue(contrainte_10(s, m))
        # 3 (souhait), 50 (manques poste 0), 20 (manques poste 1), 2 (excédent poste 1).
        self.assertEqual(fonction_objective(s, m), 3+50+20+2)

    def test_export_poste_zero_et_repos(self):
        s = Solution([[0, None, 1, None, None, None, None]])
        with tempfile.TemporaryDirectory() as d:
            fichier = Path(d)/'solution.ros'
            sauvegarder_solution_ros(s, 'Instance1.txt', str(fichier), ['A'], ['D','N'], 7)
            racine = ET.parse(fichier).getroot()
            self.assertEqual([(a.findtext('Day'), a.findtext('Shift'))
                              for a in racine.findall('Employee/Assign')], [('0','D'),('2','N')])

    def test_mouvements_rejettent_les_booleens(self):
        m = modele_test()
        s = Solution.vide(m)
        etat = EtatRecherche(s, m)
        for p in (True, False, -1, 2, 0.0):
            mouvement = Mouvement((Changement(0, 0, None, p),))
            with self.assertRaises(IndexError):
                mouvement.appliquer(s, m)
            with self.assertRaises(IndexError):
                etat.evaluer(mouvement)
            self.assertEqual(etat.solution, s)

    def test_adaptateur_choco_sans_solveur(self):
        # Charge le module sous un nom isolé : on teste uniquement la frontière
        # de représentation, sans prétendre exécuter PyChoco.
        spec = importlib.util.spec_from_file_location('_choco_test', Path(__file__).with_name('choco.py'))
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'pychoco': SimpleNamespace(Model=object)}):
            spec.loader.exec_module(module)
        m = modele_test()
        s = Solution.vide(m)
        s.affectations[0][0] = 0
        def variables(sol):
            return [[[SimpleNamespace(get_lb=lambda v=v: v, get_ub=lambda v=v: v,
                                      get_value=lambda v=v: v)
                      for e in range(len(m.E))
                      for v in [int(sol.affectations[e][j] == p)]]
                     for j in m.J] for p in range(len(m.P))]
        x = variables(s)
        self.assertEqual(module.recompleter_solution(m, x, []), s)
        autre = s.copie()
        autre.affectations[0][0] = 1
        y = variables(autre)
        with self.assertRaises(ValueError):
            module.recompleter_solution(m, y, [], s, [(1,0,0)])
        self.assertEqual(module.recompleter_solution(m, y, [], s, [(0,0,0),(1,0,0)]), autre)
        x[1][0][0] = y[1][0][0]
        with self.assertRaises(ValueError):
            module.recompleter_solution(m, x, [])

    @unittest.skipUnless(importlib.util.find_spec('pychoco'), 'PyChoco non installé')
    def test_integration_choco(self):
        from choco import construire_solution_faisable, reparer_solution
        m = modele_test()
        m.E[0].t_min = 480
        s = construire_solution_faisable(m)
        self.assertIsNotNone(s)
        self.assertTrue(est_solution_faisable(s, m))
        self.assertEqual(reparer_solution(m, s, []), s)
        r = reparer_solution(m, s, [(p,j,0) for p in range(len(m.P)) for j in m.J])
        self.assertIsNotNone(r)
        self.assertTrue(est_solution_faisable(r, m))
        self.assertEqual(r.affectations[1], s.affectations[1])


if __name__ == '__main__':
    unittest.main()
