"""Compatibilité : le moteur ML vit désormais dans le package `ml/`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ml.matching_engine import *  # noqa: F401,F403
from ml.matching_engine import main

if __name__ == "__main__":
    main()
