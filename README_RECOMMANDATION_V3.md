# SkillGraph V3

[Notebook](notebooks/SkillGraph_V3.ipynb)

Les figures et les tableaux sont produits localement. Après un clonage, suivre les étapes de reproduction avant de consulter les résultats dans le notebook.

## Utilisation

Depuis la racine PowerShell avec les dépendances du projet et le cache MiniLM indiqués dans [le guide V2](README_RECOMMANDATION.md). L’application utilise l’index V2 et matching/models/ranking/v3.joblib. Charger uniquement les artefacts de confiance. Aucun changement de schéma, de route ou de composant React. Le mode v3 utilise le même contrat et les explications existantes. L’indice affiché est une sigmoïde du score LambdaRank, uniquement pour ordonner les métiers. Les compétences absentes du texte restent à vérifier.

~~~powershell
.\venv\Scripts\Activate.ps1
$env:HF_HUB_OFFLINE="1"
$env:SKIP_CATALOG_REFRESH="1"
$env:SKILLGRAPH_RANKING="v3"
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
~~~

Vérifier occupation_ranker sur /health. La valeur attendue est v3_relative. Pour restaurer la configuration par défaut, définir SKILLGRAPH_RANKING à v2 et redémarrer. En cas d’artefact absent ou incompatible au chargement, le chemin de secours passe par V2 puis legacy.

## Reproduction

Utiliser le même Python 3.11 et les versions V2. Les modules d’expérimentation nécessitent ces compléments installés dans le venv local.

~~~powershell
python -m pip install matplotlib==3.11.2 xgboost==3.2.0 optuna==5.1.0 catboost==1.2.10
python -c "from scripts.fetch_ranking_assets import DATA,fetch; [fetch('https://huggingface.co/cross-encoder/ms-marco-TinyBERT-L2-v2/resolve/81d1926f67cb8eee2c2be17ca9f793c7c3bd20cc/'+f,DATA/'tiny_v3'/f) for f in ['config.json','model.safetensors','tokenizer.json','tokenizer_config.json','special_tokens_map.json','vocab.txt']]"
~~~

Les caches locaux split.npz et features.npy de cv_processing/output/ranking, la table privée du pilote, l’index, le modèle et selection.json V2 sont nécessaires. Pour les régénérer sur une autre machine, suivre le guide V2 en conservant les versions et partitions. Si le cache Hugging Face se trouve dans un autre profil, définir HF_HOME sur le dossier contenant hub. Les commandes suivantes remplacent les sorties V3. Le notebook lit les sorties par défaut et propose la même séquence avec rebuild=True.

~~~powershell
$env:HF_HUB_OFFLINE="1"
$env:SKIP_CATALOG_REFRESH="1"
$env:SKILLGRAPH_RANKING="v2"
python -m scripts.prepare_v3
python -m scripts.train_v3
python -m scripts.relative_v3
python -m scripts.probe_v3
python -m scripts.select_v3
python -m scripts.evaluate_v3
python -m scripts.annotations_v3
python -m scripts.benchmark_v3
python -m scripts.figures_v3
python -m pytest -q tests
npm.cmd --prefix frontend run build
~~~

Les fichiers de matching/output/v3 incluent les modèles comparatifs, config.json, les relevés par pli, les résultats par catégorie, les intervalles, les tableaux CSV et JSON et dix figures PNG 320 dpi et PDF. Les NPZ contiennent des positions et indices de catalogue par ligne, à conserver en interne. La préparation et les diagnostics ont été exécutés sur les partitions V2 inchangées. Les calculs sont locaux. Les latences dépendent de la charge et du cache.
