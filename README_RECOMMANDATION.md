# Reproduire et exploiter le classement SkillGraph

[Notebook](notebooks/SkillGraph_Ranking.ipynb)

Les figures et les tableaux sont produits localement. Après un clonage, suivre les étapes de reproduction avant de consulter les résultats dans le notebook.

## Consulter les expériences

Depuis la racine du projet, ouvrir `notebooks/SkillGraph_Ranking.ipynb` avec le noyau Python du projet. Par défaut, `rebuild = False` lit les tableaux et les figures enregistrés. Ce mode n’exige aucun CV. Jupyter et IPython sont facultatifs pour les scripts. Le notebook peut être lu dans VS Code ou avec JupyterLab. Les commandes ci-dessous exécutent le même enchaînement dans PowerShell.

## Utiliser le modèle déjà entraîné

1. Depuis la racine, activer l’environnement Python existant et installer les dépendances. Pour un environnement neuf, lancer d’abord `python -m venv venv`.

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

2. Vérifier que `matching/occupation_profiles.json`, `matching/occupation_embeddings.npy` et les deux fichiers de `matching/models/ranking/` sont présents. Pour l’encodeur MiniLM, le cache utilisé correspond à la révision ci-dessous. Sur un poste neuf, précharger le modèle avant de passer hors ligne. Le chargeur historique utilise le nom du modèle par défaut. Vérifier la révision locale si le dépôt distant a évolué.

```powershell
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2',revision='1110a243fdf4706b3f48f1d95db1a4f5529b4d41')"
Get-FileHash matching/occupation_embeddings.npy -Algorithm SHA256
```

L’empreinte du fichier de vecteurs utilisé est `E40CFE0D2D7CBC2C629394523E160DEAC4D9A6215935A02A06C95F09FA9E4867`. Le contrôle à l’exécution porte sur les valeurs de la matrice, sans l’en-tête NumPy. Charger uniquement des fichiers joblib de confiance.

3. Suivre les prérequis du [README général](README.md) pour PostgreSQL et l’interface. Lancer le backend, ou le redémarrer si un ancien processus est déjà actif. Les deux variables de mode hors ligne et de rafraîchissement ci-dessous facilitent une vérification locale sans collecte externe.

