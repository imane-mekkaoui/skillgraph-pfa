"""Figures PDF natif et PNG 320 dpi."""

import json
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter

from ml.v3 import NAMES

out = Path("matching/output/v3")
colors = ["#436180", "#008575"]
plt.rcParams.update(
    {
        "font.size": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.edgecolor": "#abbccc",
        "text.color": "#182e47",
        "axes.labelcolor": "#182e47",
        "pdf.fonttype": 42,
        "axes.prop_cycle": plt.cycler(color=colors),
    }
)


def start(title, h=5):
    fig, ax = plt.subplots(figsize=(9, h))
    ax.set_title(title, loc="left", weight="bold", pad=18, fontsize=16, color="#142d49")
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#e4ecf1")
    return ax


def save(name, note="396 CV  /  Référence unique par catégorie  /  Benchmark connu"):
    fig = plt.gcf()
    fig.text(0.04, 0.02, note, color="#52647b", fontsize=9)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    for ext in ("png", "pdf"):
        fig.savefig(out / (name + "." + ext), dpi=320)
    plt.close(fig)


def main():
    m = pd.read_csv(out / "metrics.csv").query("split=='test'").set_index("model")
    b = joblib.load("matching/models/ranking/v3.joblib")
    v = pd.read_csv(out / "comparison.csv").groupby("model").r10.max()
    v["relative"] = json.loads((out / "relative.json").read_text())["r10"]
    ax = start("Recall@10 en validation")
    v.sort_values().plot.barh(ax=ax, color=colors[0])
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    save(
        "models",
        "1 584 CV  /  Moyenne de trois plis  /  Meilleure taille par configuration",
    )
    for key, k in [("recall", [1, 3, 5, 10, 20, 50, 100]), ("precision", [1, 5, 10])]:
        ax = start(key.capitalize() + " selon la profondeur K")
        for label, row in m.iterrows():
            ax.plot(
                list(map(str, k)),
                [row[f"{key}@{i}"] for i in k],
                "o-",
                lw=2,
                label=label,
            )
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.legend()
        save(key)
    ax = start("Rang réciproque et gains actualisés")
    m[["mrr", "ndcg@5", "ndcg@10", "binary_ndcg@10"]].T.plot.bar(ax=ax, rot=0)
    save(
        "ranking",
        "nDCG historique selon les préfixes SOC  /  binary_ndcg pour la seule référence",
    )
    ax = start("Importance des variables", 8)
    gain = b["model"].feature_importance(importance_type="gain")
    pd.Series(gain / gain.sum(), index=NAMES[: len(gain)]).sort_values().plot.barh(
        ax=ax, color=colors[1]
    )
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    save(
        "importance",
        "Part du gain LightGBM sur le développement  /  Variables corrélées",
    )
    ax = start("Perte de Recall@10 après masquage")
    a = pd.read_csv(out / "ablation.csv").query("split=='test'").set_index("group")
    a.loss.sort_values().plot.barh(ax=ax, color=colors[1])
    ax.axvline(0, color="black", lw=0.6)
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    save(
        "ablation",
        "396 CV  /  Masquage avant fusion et reclassement sans réentraînement",
    )
    ax = start("Recall@10 par catégorie", 10)
    g = pd.read_csv(out / "categories.csv").query("split=='test'")
    g["label"] = g.category + "  ·  " + g.n.astype(str)
    g.pivot(index="label", columns="model", values="recall10").sort_values(
        "V3"
    ).plot.barh(ax=ax, width=0.8)
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.set_ylabel("")
    save(
        "categories",
        "Effectifs indiqués après chaque catégorie  /  Interpréter les petits groupes avec prudence",
    )
    ax = start("Distribution du score du premier métier")
    from scipy.special import expit

    ax.hist(
        expit(np.load(out / "test.npz")["scores"]),
        bins=np.linspace(0, 1, 21),
        color=colors[1],
        edgecolor="white",
    )
    ax.set_ylabel("Nombre de CV")
    save(
        "scores",
        "Indice de classement après sigmoïde  /  Aucune calibration en probabilité",
    )
    ax = start("Latence du classement à chaud en ms")
    lat = json.loads((out / "latency.json").read_text())
    pd.DataFrame(
        {k: [lat[k]["mean_ms"], lat[k]["p95_ms"]] for k in ["v2", "v3"]},
        index=["Moyenne", "P95"],
    ).plot.bar(ax=ax, rot=0)
    save("latency", "32 CV par moteur  /  CPU  /  Hors extraction de fichier et offres")
    ax = start("Du CV aux recommandations")
    ax.axis("off")
    for i, t in enumerate(
        [
            "CV local  ·  nettoyage et découpe de l’expérience",
            "939 métiers  ·  lexique, MiniLM, compétences et graphe",
            "Fusion RRF pondérée  ·  " + str(b["cap"]) + " candidats",
            "LambdaRank  ·  " + str(b["model"].num_feature()) + " variables",
            "FastAPI et React  ·  indices, compétences et fiche O*NET",
        ]
    ):
        y = 0.91 - 0.21 * i
        ax.text(
            0.5,
            y,
            t,
            transform=ax.transAxes,
            ha="center",
            va="center",
            color="white",
            bbox=dict(boxstyle="round,pad=.6", fc=colors[i % 2], ec="none"),
        )
        if i < 4:
            ax.text(
                0.5, y - 0.11, "↓", transform=ax.transAxes, ha="center", va="center"
            )
    save(
        "architecture",
        "V3 expérimentale  /  Repli V2 puis historique  /  Classement des offres séparé",
    )


if __name__ == "__main__":
    main()
