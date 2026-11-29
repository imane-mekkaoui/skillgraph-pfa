-- Schéma de base de données pour les CV
-- Extension du schéma onet pour SkillGraph

-- Table pour les CV
CREATE TABLE IF NOT EXISTS onet.resumes (
    id SERIAL PRIMARY KEY,
    filename VARCHAR(255) NOT NULL UNIQUE,
    file_path TEXT,
    full_text TEXT,
    email VARCHAR(255),
    phone VARCHAR(50),
    extracted_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Index pour optimiser les recherches
CREATE INDEX IF NOT EXISTS idx_resumes_filename ON onet.resumes(filename);
CREATE INDEX IF NOT EXISTS idx_resumes_email ON onet.resumes(email);
CREATE INDEX IF NOT EXISTS idx_resumes_extracted_at ON onet.resumes(extracted_at);

-- Table pour les URLs des CV (LinkedIn, GitHub, etc.)
CREATE TABLE IF NOT EXISTS onet.resume_urls (
    id SERIAL PRIMARY KEY,
    resume_id INTEGER REFERENCES onet.resumes(id) ON DELETE CASCADE,
    url VARCHAR(500) NOT NULL,
    url_type VARCHAR(50),  -- linkedin, github, portfolio, etc.
    UNIQUE(resume_id, url)
);

CREATE INDEX IF NOT EXISTS idx_resume_urls_resume_id ON onet.resume_urls(resume_id);
CREATE INDEX IF NOT EXISTS idx_resume_urls_type ON onet.resume_urls(url_type);

-- Table pour les compétences extraites des CV
CREATE TABLE IF NOT EXISTS onet.resume_skills (
    id SERIAL PRIMARY KEY,
    resume_id INTEGER REFERENCES onet.resumes(id) ON DELETE CASCADE,
    skill_name VARCHAR(255) NOT NULL,
    skill_type VARCHAR(50),  -- hard_skill, soft_skill, tool, language
    confidence_score DECIMAL(3,2),  -- 0.00 to 1.00
    extracted_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(resume_id, skill_name)
);

CREATE INDEX IF NOT EXISTS idx_resume_skills_resume_id ON onet.resume_skills(resume_id);
CREATE INDEX IF NOT EXISTS idx_resume_skills_name ON onet.resume_skills(skill_name);

-- Table pour les sections des CV (expérience, éducation, etc.)
CREATE TABLE IF NOT EXISTS onet.resume_sections (
    id SERIAL PRIMARY KEY,
    resume_id INTEGER REFERENCES onet.resumes(id) ON DELETE CASCADE,
    section_name VARCHAR(100) NOT NULL,  -- experience, education, skills, summary
    section_content TEXT,
    UNIQUE(resume_id, section_name)
);

CREATE INDEX IF NOT EXISTS idx_resume_sections_resume_id ON onet.resume_sections(resume_id);
CREATE INDEX IF NOT EXISTS idx_resume_sections_name ON onet.resume_sections(section_name);

-- Table pour le matching CV-métiers O*NET
CREATE TABLE IF NOT EXISTS onet.resume_occupations (
    id SERIAL PRIMARY KEY,
    resume_id INTEGER REFERENCES onet.resumes(id) ON DELETE CASCADE,
    onet_soc_code VARCHAR(20) REFERENCES onet.occupations(onet_soc_code),
    match_score DECIMAL(3,2),  -- 0.00 to 1.00
    matched_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(resume_id, onet_soc_code)
);

CREATE INDEX IF NOT EXISTS idx_resume_occupations_resume_id ON onet.resume_occupations(resume_id);
CREATE INDEX IF NOT EXISTS idx_resume_occupations_soc_code ON onet.resume_occupations(onet_soc_code);

-- Table pour le matching CV-offres d'emploi (à créer après chargement des offres)
-- CREATE TABLE IF NOT EXISTS onet.resume_job_matches (
--     id SERIAL PRIMARY KEY,
--     resume_id INTEGER REFERENCES onet.resumes(id) ON DELETE CASCADE,
--     job_offer_id INTEGER REFERENCES onet.job_offers(id) ON DELETE CASCADE,
--     match_score DECIMAL(3,2),  -- 0.00 to 1.00
--     matched_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
--     UNIQUE(resume_id, job_offer_id)
-- );

-- CREATE INDEX IF NOT EXISTS idx_resume_job_matches_resume_id ON onet.resume_job_matches(resume_id);
-- CREATE INDEX IF NOT EXISTS idx_resume_job_matches_job_offer_id ON onet.resume_job_matches(job_offer_id);
-- CREATE INDEX IF NOT EXISTS idx_resume_job_matches_score ON onet.resume_job_matches(match_score);

-- Vue pour les CV avec leurs compétences
CREATE OR REPLACE VIEW onet.resumes_with_skills AS
SELECT 
    r.id,
    r.filename,
    r.email,
    r.phone,
    r.extracted_at,
    ARRAY_AGG(DISTINCT rs.skill_name) as skills
FROM onet.resumes r
LEFT JOIN onet.resume_skills rs ON r.id = rs.resume_id
GROUP BY r.id;

-- Vue pour les CV avec leurs métiers O*NET
CREATE OR REPLACE VIEW onet.resumes_with_occupations AS
SELECT 
    r.id,
    r.filename,
    r.email,
    ARRAY_AGG(DISTINCT o.title) as matched_occupations,
    ARRAY_AGG(DISTINCT ro.onet_soc_code) as onet_soc_codes,
    MAX(ro.match_score) as max_match_score
FROM onet.resumes r
LEFT JOIN onet.resume_occupations ro ON r.id = ro.resume_id
LEFT JOIN onet.occupations o ON ro.onet_soc_code = o.onet_soc_code
GROUP BY r.id;

-- Vue pour les CV avec leurs URLs
CREATE OR REPLACE VIEW onet.resumes_with_urls AS
SELECT 
    r.id,
    r.filename,
    r.email,
    ARRAY_AGG(DISTINCT ru.url) as urls,
    ARRAY_AGG(DISTINCT ru.url_type) as url_types
FROM onet.resumes r
LEFT JOIN onet.resume_urls ru ON r.id = ru.resume_id
GROUP BY r.id;

-- Fonction pour mettre à jour le timestamp updated_at
CREATE OR REPLACE FUNCTION onet.update_resumes_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger pour resumes
DROP TRIGGER IF EXISTS update_resumes_updated_at ON onet.resumes;
CREATE TRIGGER update_resumes_updated_at
    BEFORE UPDATE ON onet.resumes
    FOR EACH ROW
    EXECUTE FUNCTION onet.update_resumes_updated_at();

-- Commentaires sur les tables
COMMENT ON TABLE onet.resumes IS 'CV des candidats avec texte extrait';
COMMENT ON TABLE onet.resume_urls IS 'URLs des CV (LinkedIn, GitHub, etc.)';
COMMENT ON TABLE onet.resume_skills IS 'Compétences extraites des CV';
COMMENT ON TABLE onet.resume_sections IS 'Sections des CV (expérience, éducation, etc.)';
COMMENT ON TABLE onet.resume_occupations IS 'Matching CV-métiers O*NET';
COMMENT ON TABLE onet.resume_job_matches IS 'Matching CV-offres d''emploi';
