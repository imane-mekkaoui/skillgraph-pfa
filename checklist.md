# SkillGraph — Checklist de suivi (cahier des charges)

Légende : `[x]` fait · `[ ]` à faire · `[~]` partiel · `[-]` hors périmètre (décision d’équipe)

## Organisation du code

- `nlp/` — pipeline NLP (nettoyage, spaCy/NER, compétences O\*NET)
- `ml/` — moteur ML (Jaccard, TF-IDF, Sentence Transformers, K-Means, LogReg, RF)
- `cv_processing/` — lecture des fichiers CV (PDF/DOCX/TXT)
- `matching/` — caches et résultats du matching (`output/`, profils métiers)

---

## Semaine 1–2 — Cadrage et données

- [x] Cahier des charges (`pfa_cahier_de_charge.pdf`)
- [x] Exploration des datasets O*NET
- [x] Nettoyage et consolidation des données
- [x] Schéma PostgreSQL + Docker
- [x] Chargement du référentiel métiers / compétences
- [ ] Maquettes UI/UX de la plateforme
- [ ] Schéma d’architecture (un schéma à mettre dans le rapport)

---

## Semaine 3 — CV et offres

- [x] Extraction de texte CV (PDF, TXT)
- [x] Support DOCX (basique)
- [x] Identification email, téléphone, sections
- [x] CV de test multi-domaines
- [~] Collecte d’offres (scripts Apify / exemples JSON, **pas** de saisie d’URL dans l’app)
- [ ] Saisie d’une URL de site d’emploi
- [ ] Suivi d’état de la collecte (succès / échec / accès restreint)
- [ ] Déduplication et traçabilité source + date

---

## Semaine 4 — NLP

- [x] Nettoyage et tokenisation
- [x] Extraction des compétences (lexique + O*NET, tous domaines)
- [x] Normalisation et mapping vers O*NET
- [x] Détection de métiers dans le texte
- [x] spaCy / NER (en_core_web_sm + fr_core_news_sm)

---

## Semaine 5 — Module ML (§4)

- [x] Jaccard (baseline recouvrement)
- [x] TF-IDF + similarité cosinus
- [x] Sentence Transformers (`all-MiniLM-L6-v2`)
- [x] K-Means (groupes de métiers)
- [x] Logistic Regression (exploratoire, 8 CV annotés)
- [x] Random Forest (exploratoire, leave-one-out)
- [x] Classement explicable (compétences communes / manquantes)
- [x] Precision@5
- [x] Precision@10
- [x] Recall@10
- [x] nDCG@10
- [x] MRR
- [x] Comparaison des méthodes (`matching/output/evaluation_summary.json`)
- [x] Tests unitaires des métriques (`tests/test_metrics.py`)
- [ ] Annoter plus de paires profil–offre si on veut un vrai modèle supervisé

---

## Semaine 6 — Graphe et RAG

- [-] Knowledge Graph Neo4j (écarté)
- [ ] Assistant RAG avec citations
- [ ] Index vectoriel (FAISS ou Chroma)
- [ ] Le RAG ne doit pas remplacer le score ML

---

## Semaine 7 — Interface (priorité 1 restante)

### Écrans du cahier (§7)

- [~] Mon profil (import CV + correction) — page `web/` commencée
- [ ] Tableau de bord
- [ ] Métiers recommandés (classement + compétences à renforcer)
- [ ] Détail d’un métier
- [ ] Offres d’emploi (liste, score, lien source)
- [ ] Collecte des offres (URL)
- [ ] Inscription / connexion
- [ ] Assistant IA
- [ ] Paramètres (suppression des données)
- [ ] Écran admin (sources, erreurs)

### Technique

- [~] Backend FastAPI (upload + profil)
- [ ] Brancher le matching ML sur l’API
- [ ] Frontend React (Node n’est pas installé pour l’instant ; HTML actuel)
- [ ] Tests du parcours : CV → profil → recommandations

---

## Semaine 8 — Livrables et soutenance

- [x] Cahier des charges
- [~] Base de données et référentiel
- [x] Module extraction CV
- [~] Module collecte d’offres
- [x] Pipeline NLP
- [x] Moteur de recommandation + métriques ML
- [-] Knowledge Graph
- [ ] Assistant RAG
- [ ] Application web intégrée
- [ ] Rapport de tests
- [ ] Documentation technique
- [ ] Rapport final + préparation soutenance

---

## Priorité 1 du cahier (§14.2) — à finir d’abord

- [x] Import et extraction d’un CV
- [~] Profil candidat modifiable (existe, à relier au matching)
- [x] Référentiel métiers et compétences
- [~] Collecte d’offres (sources limitées)
- [x] Comparaison et classement
- [ ] Interface de consultation des résultats *(reportée : pas de frontend pour l’instant)*

## Priorité 2 — si le temps le permet

- [x] Expérimentation modèle supervisé (petit jeu annoté)
- [-] Knowledge Graph
- [ ] RAG avec citations
- [ ] Sources d’offres supplémentaires

---

## Prochaine action (sans frontend)

1. **API FastAPI** : upload CV → profil NLP → ranking ML (JSON)  
2. Collecte d’offres par URL (côté backend)  
3. RAG plus tard si le temps le permet  
4. Frontend React : **plus tard**
