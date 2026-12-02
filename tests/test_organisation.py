"""Tests de non-régression des imports et des points d'entrée."""

import subprocess
import sys
import unittest
from pathlib import Path


RACINE = Path(__file__).resolve().parents[1]


class TestsOrganisation(unittest.TestCase):
    def executer(self, *args: str) -> subprocess.CompletedProcess[str]:
        resultat = subprocess.run(
            [sys.executable, *args],
            cwd=RACINE,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        return resultat

    def test_import_sans_solveur(self) -> None:
        self.executer(
            "-c",
            "import sys; import nurse_rostering; "
            "import nurse_rostering.execution; import nurse_rostering.analyse_resultats; "
            "assert 'pychoco' not in sys.modules; "
            "from nurse_rostering.objets import Solution; "
            "assert nurse_rostering.Solution is Solution",
        )

    def test_scripts_historiques(self) -> None:
        for script, option in (
            ("main.py", "--duree-initialisation"),
            ("experimentations.py", "--graines"),
            ("analyse_resultats.py", "--graphiques"),
        ):
            with self.subTest(script=script):
                resultat = self.executer(script, "--help")
                self.assertIn(option, resultat.stdout)

    def test_module_executable(self) -> None:
        for module, option in (
            ("nurse_rostering", "--graine"),
            ("nurse_rostering.experimentations", "--instances"),
            ("nurse_rostering.analyse_resultats", "--graphiques"),
        ):
            with self.subTest(module=module):
                resultat = self.executer("-m", module, "--help")
                self.assertIn(option, resultat.stdout)


if __name__ == "__main__":
    unittest.main()
