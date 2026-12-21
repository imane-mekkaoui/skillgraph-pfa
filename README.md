# SkillGraph — PFA

Plateforme d’aide à l’orientation : extraire les compétences d’un CV, les lier au référentiel **O\*NET**, puis recommander des **métiers** et des **offres d’emploi**.

Projet de fin d’année EMSI 2026–2027. Cahier des charges : `pfa_cahier_de_charge.pdf`.

Le classement des métiers combine désormais une recherche sur 939 fiches et un reclassement LightGBM. Consulter [le guide de reproduction](README_RECOMMANDATION.md) et [le guide V3](README_RECOMMANDATION_V3.md).

---

## Objectif

Un candidat importe son CV. Le système :

1. lit le document (PDF, DOCX ou TXT) ;
2. extrait et normalise les compétences (NLP) ;
3. les rattache à O\*NET ;
4. classe les métiers (et, ensuite, les offres scrapées) avec plusieurs méthodes de Machine Learning.

Le classement est **explicable** : score, compétences communes, compétences manquantes.

---

## Ce qui a été réalisé

| Bloc | Contenu |
|---|---|
| Données O\*NET | Nettoyage, consolidation, schéma PostgreSQL, Docker |
| Extraction CV | Texte, email, téléphone, sections, plusieurs domaines (IT, santé, droit, BTP, etc.) |
| NLP | Nettoyage, lexique d’alias, mapping O\*NET, NER spaCy (anglais + français) |
| ML | Recherche hybride puis LambdaRank sur 939 métiers, comparaison sur 396 et 497 CV |
| Évaluation | Précision, rappel, taux de succès, nDCG, MRR, MAP, diversité, mémoire et latence |
| Scraping | Scripts de collecte d’offres (utilisés pour **classer** les annonces, pas pour entraîner) |
| Assistant RAG local | Recherche dans O*NET et le catalogue d’offres, explication du classement ML et réponses avec des sources, générées par Qwen via Ollama |

**Hors périmètre pour l’instant**

- Neo4j / Knowledge Graph (choix d’équipe)


Suivi détaillé : `checklist.md`.

## Espaces et rôles

| Rôle | Fonctionnalités |
|---|---|
| Candidat | Profil, CV, recommandations, assistant IA, préférences, favoris, import et suivi des offres |
| Administrateur | Création, recherche, modification du nom et de l’e-mail, suppression des candidats depuis `/admin` |

Les anciens comptes simples et avancés deviennent candidats au démarrage.

Pour créer le premier administrateur, démarrez PostgreSQL puis lancez cette commande depuis la racine du projet, avec une adresse dédiée. Le mot de passe est saisi dans le terminal.

```sh
python -m scripts.create_admin --name "Administration" --email "admin@example.com"
```

Connectez-vous avec ce compte sur la page de connexion habituelle. L’application ouvre directement l’espace d’administration.

---

## Architecture générale

```
CV  ──►  lecture  ──►  NLP  ──►  compétences + codes O*NET
                                      │
O*NET ──────────────────────────────► ML métiers ──► classement des métiers
                                      │
Offres scrapées ─────────────────────► ML offres  ──► classement des offres
                                      │
                                      └── modèles préchargés
```

PostgreSQL stocke le référentiel. Les résultats de matching sont dans `matching/output/`.

---

## Architecture du module ML (deux parties)

Les deux classements partagent le traitement du CV et l’encodeur MiniLM. Ils disposent chacun de leur propre modèle supervisé.

### 1. Partie métiers (O\*NET)

Le nouveau modèle apprend sur les CV de développement et la correspondance historique de `ml/resume_categories.json`. Il recherche les 100 premières fiches parmi 939 puis les reclasse avec LambdaRank. Le candidat peut consulter les correspondances et la fiche O\*NET. Le fichier `ml/annotations.json` concerne l’expérience initiale sur huit exemples.

### 2. Partie offres (scraping)

- Le scraping **n’entraîne pas** le modèle.
- On **réutilise** les mêmes scores (Jaccard, TF-IDF, embeddings) sur de vraies annonces.
- **Sortie :** liste d’offres classées.

Dans **Mes offres**, « Pour vous » reprend les préférences enregistrées et affiche jusqu’à 30 recommandations avec un CV. « Toutes les offres » ouvre le catalogue complet, les collectes et les imports. Les filtres de recherche sont temporaires. Une même annonce peut regrouper plusieurs liens pour postuler.

