# SkillGraph — Fonctionnalités et méthodes d’évaluation

SkillGraph aide les candidats à identifier des métiers et des offres à partir de leur CV. Ce document décrit ce que chaque utilisateur peut faire, les outils qui assurent le traitement et les contrôles permettant d’évaluer le résultat. Le [README](README.md) décrit l’installation et le lancement.

## 1. Parcours des utilisateurs

| Utilisateur | Fonctionnalités | Scénario de validation |
|---|---|---|
| Visiteur | Déposer un CV, consulter l’analyse initiale, s’inscrire ou se connecter | Déposer un CV puis créer un compte. Vérifier que le CV est rattaché au bon compte après reconnexion. |
| Candidat | Profil, CV, recommandations, assistant IA, favoris, recherche et suivi des offres | Enregistrer deux sites, filtrer temporairement les résultats et ajouter une offre aux favoris. Vérifier les préférences et les favoris après reconnexion. |
| Administrateur | Créer, rechercher, modifier et supprimer des candidats | Créer un compte de test, modifier son e-mail, vérifier ses accès puis le supprimer. Contrôler que sa session devient invalide. |

## 2. Extraction du CV et reconnaissance optique de caractères (OCR)

Le [lecteur de CV](cv_processing/extract_cv_text.py) traite les PDF page par page. Un même document peut combiner une première page scannée et une seconde page contenant du texte sélectionnable.

1. **Lecture directe.** pdfplumber extrait la couche texte du PDF. Les fichiers DOCX sont lus avec ZipFile et ElementTree, les TXT en texte brut.
2. **Détection du scan.** Si une page PDF contient une image et aucun texte exploitable après suppression des espaces, PyMuPDF convertit la page en image.
3. **Transcription locale.** Sous Windows, [WinRT et Windows.Media.Ocr](cv_processing/ocr_windows.py) reconnaissent le texte en mémoire. Le moteur privilégie le français installé, puis utilise les langues du profil Windows. Sur les autres systèmes, PyMuPDF appelle Tesseract avec les données linguistiques françaises et anglaises.
4. **Analyse.** Le lecteur réunit les pages dans leur ordre d’origine et transmet le texte au même traitement NLP que pour un CV numérique.

**Contrôle réalisé sous Windows.** Le [test OCR](tests/test_cv_ocr.py) transforme « Python SQL Excel » en image dans un PDF dépourvu de couche texte. Il vérifie les mots reconnus, puis ajoute une page numérique « Formation » et contrôle l’ordre des quatre mots. Les deux vérifications ont réussi sur ce document synthétique.

**Limites.** Une page avec un simple numéro en texte et le reste du CV en image peut échapper à l’OCR. Une page non reconnue peut manquer dans le texte final. Le chemin Tesseract hors Windows reste à tester et nécessite les données `fra` et `eng`. Sous Windows, les dépendances Python figurent dans [requirements.txt](requirements.txt) et une langue OCR doit être installée.

**Comment mesurer la précision sur des CV réels ?** Constituer un échantillon anonymisé de scans nets, inclinés et en plusieurs colonnes. Transcrire chaque CV manuellement, puis comparer les deux textes avec la même normalisation des espaces. Le CER mesure le taux d’erreur par caractère et le WER le taux d’erreur par mot. Pour chacun, diviser la somme des substitutions, suppressions et insertions par le nombre d’unités de la transcription de référence. Aucun CER ou WER global n’a encore été mesuré.

## 3. Outils et évaluation par fonctionnalité

| Fonctionnalité | Méthode ou outil utilisé | Comment évaluer le résultat |
|---|---|---|
| Extraction du profil et des compétences (NLP) | spaCy, modèles français et anglais, expressions régulières, lexique d’alias et référentiel O*NET | Les tests de champs vérifient les sections et informations extraites. Pour mesurer précision, rappel et F1, comparer les compétences aux annotations humaines sur des CV français et anglais. |
| Recherche de métiers (ML) | Jaccard, TF-IDF et cosinus, K-Means, score hybride, régression logistique et Random Forest | Comparer le classement avec le métier de référence de chaque CV. Mesurer Precision@k, Recall@10, MRR et nDCG@10. |
| Similarité sémantique (DL) | Sentence Transformers, PyTorch et MiniLM préentraîné `all-MiniLM-L6-v2` | Comparer les rangs obtenus par les vecteurs sémantiques avec ceux de TF-IDF sur les mêmes profils. |
| Collecte et import des offres | Apify, Requests, Beautiful Soup et Playwright | Vérifier titre, employeur, lieu et lien sur un échantillon d’annonces originales. Compter les doublons et les liens expirés. |
| Classement des offres | Random Forest dédié aux paires CV–annonce, avec score hybride de secours | Sur des annonces réservées au test, compter les profils ayant au moins une offre de même catégorie dans les cinq premières. |
| Assistant IA (RAG) | Recherche TF-IDF, résultats du moteur ML, Qwen 2.5 3B via Ollama, réponses structurées en JSON | Vérifier séparément la présence de la bonne source, la fidélité de la réponse et le temps de réponse. Voir le protocole ci-dessous. |
| Comptes, sessions et droits | FastAPI, Pydantic, PostgreSQL, pytest et TestClient | Vérifier le CRUD, le refus des accès anonymes (401) et des rôles non autorisés (403), ainsi que la révocation des sessions après suppression. |
| Interface | React, TypeScript, Tailwind CSS, Vite | Contrôler les types et compiler. Rejouer ensuite les parcours dans le navigateur sur ordinateur et mobile. |

