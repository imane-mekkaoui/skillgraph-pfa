-- Schema de base de données pour SkillGraph (O*NET)
-- Généré automatiquement

DROP SCHEMA IF EXISTS onet CASCADE;
CREATE SCHEMA onet;

-- Table: occupations
CREATE TABLE onet.occupations (
    onet_soc_code VARCHAR(20) PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    description TEXT
);

-- Table: job_titles
CREATE TABLE onet.job_titles (
    id SERIAL PRIMARY KEY,
    onet_soc_code VARCHAR(20),
    title VARCHAR(255) NOT NULL,
    job_title VARCHAR(255),
    short_title VARCHAR(100),
    sources VARCHAR(50)
);

-- Table: content_model_reference
CREATE TABLE onet.content_model_reference (
    element_id VARCHAR(50) PRIMARY KEY,
    element_name VARCHAR(255) NOT NULL,
    description TEXT,
    depth INTEGER,
    parent_id VARCHAR(50)
);

-- Table: related_occupations
CREATE TABLE onet.related_occupations (
    id SERIAL PRIMARY KEY,
    onet_soc_code VARCHAR(20),
    related_onet_soc_code VARCHAR(20),
    relatedness_tier VARCHAR(20),
    index INTEGER
);

-- Table: essential_skills_work_activities
CREATE TABLE onet.essential_skills_work_activities (
    id SERIAL PRIMARY KEY,
    skill_element_id VARCHAR(50),
    skill_element_name VARCHAR(255),
    target_element_id VARCHAR(50),
    target_element_name VARCHAR(255)
);

-- Table: essential_skills_work_context
CREATE TABLE onet.essential_skills_work_context (
    id SERIAL PRIMARY KEY,
    skill_element_id VARCHAR(50),
    skill_element_name VARCHAR(255),
    target_element_id VARCHAR(50),
    target_element_name VARCHAR(255)
);

-- Table: transferable_skills_work_activities
CREATE TABLE onet.transferable_skills_work_activities (
    id SERIAL PRIMARY KEY,
    skill_element_id VARCHAR(50),
    skill_element_name VARCHAR(255),
    target_element_id VARCHAR(50),
    target_element_name VARCHAR(255)
);

-- Table: transferable_skills_work_context
CREATE TABLE onet.transferable_skills_work_context (
    id SERIAL PRIMARY KEY,
    skill_element_id VARCHAR(50),
    skill_element_name VARCHAR(255),
    target_element_id VARCHAR(50),
    target_element_name VARCHAR(255)
);

-- Clés étrangères
ALTER TABLE onet.job_titles ADD CONSTRAINT fk_job_titles_onet_soc_code FOREIGN KEY (onet_soc_code) REFERENCES onet.occupations(onet_soc_code);
ALTER TABLE onet.related_occupations ADD CONSTRAINT fk_related_occupations_onet_soc_code FOREIGN KEY (onet_soc_code) REFERENCES onet.occupations(onet_soc_code);
ALTER TABLE onet.related_occupations ADD CONSTRAINT fk_related_occupations_related_onet_soc_code FOREIGN KEY (related_onet_soc_code) REFERENCES onet.occupations(onet_soc_code);

-- Index pour optimiser les requêtes
CREATE INDEX idx_job_titles_onet_soc_code ON onet.job_titles(onet_soc_code);
CREATE INDEX idx_related_occupations_onet_soc_code ON onet.related_occupations(onet_soc_code);
CREATE INDEX idx_related_occupations_related_onet_soc_code ON onet.related_occupations(related_onet_soc_code);
