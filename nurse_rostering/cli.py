"""Interface utilisateur commune, indépendante des algorithmes de résolution."""

import argparse
import re
from datetime import datetime
from pathlib import Path
from typing import TypeVar

from .analyse_resultats import analyser
from .execution import ALGORITHMES, ConfigurationRecherche
from .experimentations import lancer_campagne

T = TypeVar("T", str, int)


def _entiers(texte: str, minimum: int, maximum: int | None = None) -> list[int]:
    """Une valeur, une plage inclusive ou une liste séparée par des virgules."""
    valeurs = []
    for element in texte.split(','):
        m = re.fullmatch(r'(\d+)(?:-(\d+))?', element)
        if m is None:
            raise ValueError(f'Sélection invalide : {element!r}')
        a, b = int(m[1]), int(m[2] or m[1])
        if a < minimum or b < a or (maximum is not None and b > maximum):
            raise ValueError(f'Plage invalide : {element}')
        if b - a > 100_000:
            raise ValueError(f'Plage trop grande : {element}')
        valeurs.extend(range(a, b + 1))
    return valeurs


def _sans_doublons(valeurs: list[T], nom: str) -> list[T]:
    if len(set(valeurs)) != len(valeurs):
        raise ValueError(f'{nom} en double dans la sélection')
    return valeurs


def selection_instances(tokens: list[str], dossier: Path) -> list[Path]:
    if tokens == ['toutes']:
        tokens = ['1-24']
    chemins = []
    for token in tokens:
        if re.fullmatch(r'\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*', token):
            chemins.extend(dossier / f'Instance{n}.txt' for n in _entiers(token, 1, 24))
        else:
            chemin = Path(token)
            if chemin.suffix.lower() != '.txt':
                raise ValueError(f'Instance invalide : {token!r} (numéro, plage ou fichier .txt)')
            chemins.append(chemin)
    _sans_doublons([p.stem for p in chemins], 'Nom d’instance')
    for chemin in chemins:
        if not chemin.is_file():
            raise ValueError(f'Instance introuvable : {chemin}')
    return chemins


def selection_graines(tokens: list[str]) -> list[int]:
    return _sans_doublons([g for t in tokens for g in _entiers(t, 0)], 'Graine')


def selection_algorithmes(texte: str) -> tuple[str, ...]:
    if texte == "tous":
        return ALGORITHMES
    valeurs = texte.split(',')
    if any(v not in ALGORITHMES for v in valeurs):
        raise ValueError(f'Algorithme inconnu : {texte!r}')
    return tuple(_sans_doublons(valeurs, 'Algorithme'))


def configuration(args: argparse.Namespace) -> ConfigurationRecherche:
    """Les budgets sont publics ; les autres réglages restent dans le moteur."""
    if args.duree is None and args.propositions is None:
        return ConfigurationRecherche()
    return ConfigurationRecherche(
        duree_max=args.duree,
        max_propositions=args.propositions,
    )


def _options_recherche(parser: argparse.ArgumentParser, comparaison: bool) -> None:
    parser.add_argument('instances', nargs='+', metavar='INSTANCE',
                        help='Numéro, plage (1-10), liste (1,3,7), chemin .txt ou toutes')
    parser.add_argument('-a', '--algorithme', default='tous' if comparaison else 'hybride',
                        help='vns, tabou, hybride, liste séparée par virgules ou tous')
    parser.add_argument('-t', '--duree', type=float, help='Secondes par recherche (10 par défaut)')
    parser.add_argument('-p', '--propositions', type=int, help='Budget de propositions par recherche')
    parser.add_argument('-g', '--graines', nargs='+', default=['0-4'] if comparaison else ['42'],
                        help='Graines : 42, 0-4, 1,3,5 (par défaut : %(default)s)')
    parser.add_argument('-o', '--sortie', type=Path, help='Nouveau dossier de résultats')
    parser.add_argument('--graphiques', action='store_true', help='Ajouter les figures à l’analyse automatique')
    parser.add_argument('--duree-initialisation', type=float, default=60.0,
                        help='Budget par instance en secondes (défaut : 60)')
    parser.add_argument('--sans-ros', action='store_true', help='Ne pas exporter les plannings')


def _nouvelle_sortie(prefixe: str) -> Path:
    return Path('Resultats') / (prefixe + '_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))


def _sortie_analyse(dossier: Path) -> Path:
    cible = dossier / 'analyse'
    if cible.exists():
        cible = dossier / ('analyse_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    return cible


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='nrp', description='Résolution et comparaison de plannings infirmiers.')
    sous = parser.add_subparsers(dest='commande', required=False)
    _options_recherche(sous.add_parser('resoudre', help='Optimiser une ou plusieurs instances'), False)
    _options_recherche(sous.add_parser('comparer', help='Comparer les méthodes à budget égal'), True)
    analyse = sous.add_parser('analyser', help='Analyser une campagne existante')
    analyse.add_argument('dossier', type=Path)
    analyse.add_argument('-o', '--sortie', type=Path, help='Nouveau dossier d’analyse')
    analyse.add_argument('--graphiques', action='store_true')
    args = parser.parse_args(argv)
    if args.commande is None:
        parser.print_help()
        return 0
    try:
        if args.commande == 'analyser':
            sortie = args.sortie or _sortie_analyse(args.dossier)
            analyser(args.dossier, sortie, tracer=args.graphiques)
            print(f'Analyse : {sortie}')
            return 0
        instances = selection_instances(args.instances, Path('Instances'))
        graines = selection_graines(args.graines)
        algorithmes = selection_algorithmes(args.algorithme)
        config = configuration(args)
        sortie = args.sortie or _nouvelle_sortie(args.commande)
        print(f'{len(instances)} instance(s), {len(graines)} graine(s), '
              f'{len(algorithmes)} méthode(s) : {len(instances)*len(graines)*len(algorithmes)} recherche(s).')
        code = lancer_campagne(instances, sortie, graines, algorithmes, config,
                               exporter=not args.sans_ros,
                               duree_initialisation_max=args.duree_initialisation)
        # Même en cas d'échec partiel, conserver et analyser les résultats disponibles.
        analyser(sortie, tracer=args.graphiques)
        print(f'Analyse : {sortie / "analyse"}')
        return code
    except (ValueError, OSError, ImportError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    raise SystemExit(main())
