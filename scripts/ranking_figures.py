"""Editable vector figures, plus PDF versions for reports."""

from html import escape
import json
from pathlib import Path
import pymupdf

OUT = Path(__file__).resolve().parents[1] / "matching/output/ranking"
INK = "#172e48"
TEAL = "#00796b"
NAVY = "#385f9e"
RUST = "#ae4e22"
GREY = "#566b81"
PALE = "#eaf1f5"


def label(x, y, s, size=19, color=INK, bold=False, align="start"):
    return f'<text x="{x}" y="{y}" fill="{color}" font-family="Helvetica" font-size="{size}" font-weight="{700 if bold else 400}" text-anchor="{align}">{escape(str(s))}</text>'


def box(x, y, w, h, c=PALE, r=4):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c}"/>'


def save(name, title, subtitle, body, foot, height):
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="{height}" viewBox="0 0 1120 {height}">'
        + box(0, 0, 1120, height, "#ffffff", 0)
        + box(40, 33, 45, 5, TEAL)
        + label(96, 41, "SKILLGRAPH    /    RECOMMANDATION", 15, TEAL, True)
        + label(40, 91, title, 34, INK, True)
        + label(40, 125, subtitle, 19, GREY)
        + body
        + box(40, height - 66, 1040, 1)
        + label(40, height - 30, foot, 16, GREY)
        + "</svg>"
    )
    (OUT / f"{name}.svg").write_text(svg, encoding="utf8")
    with pymupdf.open(stream=svg.encode(), filetype="svg") as doc:
        (OUT / f"{name}.pdf").write_bytes(doc.convert_to_pdf())


def pct(x):
    return f"{100 * x:.1f} %".replace(".", ",")