**Mes préférences** permet de sélectionner jusqu’à 8 sites parmi 11, plusieurs lieux, contrats et modes de travail. Le candidat peut choisir une collecte quotidienne, hebdomadaire ou manuelle. L’API doit rester active pour les collectes planifiées. « Actualiser mes offres » recharge le catalogue et lance la collecte des sites sélectionnés avec le CV du profil.

Les préférences et les favoris sont enregistrés par compte dans PostgreSQL. Un favori conserve le contenu et le score au moment de l’ajout. Les analyses ponctuelles par lien restent dans le navigateur et sont séparées du suivi automatique.

---

## Évaluation (cahier §4)

### Comparaison contrôlée du moteur actuel

Sur 396 CV réservés, le rappel à dix atteint 56,57 % avec LambdaRank et 48,74 % avec la forêt réentraînée sur les mêmes profils. La référence reste un code unique déduit de la catégorie. Voir [la procédure de reproduction](README_RECOMMANDATION.md).

### Évaluation sur 497 CV

La comparaison couvre 24 catégories professionnelles. Deux modèles supervisés sont entraînés sur 1 984 autres profils. La référence est déduite de la catégorie du CV.

### Expérience initiale sur huit CV fictifs

8 CV de test, **1 métier O\*NET « or »** par CV (`ml/annotations.json`). On classe environ 939 métiers, puis on mesure si le métier or apparaît en haut de la liste.

Fichier de synthèse : `matching/output/evaluation_summary.json`.  
Tests : `python -m pytest tests/test_metrics.py`.

### Description des métriques

| Métrique | Description | Lecture |
|---|---|---|
| **Precision@5** | Parmi les **5** premiers métiers, quelle part est le métier or | Max = 0,20 (1/5), car un seul or |
| **Precision@10** | Idem sur les **10** premiers | Max = 0,10 (1/10) |
| **Recall@10** | Le métier or est-il dans le top 10 ? | 1,00 = oui pour tous les CV ; 0,875 = 7 CV sur 8 |
| **nDCG@10** | Qualité du **classement** jusqu’au 10ᵉ rang | Métier exact = 3, même famille = 2, même grand groupe = 1 |
| **MRR** | Inverse du **rang** du métier or | 1,00 = toujours 1ᵉʳ ; 0,50 = en moyenne 2ᵉ |

Precision@k est **volontairement basse** : un seul métier annoté. Pour comparer les méthodes, **nDCG@10** et **MRR** sont les plus parlants.

### Tableau d’évaluation initiale sur huit CV fictifs — métiers O\*NET

| Méthode | Description | P@5 | P@10 | R@10 | nDCG@10 | MRR |
|---|---|---|---|---|---|---|
| **Sentence Transformers** (`all-MiniLM-L6-v2`) | Similarité sémantique (sens du texte CV / métier) | **0,150** | **0,088** | **0,875** | **0,693** | **0,617** |
| Random Forest | Modèle supervisé exploratoire (scores + compétences communes / manquantes) | 0,125 | 0,075 | 0,750 | 0,605 | 0,429 |
| TF-IDF + cosinus | Similarité lexicale des mots | 0,125 | 0,075 | 0,750 | 0,562 | 0,539 |
| Hybride | 40 % Jaccard + 35 % TF-IDF + 25 % sémantique | 0,100 | 0,075 | 0,750 | 0,557 | 0,473 |
| Régression logistique | Supervisé linéaire exploratoire | 0,075 | 0,050 | 0,500 | 0,361 | 0,326 |
| Jaccard | Recouvrement des ensembles de compétences | 0,075 | 0,038 | 0,375 | 0,299 | 0,281 |
| K-Means (18 clusters) | Groupes de métiers proches | 0,050 | 0,025 | 0,250 | 0,232 | 0,156 |

Sur ces huit exemples, Sentence Transformers arrive en tête des cinq métriques.

- Recall@10 = 0,875 : le bon métier est dans le top 10 pour **7 CV sur 8**.
- MRR = 0,617 : moyenne des inverses des rangs du métier de référence.
- Pourquoi elle gagne : Jaccard et TF-IDF exigent des mots proches. L’embedding relie par exemple *IFRS / accounting* et *Accountants and Auditors*.

