"""Compatibilité : le NLP vit désormais dans le package `nlp/`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nlp.pipeline import *  # noqa: F401,F403
from nlp.pipeline import NLPPipeline, clean_text, extract_named_entities, tokenize
