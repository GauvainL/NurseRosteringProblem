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

    def test_script_principal(self) -> None:
        resultat = self.executer("main.py", "--help")
        for commande in ("resoudre", "comparer", "analyser"):
            self.assertIn(commande, resultat.stdout)
        for fichier in ("experimentations.py", "analyse_resultats.py", "configuration.exemple.toml"):
            self.assertFalse((RACINE / fichier).exists())

    def test_module_executable(self) -> None:
        principal = self.executer("main.py", "comparer", "--help")
        module = self.executer("-m", "nurse_rostering", "comparer", "--help")
        self.assertEqual(principal.stdout, module.stdout)
        self.assertNotIn("--config", module.stdout)
        self.assertIn("--graines", module.stdout)


if __name__ == "__main__":
    unittest.main()
