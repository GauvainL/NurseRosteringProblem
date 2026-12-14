"""Tests de la formulation compacte, avec et sans le solveur natif.

Le modèle symbolique ci-dessous ne simule pas la propagation de Choco :
il vérifie seulement les relations effectivement postées, sur des affectations
concrètes, avec les auxiliaires déterminés par le planning.
"""
import importlib.util
import sys
import unittest
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from nurse_rostering.contraintes import est_solution_faisable
from nurse_rostering.objets import Solution
from tests.test_representation import modele_test, reference_binaire
from tests.test_experimentations import INSTANCE
from nurse_rostering.lecture_ecriture import lire_donnees


class Variable:
    def __init__(self, domaine, nom):
        self.domaine = domaine
        self.nom = nom
        self.valeur = None

    def get_lb(self):
        return self.valeur if self.valeur is not None else min(self.domaine)

    def get_ub(self):
        return self.valeur if self.valeur is not None else max(self.domaine)

    def get_value(self):
        return self.valeur


class ModeleSymbolique:
    """Enregistre les prédicats postés et énumère uniquement les petits cas."""
    def __init__(self):
        self.variables = []
        self.relations = []
        self.tables = []
        self.sum_bounds = []
        self.etat = 'TERMINATED'

    def intvar(self, lb, ub=None, name=None):
        d = list(lb) if isinstance(lb, list) else list(range(lb, (lb if ub is None else ub)+1))
        v = Variable(d, name)
        self.variables.append(v)
        return v

    def _contrainte(self, predicat):
        return SimpleNamespace(post=lambda: self.relations.append(predicat))

    def table(self, variables, tuples):
        autorises = set(map(tuple, tuples))
        self.tables.append(autorises)
        return self._contrainte(lambda: tuple(v.valeur for v in variables) in autorises)

    def count(self, valeur, variables, nombre):
        return self._contrainte(lambda: sum(v.valeur == valeur for v in variables) == nombre.valeur)

    def element(self, x, table, index, offset=0):
        return self._contrainte(lambda: x.valeur == table[index.valeur-offset])

    def max(self, x, variables):
        return self._contrainte(lambda: x.valeur == max(v.valeur for v in variables))

    def scalar(self, variables, coefficients, op, rhs):
        def predicat():
            a = sum(v.valeur*c for v,c in zip(variables, coefficients))
            return {'<=': a <= rhs, '>=': a >= rhs, '=': a == rhs}[op]
        if len(variables) != len(coefficients):
            raise AssertionError('Coefficients incohérents')
        return self._contrainte(predicat)

    def sum(self, variables, op, rhs):
        self.sum_bounds.append((op, rhs))
        return self.scalar(variables, [1]*len(variables), op, rhs)

    def compatible(self, ligne):
        for v in self.variables:
            role, i = v.nom.split('_')
            i = int(i)
            if role == 'a':
                v.valeur = ligne[i]
            elif role == 'nombre':
                v.valeur = ligne.count(i+1)
            elif role == 'travail':
                v.valeur = int(ligne[i] != 0)
            elif role == 'weekend':
                v.valeur = int(any(ligne[7*i+5:7*i+7]))
            else:
                raise AssertionError(role)
        return (all(v.valeur in v.domaine for v in self.variables)
                and all(r() for r in self.relations))

    def get_solver(self):
        return self

    def limit_time(self, valeur):
        self.limite = valeur

    def get_search_state(self):
        return self.etat

    def set_activity_based_search(self, *variables):
        self.search_variables = variables

    def solve(self):
        domaines = [v.domaine for v in self.variables if v.nom.startswith('a_')]
        return any(self.compatible(ligne) for ligne in product(*domaines))

    def find_solution(self):
        return SimpleNamespace() if self.solve() else None


def module_symbolique():
    spec = importlib.util.spec_from_file_location('nurse_rostering._choco_compact_test', Path(__file__).resolve().parents[1] / 'nurse_rostering' / 'choco.py')
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {'pychoco': SimpleNamespace(Model=ModeleSymbolique)}):
        spec.loader.exec_module(module)
    return module