Classement (nDCG@10) : Sentence Transformers > Random Forest > TF-IDF > hybride > logistique > Jaccard > K-Means.

### Tableau d’évaluation — offres d’emploi (8 annonces de test)

| Métrique | Score | Description |
|---|---|---|
| Precision@5 | 0,20 | 1 offre or parmi 5 (maximum possible) |
| Recall@5 | 1,00 | L’offre or est toujours dans le top 5 |
| MRR | 1,00 | L’offre or est toujours **1ʳᵉ** |

Pas de Precision@10 : moins de 10 offres. Ce jeu est trop petit pour conclure sur des offres réelles.

Les modèles supervisés (Random Forest, logistique) sont **exploratoires** (8 CV, leave-one-out). Un score de similarité **n’est pas** une probabilité d’embauche.

---

## Organisation du code

```
projet_pfa/
├── api/                  API FastAPI (comptes, CV, classement, lecture des sites d’offres)
├── frontend/             Interface React + Vite (TypeScript, Tailwind)
├── data_engineering/     Référentiel O*NET → PostgreSQL
├── cv_processing/        Lecture des fichiers CV
├── nlp/                  Pipeline NLP (indépendant du ML)
├── ml/                   Moteur de recommandation
├── matching/             Modèles entraînés (models/) et profils métiers
├── scraping/             Collecte d’offres (Apify) et catalogue jobs_all.json
├── training/             Scripts d’entraînement
├── tests/                Tests automatisés (pytest)
├── dataset_projetPFA_cleaned/       Données O*NET nettoyées (versionnées)
├── dataset_projetPFA_consolidated/  Référentiel consolidé (versionné)
└── pfa_cahier_de_charge.pdf
```

Le NLP et le ML sont dans des packages séparés. Le ML **importe** le NLP ; l’inverse n’existe pas.

---

## Comment lancer

Depuis la racine du projet :

```powershell
python cv_processing/extract_cv_text.py
python -m ml.matching_engine
```

- Extraction : `cv_processing/output/cv_extracted_*.json`
- Matching : `matching/output/matches_*.json`

PostgreSQL (optionnel, référentiel) :

```powershell
docker-compose up -d
python data_engineering/load_data.py
```

---

## Exemple de chaînage compétences

CV comptable : `IFRS` → compétence `Accounting` → O\*NET `2.C.1.c` *Economics and Accounting*.  
Le ML compare ensuite cet ensemble au métier *Accountants and Auditors* et aux offres du même domaine.

---

## Limites (à dire clairement)

- Un seul métier annoté par CV : Precision@k sous-estime la qualité si d’autres métiers proches sont aussi pertinents.
- La validation élargie associe une seule profession à chaque catégorie, parfois très générale.
- Un score de similarité n’est pas une probabilité d’embauche.
- O\*NET décrit surtout le marché américain.
- Les offres scrapées ne servent pas à l’apprentissage actuel.
- L’assistant s’appuie sur le référentiel et les offres indexées dans le catalogue du serveur. Les résultats dépendent de cette couverture.

---

## Suite prévue

1. Stabiliser l’application web (comptes, CV, classement, offres)  
2. Élargir la lecture des sites d’offres (navigateur, Firecrawl)  

---

## Mise en route pour un nouveau membre de l’équipe

Cette partie explique comment récupérer le projet et le faire tourner sur sa machine.

### 1. Ce qui est dans le dépôt, et ce qui ne l’est pas

| Dans le dépôt | Pas dans le dépôt (à ne jamais pousser) |
|---|---|
| Code (`api/`, `frontend/src/`, `ml/`, `nlp/`…) | `.env` : clés API et mots de passe |
| Données O\*NET nettoyées et consolidées | `dataset_projetPFA/` : données brutes (110 Mo, dont `Resume.csv`) |
| Modèles entraînés (`matching/models/*.joblib`) | `cv_processing/input/` et `output/` : CV réels et textes extraits |
| Catalogue d’offres (`scraping/output/jobs_all.json`) | `venv/`, `frontend/node_modules/` : recréés localement |
| `.env.example` (valeurs de développement, clés API vides) | Journaux, caches, fichiers `__pycache__` |
| Scripts d’évaluation et notebooks | Rapports, sources LaTeX, archives de livraison et résultats générés dans `matching/output/` |

