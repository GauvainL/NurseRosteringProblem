"""Campagne séquentielle appariée, avec sauvegarde progressive des résultats."""
import argparse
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
    ALGORITHMES, GROUPES_ALGORITHMES, ConfigurationRecherche,
    construire_initiale, executer_recherche,
)
from .objets import Solution
from .hybride import STRATEGIES_HYBRIDES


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
        resultats.writeheader(); convergence.writeheader(); f.flush(); g.flush()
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
                # Alterne l’ordre pour réduire le biais systématique de chauffe.
                ordre = algorithmes if i % 2 == 0 else algorithmes[::-1]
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
                    resultats.writerow(ligne); f.flush()
                    print(f"{chemin.stem} | {algo} | graine {graine} | "
                          f"{ligne.get('cout_initial', '-')} -> {ligne.get('cout_final', '-')} | {ligne['statut']}", flush=True)
                    if ligne['erreur']:
                        print(ligne['erreur'], file=sys.stderr, flush=True)
    return echecs


def arguments_communs(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--sortie', type=Path, help='Nouveau dossier de résultats (ne doit pas exister)')
    parser.add_argument('--algorithme', choices=(*ALGORITHMES, *GROUPES_ALGORITHMES), default='les-deux')
    parser.add_argument('--duree', type=float, help='Budget temporel par recherche (10 s par défaut sans --propositions)')
    parser.add_argument('--duree-initialisation', type=float,
                        help='Budget coopératif de construction initiale par instance (secondes)')
    parser.add_argument('--propositions', type=int, help='Budget global de propositions par recherche')
    parser.add_argument('--iterations', type=int, default=1_000_000)
    parser.add_argument('--evaluations-locales', type=int, default=500)
    parser.add_argument('--tentatives-vns', type=int, default=100)
    parser.add_argument('--tentatives-tabou', type=int, default=300)
    parser.add_argument('--duree-tabou', type=int, default=7)
    parser.add_argument('--taille-bloc', type=int, default=2)
    parser.add_argument('--voisinages-classiques', action='store_true',
                        help='Limiter les recherches aux quatre voisinages historiques')
    parser.add_argument('--ordre-vnd-fixe', action='store_true',
                        help='Désactiver les permutations aléatoires de la VND')
    parser.add_argument('--strategie-hybride', choices=STRATEGIES_HYBRIDES, default='alternance')
    parser.add_argument('--cycles-hybrides', type=int, default=2,
                        help='Nombre de couples VNS/tabou pour la stratégie alternance')
    parser.add_argument('--sans-ros', action='store_true')


def configuration(args: argparse.Namespace) -> ConfigurationRecherche:
    return ConfigurationRecherche(
        duree_max=10.0 if args.duree is None and args.propositions is None else args.duree,
        max_propositions=args.propositions, max_iterations=args.iterations,
        max_evaluations_locales=args.evaluations_locales, tentatives_vns=args.tentatives_vns,
        tentatives_tabou=args.tentatives_tabou, duree_tabou=args.duree_tabou,
        taille_bloc=args.taille_bloc, voisinages_etendus=not args.voisinages_classiques,
        ordre_vnd_fixe=args.ordre_vnd_fixe, strategie_hybride=args.strategie_hybride,
        cycles_hybrides=args.cycles_hybrides)


def lancer(
    args: argparse.Namespace, instances: Iterable[Path], graines: Iterable[int], prefixe: str
) -> int:
    algorithmes = GROUPES_ALGORITHMES.get(
        args.algorithme, (args.algorithme,))
    sortie = args.sortie or Path('Resultats') / (prefixe+'_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    config = configuration(args)
    return lancer_campagne(instances, sortie, graines, algorithmes, config,
                           exporter=not args.sans_ros,
                           duree_initialisation_max=args.duree_initialisation)


def lancer_campagne(
    instances: Iterable[Path], sortie: Path, graines: Iterable[int],
    algorithmes: Iterable[str], config: ConfigurationRecherche, *,
    exporter: bool = True, duree_initialisation_max: float | None = None,
) -> int:
    """Point d'entrée partagé par les interfaces historique et unifiée."""
    try:
        import_module(".choco", __package__)
    except ImportError as exc:
        raise ValueError(f'PyChoco indisponible : {exc}. Installer pychoco dans cet environnement Python.') from exc
    echecs = campagne(instances, sortie, graines, algorithmes, config,
                       exporter=exporter, duree_initialisation_max=duree_initialisation_max)
    print(f'Résultats : {sortie} ({echecs} exécution(s) en échec)')
    return int(echecs != 0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    arguments_communs(parser)
    parser.add_argument('--dossier-instances', type=Path, default=Path('Instances'))
    parser.add_argument('--instances', nargs='+', type=int, default=list(range(1,25)))
    parser.add_argument('--graines', nargs='+', type=int, default=[0,1,2,3,4])
    args = parser.parse_args(argv)
    if any(n < 1 or n > 24 for n in args.instances):
        parser.error('Les numéros d’instances doivent être compris entre 1 et 24')
    try:
        return lancer(args, [args.dossier_instances/f'Instance{n}.txt' for n in args.instances], args.graines, 'campagne')
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    raise SystemExit(main())
