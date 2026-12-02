"""Régression des familles de mouvements, de l'ordre et des budgets."""
import argparse
import unittest
from random import Random
from unittest.mock import patch

from nurse_rostering.contraintes import est_solution_faisable, fonction_objective
from nurse_rostering.evaluation import EtatRecherche
from nurse_rostering.experimentations import arguments_communs, configuration
from nurse_rostering.execution import executer_recherche
from nurse_rostering.metaheuristiques import voisinages, echantillon_evalue, echantillon_voisins
from nurse_rostering.objets import Employe, Modele, Poste, Solution
from nurse_rostering.recherche_locale import recherche_locale
from nurse_rostering.suivi_recherche import ControleRecherche, StatistiquesRecherche
from nurse_rostering.voisinages import Changement, FamilleVoisinage, Mouvement
from nurse_rostering.vns import vns
from nurse_rostering.tabou import recherche_tabou


def modele_test(n=1):
    return Modele(7, list(range(7)), [0],
                  [Employe([], 0, 7*480, 1, 7, 1, 1, [7, 7], {}, {}) for _ in range(n)],
                  [Poste(480, [], [0]*7, [10]*7, [3]*7),
                   Poste(360, [], [0]*7, [10]*7, [3]*7)])


class TestsRefonteVoisinages(unittest.TestCase):
    def test_n5_franchit_minimum_travail(self):
        m = modele_test()
        m.E[0].c_min = 2
        m.P[0].u_j[2:4] = [1, 1]
        s = Solution.vide(m)
        # Un jour de travail isolé au milieu de l'horizon est interdit.
        classiques = recherche_locale(s, m, voisinages(etendus=False))
        self.assertEqual(classiques, s)
        etendu = recherche_locale(s, m, voisinages())
        self.assertEqual(etendu.affectations[0], [None, None, 0, 0, None, None, None])
        self.assertEqual(fonction_objective(etendu, m), 0)
        self.assertTrue(est_solution_faisable(etendu, m))
        # Suppression du bloc, y compris si plusieurs types de poste s'y trouvent.
        mixte = Solution([[None, None, 0, 1, None, None, None]])
        retraits = [mv.appliquer(mixte, m) for mv in FamilleVoisinage(4)(mixte, m)]
        self.assertIn(s, retraits)

    def test_n6_temps_fixe_et_sequences(self):
        m = modele_test()
        emp = m.E[0]
        emp.t_min = emp.t_max = 960
        emp.c_min = emp.c_max = 2
        m.P[0].u_j[4:6] = [1, 1]
        s = Solution([[None, 0, 0, None, None, None, None]])
        self.assertTrue(est_solution_faisable(s, m))
        # Les quatre voisinages ne peuvent déplacer le bloc entier vers sa cible.
        self.assertGreater(fonction_objective(recherche_locale(s, m, voisinages(etendus=False)), m), 0)
        r = recherche_locale(s, m, voisinages())
        self.assertEqual(r.affectations[0], [None, None, None, None, 0, 0, None])
        self.assertEqual(fonction_objective(r, m), 0)
        self.assertTrue(est_solution_faisable(r, m))
        # Les échanges conservent exactement le multiensemble des postes.
        mixte = Solution([[0, 1, None, 1, 0, None, None]])
        for mv in FamilleVoisinage(5)(mixte, m):
            c = mv.appliquer(mixte, m)
            self.assertCountEqual(c.affectations[0], mixte.affectations[0])
            self.assertEqual(mv.inverse().appliquer(c, m), mixte)

    def test_tirage_et_enumeration_memes_familles(self):
        m = modele_test(3)
        s = Solution([[None, 0, 1, None, None, 0, 1],
                      [1, 0, None, 1, 0, None, None], [None]*7])
        for famille in voisinages():
            with self.subTest(famille=famille.nom):
                normal = [frozenset(mv.changements) for mv in famille(s, m)]
                permute = [frozenset(mv.changements) for mv in famille.propositions(s, m, Random(5))
                           if mv is not None]
                self.assertCountEqual(normal, permute)
                self.assertEqual(len(normal), len(set(normal)))
                rng = Random(31)
                ensemble = set(normal)
                for _ in range(300):
                    mv = famille.tirer(s, m, rng)
                    if mv is not None:
                        self.assertIn(frozenset(mv.changements), ensemble)
        self.assertEqual(list(FamilleVoisinage(5, 4)(s, m)), [])

    def test_budget_des_propositions_nulles(self):
        m = modele_test(4)
        m.P[0].u_j[0] = 4
        s = Solution.vide(m)
        stats = StatistiquesRecherche()
        r = recherche_locale(s, m, (FamilleVoisinage(1),), max_propositions=3,
                             statistiques=stats)
        self.assertEqual(r, s)
        self.assertEqual(stats.propositions, 3)
        self.assertEqual(stats.nuls_ou_doublons, 3)
        self.assertEqual(stats.evaluations_faisables, 0)
        self.assertEqual(stats.arret, 'budget_propositions')

    def test_delai_cooperatif_sur_voisinage_nul(self):
        m = modele_test(50)
        m.P[0].u_j[0] = 50
        s = Solution.vide(m)
        stats = StatistiquesRecherche()
        # Horloge virtuelle : pas de test flaky dépendant de la machine.
        instants = iter(i * 0.001 for i in range(10000))
        with patch('nurse_rostering.suivi_recherche.perf_counter', side_effect=lambda: next(instants)):
            r = recherche_locale(s, m, (FamilleVoisinage(1),), duree_max=0.01,
                                 statistiques=stats)
        self.assertEqual(r, s)
        self.assertEqual(stats.arret, 'budget_temps')
        self.assertGreater(stats.propositions, 0)
        self.assertLess(stats.propositions, 20)
        self.assertEqual(stats.nuls_ou_doublons, stats.propositions)

    def test_echantillonnages_identiques(self):
        m = modele_test(2)
        s = Solution([[0, 0, None, 1, None, None, 1], [1, None, None, 0, 0, 1, None]])
        etat = EtatRecherche(s, m)
        stats = StatistiquesRecherche()
        controle = ControleRecherche(300, None, stats)
        a = list(echantillon_voisins(s, m, Random(11), 300))
        b = list(echantillon_evalue(etat, Random(11), controle, 300))
        self.assertEqual([(mv, fonction_objective(sol, m)) for mv, sol in a], b)
        self.assertEqual(stats.propositions, 300)
        self.assertEqual(stats.propositions, stats.nuls_ou_doublons +
                         stats.evaluations_faisables + stats.rejets_infaisables)
        self.assertEqual(etat.solution, s)

    def test_validation_commune(self):
        m = modele_test()
        s = Solution([[0, None, None, None, None, None, None]])
        etat = EtatRecherche(s, m)
        invalides = [Mouvement(()), Mouvement((Changement(0, 0, 0, 0),)),
                    Mouvement((Changement(0, 0, False, 1),)),
                    Mouvement((Changement(False, 0, 0, 1),))]
        for mv in invalides:
            for f in (lambda: mv.appliquer(s, m), lambda: etat.evaluer(mv)):
                with self.assertRaises((ValueError, IndexError)):
                    f()
        self.assertEqual(etat.solution, s)

    def test_configuration_et_reproductibilite(self):
        m = modele_test(2)
        m.P[0].u_j = [1]*7
        s = Solution.vide(m)
        parser = argparse.ArgumentParser()
        arguments_communs(parser)
        for options in ([], ['--voisinages-classiques', '--ordre-vnd-fixe']):
            config = configuration(parser.parse_args(['--propositions', '300', *options]))
            self.assertEqual(config.voisinages_etendus, not options)
            self.assertEqual(config.ordre_vnd_fixe, bool(options))
            for algo in ('vns', 'tabou'):
                a, sa, _ = executer_recherche(s, m, algo, 5, config)
                b, sb, _ = executer_recherche(s, m, algo, 5, config)
                self.assertEqual(a, b)
                self.assertEqual(sa.propositions, sb.propositions)
                self.assertEqual([x[1:] for x in sa.convergence], [x[1:] for x in sb.convergence])


if __name__ == '__main__':
    unittest.main()