def main():
    data = json.loads((OUT / "metrics.json").read_text(encoding="utf8"))
    winner = data["selected"]
    test = data["splits"]["test"]
    m = test["models"]
    body = ""
    names = {
        winner: "LambdaRank retenu",
        "boost_160": "LightGBM binaire 160",
        "rf8_random": "Forêt optimisée",
        "legacy_rf": "Forêt historique",
        "legacy_lr": "Régression historique",
        "legacy_jaccard": "Jaccard initial",
        "legacy_tfidf": "TF-IDF initial",
        "minilm": "MiniLM",
        "e5": "Multilingual E5 small",
        "mpnet": "MPNet",
        "bm25": "BM25",
        "tfidf_plus": "TF-IDF enrichi",
        "weighted_jaccard": "Jaccard pondéré",
        "rrf": "Fusion RRF",
        "legacy_hybrid": "Hybride initial",
        "legacy_kmeans": "K-Means",
    }
    pairs = sorted(
        [(k, m[k]) for k in names if k in m], key=lambda p: -p[1]["recall@10"]
    )
    for i, (k, row) in enumerate(pairs):
        v = row["recall@10"]
        y = 172 + 36 * i
        c = TEAL if k == winner else NAVY if k == "legacy_rf" else "#869db0"
        body += (
            label(40, y + 15, names[k], 18, INK, k == winner)
            + box(290, y, 650, 16)
            + box(290, y, 650 * v, 16, c)
        )
        body += label(1060, y + 15, pct(v), 19, c, True, "end")
    save(
        "comparaison",
        "Rappel à dix par méthode",
        "396 CV réservés   /   939 métiers évalués   /   échelle commune de 0 à 100 %",
        body,
        "Une référence indirecte par CV. Forêt et régression réentraînées sur le même lot de développement.",
        248 + 36 * len(pairs),
    )
    body = ""
    for i, (k, title) in enumerate(
        [
            (winner, "Modèle complet"),
            ("without_title", "Sans titres et alias"),
            ("without_semantic", "Sans MiniLM"),
            ("without_skills", "Sans compétences"),
            ("without_lexical", "Sans texte ni graphe"),
            ("without_graph", "Sans graphe"),
        ]
    ):
        v = m[k]["recall@10"]
        c = TEAL if not i else NAVY
        y = 178 + i * 60
        body += (
            label(40, y + 20, title, 20)
            + box(310, y, 600, 24)
            + box(310, y, v * 600, 24, c)
        )
        body += label(1060, y + 20, pct(v), 20, c, True, "end")
    save(
        "ablation",
        "Sensibilité au retrait des signaux",
        "Rappel à dix sur les 396 profils. Chaque bloc est mis à zéro avant les deux étapes.",
        body,
        "Modèle figé. Cette perturbation ne mesure pas le résultat d’un réentraînement sans la variable.",
        600,
    )
    body = ""
    for i, r in enumerate(sorted(test["groups"], key=lambda x: -x["new"] / x["n"])):
        y = 188 + i * 32
        body += label(40, y + 4, r["category"], 15) + label(
            307, y + 4, str(r["n"]), 15, GREY, False, "end"
        )
        before, after = [350 + 590 * r[k] / r["n"] for k in ("old", "new")]
        body += box(350, y - 1, 590, 2) + box(
            min(before, after), y - 2, abs(after - before), 4, "#bbc6d0"
        )
        body += box(before - 6, y - 6, 12, 12, NAVY, 1) + box(
            after - 5, y - 5, 10, 10, TEAL, 5
        )
        body += label(1060, y + 5, f"{r['new']} / {r['n']}", 16, INK, False, "end")
    body += (
        label(307, 160, "N", 15, GREY, False, "end")
        + label(350, 160, "0 %", 15, GREY)
        + label(940, 160, "100 %", 15, GREY, False, "end")
    )
    save(
        "domaines",
        "Résultats par catégorie",
        "Carré bleu : forêt historique. Point vert : modèle retenu. À droite, succès du nouveau modèle.",
        body,
        "Les effectifs faibles et les références approximatives limitent les comparaisons entre catégories.",
        1030,
    )
    body = ""
    boxes = [
        (
            "01",
            "Document du candidat",
            "Texte normalisé et lexique français–anglais",
            "Aucun identifiant ni catégorie en entrée",
        ),
        (
            "02",
            "Catalogue complet",
            "939 codes, tâches, alias et technologies",
            "Notes d’importance O*NET et voisins",
        ),
        (
            "03",
            "Recherche hybride",
            "BM25, TF-IDF, titres et MiniLM",
            "Compétences pondérées et fusion RRF",
        ),
        (
            "04",
            "Présélection de 100 métiers",
            f"Rappel à 50 : {pct(m['rrf']['recall@50'])}",
            f"Rappel à 100 : {pct(m['rrf']['recall@100'])}",
        ),
        (
            "05",
            "Reclassement supervisé",
            winner + "    /    14 variables",
            "Classement des candidats présélectionnés",
        ),
        (
            "06",
            "Dix propositions expliquées",
            "Score, compétences et référence O*NET",
            f"Rappel à dix : {pct(m[winner]['recall@10'])}",
        ),
    ]
    for i, (n, title, a, b) in enumerate(boxes):
        x, y = 40 + 535 * (i % 2), 160 + 178 * (i // 2)
        body += box(x, y, 505, 152, "#e6f5f1" if i % 2 else PALE, 12) + label(
            x + 22, y + 35, n, 17, TEAL, True
        )
        body += (
            label(x + 22, y + 68, title, 23, INK, True)
            + label(x + 22, y + 102, a, 18)
            + label(x + 22, y + 128, b, 18)
        )
    save(
        "architecture",
        "Du CV à une liste de métiers",
        "Les deux entrées alimentent la recherche. Les scores indiqués portent sur le lot interne réservé.",
        body,
        "Apprentissage hors ligne. L’API charge les artefacts au démarrage et conserve un repli historique.",
        760,
    )


if __name__ == "__main__":
    main()
