# Data Engineering - SkillGraph O*NET

Ce dossier contient les scripts de data engineering pour préparer et charger le référentiel O*NET dans le projet SkillGraph.

## 📁 Structure

```
data_engineering/
├── explore_onet_data.py          # Exploration des datasets
├── analyze_schema.py              # Analyse du schéma et génération SQL
├── schema_onet.sql               # Schéma PostgreSQL généré
├── load_data.py                  # Pipeline de chargement PostgreSQL
├── logs/                         # Logs d'exécution
└── README.md                     # Ce fichier
```

## 📊 Datasets O*NET

Les datasets originaux sont situés dans `../dataset_projetPFA/`.
Les datasets nettoyés sont situés dans `../dataset_projetPFA_cleaned/`.

- **occupation_data.csv** (1,016 lignes) - Métiers et descriptions
- **job_titles.csv** (54,269 lignes) - Variantes de titres de postes
- **content_model_reference.csv** (3,006 lignes) - Hiérarchie des compétences
- **related_occupations.csv** (18,460 lignes) - Relations entre métiers
- **essential_skills_to_work_activities.csv** (110 lignes) - Mapping compétences essentielles → activités
- **essential_skills_to_work_context.csv** (39 lignes) - Mapping compétences essentielles → contexte
- **transferable_skills_to_work_activities.csv** (122 lignes) - Mapping compétences transférables → activités
- **transferable_skills_to_work_context.csv** (57 lignes) - Mapping compétences transférables → contexte
- **work_context.csv** (52.9 MB) - Contexte de travail détaillé

## 🚀 Utilisation

### 0. Démarrage des conteneurs Docker

**Prérequis :**
- Docker Desktop installé et en cours d'exécution
- Docker Compose installé

**Démarrage :**

Windows (PowerShell) :
```powershell
.\scripts\start_docker.ps1
```

Linux/Mac (Bash) :
```bash
bash scripts/start_docker.sh
```

Ou manuellement :
```bash
docker-compose up -d
```

**Arrêt :**
```bash
docker-compose down
```

**Services disponibles :**
- PostgreSQL : `localhost:5432`

### 1. Nettoyage des données

```bash
python data_engineering/clean_data.py
```

Ce script nettoie les datasets (suppression des doublons, gestion des valeurs manquantes, normalisation des textes) et sauvegarde les données nettoyées dans `dataset_projetPFA_cleaned/`.

### 2. Création du référentiel consolidé

```bash
python data_engineering/create_consolidated_reference.py
```

Ce script effectue les jointures entre les fichiers et crée le référentiel consolidé dans `dataset_projetPFA_consolidated/`.

### 3. Exploration des données

```bash
python data_engineering/explore_onet_data.py
```

Ce script analyse la structure, les relations et les statistiques des datasets.

### 4. Génération du schéma SQL

```bash
python data_engineering/analyze_schema.py
```

Génère le fichier `schema_onet.sql` avec le schéma PostgreSQL.

**Note :** Avec Docker, le schéma est appliqué automatiquement au démarrage du conteneur via `docker-entrypoint-initdb.d/`.

### 5. Chargement dans PostgreSQL

**Prérequis :**
- Conteneurs Docker démarrés
- Données consolidées créées (étape 2)

```bash
python data_engineering/load_data.py
```

Ce script charge les données consolidées dans PostgreSQL en utilisant les credentials du fichier `.env`.

## 📋 Schéma de base de données

### Tables PostgreSQL (schema `onet`)

- **occupations** - Métiers O*NET
  - `onet_soc_code` (PK)
  - `title`
  - `description`

- **job_titles** - Variantes de titres
  - `id` (PK)
  - `onet_soc_code` (FK)
  - `title`
  - `job_title`
  - `short_title`
  - `sources`

- **content_model_reference** - Référentiel de compétences
  - `element_id` (PK)
  - `element_name`
  - `description`
  - `depth`
  - `parent_id`

- **related_occupations** - Relations entre métiers
  - `id` (PK)
  - `onet_soc_code` (FK)
  - `related_onet_soc_code` (FK)
  - `relatedness_tier`
  - `index`

- **essential_skills_work_activities** - Mapping compétences essentielles → activités
- **essential_skills_work_context** - Mapping compétences essentielles → contexte
- **transferable_skills_work_activities** - Mapping compétences transférables → activités
- **transferable_skills_work_context** - Mapping compétences transférables → contexte

## 🔧 Configuration

### PostgreSQL

Modifier `DB_CONFIG` dans `load_data.py` :

```python
DB_CONFIG = {
    'host': 'localhost',
    'port': 5432,
    'database': 'skillgraph',
    'user': 'postgres',
    'password': 'your_password'
}
```

## 📝 Logs

Les logs d'exécution sont sauvegardés dans `data_engineering/logs/` :

- `load_data_YYYYMMDD_HHMMSS.log` - Logs du chargement PostgreSQL

## 🎯 Prochaines étapes

1. API FastAPI pour extraire un CV, matcher métiers/offres
2. Interface React (profil, recommandations)
3. Assistant RAG (optionnel, sans Neo4j)

## 📚 Références

- [O*NET Resource Center](https://www.onetcenter.org/)
- [Cahier des charges SkillGraph](../pfa_cahier_de_charge.pdf)
