"""Campagne séquentielle appariée, avec sauvegarde progressive des résultats."""
import csv
import hashlib
import json
import platform
import subprocess
import sys
from collections.abc import Callable, Iterable
from importlib import import_module
from dataclasses import asdict
from datetime import datetime, timezone
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
from math import isfinite
from time import perf_counter
from .contraintes import est_solution_faisable, fonction_objective
from .lecture_ecriture import lire_donnees, sauvegarder_solution_ros
from .execution import (
    ALGORITHMES, ConfigurationRecherche,
    construire_initiale, executer_recherche,
)
from .objets import Solution


ConstructeurInitial = Callable[..., Solution | None]

CHAMPS = ('instance', 'sha256', 'algorithme', 'graine', 'statut', 'erreur',
          'employes', 'jours', 'postes', 'initialisation_s', 'sha256_initiale', 'cout_initial', 'cout_final',
          'amelioration_pct', 'recherche_s', 'duree_interne_s', 'propositions',
          'evaluations_faisables', 'rejets_infaisables', 'nuls_ou_doublons',
          'iterations', 'arret', 'solution_ros')
CHAMPS_CONVERGENCE = ('instance', 'algorithme', 'graine', 'temps_s', 'propositions', 'cout')


def revision_git() -> str | None:
    try:
        return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=Path(__file__).resolve().parents[1],
                                       text=True, stderr=subprocess.DEVNULL, timeout=3).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def version_pychoco() -> str | None:
    try:
        return version('pychoco')
    except PackageNotFoundError:
        return None