```powershell
$env:HF_HUB_OFFLINE="1"
$env:SKIP_CATALOG_REFRESH="1"
$env:SKILLGRAPH_RANKING="v2"
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

Dans un autre terminal, `(Invoke-RestMethod http://127.0.0.1:8000/health).occupation_ranker` doit afficher `rank_160`. La valeur `legacy` désigne le chemin de secours. Contrôler les journaux, MiniLM, LightGBM, le catalogue, les vecteurs et les deux artefacts si le repli est inattendu. Pour revenir volontairement au classement précédent, définir `SKILLGRAPH_RANKING=legacy` puis redémarrer l’API. Le mode `v2` est le défaut.

## Reconstituer les expériences

La procédure écrit les caches sous `cv_processing/output/` et remplace les résultats calculés et les artefacts de classement. Pour conserver cette livraison inchangée, reconstruire dans une copie du dépôt. Les grilles et la table de liaison existantes sont protégées. Aucun schéma de base ne change.

**Environnement mesuré.** Windows, Python 3.11.3, CPU Intel Core i5-8265U, huit processeurs logiques, environ 16 Go de mémoire. Versions relevées pour les calculs principaux.

| Bibliothèque | Version | Bibliothèque | Version |
|---|---|---|---|
| numpy | 2.4.6 | scipy | 1.17.1 |
| pandas | 3.1.2 | scikit-learn | 1.9.1 |
| LightGBM | 4.6.0 | joblib | 1.6.0 |
| torch | 2.15.0 | sentence-transformers | 6.3.0 |
| psutil | 7.2.2 | Python | 3.11.3 |

Les bornes de `requirements.txt` permettent d’autres versions. Les anciens artefacts supervisés de l’application ont été sérialisés avec scikit-learn 1.8.0 et produisent un avertissement de version sous 1.9.1. Ils se sont chargés pour l’essai local. Les références de la comparaison contrôlée sont réentraînées. Des versions différentes de bibliothèques, de modèles ou de calcul parallèle peuvent modifier les mesures.

### A. Données et vérifications

Conserver les versions du projet pour `dataset_projetPFA_cleaned/job_titles.csv`, `related_occupations.csv` dans le même répertoire, les données NLP, les deux fichiers du catalogue, `ml/resume_categories.json` et générer `matching/output/resume_evaluation.json` avec les commandes ci-dessous. Le premier téléchargement requiert le réseau. Les CV restent traités localement.

```powershell
python -m scripts.fetch_ranking_assets --dense
$env:HF_HUB_OFFLINE="1"
$env:SKIP_CATALOG_REFRESH="1"
if (-not (Test-Path cv_processing/output/evaluation_features.npz)) {
    python -c "from scripts.evaluate_resumes import dataset,features; features(dataset()[0])"
}
if (-not (Test-Path matching/output/resume_evaluation.json)) {
    python -m scripts.evaluate_resumes --reuse-features
}
python -m scripts.prepare_ranking
python -m scripts.ranking_features
python -m scripts.ranking_baselines
```

Le script de téléchargement vérifie les SHA-256 du corpus et de l’archive O*NET. Si l’accès à Kaggle nécessite une connexion, déposer le fichier `Resume/Resume.csv` de l’archive dans `dataset_projetPFA/Resume.csv` puis relancer. Le cache des six variables historiques dépend du corpus, du NLP, des vecteurs et du catalogue. En cas de changement d’encodeur, de lexique ou de catalogue, recalculer explicitement `features(dataset()[0])`, même si le cache existe. Un changement de données crée une nouvelle expérience. Pour réexécuter la comparaison historique seule sur 1 984/497, utiliser `python -m scripts.evaluate_resumes --reuse-features`. Cette commande remplace le bilan historique.

La préparation filtre les répétitions avant la génération des paires supervisées, sépare les profils, vérifie les intersections et produit les clés du pilote. La détection compare des séquences de cinq mots après mise en minuscules et suppression des chiffres. Un préfiltre par hachage à 0,77 précède une vérification sur les chaînes à 0,80. Des doublons paraphrasés peuvent subsister. Les matrices de similarité sont calculées indépendamment pour chaque CV avec des index ajustés sur le seul catalogue.

### B. Sélection et évaluation

Exécuter dans l’ordre, en arrêtant en cas d’erreur. Les deux commandes `dense_comparison` calculent les comparaisons d’encodeurs sur CPU. En cas d’indisponibilité des encodeurs supplémentaires, ces deux commandes sont facultatives dans une copie sans anciens caches. Les résultats de cette livraison incluent les deux.

```powershell
python -m scripts.train_ranking
python -m scripts.train_ranking --extend
python -m scripts.dense_comparison e5
python -m scripts.dense_comparison mpnet
python -m scripts.evaluate_ranking
python -m scripts.benchmark_ranking
python -m scripts.ranking_figures
python -m scripts.ranking_annotation
```

Les deux tours de grille font partie du développement. `selection.json` fige le choix avant l’évaluation. La seconde commande réutilise les modèles du premier tour. Le test est désormais connu. Pour une prochaine optimisation confirmatoire, réserver de nouveaux profils. La comparaison des encodeurs utilise les textes originaux des fiches. Le chemin en ligne utilise MiniLM, avec les vecteurs des 939 métiers en mémoire.

Le script de latence charge l’ancien et le nouveau moteur, puis vérifie les routes avec deux textes fictifs et les annonces de démonstration. Il peut prendre plusieurs minutes sur CPU. Le script des figures produit les versions PDF et SVG. Le script d’annotation construit la seconde passe du pilote, sans accéder aux étiquettes pour former les propositions. Garder `cv_processing/output/ranking/private_lookup.csv` hors de la diffusion.

### C. Contrôles

```powershell
python -m pytest tests -q
Set-Location frontend
npm.cmd ci
npx.cmd tsc --noEmit
npm.cmd run build
Set-Location ..
```

Le contrôle de l’artefact vérifie aussi le repli lorsque les vecteurs ont changé. Les tests de l’API couvrent le format historique et le format enrichi. Le script de mesure complète ces tests par des appels FastAPI en mémoire avec les modèles chargés. Le navigateur et le service PostgreSQL de production ne sont pas sollicités par cette démonstration.

## Fonctionnement et modifications

| Emplacement | Rôle |
|---|---|
| `ml/retrieval.py` | Normalisation, synonymes et abréviations français/anglais, index des compétences, textes, tâches et graphe des professions voisines. |
| `ml/rerank.py` | Fusion par rang, échantillonnage, fonctions de perte, reclassement et métriques communes. |
| `ml/recommend.py` | Chargement, contrôles de compatibilité, calcul depuis le CV, explications et retour au modèle historique. |
| `matching/models/ranking/` | `index.joblib` contient les index. `reranker.joblib` conserve le modèle, le schéma des variables, les poids et les empreintes. |
| `api/app.py` | Même chemin pour le dépôt, la relecture et le contexte de l’assistant. Clé de cache liée au compte, aux textes et au modèle. Indicateur du modèle actif dans le bilan de santé. |
| `frontend/src/pages/Dashboard.tsx` et `frontend/src/components/CareerCard.tsx` | Affichage facultatif des explications, éléments communs, éléments non repérés et lien O*NET. |
| `scripts/` | Préparation, entraînement, mesures, figures et grilles d’annotation. |
| `tests/test_ranking.py` et `tests/test_api.py` | Contrôles des variables, du classement, de la sélection des contrastes, des métriques, du service et des grilles. |

Le dépôt `POST /cv` et la relecture `GET /cv/results` conservent les champs existants. Le chemin enrichi fournit en plus `explanation`, `onet_url` et `signals`. La sigmoïde du score brut de LambdaRank conserve l’ordre et donne une valeur entre 0 et 1. Il ne s’agit pas d’une probabilité calibrée. L’explication décrit les indices observés, sans prétendre quantifier la contribution causale de chaque variable. Les éléments non repérés sont des pistes à vérifier. Le filtre privilégie les compétences techniques et connaissances d’importance au moins 3 sur 5 et les technologies marquées demandées. L’absence d’un terme dans un CV ne prouve aucun déficit.

Le chemin des offres continue d’utiliser `match_jobs` et le modèle dédié. Le CV externe peut alimenter les métiers tandis que le profil enregistré alimente les offres. La refonte ne modifie ni les préférences de sites et de fréquence ni la collecte. Les anciens modèles restent accessibles.

### Variables et pondérations

- Les jointures utilisent les codes des 939 fiches existantes. Le relevé dénombre 46 683 intitulés alternatifs, 18 796 tâches et 18 460 relations conservées. Les tâches et technologies couvrent 923 professions, les compétences et connaissances 894. À défaut de tâches, la description tient lieu de texte d’activité.
- Les compétences et connaissances utilisent les valeurs d’importance IM non supprimées, divisées par 5. La règle locale regroupe les familles 2.B.3 et 2.B.4 comme techniques et les autres comme transversales. Dans le recouvrement global, les secondes ont un facteur 0,3. La technologie vaut 1 si elle est signalée en demande et 0,55 sinon. Ces coefficients sont des heuristiques du projet. Une fréquence documentaire inverse lissée réduit le poids des termes courants.
- Le Jaccard pondéré divise l’intersection par l’union. La couverture mesure la fraction du poids des connaissances, des compétences techniques et des technologies repérées. Le taux manquant est son complément quand la fiche contient des données. En l’absence de dénominateur, les deux valeurs sont mises à zéro. Cette convention peut signaler indirectement une fiche incomplète.
- Les autres variables combinent BM25 (k1 = 1,5 et b = 0,75), cosinus TF-IDF sur mots et bigrammes (60 000 variables au maximum par index), titre, 18 premiers mots du CV, intitulés alternatifs, expérience comparée aux tâches, MiniLM et moyenne des cosinus lexicaux des voisins. Les couvertures séparées des connaissances, technologies et compétences transversales complètent les 14 variables. Le repérage de la section expérience et les équivalences bilingues restent partiels.
- Chaque canal positif vote selon `61 / (60 + rang)`, avec rang moyen pour les ex æquo. Les poids retenus sont 1 pour BM25, 1 pour TF-IDF, 3 pour MiniLM, 0,5 pour le Jaccard pondéré, 1 pour le titre, 1 pour les intitulés alternatifs, 1 pour les tâches et 0 pour le graphe. Le graphe reste une variable du reclasseur.
- Les 100 premiers candidats passent dans LightGBM LambdaRank, avec 140 arbres, 31 feuilles, taux d’apprentissage de 0,065, 25 observations au minimum par feuille, régularisation L2 de 2 et troncature du classement à 12. La recherche et le reclassement n’utilisent aucune catégorie du CV. Les autres métiers restent dans l’ordre initial pour l’évaluation.

## Fichiers de sortie

Dans `matching/output/ranking/`, `comparison.csv` distingue `test`, `historical` et `published_497`. Les cellules vides correspondent à des mesures indisponibles. `metrics.json` regroupe les deux évaluations, les choix, l’index et les partitions. `latency.json` couvre le temps, la mémoire et les exemples synthétiques. `groups.csv` et `examples.csv` détaillent les erreurs. `architecture`, `comparaison`, `domaines` et `ablation` existent en PDF et SVG. Les grilles du pilote suivent [le protocole d’annotation](notebooks/ANNOTATION.md).

## Données et attribution

Le corpus [Resume Dataset de Snehaan Bhawal](https://www.kaggle.com/datasets/snehaanbhawal/resume-dataset) est traité localement. La table `ml/resume_categories.json` appartient au projet. Le code et les artefacts incorporent des informations adaptées de la [base O*NET 30.2](https://www.onetcenter.org/db_releases.html), U.S. Department of Labor, Employment and Training Administration, National Center for O*NET Development, sous [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) sous réserve des [exceptions et conditions O*NET](https://www.onetcenter.org/license_db.html). Le projet filtre les professions, normalise les textes, pondère les attributs et vectorise les fiches. Ces adaptations relèvent de SkillGraph.

Les modèles préentraînés utilisés sont [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), [MPNet](https://huggingface.co/sentence-transformers/all-mpnet-base-v2) et [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small). Les deux révisions de comparaison sont fixées dans `scripts/fetch_ranking_assets.py`.
