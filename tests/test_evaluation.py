"""Tests d'équivalence de l'évaluation incrémentale et du budget partagé."""
import unittest
from random import Random
from unittest.mock import patch
from nurse_rostering.objets import Modele, Employe, Poste, Solution
from nurse_rostering.contraintes import est_solution_faisable, fonction_objective
from nurse_rostering.evaluation import EtatRecherche
from nurse_rostering.suivi_recherche import StatistiquesRecherche
from nurse_rostering.metaheuristiques import voisinages, mouvement_aleatoire
from nurse_rostering.voisinages import Changement, Mouvement
from nurse_rostering.recherche_locale import recherche_locale
from nurse_rostering.vns import vns
from nurse_rostering.tabou import recherche_tabou


class TestsEvaluation(unittest.TestCase):
    def setUp(self):
        rng = Random(23)
        self.m = Modele(14, list(range(14)), [0, 1], [
            Employe([5], 0, 4000, 2, 4, 2, 1, [7, 5],
                {(j,p):rng.randrange(6) for j in range(14) for p in range(2)},
                {(j,p):rng.randrange(6) for j in range(14) for p in range(2)})
            for _ in range(3)], [
                Poste(480, [1], [rng.randrange(4) for _ in range(14)], [7]*14,[3]*14),
                Poste(360, [], [rng.randrange(4) for _ in range(14)], [11]*14,[2]*14)])
        self.s = Solution.vide(self.m)

    def verifier_mouvement(self, etat, mouvement):
        avant = etat.solution.copie()
        cout_avant = etat.cout
        r = mouvement.appliquer(avant, self.m)
        attendu = fonction_objective(r, self.m) if est_solution_faisable(r, self.m) else None
        self.assertEqual(etat.evaluer(mouvement), attendu)
        self.assertEqual(etat.solution, avant)
        self.assertEqual(etat.cout, cout_avant)
        return attendu, r

    def test_equivalence_sur_suite_de_mouvements(self):
        rng = Random(12)
        etat = EtatRecherche(self.s, self.m)
        acceptes = rejetes = 0
        for i in range(3600):
            mouvement = mouvement_aleatoire(etat.solution, self.m, i % 6, rng)
            if mouvement is None:
                continue
            cout, r = self.verifier_mouvement(etat, mouvement)
            if cout is None:
                rejetes += 1
            elif rng.random() < 0.6:
                acceptes += 1
                self.assertEqual(etat.accepter(mouvement), cout)
                self.assertEqual(etat.solution, r)
                self.assertEqual(etat.cout, fonction_objective(r, self.m))
                self.assertEqual(etat._couverture, r.effectifs(self.m))
        self.assertGreater(acceptes, 10)
        self.assertGreater(rejetes, 10)

    def test_echange_couverture_inchangee(self):
        self.s.affectations[0][0] = 0
        etat = EtatRecherche(self.s, self.m)
        m = Mouvement((Changement(0,0,0,None), Changement(1,0,None,0)))
        cout, _ = self.verifier_mouvement(etat, m)
        self.assertIsNotNone(cout)
        avant = [r.copy() for r in etat._couverture]
        etat.accepter(m)
        self.assertEqual(etat._couverture, avant)
        etat.accepter(m.inverse())
        self.assertEqual(etat.solution, self.s)

    def test_passage_manque_excedent(self):
        self.m.P[0].u_j[0] = 1
        etat = EtatRecherche(self.s, self.m)
        m = Mouvement((Changement(0,0,None,0), Changement(1,0,None,0)))
        cout, r = self.verifier_mouvement(etat,m)
        self.assertIsNotNone(cout)
        etat.accepter(m)
        self.assertEqual(etat.solution, r)
        self.assertEqual(etat._couverture[0][0], 2)

    def test_mouvement_invalide_et_rollback_exception(self):
        etat = EtatRecherche(self.s, self.m)
        c = Changement(0,0,None,0)
        for m in (Mouvement((c,c)), Mouvement((Changement(0,0,1,0),))):
            with self.assertRaises(ValueError):
                etat.evaluer(m)
            self.assertEqual(etat.solution, self.s)
        with patch('nurse_rostering.evaluation.contraintes_employe', side_effect=RuntimeError('test')):
            with self.assertRaises(RuntimeError):
                etat.evaluer(Mouvement((c,)))
        self.assertEqual(etat.solution, self.s)

    def test_copie_independante(self):
        a = EtatRecherche(self.s,self.m)
        b = a.copie()
        b.accepter(Mouvement((Changement(0,0,None,0),)))
        self.assertEqual(a.solution,self.s)
        self.assertNotEqual(a.solution,b.solution)
        self.assertEqual(a._couverture[0][0],0)

    def test_budget_global_et_statistiques(self):
        for algo in (recherche_locale, vns, recherche_tabou):
            for limite in (0, 1, 17, 100):
                with self.subTest(algo=algo.__name__, limite=limite):
                    stats = StatistiquesRecherche()
                    r = algo(self.s,self.m,max_propositions=limite,statistiques=stats)
                    self.assertTrue(est_solution_faisable(r,self.m))
                    self.assertEqual(stats.cout_final,fonction_objective(r,self.m))
                    self.assertLessEqual(stats.cout_final, stats.cout_initial)
                    self.assertLessEqual(stats.propositions,limite)
                    self.assertEqual(stats.propositions,stats.evaluations_faisables+
                        stats.rejets_infaisables+stats.nuls_ou_doublons)
                    self.assertEqual(stats.convergence[-1][2], stats.cout_final)
                    self.assertTrue(all(b[2]<a[2] and b[0]>=a[0] and b[1]>=a[1]
                        for a,b in zip(stats.convergence,stats.convergence[1:])))
                    if limite == 0:
                        self.assertEqual(r,self.s)

    def test_temps_nul_et_reutilisation_statistiques(self):
        stats = StatistiquesRecherche()
        for algo in (recherche_locale,vns,recherche_tabou):
            algo(self.s,self.m,max_propositions=10,statistiques=stats)
            r = algo(self.s,self.m,duree_max=0,statistiques=stats)
            self.assertEqual(r,self.s)
            self.assertEqual(stats.propositions,0)
            self.assertEqual(stats.arret,'budget_temps')
            self.assertEqual(len(stats.convergence),1)

    def test_budget_compte_aussi_les_rejets(self):
        for emp in self.m.E:
            emp.t_max=0
        for algo in (vns,recherche_tabou):
            stats=StatistiquesRecherche()
            r=algo(self.s,self.m,max_propositions=37,statistiques=stats)
            self.assertEqual(r,self.s)
            self.assertEqual(stats.propositions,37)
            self.assertEqual(stats.evaluations_faisables,0)


if __name__ == '__main__':
    unittest.main()