def campagne(
    instances: Iterable[str | Path],
    sortie: str | Path,
    graines: Iterable[int],
    algorithmes: Iterable[str],
    config: ConfigurationRecherche,
    *,
    exporter: bool = True,
    constructeur: ConstructeurInitial = construire_initiale,
    duree_initialisation_max: float | None = None,
) -> int:
    """Une initiale par instance, réutilisée pour toutes les graines et méthodes.

    Ne remplace jamais un dossier existant. Les échecs sont enregistrés, pas
    assimilés à des coûts nuls. Retourne le nombre d’exécutions en échec.
    """
    if duree_initialisation_max is not None and (not isfinite(duree_initialisation_max) or duree_initialisation_max < 0):
        raise ValueError("Budget d’initialisation invalide")
    instances = [Path(p) for p in instances]
    graines, algorithmes = tuple(graines), tuple(algorithmes)
    if not instances or not graines or not algorithmes:
        raise ValueError('Campagne vide')
    if len({p.stem for p in instances}) != len(instances) or len(set(graines)) != len(graines):
        raise ValueError('Noms d’instances ou graines dupliqués')
    if len(set(algorithmes)) != len(algorithmes) or set(algorithmes) - set(ALGORITHMES):
        raise ValueError('Algorithmes invalides ou dupliqués')
    sortie = Path(sortie)
    sortie.mkdir(parents=True, exist_ok=False)
    (sortie / 'configuration.json').write_text(json.dumps({
        'date_utc': datetime.now(timezone.utc).isoformat(), 'configuration': asdict(config),
        'graines': graines, 'algorithmes': algorithmes, 'instances': [str(p) for p in instances],
        'python': sys.version, 'plateforme': platform.platform(), 'processeur': platform.processor(),
        'pychoco': version_pychoco(), 'revision_git': revision_git(), 'exporter_ros': exporter,
        'constructeur': getattr(constructeur, '__name__', type(constructeur).__name__),
        'initialisation_commune': True, 'budget_inclut_initialisation': False,
        'duree_initialisation_max': duree_initialisation_max,
        'format_sha256_initiale': 'json-affectations-ej-v1',
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    echecs = 0
    with (sortie/'resultats.csv').open('w', encoding='utf-8', newline='') as f, \
         (sortie/'convergence.csv').open('w', encoding='utf-8', newline='') as g:
        resultats = csv.DictWriter(f, fieldnames=CHAMPS)
        convergence = csv.DictWriter(g, fieldnames=CHAMPS_CONVERGENCE)
        resultats.writeheader()
        convergence.writeheader()
        f.flush()
        g.flush()
        for chemin in instances:
            commun = {'instance': chemin.stem}
            statut_initial, erreur_initial = 'ok', ''
            debut = None
            try:
                commun['sha256'] = hashlib.sha256(chemin.read_bytes()).hexdigest()
                modele, staff, shifts = lire_donnees(str(chemin))
                commun.update(employes=len(modele.E), jours=modele.h, postes=len(modele.P))
                debut = perf_counter()
                initiale = (constructeur(modele) if duree_initialisation_max is None
                            else constructeur(modele, duree_max=duree_initialisation_max))
                commun['initialisation_s'] = perf_counter() - debut
                if initiale is None:
                    statut_initial = 'aucune_solution_initiale'
                    erreur_initial = 'Le constructeur n’a renvoyé aucune solution'
                elif not est_solution_faisable(initiale, modele):
                    raise RuntimeError('Solution initiale infaisable')
                else:
                    commun['cout_initial'] = fonction_objective(initiale, modele)
                    commun['sha256_initiale'] = hashlib.sha256(json.dumps(
                        initiale.affectations, separators=(',', ':')).encode('utf-8')).hexdigest()
            except Exception as exc:
                if debut is not None:
                    commun.setdefault('initialisation_s', perf_counter() - debut)
                statut_initial = ('limite_initialisation' if isinstance(exc, TimeoutError)
                                  else 'erreur_initialisation')
                erreur_initial = f'{type(exc).__name__}: {exc}'
            for i, graine in enumerate(graines):
                # Rotation pour répartir les positions d’exécution entre les méthodes.
                decalage = i % len(algorithmes)
                ordre = algorithmes[decalage:] + algorithmes[:decalage]
                for algo in ordre:
                    ligne = dict(commun, algorithme=algo, graine=graine,
                                 statut=statut_initial, erreur=erreur_initial)
                    if statut_initial == 'ok':
                        try:
                            sol, stats, duree = executer_recherche(initiale, modele, algo, graine, config)
                            ligne.update(cout_final=stats.cout_final, recherche_s=duree,
                                         duree_interne_s=stats.duree_secondes, propositions=stats.propositions,
                                         evaluations_faisables=stats.evaluations_faisables,
                                         rejets_infaisables=stats.rejets_infaisables,
                                         nuls_ou_doublons=stats.nuls_ou_doublons,
                                         iterations=stats.iterations, arret=stats.arret,
                                         amelioration_pct=(100*(stats.cout_initial-stats.cout_final)/stats.cout_initial
                                                           if stats.cout_initial else 0.0))
                            if exporter:
                                rel = Path('solutions') / chemin.stem / f'{algo}_{graine}.ros'
                                cible = sortie / rel
                                cible.parent.mkdir(parents=True, exist_ok=True)
                                sauvegarder_solution_ros(sol, str(chemin), str(cible), staff, shifts, modele.h)
                                ligne['solution_ros'] = rel.as_posix()
                            for t, n, c in stats.convergence:
                                convergence.writerow(dict(instance=chemin.stem, algorithme=algo, graine=graine,
                                                           temps_s=t, propositions=n, cout=c))
                            g.flush()
                        except Exception as exc:
                            ligne.update(statut='erreur_recherche', erreur=f'{type(exc).__name__}: {exc}')
                    echecs += ligne['statut'] != 'ok'
                    resultats.writerow(ligne)
                    f.flush()
                    print(f"{chemin.stem} | {algo} | graine {graine} | "
                          f"{ligne.get('cout_initial', '-')} -> {ligne.get('cout_final', '-')} | {ligne['statut']}", flush=True)
                    if ligne['erreur']:
                        print(ligne['erreur'], file=sys.stderr, flush=True)
    return echecs


def lancer_campagne(
    instances: Iterable[Path], sortie: Path, graines: Iterable[int],
    algorithmes: Iterable[str], config: ConfigurationRecherche, *,
    exporter: bool = True, duree_initialisation_max: float | None = None,
) -> int:
    """Lance une campagne depuis l'interface utilisateur, après contrôle du solveur."""
    try:
        import_module(".choco", __package__)
    except ImportError as exc:
        raise ValueError(f'PyChoco indisponible : {exc}. Installer pychoco dans cet environnement Python.') from exc
    echecs = campagne(instances, sortie, graines, algorithmes, config,
                       exporter=exporter, duree_initialisation_max=duree_initialisation_max)
    print(f'Résultats : {sortie} ({echecs} exécution(s) en échec)')
    return int(echecs != 0)