## 4. Résultats enregistrés pour le classement

| Expérience | Jeu d’évaluation | Résultats |
|---|---|---|
| Comparaison initiale de sept méthodes | 8 CV fictifs avec un métier de référence par CV, 939 métiers | MiniLM arrive en tête avec un nDCG@10 de 0,693 et un Recall@10 de 87,5 %, soit 7 CV sur 8. |
| Comparaison élargie | 497 CV de validation, 24 catégories | Sept méthodes évaluées avec les mêmes références issues des catégories. |
| Modèle supervisé des métiers (ancien rapport) | 1 984 CV d’entraînement, 497 CV de validation | Recall@10 de 49,09 % et MRR de 0,2605. |
| Modèle supervisé des offres | 839 offres d’entraînement, 210 offres de test, 497 CV de validation | Pour 39,84 % des profils, au moins une des cinq premières offres correspond à la catégorie du CV. |

Le **Recall@10** indique si le métier attendu apparaît parmi les dix premiers. Le **MRR** récompense un rang élevé pour le premier résultat pertinent. Le **nDCG@10** tient aussi compte des métiers de la même famille. Les catégories des offres sont attribuées automatiquement. Ces indicateurs ne mesurent pas les chances d’embauche.

Les rapports locaux se trouvent dans `matching/output/` sous les noms `resume_evaluation.json`, `evaluation_summary.json`, `resume_training_summary.json` et `job_training_summary.json`. Les résultats sur 8 et 497 profils ne sont pas directement comparables. L’API privilégie Random Forest pour les métiers lorsque son modèle est chargé et utilise la similarité sémantique en secours.

## 5. Protocole d’évaluation de l’assistant RAG

Avec un compte candidat, conserver pour chaque essai la question, les sources attendues, les références retournées, la réponse et la durée. Utiliser les outils réseau du navigateur pour chronométrer la requête `POST /rag/chat`.

| Question de test | Critère de réussite |
|---|---|
| « Selon O*NET, quelles sont les missions d’un Data Scientist ? » | Le lien ouvre la fiche pertinente et les missions annoncées figurent dans cette fiche. |
| « Quels métiers correspondent à mon profil ? » | Les métiers et scores cités concordent avec les recommandations affichées pour le même CV. |
| « Quelles compétences me manquent pour ce métier ? » | La réponse distingue les compétences absentes du CV de celles dont la maîtrise est inconnue. |
| Question sur une offre absente du catalogue | L’assistant indique les limites des données disponibles et ne fabrique aucune référence. |

Le serveur contrôle les identifiants de sources. Pour mesurer la fidélité, un évaluateur doit aussi vérifier combien d’affirmations sont justifiées par les extraits cités. Les essais manuels et les tests d’autorisation ne fournissent pas encore de score global de qualité du RAG.

## 6. Reproduire les tests

Depuis la racine du projet, avec l’environnement Python activé, exécuter les groupes de tests suivants. Le test d’intégration OCR Windows est ignoré sur les autres systèmes. Les tests de comptes nécessitent PostgreSQL.

```powershell
python -m pytest -q tests/test_cv_ocr.py tests/test_profile_fields.py
python -m pytest -q tests/test_prepare_resumes.py tests/test_metrics.py tests/test_supervised.py
python -m pytest -q tests/test_accounts.py tests/test_roles.py
python -m pytest -q tests/test_apify_sites.py tests/test_catalog_refresh.py tests/test_offer_import.py
python -m pytest -q tests/test_offer_workspace.py
cd frontend
npx tsc --noEmit
npm run build
```

Après compilation, depuis la racine du projet, lancer `python -m scripts.check_candidate_offers` avec Chromium installé pour Playwright. Le scénario utilise des réponses simulées et vérifie les préférences, la fusion des annonces, les filtres, les favoris et les imports sur des écrans de 320, 390 et 1 440 pixels. Les captures de contrôle sont enregistrées dans `logs/`.
