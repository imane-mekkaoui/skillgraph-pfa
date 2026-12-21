"""
Module Machine Learning SkillGraph (cahier des charges §4).

Méthodes comparées :
- Jaccard (recouvrement de compétences)
- TF-IDF + cosinus
- Sentence Transformers (embeddings sémantiques)
- K-Means (groupes de métiers)
- Logistic Regression et Random Forest (pertinence annotée)
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime
from pathlib import Path

import joblib
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import normalize

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nlp.pipeline import NLPPipeline, tokenize  # noqa: E402

OCCUPATION_PATH = ROOT / "dataset_projetPFA_cleaned" / "occupation_data.csv"
CV_OUTPUT_DIR = ROOT / "cv_processing" / "output"
ML_DIR = Path(__file__).resolve().parent
MATCHING_DIR = ROOT / "matching"
JOBS_PATH = ML_DIR / "sample_jobs.json"
CACHE_PATH = MATCHING_DIR / "occupation_profiles.json"
EMB_CACHE = MATCHING_DIR / "occupation_embeddings.npy"
OUTPUT_DIR = MATCHING_DIR / "output"
LOG_DIR = MATCHING_DIR / "logs"
ANNOTATIONS_PATH = ML_DIR / "annotations.json"
MODEL_PATH = MATCHING_DIR / "models" / "supervised.joblib"
JOB_MODEL_PATH = MATCHING_DIR / "models" / "supervised_jobs.joblib"

annotations = json.loads(ANNOTATIONS_PATH.read_text(encoding="utf-8"))
GOLD_OCCUPATIONS = annotations["occupations"]
GOLD_JOBS = annotations["jobs"]

logger = logging.getLogger(__name__)


def _configure_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(LOG_DIR / f"matching_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"),
            logging.StreamHandler(),
        ],
    )


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    set_a = {item.lower() for item in a if item}
    set_b = {item.lower() for item in b if item}
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def precision_at_k(ranked_ids: Sequence[str], relevant: Sequence[str], k: int = 5) -> float:
    if not relevant:
        return 0.0
    top = ranked_ids[:k]
    hits = sum(1 for item in top if item in relevant)
    return hits / k


def recall_at_k(ranked_ids: Sequence[str], relevant: Sequence[str], k: int = 10) -> float:
    if not relevant:
        return 0.0
    top = set(ranked_ids[:k])
    hits = sum(1 for item in relevant if item in top)
    return hits / len(relevant)


def mean_reciprocal_rank(ranked_ids: Sequence[str], relevant: Sequence[str]) -> float:
    if not relevant:
        return 0.0
    relevant_set = set(relevant)
    for index, item_id in enumerate(ranked_ids, start=1):
        if item_id in relevant_set:
            return 1.0 / index
    return 0.0


def ndcg_at_k(ranked_ids: Sequence[str], relevance: Dict[str, float], k: int = 10) -> float:
    def dcg(ids: Sequence[str]) -> float:
        score = 0.0
        for i, item_id in enumerate(ids[:k], start=1):
            rel = relevance.get(item_id, 0.0)
            score += (2**rel - 1) / np.log2(i + 1)
        return score

    ideal = sorted(relevance.values(), reverse=True)
    ideal_score = sum((2**rel - 1) / np.log2(i + 1) for i, rel in enumerate(ideal[:k], start=1))
    if ideal_score == 0:
        return 0.0
    return float(dcg(ranked_ids) / ideal_score)


class SemanticEncoder:
    """Embeddings Sentence Transformers, sinon LSA."""

    def __init__(self, documents: List[str], cache_path: Optional[Path] = None, shared_model=None):
        self.backend = "lsa"
        self.model = None
        self.vectorizer = None
        self.svd = None
        self.doc_matrix = None
        self._fit(documents, cache_path, shared_model)

    def _fit(self, documents: List[str], cache_path: Optional[Path], shared_model=None) -> None:
        try:
            if shared_model is not None:
                self.model = shared_model
            else:
                from sentence_transformers import SentenceTransformer

                self.model = SentenceTransformer("all-MiniLM-L6-v2")
            self.backend = "sentence-transformers"
            if cache_path and cache_path.exists() and cache_path.stat().st_size > 0:
                matrix = np.load(cache_path)
                if matrix.shape[0] == len(documents):
                    self.doc_matrix = matrix
                    logger.info("Embeddings Sentence Transformers chargés (%s)", matrix.shape)
                    return
            logger.info("Calcul des embeddings Sentence Transformers (%s textes)...", len(documents))
            self.doc_matrix = np.asarray(self.model.encode(documents, show_progress_bar=False, batch_size=16))
            if cache_path:
                np.save(cache_path, self.doc_matrix)
            logger.info("Similarité sémantique : sentence-transformers (all-MiniLM-L6-v2)")
            return
        except Exception as exc:
            logger.info("Sentence Transformers indisponible (%s). Fallback LSA.", exc)

        self.vectorizer = TfidfVectorizer(min_df=1, ngram_range=(1, 2), max_features=8000)
        tfidf = self.vectorizer.fit_transform(documents)
        n_components = min(120, max(2, tfidf.shape[0] - 1), tfidf.shape[1] - 1)
        self.svd = TruncatedSVD(n_components=n_components, random_state=42)
        self.doc_matrix = normalize(self.svd.fit_transform(tfidf))
        logger.info("Similarité sémantique : LSA (%s composantes)", n_components)

    def encode_query(self, text: str) -> np.ndarray:
        if self.backend == "sentence-transformers":
            return np.asarray(self.model.encode([text], show_progress_bar=False))
        tfidf = self.vectorizer.transform([text])
        return normalize(self.svd.transform(tfidf))


def _skill_set(record: dict) -> List[str]:
    names = list(record.get("skills") or [])
    names.extend(item.get("name") for item in record.get("onet_skills") or [] if item.get("name"))
    return [name for name in dict.fromkeys(names) if name]


def _specific_skills(skills: Sequence[str]) -> List[str]:
    """Compétences assez précises pour compter dans le matching (hors soft / O*NET larges)."""
    return [skill for skill in skills if skill and skill.lower() not in GENERIC_SKILLS]


# Compétences / connaissances trop larges : soft skills, admin et domaines O*NET
# qui matchent presque n'importe quelle annonce et faussent le score.
GENERIC_SKILLS = {
    "communication",
    "speaking",
    "writing",
    "active listening",
    "reading comprehension",
    "critical thinking",
    "complex problem solving",
    "problem solving",
    "coordination",
    "teamwork",
    "leadership",
    "social perceptiveness",
    "time management",
    "monitoring",
    "learning strategies",
    "active learning",
    "judgment and decision making",
    "service orientation",
    "instructing",
    "persuasion",
    "negotiation",
    "administration",
    "administrative",
    "administration and management",
    "management of personnel resources",
    "customer service",
    "customer and personal service",
    "education and training",
    "teaching",
    "public safety",
    "public safety and security",
    "building and construction",
    "construction",
    "fine arts",
    "design",
    "mechanical",
    "equipment maintenance",
    "mechanical maintenance",
    "physics",
    "healthcare",
    "medicine and dentistry",
    "therapy and counseling",
    "mathematics",
    "science",
    "programming",
    "technology design",
    "computers and electronics",
    "engineering and technology",
    "installation",
    "operations analysis",
    "systems analysis",
    "systems evaluation",
    "quality control analysis",
    "troubleshooting",
    "equipment selection",
    "operations monitoring",
}
# Mots du titre trop génériques pour juger du métier.
TITLE_STOP = {
    "developpeur",
    "developer",
    "analyste",
    "analyst",
    "programmeur",
    "programmer",
    "ingenieur",
    "engineer",
    "consultant",
    "consultante",
    "senior",
    "junior",
    "confirme",
    "confirmé",
    "expert",
    "lead",
    "manager",
    "stage",
    "stagiaire",
    "alternance",
    "freelance",
    "cdi",
    "cdd",
    "temps",
    "plein",
    "h",
    "f",
    "hf",
    "h/f",
    "m/f",
    "f/h",
    "m",
    "w",
    "sur",
    "paris",
    "casablanca",
    "france",
    "maroc",
    "remote",
    "mois",
    "etude",
    "etudes",
    "fin",
    "core",
    "platform",
    "plateforme",
    "team",
    "equipe",
}
# Équivalences FR/EN : « Data Scientist » doit matcher un CV qui dit « Data Science ».
TITLE_EQUIV = {
    "scientist": {"science", "scientist", "scientifique"},
    "science": {"science", "scientist", "scientifique"},
    "scientifique": {"science", "scientist", "scientifique"},
    "engineer": {"engineer", "ingenieur", "engineering", "ingenierie"},
    "ingenieur": {"engineer", "ingenieur", "engineering", "ingenierie"},
    "engineering": {"engineer", "ingenieur", "engineering", "ingenierie"},
    "ingenierie": {"engineer", "ingenieur", "engineering", "ingenierie"},
    "developer": {"developer", "developpeur", "dev"},
    "developpeur": {"developer", "developpeur", "dev"},
    "analyst": {"analyst", "analyste", "analysis", "analyse"},
    "analyste": {"analyst", "analyste", "analysis", "analyse"},
    "analysis": {"analyst", "analyste", "analysis", "analyse"},
    "analyse": {"analyst", "analyste", "analysis", "analyse"},
}
# Part maximale du score retirée quand les compétences spécifiques de l'annonce manquent au CV.
GAP_WEIGHT = 0.5
# En dessous de ce nombre de compétences spécifiques, on croise aussi avec le titre.
SPARSE_TECH = 3


def _title_token_hit(token: str, have: set[str]) -> bool:
    if token in have:
        return True
    return bool(set(TITLE_EQUIV.get(token, ())) & have)


def _cv_title_bag(cv_text: str) -> set[str]:
    """Jetons du CV + équivalents (science ↔ scientist, etc.)."""
    have = set(tokenize(cv_text or ""))
    expanded = set(have)
    for token in list(have):
        expanded.update(TITLE_EQUIV.get(token, ()))
    # Compétences listées collent aussi au titre (« Data Science » dans skills).
    return expanded


def title_overlap_score(cv_text: str, title: str) -> float:
    """Part des mots du titre présents dans le CV (avec synonymes FR/EN)."""
    title_tokens = set(tokenize(title or ""))
    if not title_tokens:
        return 0.0
    have = _cv_title_bag(cv_text)
    return sum(1 for token in title_tokens if _title_token_hit(token, have)) / len(title_tokens)


def title_factor(cv_text: str, title: str) -> float:
    """1 si les mots distinctifs du titre apparaissent dans le CV, 0.5 s'ils sont tous absents."""
    tokens = [token for token in tokenize(title or "") if token not in TITLE_STOP and len(token) > 2]
    if not tokens:
        return 1.0
    have = _cv_title_bag(cv_text)
    covered = sum(1 for token in tokens if _title_token_hit(token, have))
    return 0.5 + 0.5 * (covered / len(tokens))


