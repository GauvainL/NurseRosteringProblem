"""Point d’entrée unifié ; les anciennes commandes restent acceptées."""

from nurse_rostering.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
