import csv
import json
import importlib.util
import tempfile
import unittest
from pathlib import Path
from itertools import combinations
from unittest.mock import patch
from nurse_rostering.objets import Solution
from nurse_rostering.contraintes import est_solution_faisable, fonction_objective
from nurse_rostering.lecture_ecriture import lire_donnees
from nurse_rostering.execution import ConfigurationRecherche, executer_recherche
from nurse_rostering.experimentations import campagne
from nurse_rostering.analyse_resultats import analyser, lire_csv, synthetiser

INSTANCE = Path(__file__).resolve().parents[1]/'Instances'/'Instance1.txt'


def initiale_test(modele):
    """Énumération indépendante de PyChoco, uniquement pour Instance1."""
    assert len(modele.P)==1
    s = Solution.vide(modele)
    for e, emp in enumerate(modele.E):
        for jours in combinations([j for j in modele.J if j not in emp.R],emp.t_min//modele.P[0].d_min):
            for j in modele.J: s.affectations[e][j] = 0 if j in jours else None
            if est_solution_faisable(s,modele,e): break
        else: raise RuntimeError('Initiale de test impossible')
    return s


@unittest.skipUnless(INSTANCE.exists(),'Instance1 absente')
class TestsExperimentations(unittest.TestCase):
    def setUp(self):
        self.config = ConfigurationRecherche(duree_max=None,max_propositions=150)
        self.modele,*_ = lire_donnees(str(INSTANCE))
        self.initiale = initiale_test(self.modele)

    def test_execution(self):
        original = self.initiale.copie()
        for algo in ('vns','tabou'):
            r,stats,_ = executer_recherche(self.initiale,self.modele,algo,42,self.config)
            self.assertTrue(est_solution_faisable(r,self.modele))
            self.assertEqual(stats.cout_final,fonction_objective(r,self.modele))
            self.assertLessEqual(stats.propositions,150)
            self.assertEqual(self.initiale,original)

    def test_campagne_et_analyse(self):
        appels=[]
        def construire(m):
            appels.append(m)
            return initiale_test(m)
        with tempfile.TemporaryDirectory() as d:
            sortie=Path(d)/'campagne'
            self.assertEqual(campagne([INSTANCE],sortie,[1,2],('vns','tabou'),self.config,constructeur=construire),0)
            self.assertEqual(len(appels),1)
            rs=lire_csv(sortie/'resultats.csv')
            self.assertEqual(len(rs),4)
            self.assertEqual(len({r['cout_initial'] for r in rs}),1)
            self.assertTrue(all((sortie/r['solution_ros']).is_file() for r in rs))
            self.assertEqual([r['algorithme'] for r in rs],['vns','tabou','tabou','vns'])
            self.assertEqual(json.loads((sortie/'configuration.json').read_text())['graines'],[1,2])
            synthese,paires=analyser(sortie)
            self.assertEqual(len(synthese),2)
            self.assertEqual(len(paires),2)
            self.assertTrue((sortie/'analyse'/'synthese.csv').is_file())
            with self.assertRaises(FileExistsError):
                campagne([INSTANCE],sortie,[1],('vns',),self.config,constructeur=construire)

    def test_rotation_et_meilleure_graine(self):
        """Les trois méthodes occupent successivement chaque position."""
        with tempfile.TemporaryDirectory() as d:
            sortie = Path(d) / 'campagne'
            algos = ('vns', 'tabou', 'hybride')
            self.assertEqual(campagne([INSTANCE], sortie, [4, 2, 8], algos,
                                      self.config, constructeur=initiale_test), 0)
            rs = lire_csv(sortie / 'resultats.csv')
            self.assertEqual([r['algorithme'] for r in rs],
                             list(algos + algos[1:] + algos[:1] + algos[2:] + algos[:2]))
            self.assertEqual(len({r['sha256_initiale'] for r in rs}), 1)
            synthese, paires = analyser(sortie)
            self.assertEqual(len(paires), 9)
            for ligne in synthese:
                meilleur = min((r for r in rs if r['algorithme'] == ligne['algorithme']),
                               key=lambda r: (int(r['cout_final']), int(r['graine'])))
                self.assertEqual(ligne['meilleure_graine'], int(meilleur['graine']))
                self.assertEqual(ligne['minimum'], int(meilleur['cout_final']))
                self.assertEqual(ligne['meilleure_solution_ros'], meilleur['solution_ros'])
                self.assertTrue((sortie / ligne['meilleure_solution_ros']).is_file())

    def test_paires_et_egalites(self):
        """Même structure CSV brute que les anciennes campagnes."""
        base = dict(instance='Instance1', graine='42', statut='ok', sha256='x',
                    sha256_initiale='y', cout_initial='100', amelioration_pct='50',
                    recherche_s='1', propositions='100')
        lignes = [dict(base, algorithme=a, cout_final=c) for a, c in
                  (('vns', '50'), ('tabou', '50'), ('hybride', '40'))]
        _, paires = synthetiser(lignes)
        self.assertEqual([p['gagnant'] for p in paires], ['egalite', 'hybride', 'hybride'])
        lignes[1]['statut'] = 'erreur_recherche'
        self.assertEqual(len(synthetiser(lignes)[1]), 1)
        lignes[2]['sha256_initiale'] = 'autre'
        with self.assertRaises(ValueError):
            synthetiser(lignes)

    def test_echec_initialisation(self):
        with tempfile.TemporaryDirectory() as d:
            sortie=Path(d)/'echec'
            self.assertEqual(campagne([INSTANCE],sortie,[0],('vns','tabou'),self.config,constructeur=lambda m:None),2)
            rs=lire_csv(sortie/'resultats.csv')
            self.assertTrue(all(r['statut']=='aucune_solution_initiale' and not r['cout_final'] for r in rs))
            synthese,paires=analyser(sortie)
            self.assertEqual(paires,[])
            self.assertTrue(all(r['succes']==0 for r in synthese))

    def test_limite_initialisation(self):
        def construire(m, *, duree_max):
            self.assertEqual(duree_max, 0.5)
            raise TimeoutError('budget')
        with tempfile.TemporaryDirectory() as d:
            sortie=Path(d)/'limite'
            self.assertEqual(campagne([INSTANCE],sortie,[0],('vns','tabou'),self.config,
                                      constructeur=construire,duree_initialisation_max=0.5),2)
            self.assertTrue(all(r['statut']=='limite_initialisation' and not r['cout_final']
                                for r in lire_csv(sortie/'resultats.csv')))
            self.assertEqual(json.loads((sortie/'configuration.json').read_text())['duree_initialisation_max'],0.5)
            self.assertEqual(analyser(sortie)[1],[])

    def test_echec_recherche_et_paire_incomplete(self):
        with tempfile.TemporaryDirectory() as d:
            sortie=Path(d)/'echec'
            def executer(s,m,a,g,c):
                if a=='vns': raise RuntimeError('test')
                return executer_recherche(s,m,a,g,c)
            with patch('nurse_rostering.experimentations.executer_recherche',side_effect=executer):
                self.assertEqual(campagne([INSTANCE],sortie,[0],('vns','tabou'),self.config,constructeur=initiale_test,exporter=False),1)
            self.assertEqual(analyser(sortie)[1],[])
            self.assertFalse((sortie/'solutions').exists())

    def test_reproductibilite(self):
        for algo in ('vns','tabou'):
            a,sa,_=executer_recherche(self.initiale,self.modele,algo,42,self.config)
            b,sb,_=executer_recherche(self.initiale,self.modele,algo,42,self.config)
            self.assertEqual(a,b)
            self.assertEqual(sa.propositions,sb.propositions)
            self.assertEqual([p[1:] for p in sa.convergence],[p[1:] for p in sb.convergence])

    def test_campagne_interrompue(self):
        with tempfile.TemporaryDirectory() as d:
            sortie=Path(d)/'campagne'
            campagne([INSTANCE],sortie,[1,2],('vns','tabou'),self.config,
                     constructeur=initiale_test,exporter=False)
            chemin=sortie/'resultats.csv'
            lignes=chemin.read_text(encoding='utf-8').splitlines()
            chemin.write_text('\n'.join(lignes[:3])+'\n',encoding='utf-8')
            self.assertEqual(len(analyser(sortie)[1]),1)
            bilan=(sortie/'analyse'/'bilan.txt').read_text(encoding='utf-8')
            self.assertIn('Exécutions non enregistrées : 2',bilan)
            self.assertIn('Paires complètes : 1/2',bilan)

    @unittest.skipUnless(importlib.util.find_spec('matplotlib'), 'Matplotlib absent')
    def test_graphiques(self):
        with tempfile.TemporaryDirectory() as d:
            sortie=Path(d)/'campagne'
            campagne([INSTANCE],sortie,[1],('vns','tabou'),self.config,
                     constructeur=initiale_test,exporter=False)
            analyser(sortie,tracer=True)
            for nom in ('ameliorations.png','Instance1_temps.png','Instance1_propositions.png'):
                self.assertGreater((sortie/'analyse'/nom).stat().st_size,1000)

    def test_configuration(self):
        for params in ({'duree_max':-1},{'max_propositions':-1},{'taille_bloc':1},{'tentatives_tabou':0}):
            with self.assertRaises(ValueError): ConfigurationRecherche(**params)


if __name__=='__main__': unittest.main()