def gap_factor(
    cv_skills: Sequence[str],
    target_skills: Sequence[str],
    cv_text: str = "",
    title: str = "",
) -> float:
    """Coefficient appliqué au score : baisse si les compétences/outils spécifiques manquent, ou si le titre ne colle pas."""
    tech = _specific_skills(target_skills)
    have = {skill.lower() for skill in _specific_skills(cv_skills)}
    if tech:
        missing = sum(1 for skill in tech if skill.lower() not in have)
        skill_part = 1.0 - GAP_WEIGHT * missing / len(tech)
    else:
        # Annonce sans outil détecté : on se fie au titre (sinon on laisserait passer un AS400 via SQL seul).
        skill_part = title_factor(cv_text, title) if title else 0.5
    tech_set = {skill.lower() for skill in tech}
    # Soft skills seuls (Teamwork, Healthcare…) ne doivent pas sauver un match hors sujet.
    if title and not (have & tech_set):
        return skill_part * title_factor(cv_text, title)
    if title and len(tech) < SPARSE_TECH:
        return skill_part * title_factor(cv_text, title)
    return skill_part


def _cv_key(filename: str) -> Optional[str]:
    stem = Path(filename).stem.lower()
    for key in GOLD_OCCUPATIONS:
        if key in stem:
            return key
    return None