class TestsChocoSymbolique(unittest.TestCase):
    def setUp(self):
        self.choco = module_symbolique()
        self.m = modele_test()

    def test_equivalence_formules(self):
        m = self.m
        emp = m.E[0]
        # Vérifie plusieurs contrats, dont maxima nuls et temps minimum non nul.
        for c_min, c_max, r_min, w_max, t_min, t_max, maxima in (
                (2,4,2,1,480,1800,[5,6]), (1,7,1,0,0,3360,[7,7]),
                (3,3,3,1,360,1440,[0,4]), (0,0,0,0,0,0,[0,0])):
            emp.c_min, emp.c_max, emp.r_min, emp.w_max = c_min,c_max,r_min,w_max
            emp.t_min, emp.t_max, emp.m_max_p = t_min,t_max,maxima
            modele, variables = self.choco.creer_modele_employe(m,0)
            self.assertEqual(len(variables),m.h)
            s = Solution.vide(m)
            for ligne in product((0,1,2), repeat=m.h):
                s.affectations[0] = [p-1 if p else None for p in ligne]
                self.assertEqual(modele.compatible(ligne), all(reference_binaire(s,m,0)), ligne)

    def test_borne_jours_travailles_tient_compte_des_quotas(self):
        employe = self.m.E[0]
        self.m.P[1].d_min = 600
        employe.m_max_p = [7, 1]
        employe.t_min = 2400

        modele, _ = self.choco.creer_modele_employe(self.m, 0)

        self.assertIn(('>=', 5), modele.sum_bounds)

    def test_transitions_filtrees_par_domaines_journaliers(self):
        domaines = [[0, 1] for _ in self.m.J]

        modele, _ = self.choco.creer_modele_employe(self.m, 0, domaines)

        attendues = {
            tuple(t) for t in self.choco._transitions(self.m)
            if t[0] in (0, 1) and t[1] in (0, 1)
        }
        self.assertTrue(modele.tables)
        self.assertTrue(all(table == attendues for table in modele.tables))

    def test_decomposition_et_copie(self):
        self.m.E[0].t_min = 480
        with patch.object(self.choco, '_creer_modele_employe', wraps=self.choco._creer_modele_employe) as creer:
            s = self.choco.construire_solution_faisable(self.m)
            self.assertTrue(est_solution_faisable(s,self.m))
            self.assertEqual(creer.call_count, len(self.m.E))
            original = s.copie()
            creer.reset_mock()
            r = self.choco.reparer_jours(self.m,s,[(0,j) for j in self.m.J])
            self.assertTrue(est_solution_faisable(r,self.m))
            self.assertEqual(creer.call_count,1)
            self.assertEqual(r.affectations[1], s.affectations[1])
            self.assertEqual(s,original)
            creer.reset_mock()
            self.assertEqual(self.choco.reparer_solution(self.m,s,[]),s)
            self.assertEqual(creer.call_count,0)

    def test_semantique_ancienne_reparation(self):
        s = Solution.vide(self.m)
        s.affectations[0][0] = 0
        self.assertTrue(est_solution_faisable(s,self.m))
        with patch.object(self.choco,'_reparer',wraps=self.choco._reparer) as reparer:
            self.assertEqual(self.choco.reparer_solution(self.m,s,[(1,0,0)]),s)
            self.assertEqual(reparer.call_args.args[2],{})
            self.choco.reparer_solution(self.m,s,[(0,0,0)])
            self.assertEqual(reparer.call_args.args[2][0][0],[0,1])
            self.choco.reparer_solution(self.m,s,[(0,0,0),(1,0,0)])
            self.assertEqual(reparer.call_args.args[2][0][0],[0,1,2])
            self.choco.reparer_solution(self.m,s,[(1,1,0)])
            self.assertEqual(reparer.call_args.args[2][0][1],[0,2])
        for coord in [(-1,0,0),(0,7,0),(0,0,2),(True,0,0)]:
            with self.assertRaises(IndexError):
                self.choco.reparer_solution(self.m,s,[coord])

    def test_reparation_infaisable(self):
        s = Solution.vide(self.m)
        self.m.E[1].t_min = 480
        self.assertIsNone(self.choco.reparer_jours(self.m,s,[(0,0)]))
        self.m.E[1].t_min = 0
        self.m.E[0].R = [0]
        s.affectations[0][0] = 0
        self.assertIsNone(self.choco.reparer_jours(self.m,s,[]))
        self.assertTrue(est_solution_faisable(self.choco.reparer_jours(self.m,s,[(0,0)]),self.m))
        self.m.E[0].m_max_p = [0,0]
        self.m.E[0].t_min = 480
        self.assertIsNone(self.choco.construire_solution_faisable(self.m))

    def test_budget_et_etat_solveur(self):
        with self.assertRaises(TimeoutError):
            self.choco.construire_solution_faisable(self.m,duree_max=0)
        with self.assertRaises(ValueError):
            self.choco.construire_solution_faisable(self.m,duree_max=-1)
        for etat, exception in [('TERMINATED',None),('STOPPED',TimeoutError),('KILLED',RuntimeError)]:
            solveur = SimpleNamespace(find_solution=lambda:None, limit_time=lambda t:None,
                                      set_activity_based_search=lambda *vs:None,
                                      get_search_state=lambda:etat)
            with patch.object(self.choco,'_creer_modele_employe',return_value=(
                    SimpleNamespace(get_solver=lambda:solveur),[])):
                if exception is None:
                    self.assertIsNone(self.choco.construire_solution_faisable(self.m,duree_max=10))
                else:
                    with self.assertRaises(exception):
                        self.choco.construire_solution_faisable(self.m,duree_max=10)

    def test_find_solution_avec_etat_terminated(self):
        variable = Variable([0], 'a_0')
        variable.valeur = 0
        solveur = SimpleNamespace(find_solution=lambda:SimpleNamespace(),
                                  set_activity_based_search=lambda *vs:None,
                                  get_search_state=lambda:'TERMINATED')
        modele = SimpleNamespace(get_solver=lambda:solveur)
        with patch.object(self.choco,'_creer_modele_employe',
                          return_value=(modele,[variable])):
            ligne = self.choco._resoudre_employe(
                self.m, 0, None, self.choco._transitions(self.m), None)
        self.assertEqual(ligne,[None])