Si tu as besoin des données brutes, télécharge-les toi-même :
- O\*NET (référentiel des métiers et compétences) : onetcenter.org, base de données au format texte.
- Resume.csv (jeu de CV) : [Resume Dataset](https://www.kaggle.com/datasets/snehaanbhawal/resume-dataset), fichier `Resume/Resume.csv` à placer dans `dataset_projetPFA/`.

### 2. Prérequis

- Git, Python 3.11 à 3.13, Node.js 20 ou plus récent, Docker Desktop (pour PostgreSQL).

### 3. Installation

```powershell
git clone <URL-DU-DEPOT>
cd projet_pfa

# Python
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm
python -m spacy download fr_core_news_sm
python -m playwright install chromium

# Frontend
cd frontend
npm install
cd ..
```

### 4. Configuration

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
```

Puis ouvre `.env` et remplis les valeurs. Demande les clés API à l’équipe par un canal privé (jamais par GitHub, ni par capture d’écran).

L’API et les tests de comptes utilisent PostgreSQL. Si une autre instance occupe déjà le port 5432, choisis un port libre, par exemple `POSTGRES_PORT=5433`, dans `.env` avant de démarrer Docker Compose. Le service et les tests utiliseront alors le même port local.

### 5. Lancer le projet

Dans trois terminaux séparés :

```powershell
# 1. Base de données de l’application
docker-compose up -d

# 2. API (depuis la racine ; le démarrage prend 5 à 6 minutes la première fois)
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000

# 3. Interface (depuis frontend/)
cd frontend
npm run dev
```

Puis ouvre http://localhost:5173/. Vérifie que l’API répond : http://127.0.0.1:8000/health doit afficher `"ready": true`.

### Assistant IA local avec Ollama

Le chatbot génère ses réponses sur la machine qui héberge SkillGraph, sans API externe ni clé API. Démarre Ollama sur la même machine que FastAPI. Si le modèle n’apparaît pas dans `ollama list`, télécharge-le une première fois.

```powershell
ollama pull qwen2.5:3b
```

Dans le fichier `.env` à la racine du projet, utilise cette configuration, puis démarre ou redémarre FastAPI.

```dotenv
RAG_PROVIDER=ollama
OLLAMA_MODEL=qwen2.5:3b
```

Connecte-toi avec un compte **candidat** et ouvre **Assistant IA**. Tu peux demander quels métiers correspondent à ton profil, quelles compétences te manquent pour un métier ou quelles compétences reviennent le plus souvent dans le catalogue.

Le chat répond aussi aux questions générales et aux demandes de rédaction. Les réponses sur les données de SkillGraph s’appuient sur les sources disponibles et affichent leurs références.

Le moteur de classement utilise Sentence Transformers (`all-MiniLM-L6-v2`) pour mesurer la similarité sémantique entre les CV et les métiers ou les offres. Pour répondre à une question, `POST /rag/chat` sélectionne les passages pertinents avec TF-IDF et récupère les résultats de classement utiles au profil. FastAPI transmet ce contexte à Ollama via HTTP sur la boucle locale (`127.0.0.1:11434`). Qwen génère la réponse à partir des passages et des résultats fournis. Le texte intégral du CV sert au moteur de classement local. Les références affichent un extrait et un lien lorsqu’il est disponible.

### 6. Tests

```powershell
python -m pytest -q
cd frontend
node node_modules/typescript/bin/tsc --noEmit -p tsconfig.json
```

### 7. Travailler à deux sur le dépôt

- Ne travaille jamais directement sur `main` : crée une branche (`git switch -c nom-de-la-tache`), puis ouvre une Pull Request.
- Avant chaque travail : `git pull`.
- Avant chaque commit : vérifie que `.env` et les fichiers personnels n’apparaissent pas (`git status`).
- Un changement dans `api/app.py` ou `api/offer_import.py` demande de redémarrer l’API (pas de rechargement automatique).

### 8. Points d’attention

- Les fichiers `.joblib` sont des modèles Python : ne charge que ceux de ce dépôt.
- Le scraping d’offres respecte les `robots.txt`, mais certains sites interdisent l’accès automatique : ne contourne pas ces blocages.
- Le score d’un métier ou d’une offre est une similarité, pas une probabilité d’embauche.
