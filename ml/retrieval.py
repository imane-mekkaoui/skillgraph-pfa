"""Occupation documents and query-only features shared by the benchmark and API."""

import csv
import hashlib
import json
import re
import unicodedata
import zipfile
from io import TextIOWrapper
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "matching/models/ranking"
ARCHIVE = ROOT / "dataset_projetPFA/onet_30_2.zip"
FEATURES = (
    "bm25",
    "tfidf_plus",
    "title",
    "headline",
    "aliases",
    "tasks",
    "knowledge",
    "weighted_jaccard",
    "coverage",
    "missing",
    "transversal",
    "semantic",
    "graph",
    "technology",
)
F = {k: i for i, k in enumerate(FEATURES)}
# Generic dictionary independent of the Resume.csv category mapping.
LEXICON = {
    "gestion de projet": "project management",
    "bases de donnees": "databases",
    "base de donnees": "database",
    "analyse de donnees": "data analysis",
    "analyse des donnees": "data analysis",
    "apprentissage automatique": "machine learning",
    "informatique": "computer science",
    "ingenieur": "engineer",
    "ingenieure": "engineer",
    "developpeuse": "developer",
    "developpeur": "developer",
    "logiciel": "software",
    "logiciels": "software",
    "donnees": "data",
    "scientifique": "scientist",
    "reseaux": "networks",
    "securite": "security",
    "conception": "design",
    "infirmier": "nurse",
    "infirmiere": "nurse",
    "soins": "care",
    "sante": "health",
    "comptable": "accountant",
    "comptabilite": "accounting",
    "audit financier": "financial audit",
    "gestion": "management",
    "ressources humaines": "human resources",
    "paie": "payroll",
    "enseignant": "teacher",
    "enseignante": "teacher",
    "enseignement": "teaching",
    "formation": "training",
    "achats": "purchasing",
    "ventes": "sales",
    "vente": "sales",
    "conseiller": "advisor",
    "conseillere": "advisor",
    "clientele": "customer service",
    "communication orale": "speaking",
    "travail en equipe": "teamwork",
    "resolution de problemes": "problem solving",
    "pensee critique": "critical thinking",
    "ecoute active": "active listening",
    "redaction": "writing",
    "mathematiques": "mathematics",
    "programmation": "programming",
    "gestion du temps": "time management",
    "gestion de stocks": "inventory management",
    "rh": "human resources",
    "nlp": "natural language processing",
    "ml": "machine learning",
    "js": "javascript",
    "aws": "amazon web services",
    "ms excel": "excel",
    "microsoft excel": "excel",
    "microsoft power bi": "power bi",
    "powerbi": "power bi",
    "ms word": "microsoft word",
    "sql server": "sql server",
    "amazon web services aws": "amazon web services",
    "controle qualite": "quality control",
    "maintenance industrielle": "industrial maintenance",
}
PHRASE = re.compile(
    r"(?<!\w)("
    + "|".join(map(re.escape, sorted(LEXICON, key=len, reverse=True)))
    + r")(?!\w)"
)
CONTACT = re.compile(r"(?:\S+@\S+|(?:https?://|www\.)\S+|\+?\d[\d\s().-]{7,}\d)", re.I)