class MatchingEngine:
    def __init__(self, nlp: Optional[NLPPipeline] = None):
        self.nlp = nlp or NLPPipeline()
        self.occupations: List[dict] = []
        self.jobs: List[dict] = []
        self.tfidf = None
        self.occupation_tfidf = None
        self.semantic = None
        self.job_tfidf = None
        self.job_semantic = None
        self.kmeans = None
        self.cluster_space = None
        self.cluster_svd = None
        self.cluster_labels: Optional[np.ndarray] = None
        self.logreg = None
        self.forest = None
        self.job_logreg = None
        self.job_forest = None

    def load_occupations(self, force_refresh: bool = False) -> None:
        if CACHE_PATH.exists() and not force_refresh:
            self.occupations = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            logger.info("Profils métiers chargés depuis le cache (%s)", len(self.occupations))
            return

        logger.info("Construction des profils de compétences O*NET...")
        df = pd.read_csv(OCCUPATION_PATH)
        profiles = []
        for _, row in df.iterrows():
            title = str(row["Title"])
            if "all other" in title.lower():
                continue
            description = str(row.get("Description") or "")
            analyzed = self.nlp.analyze_text(f"{title}. {description}", source_type="job")
            profiles.append(
                {
                    "onet_soc_code": str(row["O*NET-SOC Code"]),
                    "title": title,
                    "description": description,
                    "skills": analyzed["skill_names"],
                    "onet_skills": analyzed["onet_skills"],
                    "text": f"{title}. {description}",
                }
            )
        CACHE_PATH.write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")
        self.occupations = profiles
        logger.info("%s profils métiers sauvegardés", len(profiles))

    def load_jobs(self, path: Path = JOBS_PATH) -> None:
        raw_jobs = json.loads(path.read_text(encoding="utf-8"))
        jobs = []
        for job in raw_jobs:
            analyzed = self.nlp.analyze_job_text(job.get("title", ""), job.get("description", ""))
            item = dict(job)
            item["skills"] = analyzed["skill_names"]
            item["onet_skills"] = analyzed["onet_skills"]
            item["conditions"] = analyzed.get("conditions") or {
                "age": None,
                "sexe": None,
                "situation_familiale": None,
                "motorise": False,
                "permis": False,
                "texte": [],
            }
            item["text"] = f"{job.get('title', '')}. {job.get('description', '')}"
            jobs.append(item)
        self.jobs = jobs
        logger.info("%s offres indexées", len(jobs))

    def fit_vectorizers(self) -> None:
        documents = [item["text"] for item in self.occupations]
        self.tfidf = TfidfVectorizer(min_df=1, ngram_range=(1, 2), max_features=12000)
        self.occupation_tfidf = self.tfidf.fit_transform(documents)
        self.semantic = SemanticEncoder(documents, cache_path=EMB_CACHE)
        if self.jobs:
            job_docs = [job["text"] for job in self.jobs]
            self.job_tfidf = self.tfidf.transform(job_docs)
            shared = self.semantic.model if self.semantic.backend == "sentence-transformers" else None
            self.job_semantic = SemanticEncoder(job_docs, shared_model=shared)
        self._fit_kmeans()
        logger.info("Vectoriseurs TF-IDF, sémantiques et K-Means prêts")

    def _fit_kmeans(self, n_clusters: int = 18) -> None:
        n_components = min(80, max(2, self.occupation_tfidf.shape[0] - 1), self.occupation_tfidf.shape[1] - 1)
        self.cluster_svd = TruncatedSVD(n_components=n_components, random_state=42)
        self.cluster_space = self.cluster_svd.fit_transform(self.occupation_tfidf)
        k = min(n_clusters, len(self.occupations) - 1)
        self.kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
        self.cluster_labels = self.kmeans.fit_predict(self.cluster_space)
        for index, occupation in enumerate(self.occupations):
            occupation["cluster"] = int(self.cluster_labels[index])
        logger.info("K-Means : %s groupes de métiers", k)

    def _explain(self, cv_skills: Sequence[str], target_skills: Sequence[str]) -> dict:
        cv_set = {skill.lower(): skill for skill in cv_skills}
        target_set = {skill.lower(): skill for skill in target_skills}
        common = [cv_set[key] for key in cv_set.keys() & target_set.keys() if key not in GENERIC_SKILLS]
        missing = [target_set[key] for key in target_set.keys() - cv_set.keys() if key not in GENERIC_SKILLS]
        extra = [cv_set[key] for key in cv_set.keys() - target_set.keys()]
        return {
            "common_skills": common[:12],
            "missing_skills": missing[:12],
            "extra_skills": extra[:8],
        }

    def _occupation_relevance(self, gold_code: str) -> Dict[str, float]:
        relevance = {}
        gold_major = gold_code[:2]
        gold_detailed = gold_code[:7]
        for occupation in self.occupations:
            code = occupation["onet_soc_code"]
            if code == gold_code:
                relevance[code] = 3.0
            elif code[:7] == gold_detailed:
                relevance[code] = 2.0
            elif code[:2] == gold_major:
                relevance[code] = 1.0
        return relevance

    def _pair_features(
        self,
        cv_skills: Sequence[str],
        cv_text: str,
        occupation_index: int,
        jaccard_score: float,
        tfidf_score: float,
        semantic_score: float,
    ) -> List[float]:
        occupation = self.occupations[occupation_index]
        target_skills = _specific_skills(_skill_set(occupation))
        cv_set = {s.lower() for s in _specific_skills(cv_skills)}
        target_set = {s.lower() for s in target_skills}
        title_tokens = set(tokenize(occupation["title"]))
        cv_tokens = set(tokenize(cv_text))
        title_overlap = (len(title_tokens & cv_tokens) / len(title_tokens)) if title_tokens else 0.0
        return [
            jaccard_score,
            tfidf_score,
            semantic_score,
            float(len(cv_set & target_set)),
            float(len(target_set - cv_set)),
            title_overlap,
        ]

    def score_occupations(self, cv: dict) -> List[dict]:
        cv_text = cv.get("full_text") or " ".join(cv.get("skills") or [])
        cv_skills = _skill_set(cv)
        cv_specific = _specific_skills(cv_skills)
        query_tfidf = self.tfidf.transform([cv_text])
        tfidf_scores = cosine_similarity(query_tfidf, self.occupation_tfidf).ravel()
        semantic_scores = cosine_similarity(self.semantic.encode_query(cv_text), self.semantic.doc_matrix).ravel()
        cv_cluster_vec = self.cluster_svd.transform(query_tfidf)
        cv_cluster = int(self.kmeans.predict(cv_cluster_vec)[0])
        cluster_distances = np.linalg.norm(self.cluster_space - cv_cluster_vec, axis=1)
        max_dist = float(cluster_distances.max() or 1.0)

        scored = []
        for index, occupation in enumerate(self.occupations):
            target_skills = _skill_set(occupation)
            jaccard_score = jaccard(cv_specific, _specific_skills(target_skills))
            tfidf_score = float(tfidf_scores[index])
            semantic_score = float(semantic_scores[index])
            kmeans_score = 1.0 - (float(cluster_distances[index]) / max_dist)
            if occupation.get("cluster") == cv_cluster:
                kmeans_score = 0.5 + 0.5 * kmeans_score
            else:
                kmeans_score = 0.5 * kmeans_score
            hybrid = 0.40 * jaccard_score + 0.35 * tfidf_score + 0.25 * semantic_score
            explanation = self._explain(cv_skills, target_skills)
            scored.append(
                {
                    "onet_soc_code": occupation["onet_soc_code"],
                    "title": occupation["title"],
                    "cluster": occupation.get("cluster"),
                    "same_cluster": occupation.get("cluster") == cv_cluster,
                    "jaccard": round(jaccard_score, 4),
                    "tfidf_cosine": round(tfidf_score, 4),
                    "semantic": round(semantic_score, 4),
                    "kmeans": round(float(kmeans_score), 4),
                    "hybrid": round(hybrid, 4),
                    "features": self._pair_features(
                        cv_skills, cv_text, index, jaccard_score, tfidf_score, semantic_score
                    ),
                    **explanation,
                }
            )
        return scored

    def _rank(self, scored: List[dict], method: str, top_n: int = 10) -> List[dict]:
        key = {
            "jaccard": "jaccard",
            "tfidf": "tfidf_cosine",
            "semantic": "semantic",
            "kmeans": "kmeans",
            "hybrid": "hybrid",
            "logreg": "logreg",
            "random_forest": "random_forest",
        }[method]
        ranked = sorted(scored, key=lambda item: item.get(key, 0.0), reverse=True)
        slim = []
        for item in ranked[:top_n]:
            slim.append(
                {
                    "onet_soc_code": item["onet_soc_code"],
                    "title": item["title"],
                    "score": item.get(key, 0.0),
                    "jaccard": item["jaccard"],
                    "tfidf_cosine": item["tfidf_cosine"],
                    "semantic": item["semantic"],
                    "kmeans": item["kmeans"],
                    "common_skills": item["common_skills"],
                    "missing_skills": item["missing_skills"],
                    "factors": {
                        "jaccard": item["jaccard"],
                        "tfidf": item["tfidf_cosine"],
                        "semantic": item["semantic"],
                        "kmeans_cluster": item["same_cluster"],
                    },
                }
            )
        return slim

    def match_jobs(self, cv: dict, top_jobs: int = 5, candidate_cap: Optional[int] = 220) -> List[dict]:
        """Classe les offres. Par défaut, ne peaufine que les meilleures candidates (accueil rapide)."""
        cv_text = cv.get("full_text") or " ".join(cv.get("skills") or [])
        cv_skills = _skill_set(cv)
        cv_specific = _specific_skills(cv_skills)
        query_tfidf = self.tfidf.transform([cv_text])
        ranked_jobs = []
        if not self.jobs or self.job_tfidf is None:
            return ranked_jobs
        job_tfidf_scores = cosine_similarity(query_tfidf, self.job_tfidf).ravel()
        job_semantic_scores = cosine_similarity(
            self.job_semantic.encode_query(cv_text), self.job_semantic.doc_matrix
        ).ravel()
        # Préfiltre cheap : évite Jaccard/gap/RF sur les 1200+ offres à chaque visite Accueil.
        cheap = 0.55 * job_semantic_scores + 0.45 * job_tfidf_scores
        if candidate_cap is None or candidate_cap >= len(self.jobs):
            candidate_indices = list(range(len(self.jobs)))
        else:
            cap = max(int(candidate_cap), int(top_jobs))
            candidate_indices = np.argsort(-cheap)[:cap].tolist()
        feature_rows = []
        explanations = []
        hybrids = []
        factors = []
        jaccards = []
        for index in candidate_indices:
            job = self.jobs[index]
            target_skills = _skill_set(job)
            target_specific = _specific_skills(target_skills)
            factors.append(gap_factor(cv_skills, target_skills, cv_text, job.get("title") or ""))
            jaccard_score = jaccard(cv_specific, target_specific)
            jaccards.append(jaccard_score)
            title_overlap = title_overlap_score(cv_text, job.get("title") or "")
            cv_set = {skill.lower() for skill in cv_specific}
            target_set = {skill.lower() for skill in target_specific}
            feature_rows.append(
                [
                    jaccard_score,
                    float(job_tfidf_scores[index]),
                    float(job_semantic_scores[index]),
                    float(len(cv_set & target_set)),
                    float(len(target_set - cv_set)),
                    title_overlap,
                ]
            )
            hybrids.append(
                0.35 * jaccard_score
                + 0.25 * float(job_tfidf_scores[index])
                + 0.20 * float(job_semantic_scores[index])
                + 0.20 * title_overlap
            )
            explanations.append(self._explain(cv_skills, target_skills))
        if self.job_forest is not None and feature_rows:
            hybrids = self.job_forest.predict_proba(np.asarray(feature_rows, dtype=float))[:, 1].tolist()
        for row, index in enumerate(candidate_indices):
            job = self.jobs[index]
            hybrid = float(hybrids[row]) * factors[row]
            explanation = explanations[row]
            ranked_jobs.append(
                {
                    "id": job.get("id"),
                    "title": job.get("title"),
                    "company": job.get("company"),
                    "location": job.get("location") or "",
                    "url": job.get("url") or "",
                    "logo": job.get("logo") or "",
                    "posted_date": job.get("posted_date") or "",
                    "description": job.get("description") or "",
                    "job_type": job.get("job_type") or "",
                    "remote": job.get("remote"),
                    "workplace": job.get("workplace") or "",
                    "contract": job.get("contract") or "",
                    "published": job.get("published") or "",
                    "source": job.get("source") or "",
                    "scraped_at": job.get("scraped_at") or "",
                    "score": round(hybrid, 4),
                    "jaccard": round(jaccards[row], 4),
                    "tfidf_cosine": round(float(job_tfidf_scores[index]), 4),
                    "semantic": round(float(job_semantic_scores[index]), 4),
                    "conditions": job.get("conditions")
                    or {
                        "age": None,
                        "sexe": None,
                        "situation_familiale": None,
                        "motorise": False,
                        "permis": False,
                        "texte": [],
                    },
                    **explanation,
                }
            )
        ranked_jobs.sort(key=lambda item: item["score"], reverse=True)
        return ranked_jobs[:top_jobs]

    def score_offer(self, cv: dict, job: dict) -> dict:
        """Classe une annonce collée, avec le même score que les offres déjà chargées."""
        cv_text = cv.get("full_text") or " ".join(cv.get("skills") or [])
        cv_skills = _skill_set(cv)
        target_skills = _skill_set(job)
        cv_specific = _specific_skills(cv_skills)
        target_specific = _specific_skills(target_skills)
        jaccard_score = jaccard(cv_specific, target_specific)
        tfidf_score = float(cosine_similarity(self.tfidf.transform([cv_text]), self.tfidf.transform([job["text"]]))[0, 0])
        semantic_score = float(
            cosine_similarity(self.semantic.encode_query(cv_text), self.semantic.encode_query(job["text"]))[0, 0]
        )
        title_overlap = title_overlap_score(cv_text, job.get("title") or "")
        cv_set = {skill.lower() for skill in cv_specific}
        target_set = {skill.lower() for skill in target_specific}
        shared = float(len(cv_set & target_set))
        missing = float(len(target_set - cv_set))
        features = [[jaccard_score, tfidf_score, semantic_score, shared, missing, title_overlap]]
        if self.job_forest is not None:
            hybrid = float(self.job_forest.predict_proba(np.asarray(features, dtype=float))[0, 1])
        else:
            hybrid = 0.35 * jaccard_score + 0.25 * tfidf_score + 0.20 * semantic_score + 0.20 * title_overlap
        hybrid *= gap_factor(cv_skills, target_skills, cv_text, job.get("title") or "")
        return {
            "id": job.get("id") or "offre-collee",
            "title": job.get("title"),
            "company": job.get("company") or "",
            "location": job.get("location") or "",
            "url": job.get("url") or "",
            "logo": job.get("logo") or "",
            "posted_date": job.get("posted_date") or "",
            "description": job.get("description") or "",
            "job_type": job.get("job_type") or "",
            "remote": job.get("remote"),
            "workplace": job.get("workplace") or "",
            "contract": job.get("contract") or "",
            "published": job.get("published") or "",
            "source": job.get("source") or "texte_colle",
            "score": round(hybrid, 4),
            "conditions": job.get("conditions") or {"texte": []},
            **self._explain(cv_skills, target_skills),
        }

    def _build_supervised_set(
        self,
        cv_scores: Dict[str, List[dict]],
        holdout: Optional[str] = None,
        negatives: int = 25,
        all_negatives: bool = False,
    ) -> Tuple[np.ndarray, np.ndarray]:
        rng = np.random.default_rng(42)
        rows = []
        labels = []
        for filename, scored in cv_scores.items():
            key = _cv_key(filename)
            if not key or filename == holdout:
                continue
            gold = GOLD_OCCUPATIONS[key]
            positive = next((item for item in scored if item["onet_soc_code"] == gold), None)
            if positive:
                rows.append(positive["features"])
                labels.append(1)
            others = [item for item in scored if item["onet_soc_code"] != gold]
            if all_negatives:
                picked = others
            else:
                chosen = rng.choice(len(others), size=min(negatives, len(others)), replace=False)
                picked = [others[int(idx)] for idx in chosen]
            for item in picked:
                rows.append(item["features"])
                labels.append(0)
        return np.asarray(rows, dtype=float), np.asarray(labels, dtype=int)

    def fit_supervised_all(self, cv_scores: Dict[str, List[dict]]) -> dict:
        """Entraîne sur tous les CV annotés et tous les métiers, sans en écarter un."""
        x_train, y_train = self._build_supervised_set(cv_scores, holdout=None, all_negatives=True)
        if len(x_train) == 0 or len(set(y_train.tolist())) < 2:
            raise ValueError("Pas assez de paires annotées pour entraîner.")
        self.logreg = LogisticRegression(max_iter=500, class_weight="balanced")
        self.forest = RandomForestClassifier(
            n_estimators=120, max_depth=8, random_state=42, class_weight="balanced"
        )
        self.logreg.fit(x_train, y_train)
        self.forest.fit(x_train, y_train)
        profiles = sorted(name for name in cv_scores if _cv_key(name))
        stats = {
            "profiles": profiles,
            "n_profiles": len(profiles),
            "n_rows": int(len(y_train)),
            "n_positive": int(y_train.sum()),
        }
        logger.info(
            "Entraînement complet : %s CV, %s paires, %s métiers corrects",
            stats["n_profiles"],
            stats["n_rows"],
            stats["n_positive"],
        )
        return stats

    def save_supervised(self, path: Path = MODEL_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({"logreg": self.logreg, "forest": self.forest}, path)
        logger.info("Modèle enregistré : %s", path)

    def save_job_model(self, path: Path = JOB_MODEL_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({"logreg": self.job_logreg, "forest": self.job_forest}, path)
        logger.info("Modèle des offres enregistré : %s", path)

    def load_job_model(self, path: Path = JOB_MODEL_PATH) -> bool:
        if not path.exists():
            logger.info("Pas de modèle d'offres (%s). Score hybride.", path)
            return False
        payload = joblib.load(path)
        self.job_logreg = payload["logreg"]
        self.job_forest = payload["forest"]
        logger.info("Modèle des offres chargé : %s", path)
        return True

    def load_supervised(self, path: Path = MODEL_PATH) -> bool:
        if not path.exists():
            logger.info("Pas de modèle supervisé (%s). Classement sémantique.", path)
            return False
        payload = joblib.load(path)
        self.logreg = payload["logreg"]
        self.forest = payload["forest"]
        logger.info("Modèle supervisé chargé : %s", path)
        return True

    def apply_loaded_model(self, scored: List[dict]) -> str:
        """Pose les probabilités du modèle entraîné. Sans modèle, le classement reste sémantique."""
        if self.forest is None or not scored or "features" not in scored[0]:
            return "semantic"
        matrix = np.asarray([item["features"] for item in scored], dtype=float)
        forest_scores = self.forest.predict_proba(matrix)[:, 1]
        logreg_scores = self.logreg.predict_proba(matrix)[:, 1] if self.logreg is not None else forest_scores
        for item, lr_score, rf_score in zip(scored, logreg_scores, forest_scores):
            item["logreg"] = round(float(lr_score), 4)
            item["random_forest"] = round(float(rf_score), 4)
        return "random_forest"

    def apply_supervised(self, cv_scores: Dict[str, List[dict]]) -> None:
        """Leave-one-CV-out : le modèle ne voit pas le CV qu'il classe."""
        for filename, scored in cv_scores.items():
            x_train, y_train = self._build_supervised_set(cv_scores, holdout=filename)
            if len(set(y_train)) < 2:
                continue
            logreg = LogisticRegression(max_iter=500, class_weight="balanced")
            forest = RandomForestClassifier(
                n_estimators=120, max_depth=8, random_state=42, class_weight="balanced"
            )
            logreg.fit(x_train, y_train)
            forest.fit(x_train, y_train)
            x_all = np.asarray([item["features"] for item in scored], dtype=float)
            logreg_scores = logreg.predict_proba(x_all)[:, 1]
            forest_scores = forest.predict_proba(x_all)[:, 1]
            for item, lr_score, rf_score in zip(scored, logreg_scores, forest_scores):
                item["logreg"] = round(float(lr_score), 4)
                item["random_forest"] = round(float(rf_score), 4)

    def match_cv(self, cv: dict, scored: Optional[List[dict]] = None, top_occupations: int = 10, top_jobs: int = 5) -> dict:
        scored = scored or self.score_occupations(cv)
        return {
            "filename": cv.get("filename"),
            "candidate_skills": _skill_set(cv),
            "occupations": self._rank(scored, "hybrid", top_occupations),
            "by_method": {
                "jaccard": self._rank(scored, "jaccard", 5),
                "tfidf": self._rank(scored, "tfidf", 5),
                "semantic": self._rank(scored, "semantic", 5),
                "kmeans": self._rank(scored, "kmeans", 5),
                "logreg": self._rank(scored, "logreg", 5) if scored and "logreg" in scored[0] else [],
                "random_forest": self._rank(scored, "random_forest", 5) if scored and "random_forest" in scored[0] else [],
            },
            "jobs": self.match_jobs(cv, top_jobs=top_jobs),
        }

    def evaluate_method(self, rankings: Dict[str, List[str]], method: str) -> dict:
        p5, p10, r10, ndcg, mrr = [], [], [], [], []
        per_cv = []
        for filename, ranked_ids in rankings.items():
            key = _cv_key(filename)
            if not key:
                continue
            gold = GOLD_OCCUPATIONS[key]
            relevant = [gold]
            row = {
                "filename": filename,
                "gold": gold,
                "precision_at_5": round(precision_at_k(ranked_ids, relevant, k=5), 4),
                "precision_at_10": round(precision_at_k(ranked_ids, relevant, k=10), 4),
                "recall_at_10": round(recall_at_k(ranked_ids, relevant, k=10), 4),
                "ndcg_at_10": round(ndcg_at_k(ranked_ids, self._occupation_relevance(gold), k=10), 4),
                "mrr": round(mean_reciprocal_rank(ranked_ids, relevant), 4),
            }
            per_cv.append(row)
            p5.append(row["precision_at_5"])
            p10.append(row["precision_at_10"])
            r10.append(row["recall_at_10"])
            ndcg.append(row["ndcg_at_10"])
            mrr.append(row["mrr"])
        n = len(p5)
        return {
            "method": method,
            "n_profiles": n,
            "precision_at_5": round(float(np.mean(p5) if n else 0.0), 4),
            "precision_at_10": round(float(np.mean(p10) if n else 0.0), 4),
            "recall_at_10": round(float(np.mean(r10) if n else 0.0), 4),
            "ndcg_at_10": round(float(np.mean(ndcg) if n else 0.0), 4),
            "mrr": round(float(np.mean(mrr) if n else 0.0), 4),
            "per_cv": per_cv,
        }

    def evaluate_jobs(self, rankings: Dict[str, List[str]]) -> dict:
        p5, r5, mrr = [], [], []
        for filename, ranked_ids in rankings.items():
            key = _cv_key(filename)
            if not key:
                continue
            relevant = [GOLD_JOBS[key]]
            p5.append(precision_at_k(ranked_ids, relevant, k=5))
            r5.append(recall_at_k(ranked_ids, relevant, k=5))
            mrr.append(mean_reciprocal_rank(ranked_ids, relevant))
        n = len(p5)
        return {
            "n_profiles": n,
            "precision_at_5": round(float(np.mean(p5) if n else 0.0), 4),
            "recall_at_5": round(float(np.mean(r5) if n else 0.0), 4),
            "mrr": round(float(np.mean(mrr) if n else 0.0), 4),
            "note": "8 offres de test seulement : Precision@10 n'est pas calculée (moins de 10 items).",
        }


RESUME_TRAIN_PATH = CV_OUTPUT_DIR / "resumes_train.json"
RESUME_VALID_PATH = CV_OUTPUT_DIR / "resumes_valid.json"


def _batch_similarities(engine: "MatchingEngine", texts: Sequence[str]) -> Tuple[np.ndarray, np.ndarray]:
    """Cosinus TF-IDF et sémantique de chaque CV vers tous les métiers."""
    tfidf_scores = cosine_similarity(engine.tfidf.transform(list(texts)), engine.occupation_tfidf)
    if engine.semantic.backend == "sentence-transformers":
        embeddings = np.asarray(
            engine.semantic.model.encode(list(texts), batch_size=32, show_progress_bar=False)
        )
    else:
        embeddings = np.vstack([engine.semantic.encode_query(text) for text in texts])
    semantic_scores = cosine_similarity(embeddings, engine.semantic.doc_matrix)
    return tfidf_scores, semantic_scores


def _pair_rows(
    cv: dict,
    tfidf_row: np.ndarray,
    semantic_row: np.ndarray,
    targets: Sequence[dict],
) -> np.ndarray:
    cv_skills = _skill_set(cv)
    cv_set = {skill.lower() for skill in cv_skills}
    cv_tokens = set(tokenize(cv.get("full_text") or ""))
    rows = np.empty((len(targets), 6), dtype=np.float32)
    for index, target in enumerate(targets):
        target_set = target["skill_set"]
        if not cv_set or not target_set:
            overlap = 0.0
        else:
            shared = len(cv_set & target_set)
            overlap = shared / (len(cv_set) + len(target_set) - shared)
        title_tokens = target["title_tokens"]
        title_overlap = (len(title_tokens & cv_tokens) / len(title_tokens)) if title_tokens else 0.0
        rows[index] = (
            overlap,
            tfidf_row[index],
            semantic_row[index],
            float(len(cv_set & target_set)),
            float(len(target_set - cv_set)),
            title_overlap,
        )
    return rows


def _occupation_targets(engine: "MatchingEngine") -> List[dict]:
    targets = []
    for occupation in engine.occupations:
        skills = _skill_set(occupation)
        targets.append(
            {
                "code": occupation["onet_soc_code"],
                "skill_set": {skill.lower() for skill in skills},
                "title_tokens": set(tokenize(occupation["title"])),
            }
        )
    return targets


def _ranking_metrics(engine: "MatchingEngine", cvs: Sequence[dict], targets: Sequence[dict]) -> dict:
    codes = [item["code"] for item in targets]
    tfidf_scores, semantic_scores = _batch_similarities(engine, [cv.get("full_text") or "" for cv in cvs])
    reciprocal = []
    in_top_10 = 0
    skipped = 0
    for index, cv in enumerate(cvs):
        gold = cv.get("onet_soc_code")
        if gold not in codes:
            skipped += 1
            continue
        rows = _pair_rows(cv, tfidf_scores[index], semantic_scores[index], targets)
        probabilities = engine.forest.predict_proba(rows)[:, 1]
        order = np.argsort(-probabilities)
        rank = int(np.flatnonzero(np.asarray(codes)[order] == gold)[0]) + 1
        reciprocal.append(1.0 / rank)
        if rank <= 10:
            in_top_10 += 1
        if (index + 1) % 100 == 0:
            logger.info("Évaluation : %s / %s", index + 1, len(cvs))
    counted = len(reciprocal)
    return {
        "n_profiles": counted,
        "skipped": skipped,
        "recall_at_10": round(in_top_10 / counted, 4) if counted else 0.0,
        "mrr": round(float(np.mean(reciprocal) if counted else 0.0), 4),
    }


def train_resume_dataset(
    train_path: Path = RESUME_TRAIN_PATH,
    valid_path: Path = RESUME_VALID_PATH,
    jobs_path: Optional[Path] = None,
) -> dict:
    """Entraîne sur resumes_train.json. Le fichier d'évaluation ne sert qu'à mesurer."""
    _configure_logging()
    train_cvs = json.loads(train_path.read_text(encoding="utf-8"))
    valid_cvs = json.loads(valid_path.read_text(encoding="utf-8"))
    engine = MatchingEngine()
    engine.load_occupations()
    engine.load_jobs(jobs_path or (ROOT / "scraping" / "output" / "jobs_ready.json"))
    engine.fit_vectorizers()
    targets = _occupation_targets(engine)
    codes = [item["code"] for item in targets]
    logger.info("Similarités des %s CV d'entraînement", len(train_cvs))
    tfidf_scores, semantic_scores = _batch_similarities(
        engine, [cv.get("full_text") or "" for cv in train_cvs]
    )
    code_index = {code: index for index, code in enumerate(codes)}
    usable = [(index, cv) for index, cv in enumerate(train_cvs) if cv.get("onet_soc_code") in code_index]
    features = np.empty((len(usable) * len(targets), 6), dtype=np.float32)
    labels = np.zeros(len(usable) * len(targets), dtype=np.int8)
    cursor = 0
    for index, (source_index, cv) in enumerate(usable):
        rows = _pair_rows(cv, tfidf_scores[source_index], semantic_scores[source_index], targets)
        features[cursor : cursor + len(targets)] = rows
        labels[cursor + code_index[cv["onet_soc_code"]]] = 1
        cursor += len(targets)
        if (index + 1) % 200 == 0 or index + 1 == len(usable):
            logger.info("Paires construites : %s / %s", index + 1, len(usable))
    logger.info("Entraînement : %s CV, %s paires, %s métiers corrects", len(usable), len(labels), int(labels.sum()))
    engine.logreg = LogisticRegression(max_iter=500, class_weight="balanced")
    engine.forest = RandomForestClassifier(
        n_estimators=120, max_depth=8, random_state=42, class_weight="balanced", n_jobs=1
    )
    engine.logreg.fit(features, labels)
    engine.forest.fit(features, labels)
    engine.save_supervised()
    logger.info("Mesure sur les %s CV tenus à l'écart", len(valid_cvs))
    metrics = _ranking_metrics(engine, valid_cvs, targets)
    summary = {
        "train_profiles": len(usable),
        "train_rows": int(len(labels)),
        "train_positive": int(labels.sum()),
        "validation": metrics,
        "model": str(MODEL_PATH),
    }
    summary_path = OUTPUT_DIR / "resume_training_summary.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Validation : R@10=%s | MRR=%s", metrics["recall_at_10"], metrics["mrr"])
    return summary


def _job_documents(jobs: Sequence[dict]) -> List[str]:
    return [f"{job.get('title') or ''}. {job.get('description') or ''}" for job in jobs]


def _label_jobs(engine: "MatchingEngine", jobs: Sequence[dict]) -> List[str]:
    """Associe chaque annonce au métier O*NET le plus proche parmi les 24 catégories."""
    categories = json.loads((ML_DIR / "resume_categories.json").read_text(encoding="utf-8"))["categories"]
    profiles = {item["onet_soc_code"]: item for item in engine.occupations}
    codes = []
    texts = []
    for name, item in categories.items():
        code = item["onet_soc_code"]
        profile = profiles.get(code)
        if profile is None:
            continue
        codes.append(code)
        texts.append(f"{profile['title']}. {profile.get('description') or ''}"[:800])
        del name
    if engine.semantic.backend == "sentence-transformers":
        encoded = np.asarray(engine.semantic.model.encode(texts + _job_documents(jobs), batch_size=32, show_progress_bar=False))
    else:
        encoded = np.vstack([engine.semantic.encode_query(text) for text in texts + _job_documents(jobs)])
    similarity = cosine_similarity(encoded[len(codes) :], encoded[: len(codes)])
    return [codes[int(index)] for index in similarity.argmax(axis=1)]


def _job_skill_sets(jobs: Sequence[dict]) -> List[set]:
    from nlp.pipeline import SkillExtractor

    extractor = SkillExtractor()
    sets = []
    for text in _job_documents(jobs):
        extracted = extractor.extract(text)
        onet = []
        for skill in extracted:
            onet.extend({"element_id": element_id, "name": name} for element_id, name in zip(skill.onet_element_ids, skill.onet_names))
        sets.append(set(skill.lower() for skill in _skill_set({"skills": [skill.name for skill in extracted], "onet_skills": onet})))
    return sets


def _pair_features(engine: "MatchingEngine", cvs: Sequence[dict], jobs: Sequence[dict], job_sets: List[set]) -> np.ndarray:
    """Six caractéristiques par couple (CV, offre), dans l'ordre CV puis offre."""
    job_texts = _job_documents(jobs)
    cv_texts = [cv.get("full_text") or "" for cv in cvs]
    tfidf_scores = cosine_similarity(engine.tfidf.transform(cv_texts), engine.tfidf.transform(job_texts))
    if engine.semantic.backend == "sentence-transformers":
        cv_vectors = np.asarray(engine.semantic.model.encode(cv_texts, batch_size=32, show_progress_bar=False))
        job_vectors = np.asarray(engine.semantic.model.encode(job_texts, batch_size=32, show_progress_bar=False))
    else:
        cv_vectors = np.vstack([engine.semantic.encode_query(text) for text in cv_texts])
        job_vectors = np.vstack([engine.semantic.encode_query(text) for text in job_texts])
    semantic_scores = cosine_similarity(cv_vectors, job_vectors)
    job_tokens = [set(tokenize(job.get("title") or "")) for job in jobs]
    features = np.empty((len(cvs) * len(jobs), 6), dtype=np.float32)
    cursor = 0
    for cv_index, cv in enumerate(cvs):
        cv_skills = {skill.lower() for skill in _skill_set(cv)}
        cv_tokens = set(tokenize(cv.get("full_text") or ""))
        for job_index in range(len(jobs)):
            target_set = job_sets[job_index]
            if not cv_skills or not target_set:
                overlap = 0.0
                shared = 0
            else:
                shared = len(cv_skills & target_set)
                overlap = shared / (len(cv_skills) + len(target_set) - shared)
            title_tokens = job_tokens[job_index]
            title_overlap = (len(title_tokens & cv_tokens) / len(title_tokens)) if title_tokens else 0.0
            features[cursor] = (
                overlap,
                tfidf_scores[cv_index, job_index],
                semantic_scores[cv_index, job_index],
                float(shared),
                float(len(target_set - cv_skills)),
                title_overlap,
            )
            cursor += 1
    return features


def train_scraped_jobs(
    jobs_path: Path = ROOT / "scraping" / "output" / "jobs_train.json",
    train_path: Path = RESUME_TRAIN_PATH,
    valid_path: Path = RESUME_VALID_PATH,
    test_jobs_path: Path = ROOT / "scraping" / "output" / "jobs_test.json",
) -> dict:
    """Entraîne le score des offres sur jobs_train.json uniquement, puis mesure sur jobs_test.json."""
    _configure_logging()
    ready = json.loads(jobs_path.read_text(encoding="utf-8"))
    jobs = [job for job in ready if job.get("source") not in {"jeu_de_test", "exemple"}]
    if not jobs:
        raise FileNotFoundError(f"Aucune annonce d'entraînement dans {jobs_path.name}")
    test_jobs = []
    if test_jobs_path.exists():
        test_jobs = [job for job in json.loads(test_jobs_path.read_text(encoding="utf-8")) if job.get("source") not in {"jeu_de_test", "exemple"}]
    train_cvs = json.loads(train_path.read_text(encoding="utf-8"))
    valid_cvs = json.loads(valid_path.read_text(encoding="utf-8"))
    engine = MatchingEngine()
    engine.load_occupations()
    engine.load_jobs(jobs_path)
    engine.fit_vectorizers()
    labels_by_job = _label_jobs(engine, jobs)
    logger.info("Entraînement : %s CV x %s annonces d'entraînement", len(train_cvs), len(jobs))
    job_sets = _job_skill_sets(jobs)
    features = _pair_features(engine, train_cvs, jobs, job_sets)
    labels = np.zeros(len(train_cvs) * len(jobs), dtype=np.int8)
    for cv_index, cv in enumerate(train_cvs):
        gold = cv.get("onet_soc_code")
        row = np.array([labels_by_job[job_index] == gold for job_index in range(len(jobs))], dtype=np.int8)
        labels[cv_index * len(jobs) : (cv_index + 1) * len(jobs)] = row
    logger.info(
        "Entraînement offres : %s CV, %s annonces, %s paires, %s positives",
        len(train_cvs),
        len(jobs),
        len(labels),
        int(labels.sum()),
    )
    engine.job_logreg = LogisticRegression(max_iter=500, class_weight="balanced")
    engine.job_forest = RandomForestClassifier(
        n_estimators=120, max_depth=8, random_state=42, class_weight="balanced", n_jobs=1
    )
    engine.job_logreg.fit(features, labels)
    engine.job_forest.fit(features, labels)
    engine.save_job_model()
    hits = 0
    counted = 0
    test_labels: List[str] = []
    if test_jobs and valid_cvs:
        test_labels = _label_jobs(engine, test_jobs)
        test_features = _pair_features(engine, valid_cvs, test_jobs, _job_skill_sets(test_jobs))
        probabilities = engine.job_forest.predict_proba(test_features)[:, 1].reshape(len(valid_cvs), len(test_jobs))
        counted = len(valid_cvs)
        for index, cv in enumerate(valid_cvs):
            top = np.argsort(-probabilities[index])[:5]
            if any(test_labels[job_index] == cv.get("onet_soc_code") for job_index in top):
                hits += 1
    summary = {
        "jobs_train": len(jobs),
        "jobs_test": len(test_jobs),
        "train_profiles": len(train_cvs),
        "valid_profiles": len(valid_cvs),
        "train_rows": int(len(labels)),
        "train_positive": int(labels.sum()),
        "validation_top5_same_category": round(hits / counted, 4) if counted else 0.0,
        "evaluation": "top 5 des annonces de jobs_test.json, comparé à la famille du CV de validation",
        "model": str(JOB_MODEL_PATH),
    }
    summary_path = OUTPUT_DIR / "job_training_summary.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Validation offres (test), top 5 même catégorie : %s", summary["validation_top5_same_category"])
    return summary

