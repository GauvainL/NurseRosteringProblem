"""Sélections, configuration et intégration de l'interface unifiée."""

import argparse
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nurse_rostering import cli
from nurse_rostering.analyse_resultats import lire_csv
from nurse_rostering.experimentations import campagne
from tests.test_experimentations import INSTANCE, initiale_test


class TestsCLI(unittest.TestCase):
    def test_selection_instances(self):
        with tempfile.TemporaryDirectory() as d:
            dossier = Path(d)
            for i in range(1, 25):
                (dossier / f'Instance{i}.txt').touch()
            self.assertEqual(len(cli.selection_instances(['toutes'], dossier)), 24)
            self.assertEqual([p.stem for p in cli.selection_instances(['1-3,7', '9'], dossier)],
                             ['Instance1', 'Instance2', 'Instance3', 'Instance7', 'Instance9'])
            self.assertEqual(cli.selection_instances([str(dossier/'Instance1.txt')], dossier),
                             [dossier/'Instance1.txt'])
            for tokens in (['25'], ['0'], ['3-1'], ['1-2','2'], ['introuvable.txt'], ['toutes','1']):
                with self.subTest(tokens=tokens), self.assertRaises(ValueError):
                    cli.selection_instances(tokens, dossier)

    def test_graines_et_algorithmes(self):
        self.assertEqual(cli.selection_graines(['0-2','4,8']), [0,1,2,4,8])
        self.assertEqual(cli.selection_algorithmes('tous'), ('vns','tabou','hybride'))
        self.assertEqual(cli.selection_algorithmes('vns,hybride'), ('vns','hybride'))
        for tokens in (['2-1'], ['-1'], ['0-2','2'], ['a']):
            with self.assertRaises(ValueError):
                cli.selection_graines(tokens)
        for token in ('vns,vns','tous,vns','inconnu'):
            with self.assertRaises(ValueError):
                cli.selection_algorithmes(token)

    def test_configuration_et_priorites(self):
        args = argparse.Namespace(config=None, duree=None, propositions=None)
        self.assertEqual(cli.lire_configuration(args).duree_max, 10)
        with tempfile.TemporaryDirectory() as d:
            args.config = Path(d)/'reglages.toml'
            args.config.write_text('[recherche]\nmax_propositions=20\ncycles_hybrides=5\n', encoding='utf-8')
            config = cli.lire_configuration(args)
            self.assertIsNone(config.duree_max)
            self.assertEqual(config.max_propositions, 20)
            self.assertEqual(config.cycles_hybrides, 5)
            args.duree = 3
            config = cli.lire_configuration(args)
            self.assertEqual(config.duree_max, 3)
            self.assertIsNone(config.max_propositions)
            args.propositions = 12
            self.assertEqual(cli.lire_configuration(args).max_propositions, 12)
            for contenu in ('[recherche]\nunknown=2', '[recherche]\ncycles_hybrides=true',
                            '[recherche]\ncycles_hybrides=0', '[autre]\nabc=1'):
                args.config.write_text(contenu, encoding='utf-8')
                with self.assertRaises(ValueError):
                    cli.lire_configuration(args)

    @unittest.skipUnless(INSTANCE.exists(), 'Instance1 absente')
    def test_defauts_et_campagne(self):
        def lancer(instances, sortie, graines, algorithmes, config, **kw):
            def constructeur(m, **_):
                return initiale_test(m)
            return int(campagne(instances, sortie, graines, algorithmes, config,
                                constructeur=constructeur, **kw) != 0)
        with tempfile.TemporaryDirectory() as d, \
             patch('nurse_rostering.cli.lancer_campagne', side_effect=lancer), \
             contextlib.redirect_stdout(io.StringIO()):
            a = Path(d)/'a'
            self.assertEqual(cli.main(['resoudre',str(INSTANCE),'-p','100','-o',str(a),'--sans-ros']),0)
            lignes = lire_csv(a/'resultats.csv')
            self.assertEqual([(r['algorithme'],r['graine']) for r in lignes], [('hybride','42')])
            self.assertEqual(json.loads((a/'configuration.json').read_text())['duree_initialisation_max'],60)
            self.assertTrue((a/'analyse'/'synthese.csv').is_file())
            b = Path(d)/'b'
            self.assertEqual(cli.main(['comparer',str(INSTANCE),'-p','100','-o',str(b)]),0)
            lignes = lire_csv(b/'resultats.csv')
            self.assertEqual(len(lignes),15)
            self.assertEqual({r['graine'] for r in lignes},set(map(str,range(5))))
            self.assertEqual(len({r['sha256_initiale'] for r in lignes}),1)
            self.assertTrue(all((b/r['solution_ros']).is_file() for r in lignes))
            self.assertEqual(len(lire_csv(b/'analyse'/'comparaisons_hybrides.csv')),10)
            self.assertEqual(cli.main(['analyser',str(b)]),0)
            self.assertEqual(len(list(b.glob('analyse*'))),2)

    @unittest.skipUnless(INSTANCE.exists(), 'Instance1 absente')
    def test_erreurs_et_compatibilite(self):
        with patch('nurse_rostering.cli.main_historique',return_value=0) as ancien:
            self.assertEqual(cli.main([str(INSTANCE),'--duree','2']),0)
            ancien.assert_called_once_with([str(INSTANCE),'--duree','2'])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            cli.main(['resoudre','25'])
        self.assertEqual(exc.exception.code,2)

    @unittest.skipUnless(INSTANCE.exists(), 'Instance1 absente')
    def test_echec_partiel_analyse(self):
        def lancer(instances, sortie, graines, algorithmes, config, **kw):
            return int(campagne(instances, sortie, graines, algorithmes, config,
                                constructeur=lambda m, **_: None, **kw) != 0)
        with tempfile.TemporaryDirectory() as d, \
             patch('nurse_rostering.cli.lancer_campagne', side_effect=lancer), \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            sortie=Path(d)/'echec'
            self.assertEqual(cli.main(['comparer',str(INSTANCE),'-g','0','-p','10','-o',str(sortie)]),1)
            self.assertTrue((sortie/'analyse'/'bilan.txt').is_file())
            self.assertEqual(len(lire_csv(sortie/'resultats.csv')),3)


if __name__ == '__main__':
    unittest.main()
