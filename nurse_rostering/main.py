"""Résolution d’une instance depuis la ligne de commande."""
import argparse
from pathlib import Path
from .experimentations import arguments_communs, lancer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('instance', type=Path)
    parser.add_argument('--graine', type=int, default=42)
    arguments_communs(parser)
    args = parser.parse_args(argv)
    try:
        return lancer(args, [args.instance], [args.graine], args.instance.stem)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    raise SystemExit(main())