def latest_cv_file() -> Path:
    files = sorted(CV_OUTPUT_DIR.glob("cv_extracted_*.json"))
    if not files:
        raise FileNotFoundError("Aucun CV extrait. Lancez d'abord python cv_processing/extract_cv_text.py")
    return files[-1]


def train_all(jobs_path: Optional[Path] = None) -> dict:
    """Entraîne sur les 8 CV annotés et tous les métiers, puis enregistre le modèle."""
    _configure_logging()
    engine = MatchingEngine()
    engine.load_occupations()
    engine.load_jobs(jobs_path or JOBS_PATH)
    engine.fit_vectorizers()
    cv_path = latest_cv_file()
    cvs = json.loads(cv_path.read_text(encoding="utf-8"))
    logger.info("CV sources : %s (%s profils)", cv_path.name, len(cvs))
    cv_scores = {cv["filename"]: engine.score_occupations(cv) for cv in cvs}
    stats = engine.fit_supervised_all(cv_scores)
    engine.save_supervised()
    return stats


def main(jobs_path: Optional[Path] = None) -> None:
    _configure_logging()
    logger.info("Module ML SkillGraph (§4)")
    engine = MatchingEngine()
    engine.load_occupations()
    engine.load_jobs(jobs_path or JOBS_PATH)
    engine.fit_vectorizers()

    cv_path = latest_cv_file()
    cvs = json.loads(cv_path.read_text(encoding="utf-8"))
    logger.info("CV sources : %s (%s profils)", cv_path.name, len(cvs))

    cv_scores = {cv["filename"]: engine.score_occupations(cv) for cv in cvs}
    engine.apply_supervised(cv_scores)

    methods = ["jaccard", "tfidf", "semantic", "kmeans", "hybrid", "logreg", "random_forest"]
    comparison = []
    results = []
    for cv in cvs:
        scored = cv_scores[cv["filename"]]
        result = engine.match_cv(cv, scored=scored)
        results.append(result)
        logger.info(
            "%s -> %s (hybrid %.3f)",
            result["filename"],
            result["occupations"][0]["title"] if result["occupations"] else "-",
            result["occupations"][0]["score"] if result["occupations"] else 0,
        )

    for method in methods:
        rankings = {}
        for cv in cvs:
            scored = cv_scores[cv["filename"]]
            ranked = engine._rank(scored, method, 10)
            rankings[cv["filename"]] = [item["onet_soc_code"] for item in ranked]
        metrics = engine.evaluate_method(rankings, method)
        comparison.append(metrics)
        logger.info(
            "  %s | P@5=%s | P@10=%s | R@10=%s | nDCG@10=%s | MRR=%s",
            method,
            metrics["precision_at_5"],
            metrics["precision_at_10"],
            metrics["recall_at_10"],
            metrics["ndcg_at_10"],
            metrics["mrr"],
        )

    job_rankings = {}
    for cv in cvs:
        jobs = engine.match_jobs(cv, top_jobs=len(engine.jobs) or 8)
        job_rankings[cv["filename"]] = [item["id"] for item in jobs]
    job_eval = engine.evaluate_jobs(job_rankings)
    logger.info(
        "  offres | P@5=%s | R@5=%s | MRR=%s",
        job_eval["precision_at_5"],
        job_eval["recall_at_5"],
        job_eval["mrr"],
    )

    best = max(comparison, key=lambda row: (row["ndcg_at_10"], row["mrr"]))
    evaluation_protocol = {
        "profiles": 8,
        "gold_occupations": "1 métier O*NET pertinent par CV (annotations.json)",
        "metrics": [
            "Precision@5",
            "Precision@10",
            "Recall@10",
            "nDCG@10 (pertinence graduelle : métier exact=3, famille=2, grand groupe=1)",
            "MRR (rang du métier or)",
        ],
        "limits": [
            "Jugements incomplets : un seul métier or par profil, donc Precision@k est faible même si le bon métier est bien classé (max 1/k).",
            "Recall@10 = 1 si le métier or est dans le top 10, sinon 0.",
            "LogReg / Random Forest : 8 CV, leave-one-out, négatifs échantillonnés : expérience exploratoire.",
            "O*NET est un référentiel US ; les CV de test sont fictifs.",
        ],
        "best_method": best["method"],
        "best_ndcg_at_10": best["ndcg_at_10"],
    }

    payload = {
        "created_at": datetime.now().isoformat(),
        "cv_source": str(cv_path),
        "semantic_backend": engine.semantic.backend,
        "note": (
            "Jaccard / TF-IDF / Sentence Transformers / K-Means sont non supervisés. "
            "LogReg et Random Forest sont entraînés en leave-one-out sur 8 paires annotées : expérimentation exploratoire."
        ),
        "evaluation_protocol": evaluation_protocol,
        "method_comparison": comparison,
        "job_evaluation": job_eval,
        "results": results,
    }
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"matches_{stamp}.json"
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        "created_at": payload["created_at"],
        "evaluation_protocol": evaluation_protocol,
        "method_comparison": [
            {k: v for k, v in row.items() if k != "per_cv"} for row in comparison
        ],
        "job_evaluation": job_eval,
        "per_cv": {row["method"]: row["per_cv"] for row in comparison},
    }
    summary_path = OUTPUT_DIR / "evaluation_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Résultat : %s", output_path)
    logger.info("Synthèse évaluation : %s", summary_path)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Classe les métiers et les offres pour les CV extraits.")
    parser.add_argument(
        "--jobs",
        type=Path,
        default=None,
        help="Fichier d'offres préparé. Sans cet argument, le jeu de 8 annonces est utilisé.",
    )
    parser.add_argument(
        "--train-all",
        action="store_true",
        help="Entraîne sur tous les CV annotés et tous les métiers, puis enregistre le modèle.",
    )
    parser.add_argument(
        "--train-resumes",
        action="store_true",
        help="Entraîne sur cv_processing/output/resumes_train.json et mesure resumes_valid.json.",
    )
    parser.add_argument(
        "--train-jobs",
        action="store_true",
        help="Entraîne le score des offres sur scraping/output/jobs_train.json et mesure sur jobs_test.json.",
    )
    args = parser.parse_args()
    if args.train_jobs:
        train_scraped_jobs()
    elif args.train_resumes:
        train_resume_dataset(jobs_path=args.jobs)
    elif args.train_all:
        train_all(args.jobs)
    else:
        main(args.jobs)