def clean(text):
    text = unicodedata.normalize("NFKD", CONTACT.sub(" ", text).casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9+#.]+", " ", text).strip()
    return PHRASE.sub(lambda m: LEXICON[m.group(0)], text)


def terms(text):
    out = []
    for w in re.findall(r"[a-z][a-z0-9]*(?:\+\+|#)?", text):
        if len(w) < 2:
            continue
        if len(w) > 4 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif (
            len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is", "ics"))
        ):
            w = w[:-1]
        out.append(w)
    return out


def fingerprint(occupations):
    return hashlib.sha256(
        json.dumps(
            [(x["onet_soc_code"], x["text"]) for x in occupations], ensure_ascii=False
        ).encode()
    ).hexdigest()


def documents(occupations, archive=ARCHIVE):
    """Join by official code only. Missing importance remains unknown, never an invented rating."""
    docs = {
        o["onet_soc_code"]: dict(
            title=o["title"],
            desc=o["description"],
            aliases=[],
            tasks=[],
            knowledge={},
            technical={},
            transversal={},
            tech={},
            related=[],
        )
        for o in occupations
    }
    with zipfile.ZipFile(archive) as z:
        for table in ("Skills", "Knowledge", "Task Statements", "Technology Skills"):
            path = next(n for n in z.namelist() if n.endswith("/" + table + ".txt"))
            with TextIOWrapper(z.open(path), encoding="utf-8-sig") as stream:
                for row in csv.DictReader(stream, delimiter="\t"):
                    d = docs.get(row["O*NET-SOC Code"])
                    if d is None:
                        continue
                    if table == "Task Statements":
                        d["tasks"].append(row["Task"])
                    elif table == "Technology Skills":
                        d["tech"][row["Example"]] = (
                            1.0 if row["In Demand"] == "Y" else 0.55
                        )
                    elif row["Scale ID"] == "IM" and row["Recommend Suppress"] != "Y":
                        kind = (
                            "knowledge"
                            if table == "Knowledge"
                            else "technical"
                            if row["Element ID"].startswith(("2.B.3", "2.B.4"))
                            else "transversal"
                        )
                        d[kind][row["Element Name"]] = float(row["Data Value"]) / 5
    for path, field, col in [
        ("job_titles", "aliases", "Job Title"),
        ("related_occupations", "related", "Related O*NET-SOC Code"),
    ]:
        with (ROOT / "dataset_projetPFA_cleaned" / (path + ".csv")).open(
            encoding="utf-8-sig"
        ) as stream:
            for row in csv.DictReader(stream):
                d = docs.get(row["O*NET-SOC Code"])
                if d is not None and (field == "aliases" or row[col] in docs):
                    d[field].append(row[col])
    return list(docs.values())


class BM25:
    def __init__(self, texts, k=1.5, b=0.75):
        from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

        self.vectorizer = CountVectorizer(
            tokenizer=terms, token_pattern=None, lowercase=False, dtype=np.float32
        )
        self.stops = set(terms(" ".join(ENGLISH_STOP_WORDS)))
        X = self.vectorizer.fit_transform(texts).tocsr()
        N = X.shape[0]
        length = np.asarray(X.sum(axis=1)).ravel()
        df = X.getnnz(axis=0)
        self.idf = np.log1p((N - df + 0.5) / (df + 0.5))
        for w in self.stops:
            if w in self.vectorizer.vocabulary_:
                self.idf[self.vectorizer.vocabulary_[w]] = 0
        denominator = k * (1 - b + b * length / max(1, length.mean()))
        X.data *= (k + 1) / (X.data + np.repeat(denominator, np.diff(X.indptr)))
        self.matrix = X.multiply(self.idf).astype(np.float32).T.tocsr()

    def transform(self, texts):
        q = self.vectorizer.transform(texts).tocsr()
        q.data = 1 + np.log(q.data)
        return (q @ self.matrix).toarray()


class Lexical:
    def __init__(self, texts):
        self.vectorizer = TfidfVectorizer(
            tokenizer=terms,
            token_pattern=None,
            lowercase=False,
            ngram_range=(1, 2),
            sublinear_tf=True,
            dtype=np.float32,
            max_features=60000,
        )
        self.matrix = self.vectorizer.fit_transform(texts).T.tocsr()

    def transform(self, texts):
        return (self.vectorizer.transform(texts) @ self.matrix).toarray()


class SkillIndex:
    """Weighted fuzzy sets. Query membership is one, occupation membership is in [0,1]."""

    def __init__(self, docs):
        self.vocab = {}
        self.names = {}
        self.matrices = {}
        for kind in ("technical", "tech", "knowledge", "transversal"):
            rows, cols, values = [], [], []
            for i, d in enumerate(docs):
                for name, w in d[kind].items():
                    key = clean(name)
                    if len(key) < 2 or key in {
                        "go",
                        "access",
                        "word",
                        "r",
                        "outlook",
                        "windows",
                        "office",
                        "teams",
                        "act",
                        "one",
                    }:
                        continue
                    j = self.vocab.setdefault(key, len(self.vocab))
                    self.names.setdefault(j, name)
                    rows.append(i)
                    cols.append(j)
                    values.append(w)
            self.matrices[kind] = (rows, cols, values)
        shape = (len(docs), len(self.vocab))
        total = csr_matrix(shape, dtype=np.float32)
        for kind, (r, c, v) in self.matrices.items():
            m = csr_matrix((v, (r, c)), shape=shape, dtype=np.float32)
            m.data = m.data.clip(0, 1)
            self.matrices[kind] = m
            total = total.maximum(m)
        self.keys = set(self.vocab)
        self.starts = {s.split()[0] for s in self.keys}
        self.idf = np.log((1 + len(docs)) / (1 + total.getnnz(axis=0))) + 1
        self.weighted = {}
        for name, m in self.matrices.items():
            self.weighted[name] = m.multiply(self.idf).astype(np.float32).tocsr()
        primary = (
            self.weighted["technical"]
            .maximum(self.weighted["tech"])
            .maximum(self.weighted["knowledge"])
        )
        self.weighted["all"] = primary.maximum(
            0.3 * self.weighted["transversal"]
        ).tocsr()
        self.required = primary.tocsr()
        self.weights = np.asarray(self.weighted["all"].sum(axis=1)).ravel()

    def detect(self, text):
        words = text.replace(". ", " ").strip(".").split()
        return {
            self.vocab[s]
            for i, w in enumerate(words)
            if w in self.starts
            for size in range(1, min(6, len(words) - i) + 1)
            if (s := " ".join(words[i : i + size])) in self.keys
        }

    def transform(self, texts):
        found = [self.detect(t) for t in texts]
        pairs = [(i, j) for i, r in enumerate(found) for j in sorted(r)]
        r, c = zip(*pairs) if pairs else ([], [])
        q = csr_matrix(
            (np.ones(len(pairs), dtype=np.float32), (r, c)),
            shape=(len(found), len(self.vocab)),
        )
        overlap = (q @ self.weighted["all"].T).toarray()
        union = (q @ self.idf)[:, None] + self.weights - overlap
        scores = {"weighted_jaccard": overlap / np.maximum(union, 1e-8)}
        for field, key in (
            ("transversal", "transversal"),
            ("knowledge", "knowledge"),
            ("tech", "technology"),
        ):
            m = self.weighted[field]
            scores[key] = (q @ m.T).toarray() / np.maximum(
                1e-8, np.asarray(m.sum(axis=1)).ravel()
            )
        denom = np.asarray(self.required.sum(axis=1)).ravel()
        scores["coverage"] = (q @ self.required.T).toarray() / np.maximum(1e-8, denom)
        scores["missing"] = np.where(denom > 0, 1 - scores["coverage"], 0)
        return scores, found


class Index:
    def __init__(self, occupations, docs):
        self.digest = fingerprint(occupations)
        self.codes = [o["onet_soc_code"] for o in occupations]
        self.skills = SkillIndex(docs)
        titles = [clean(d["title"]) for d in docs]
        aliases = [clean(d["title"] + " " + " ".join(d["aliases"])) for d in docs]
        tasks = [clean(" ".join(d["tasks"]) or d["desc"]) for d in docs]
        full = [
            clean(d["title"] + " " + d["title"] + " " + d["desc"]) + " " + t + " " + a
            for d, t, a in zip(docs, tasks, aliases)
        ]
        self.bm = BM25(full)
        self.text = Lexical(full)
        self.title = Lexical(titles)
        self.aliases = Lexical(aliases)
        self.tasks = Lexical(tasks)
        pos = {k: i for i, k in enumerate(self.codes)}
        edges = [
            (i, pos[c]) for i, d in enumerate(docs) for c in d["related"] if c in pos
        ]
        a, b = zip(*edges) if edges else ([], [])
        graph = csr_matrix((np.ones(len(edges)), (a, b)), shape=(len(docs), len(docs)))
        self.graph = (
            graph.multiply(1 / np.maximum(1, graph.sum(axis=1).A))
            .astype(np.float32)
            .tocsr()
        )

    def transform(self, texts, semantic):
        if np.shape(semantic) != (len(texts), len(self.codes)):
            raise ValueError("Matrice sémantique incompatible")
        cleaned = [clean(t) for t in texts]
        heads = [" ".join(t.split()[:18]) for t in cleaned]
        experience = []
        for text in cleaned:
            pieces = re.split(
                r"\b(?:professional experience|work history|experience professionnelle|experience)\b",
                text,
                1,
            )
            experience.append(
                re.split(r"\b(?:education|formation|certifications)\b", pieces[-1], 1)[
                    0
                ]
                or text
            )
        d, found = self.skills.transform(cleaned)
        d.update(
            bm25=self.bm.transform(cleaned),
            tfidf_plus=self.text.transform(cleaned),
            title=self.title.transform(cleaned),
            headline=self.title.transform(heads),
            aliases=self.aliases.transform(cleaned),
            tasks=self.tasks.transform(experience),
            semantic=semantic,
        )
        d["graph"] = (self.graph @ d["tfidf_plus"].T).T
        return np.stack([d[k] for k in FEATURES], axis=2).astype(np.float32), found
