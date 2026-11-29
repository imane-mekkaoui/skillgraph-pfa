-- Schéma de base de données pour les offres d'emploi scrapées
-- Extension du schéma onet pour SkillGraph

-- Table pour les offres d'emploi
CREATE TABLE IF NOT EXISTS onet.job_offers (
    id SERIAL PRIMARY KEY,
    url VARCHAR(500) UNIQUE NOT NULL,
    source VARCHAR(50) NOT NULL,  -- linkedin, indeed, glassdoor, etc.
    title VARCHAR(255) NOT NULL,
    company VARCHAR(255),
    location VARCHAR(255),
    description TEXT,
    posted_date DATE,
    salary_range VARCHAR(255),
    job_type VARCHAR(100),  -- full-time, part-time, contract, etc.
    scraped_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Index pour optimiser les recherches
CREATE INDEX IF NOT EXISTS idx_job_offers_source ON onet.job_offers(source);
CREATE INDEX IF NOT EXISTS idx_job_offers_title ON onet.job_offers(title);
CREATE INDEX IF NOT EXISTS idx_job_offers_location ON onet.job_offers(location);
CREATE INDEX IF NOT EXISTS idx_job_offers_company ON onet.job_offers(company);
CREATE INDEX IF NOT EXISTS idx_job_offers_scraped_at ON onet.job_offers(scraped_at);

-- Table pour les compétences extraites des offres
CREATE TABLE IF NOT EXISTS onet.job_offer_skills (
    id SERIAL PRIMARY KEY,
    job_offer_id INTEGER REFERENCES onet.job_offers(id) ON DELETE CASCADE,
    skill_name VARCHAR(255) NOT NULL,
    skill_type VARCHAR(50),  -- hard_skill, soft_skill, tool, language
    confidence_score DECIMAL(3,2),  -- 0.00 to 1.00
    extracted_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(job_offer_id, skill_name)
);

CREATE INDEX IF NOT EXISTS idx_job_offer_skills_offer_id ON onet.job_offer_skills(job_offer_id);
CREATE INDEX IF NOT EXISTS idx_job_offer_skills_name ON onet.job_offer_skills(skill_name);

-- Table pour les métiers détectés dans les offres (mapping vers O*NET)
CREATE TABLE IF NOT EXISTS onet.job_offer_occupations (
    id SERIAL PRIMARY KEY,
    job_offer_id INTEGER REFERENCES onet.job_offers(id) ON DELETE CASCADE,
    onet_soc_code VARCHAR(20) REFERENCES onet.occupations(onet_soc_code),
    match_score DECIMAL(3,2),  -- 0.00 to 1.00
    matched_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(job_offer_id, onet_soc_code)
);

CREATE INDEX IF NOT EXISTS idx_job_offer_occupations_offer_id ON onet.job_offer_occupations(job_offer_id);
CREATE INDEX IF NOT EXISTS idx_job_offer_occupations_soc_code ON onet.job_offer_occupations(onet_soc_code);

-- Table pour le suivi des collectes (logs de scraping)
CREATE TABLE IF NOT EXISTS onet.scraping_logs (
    id SERIAL PRIMARY KEY,
    source VARCHAR(50) NOT NULL,
    search_query VARCHAR(255),
    location VARCHAR(255),
    items_collected INTEGER DEFAULT 0,
    status VARCHAR(50),  -- success, failed, partial
    error_message TEXT,
    started_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX IF NOT EXISTS idx_scraping_logs_source ON onet.scraping_logs(source);
CREATE INDEX IF NOT EXISTS idx_scraping_logs_started_at ON onet.scraping_logs(started_at);

-- Vue pour les offres avec leurs compétences
CREATE OR REPLACE VIEW onet.job_offers_with_skills AS
SELECT 
    jo.id,
    jo.url,
    jo.source,
    jo.title,
    jo.company,
    jo.location,
    jo.description,
    jo.posted_date,
    jo.salary_range,
    jo.job_type,
    jo.scraped_at,
    ARRAY_AGG(DISTINCT jos.skill_name) as skills
FROM onet.job_offers jo
LEFT JOIN onet.job_offer_skills jos ON jo.id = jos.job_offer_id
GROUP BY jo.id;

-- Vue pour les offres avec leurs métiers O*NET
CREATE OR REPLACE VIEW onet.job_offers_with_occupations AS
SELECT 
    jo.id,
    jo.url,
    jo.source,
    jo.title,
    jo.company,
    jo.location,
    ARRAY_AGG(DISTINCT o.title) as matched_occupations,
    ARRAY_AGG(DISTINCT joo.onet_soc_code) as onet_soc_codes,
    MAX(joo.match_score) as max_match_score
FROM onet.job_offers jo
LEFT JOIN onet.job_offer_occupations joo ON jo.id = joo.job_offer_id
LEFT JOIN onet.occupations o ON joo.onet_soc_code = o.onet_soc_code
GROUP BY jo.id;

-- Fonction pour mettre à jour le timestamp updated_at
CREATE OR REPLACE FUNCTION onet.update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger pour job_offers
DROP TRIGGER IF EXISTS update_job_offers_updated_at ON onet.job_offers;
CREATE TRIGGER update_job_offers_updated_at
    BEFORE UPDATE ON onet.job_offers
    FOR EACH ROW
    EXECUTE FUNCTION onet.update_updated_at_column();

-- Commentaires sur les tables
COMMENT ON TABLE onet.job_offers IS 'Offres d''emploi scrapées depuis différentes sources';
COMMENT ON TABLE onet.job_offer_skills IS 'Compétences extraites des offres d''emploi';
COMMENT ON TABLE onet.job_offer_occupations IS 'Métiers O*NET détectés dans les offres';
COMMENT ON TABLE onet.scraping_logs IS 'Logs des sessions de scraping';
