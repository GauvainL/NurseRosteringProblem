"""Budgets, enchaînement, reproductibilité et intégration de l'hybride."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nurse_rostering.analyse_resultats import analyser, lire_csv, synthetiser
from nurse_rostering.contraintes import est_solution_faisable, fonction_objective
from nurse_rostering.execution import ConfigurationRecherche, executer_recherche
from nurse_rostering.experimentations import campagne
from nurse_rostering.hybride import STRATEGIES_HYBRIDES, recherche_hybride
from nurse_rostering.lecture_ecriture import lire_donnees
from nurse_rostering.suivi_recherche import StatistiquesRecherche
from nurse_rostering.vns import vns
from nurse_rostering.tabou import recherche_tabou
from tests.test_experimentations import INSTANCE, initiale_test


@unittest.skipUnless(INSTANCE.exists(), 'Instance1 absente')
class TestsHybride(unittest.TestCase):
    def setUp(self):
        self.m, *_ = lire_donnees(str(INSTANCE))
        self.s = initiale_test(self.m)

    def verifier_stats(self, resultat, stats, budget, iterations):
        self.assertTrue(est_solution_faisable(resultat, self.m))
        self.assertEqual(stats.cout_initial, fonction_objective(self.s, self.m))
        self.assertEqual(stats.cout_final, fonction_objective(resultat, self.m))
        self.assertLessEqual(stats.cout_final, stats.cout_initial)
        self.assertLessEqual(stats.propositions, budget)
        self.assertLessEqual(stats.iterations, iterations)
        self.assertEqual(stats.propositions, stats.evaluations_faisables +
                         stats.rejets_infaisables + stats.nuls_ou_doublons)
        self.assertEqual(stats.convergence[0][1:], (0, stats.cout_initial))
        self.assertEqual(stats.convergence[-1][2], stats.cout_final)
        for (t,n,c), (t2,n2,c2) in zip(stats.convergence, stats.convergence[1:]):
            self.assertLessEqual(t, t2)
            self.assertLessEqual(n, n2)
            self.assertGreater(c, c2)
        self.assertLessEqual(stats.convergence[-1][0], stats.duree_secondes)
        self.assertLessEqual(stats.convergence[-1][1], stats.propositions)

    def test_strategies_et_reproductibilite(self):
        original = self.s.copie()
        for strategie in STRATEGIES_HYBRIDES:
            with self.subTest(strategie=strategie):
                config = ConfigurationRecherche(duree_max=None, max_propositions=601,
                                                max_iterations=80, strategie_hybride=strategie)
                a, sa, _ = executer_recherche(self.s, self.m, 'hybride', 42, config)
                b, sb, _ = executer_recherche(self.s, self.m, 'hybride', 42, config)
                self.assertEqual(a,b)
                self.assertEqual([x[1:] for x in sa.convergence], [x[1:] for x in sb.convergence])
                self.verifier_stats(a, sa, 601, 80)
                self.assertEqual(self.s, original)

    def test_transmission_et_budgets_phases(self):
        for strategie, ordre in [('vns-tabou', ['vns','tabou']),
                                 ('tabou-vns', ['tabou','vns']),
                                 ('alternance', ['vns','tabou','vns','tabou'])]:
            appels = []
            def envelopper(nom, algo):
                def appel(s, m, **kwargs):
                    r = algo(s, m, **kwargs)
                    appels.append((nom, s.copie(), r.copie(), kwargs))
                    return r
                return appel
            stats = StatistiquesRecherche()
            with patch('nurse_rostering.hybride.vns', side_effect=envelopper('vns', vns)), \
                 patch('nurse_rostering.hybride.recherche_tabou', side_effect=envelopper('tabou', recherche_tabou)):
                r = recherche_hybride(self.s, self.m, strategie=strategie, max_iterations=80,
                                      max_propositions=600, graine=42, statistiques=stats)
            self.assertEqual([a[0] for a in appels], ordre)
            self.assertEqual(appels[0][1], self.s)
            self.assertEqual(appels[-1][2], r)
            for a,b in zip(appels, appels[1:]):
                self.assertEqual(a[2], b[1])
            self.assertEqual(sum(a[3]['statistiques'].propositions for a in appels), stats.propositions)
            self.verifier_stats(r, stats, 600, 80)

    def test_budgets_nuls_et_petits(self):
        for kw in ({'max_propositions':0}, {'max_iterations':0}, {'duree_max':0}):
            stats = StatistiquesRecherche()
            r = recherche_hybride(self.s,self.m,statistiques=stats,**kw)
            self.assertEqual(r,self.s)
            self.assertIsNot(r,self.s)
            self.assertEqual(stats.propositions,0)
        for budget in (1,2,3,7):
            stats = StatistiquesRecherche()
            r = recherche_hybride(self.s,self.m,max_propositions=budget,graine=42,statistiques=stats)
            self.verifier_stats(r,stats,budget,100)

    def test_parametres(self):
        for kw in ({'strategie':'inconnue'},{'cycles':0},{'max_iterations':-1},
                   {'max_propositions':-1},{'duree_max':-1},{'taille_bloc':1}):
            with self.assertRaises(ValueError):
                recherche_hybride(self.s,self.m,**kw)
        for kw in ({'strategie_hybride': 'inconnue'}, {'cycles_hybrides': 0}):
            with self.assertRaises(ValueError):
                ConfigurationRecherche(**kw)
        c = ConfigurationRecherche(strategie_hybride='tabou-vns', cycles_hybrides=3)
        self.assertEqual(c.strategie_hybride,'tabou-vns')
        self.assertEqual(c.cycles_hybrides,3)

    def test_budget_temporel_partage(self):
        stats = StatistiquesRecherche()
        r = recherche_hybride(self.s,self.m,duree_max=.05,max_propositions=100000,
                              graine=42,statistiques=stats)
        self.verifier_stats(r,stats,100000,100)
        # Pas de contrainte de temps réel stricte : le budget est coopératif.
        self.assertIn(stats.arret, ('budget_temps','iterations','phases','cout_nul'))

    def test_campagne_et_comparaisons(self):
        with tempfile.TemporaryDirectory() as d:
            sortie = Path(d)/'campagne'
            c = ConfigurationRecherche(duree_max=None,max_propositions=150)
            self.assertEqual(campagne([INSTANCE],sortie,[42],('vns','tabou','hybride'),c,
                                      constructeur=initiale_test),0)
            lignes = lire_csv(sortie/'resultats.csv')
            self.assertEqual(len(lignes),3)
            self.assertEqual(len({r['sha256_initiale'] for r in lignes}),1)
            self.assertTrue((sortie/'solutions'/'Instance1'/'hybride_42.ros').is_file())
            synthese,paires = analyser(sortie)
            self.assertEqual(len(synthese),3)
            self.assertEqual(len(paires),3)
            self.assertEqual(len(lire_csv(sortie/'analyse'/'comparaisons_appariees.csv')),3)
            self.assertEqual({(p['algorithme_a'], p['algorithme_b']) for p in paires},
                             {('vns','tabou'), ('vns','hybride'), ('tabou','hybride')})
            self.assertIn('Paires complètes : 1/1',(sortie/'analyse'/'bilan.txt').read_text(encoding='utf-8'))
            self.assertEqual(len(synthetiser([r for r in lignes if r['algorithme']!='vns'])[1]),1)
            lignes[-1]['sha256_initiale']='different'
            with self.assertRaises(ValueError): synthetiser(lignes)
