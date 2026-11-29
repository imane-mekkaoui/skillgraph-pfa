-- Script d'initialisation des données pour SkillGraph
-- Ce script est exécuté automatiquement au démarrage du conteneur PostgreSQL

-- Vérifier que le schéma onet existe
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name = 'onet') THEN
        RAISE NOTICE 'Le schéma onet sera créé par 01_schema.sql';
    END IF;
END $$;

-- Créer une vue pour les métiers avec leurs titres
CREATE OR REPLACE VIEW onet.occupations_with_titles AS
SELECT 
    o.onet_soc_code,
    o.title,
    o.description,
    COUNT(jt.id) as job_titles_count
FROM onet.occupations o
LEFT JOIN onet.job_titles jt ON o.onet_soc_code = jt.onet_soc_code
GROUP BY o.onet_soc_code, o.title, o.description;

-- Créer une vue pour les compétences avec leur type
CREATE OR REPLACE VIEW onet.skills_with_type AS
SELECT 
    element_id,
    element_name,
    description,
    depth,
    parent_id,
    CASE 
        WHEN element_id LIKE '2.A%' THEN 'ESSENTIAL'
        WHEN element_id LIKE '2.B%' THEN 'TRANSFERABLE'
        ELSE 'OTHER'
    END as skill_type
FROM onet.content_model_reference
WHERE element_id LIKE '2.%';

-- Créer une vue pour les métiers liés
CREATE OR REPLACE VIEW onet.occupations_related AS
SELECT 
    ro.onet_soc_code,
    o1.title as occupation_title,
    ro.related_onet_soc_code,
    o2.title as related_title,
    ro.relatedness_tier,
    ro.index
FROM onet.related_occupations ro
JOIN onet.occupations o1 ON ro.onet_soc_code = o1.onet_soc_code
JOIN onet.occupations o2 ON ro.related_onet_soc_code = o2.onet_soc_code;

-- Insérer des données de test (optionnel)
-- Commenté par défaut, à décommenter pour tester
-- INSERT INTO onet.occupations (onet_soc_code, title, description)
-- VALUES 
-- ('00-0000.00', 'Test Occupation', 'This is a test occupation for development purposes')
-- ON CONFLICT (onet_soc_code) DO NOTHING;

-- Afficher un message de confirmation
DO $$
BEGIN
    RAISE NOTICE 'Initialisation des données terminée avec succès';
END $$;
