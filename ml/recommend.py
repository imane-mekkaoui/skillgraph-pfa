"""Serve the frozen two-stage occupational model or retain historical behaviour."""

import logging
import hashlib
import os

import joblib
import numpy as np
from scipy.special import expit
from sklearn.metrics.pairwise import cosine_similarity
from nlp.pipeline import clean_text
from ml.retrieval import MODEL, FEATURES, F, fingerprint
from ml.rerank import candidates
from ml.v3 import NAMES, rank_bundle


class Recommender:
    def __init__(self, engine, folder=MODEL, artifact="reranker.joblib"):
        self.index = joblib.load(folder / "index.joblib")
        bundle = joblib.load(folder / artifact)
        self.bundle = bundle
        if (
            self.index.digest != fingerprint(engine.occupations)
            or bundle["fingerprint"] != self.index.digest
        ):
            raise ValueError("Catalogue incompatible avec les variables entraînées")
        if (
            tuple(bundle["features"]) != FEATURES
            or engine.semantic.backend != "sentence-transformers"
        ):
            raise ValueError("Encodeur ou schéma incompatible")
        if (
            bundle.get("vectors")
            != hashlib.sha256(engine.semantic.doc_matrix.tobytes()).hexdigest()
        ):
            raise ValueError("Les vecteurs ont changé depuis l'entraînement")
        self.encoder = engine.semantic
        self.titles = [o["title"] for o in engine.occupations]
        self.model = bundle["model"]
        if bundle.get("relative") and self.model.num_feature() != len(NAMES):
            raise ValueError("Schéma V3 incompatible")
        self.name = bundle["name"]
        self.cap = bundle["cap"]
        self.weights = bundle["weights"]

    def transform(self, cv):
        text = clean_text(
            cv.get("full_text") or " ".join(cv.get("skills", [])), keep_newlines=True
        )
        v = self.encoder.encode_query(text)
        semantic = cosine_similarity(v, self.encoder.doc_matrix)
        return self.index.transform([text], semantic)

    def recommend(self, cv, k=10):
        features, found = self.transform(cv)
        retrieval = candidates(features, self.weights)

        ranked, scores = rank_bundle(self.bundle, features, retrieval)
        scores = scores[0]
        if self.name.startswith(("rank_", "v3_rank", "v3_trial", "v3_relative")):
            scores = expit(scores)
        return [
            self.explain(int(i), float(s), features[0, i], found[0])
            for i, s in zip(ranked[0, : min(self.cap, k)], scores)
        ]

    def explain(self, i, score, features, seen):
        index = self.index.skills
        row = index.weighted["all"].getrow(i)
        common = [
            index.names[j] for j in row.indices[np.argsort(-row.data)] if j in seen
        ][:10]
        # Rare product names carry large IDF, but are poor advice for a candidate.
        # Prefer substantial O*NET importance (>=3/5) and only in-demand tools.
        missing = []
        for kind, minimum, limit in (
            ("technical", 0.6, 2),
            ("knowledge", 0.6, 2),
            ("tech", 1.0, 2),
        ):
            skills = index.matrices[kind].getrow(i)
            priority = sorted(
                zip(skills.data, skills.indices), key=lambda p: (-p[0], index.idf[p[1]])
            )
            missing.extend(
                [
                    index.names[j]
                    for weight, j in priority
                    if weight >= minimum
                    and j not in seen
                    and index.names[j] not in missing
                ][:limit]
            )
        code = self.index.codes[i]
        signals = []
        if features[F["title"]] > 0:
            signals.append("termes du titre présents dans le CV")
        if features[F["tasks"]] > 0:
            signals.append("vocabulaire commun avec les activités")
        if features[F["semantic"]] > 0:
            signals.append("proximité sémantique avec la fiche")
        if common:
            signals.append("compétences ou outils reconnus")
        explanation = (
            ("Indices observés : " + ", ".join(signals) + ".")
            if signals
            else "Peu d’indices directs. Vérifier la fiche métier."
        )
        if missing:
            explanation += " Les éléments non repérés sont des pistes à vérifier, sans obligation de maîtrise."
        return dict(
            title=self.titles[i],
            score=round(score, 5),
            common_skills=common,
            missing_skills=missing,
            explanation=explanation,
            onet_url="https://www.onetonline.org/link/summary/" + code,
            signals={
                k: round(float(features[F[k]]), 4)
                for k in ("semantic", "coverage", "weighted_jaccard")
            },
        )


def preload(engine):
    engine.recommender = None
    if os.getenv("SKILLGRAPH_RANKING", "v2").lower() == "legacy":
        return
    if os.getenv("SKILLGRAPH_RANKING", "v2").lower() == "v3":
        try:
            engine.recommender = Recommender(engine, artifact="v3.joblib")
            return
        except (
            OSError,
            ValueError,
            ImportError,
            KeyError,
            AttributeError,
            EOFError,
        ) as exc:
            logging.warning("V3 indisponible, essai V2 %s", exc)
    try:
        engine.recommender = Recommender(engine)
    except (
        OSError,
        ValueError,
        ImportError,
        KeyError,
        AttributeError,
        EOFError,
    ) as exc:
        logging.warning("Classement historique actif : %s", exc)
