"""Évaluation reproductible des métiers sur les catégories du corpus Resume.csv."""
import hashlib
import json
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("OMP_NUM_THREADS", "4")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression

from cv_processing import prepare_resumes as prep
from ml import matching_engine as ml

CACHE = prep.OUTPUT_DIR / "evaluation_features.npz"


def dataset():
    raw = pd.read_csv(prep.RESUME_CSV, usecols=["ID", "Resume_str", "Category"])
    frame, stats = prep.clean_resume_frame(raw)
    categories = prep.load_categories()
    prep.check_categories(categories, prep.known_occupation_codes())
    train, valid = prep.split_resumes(prep.label_resumes(frame, categories))
    assert set(train.ID).isdisjoint(valid.ID)
    assert set(train.Resume_str).isdisjoint(valid.Resume_str)
    print(stats, len(train), len(valid), flush=True)
    return pd.concat([train, valid], ignore_index=True), len(train), stats


def features(frame):
    engine = ml.MatchingEngine()
    engine.load_occupations()
    engine.fit_vectorizers()
    if engine.semantic.backend != "sentence-transformers":
        raise RuntimeError("MiniLM requis. Vérifier le cache Hugging Face.")
    targets = ml._occupation_targets(engine)
    for target in targets:
        target["skill_set"] -= ml.GENERIC_SKILLS
    texts = frame.Resume_str.tolist()
    print("Encodage MiniLM", flush=True)
    tfidf, semantic = ml._batch_similarities(engine, texts)
    vectors = engine.cluster_svd.transform(engine.tfidf.transform(texts))
    clusters = engine.kmeans.predict(vectors)
    rows = np.empty((len(frame), len(targets), 6), dtype=np.float32)
    kmeans = np.empty(tfidf.shape, dtype=np.float32)
    for i, text in enumerate(texts):
        skills = engine.nlp.extractor.extract(text)
        names = [s.name for s in skills] + [s["name"] for s in prep._onet_skills(skills)]
        cv = {"full_text": text, "skills": ml._specific_skills(names)}
        rows[i] = ml._pair_rows(cv, tfidf[i], semantic[i], targets)
        dist = np.linalg.norm(engine.cluster_space - vectors[i], axis=1)
        kmeans[i] = .5 * (1 - dist / (dist.max() or 1)) + .5 * (engine.cluster_labels == clusters[i])
        if i % 250 == 0:
            print("Profils", i, flush=True)
    CACHE.parent.mkdir(exist_ok=True, parents=True)
    np.savez(CACHE, rows=rows, kmeans=kmeans, codes=[t["code"] for t in targets],
             ids=frame.ID.to_numpy(), digest=digest())
    print("Variables prêtes", flush=True)


def digest():
    return hashlib.sha256(prep.RESUME_CSV.read_bytes()).hexdigest()


def metrics(ranks, gains):
    ranks = np.asarray(ranks)
    hits = int((ranks <= 10).sum())
    return {
        "n": len(ranks), "hits_at_10": hits,
        "precision_at_5": round(float(np.mean(ranks <= 5)) / 5, 6),
        "precision_at_10": round(hits / len(ranks) / 10, 6),
        "recall_at_10": round(hits / len(ranks), 6),
        "ndcg_at_10": round(float(np.mean(gains)), 6),
        "mrr": round(float(np.mean(1 / ranks)), 6),
    }


def evaluate(frame, split, stats):
    with np.load(CACHE, allow_pickle=False) as cache:
        if cache["digest"].item() != digest() or not np.array_equal(frame.ID, cache["ids"]):
            raise ValueError("Corpus modifié. Recalculer les variables.")
        rows, kmeans, codes = cache["rows"], cache["kmeans"], cache["codes"].tolist()
    engine = ml.MatchingEngine()
    engine.load_occupations()
    assert codes == [o["onet_soc_code"] for o in engine.occupations]
    gold = frame.onet_soc_code.to_numpy()
    valid = frame.iloc[split:]
    labels = (gold[:split, None] == np.asarray(codes)[None, :])
    assert np.all(labels.sum(axis=1) == 1)
    x_train = rows[:split].reshape(-1, 6)
    x_valid = rows[split:].reshape(-1, 6)
    j, t, s = rows[split:, :, :3].transpose(2, 0, 1)
    scores = {"jaccard": j, "tfidf": t, "semantic": s, "kmeans": kmeans[split:],
              "hybrid": .40*j + .35*t + .25*s}
    models = {
        "logreg": LogisticRegression(max_iter=500, class_weight="balanced"),
        "random_forest": RandomForestClassifier(n_estimators=120, max_depth=8,
                          random_state=42, class_weight="balanced", n_jobs=4),
    }
    for name, model in models.items():
        print("Entraînement", name, flush=True)
        model.fit(x_train, labels.ravel())
        scores[name] = model.predict_proba(x_valid)[:, 1].reshape(j.shape)
    report = dict(source="https://www.kaggle.com/datasets/snehaanbhawal/resume-dataset",
                  csv_sha256=digest(), cleaning=stats, seed=42, train=split, validation=len(valid),
                  occupations=len(codes), labels="Category -> ml/resume_categories.json",
                  methods={}, by_category={})
    relevance = {code: engine._occupation_relevance(code) for code in set(gold)}
    for name, matrix in scores.items():
        order = np.argsort(-matrix, axis=1, kind="stable")
        ranks, gains = [], []
        for expected, indices in zip(gold[split:], order):
            ranked = [codes[i] for i in indices]
            ranks.append(ranked.index(expected) + 1)
            gains.append(ml.ndcg_at_k(ranked, relevance[expected]))
        report["methods"][name] = metrics(ranks, gains)
        print(name, report["methods"][name], flush=True)
        for category in sorted(valid.Category.unique()):
            mask = valid.Category.to_numpy() == category
            report["by_category"].setdefault(category, {})[name] = metrics(
                np.asarray(ranks)[mask], np.asarray(gains)[mask])
    ml.OUTPUT_DIR.mkdir(exist_ok=True, parents=True)
    (ml.OUTPUT_DIR / "resume_evaluation.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--reuse-features", action="store_true")
    args = parser.parse_args()
    frame, split, stats = dataset()
    if not args.reuse_features:
        features(frame)
    evaluate(frame, split, stats)