@unittest.skipUnless(importlib.util.find_spec('pychoco'), 'PyChoco non installé')
class TestsChocoNatif(unittest.TestCase):
    def test_instance1(self):
        if not INSTANCE.exists():
            self.skipTest('Instance1 absente')
        from nurse_rostering.choco import construire_solution_faisable, reparer_jours
        m, *_ = lire_donnees(str(INSTANCE))
        s = construire_solution_faisable(m,duree_max=30)
        self.assertIsNotNone(s)
        self.assertTrue(est_solution_faisable(s,m))
        r = reparer_jours(m,s,[(0,j) for j in m.J],duree_max=15)
        self.assertIsNotNone(r)
        self.assertEqual(r.affectations[1:],s.affectations[1:])
        self.assertTrue(est_solution_faisable(r,m))

    def test_ensemble_solutions(self):
        from nurse_rostering.choco import creer_modele_employe, _extraire_affectations
        m = modele_test()
        m.E[0].t_min = 480
        modele, a = creer_modele_employe(m,0)
        solveur = modele.get_solver()
        solveur.limit_time('30s')
        obtenues = set()
        while solveur.solve():
            ligne = tuple(_extraire_affectations(a,len(m.P)))
            self.assertNotIn(ligne,obtenues)
            obtenues.add(ligne)
        self.assertEqual(solveur.get_search_state(),'TERMINATED')
        attendues = set()
        s = Solution.vide(m)
        for ligne in product((None,0,1),repeat=m.h):
            s.affectations[0] = list(ligne)
            if all(reference_binaire(s,m,0)):
                attendues.add(ligne)
        self.assertEqual(obtenues,attendues)


if __name__ == '__main__':
    unittest.main()
