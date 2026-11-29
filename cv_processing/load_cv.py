"""
Pipeline de chargement des CV extraits dans PostgreSQL
Charge les fichiers JSON générés par extract_cv_text.py dans la base de données
"""

import json
import psycopg2
from psycopg2 import sql
from pathlib import Path
import logging
from datetime import datetime
import os
from dotenv import load_dotenv

# Charger les variables d'environnement
load_dotenv()

# Configuration
INPUT_DIR = Path("cv_processing/output")
LOG_DIR = Path("cv_processing/logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)

# Configuration de la base de données
DB_CONFIG = {
    'host': os.getenv('POSTGRES_HOST', 'localhost'),
    'port': int(os.getenv('POSTGRES_PORT', 5432)),
    'database': os.getenv('POSTGRES_DB', 'skillgraph'),
    'user': os.getenv('POSTGRES_USER', 'postgres'),
    'password': os.getenv('POSTGRES_PASSWORD', 'postgres')
}

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_DIR / f'load_cv_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class CVLoader:
    """Classe pour charger les CV dans PostgreSQL"""
    
    def __init__(self, db_config):
        self.db_config = db_config
        self.conn = None
    
    def connect(self):
        """Établit la connexion à la base de données"""
        try:
            self.conn = psycopg2.connect(**self.db_config)
            logger.info("Connexion a la base de donnees reussie")
            return True
        except psycopg2.Error as e:
            logger.error(f"Erreur de connexion: {e}")
            return False
    
    def close(self):
        """Ferme la connexion a la base de donnees"""
        if self.conn:
            self.conn.close()
            logger.info("Connexion fermee")
    
    def load_resume(self, cv_info):
        """Charge un CV dans la base de données"""
        cursor = self.conn.cursor()
        
        try:
            # Insérer le CV principal
            query = sql.SQL("""
                INSERT INTO onet.resumes (filename, file_path, full_text, email, phone, extracted_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (filename) 
                DO UPDATE SET 
                    full_text = EXCLUDED.full_text,
                    email = EXCLUDED.email,
                    phone = EXCLUDED.phone,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING id
            """)
            
            cursor.execute(query, (
                cv_info['filename'],
                cv_info['file_path'],
                cv_info['full_text'],
                cv_info.get('email'),
                cv_info.get('phone'),
                cv_info['extracted_at']
            ))
            
            resume_id = cursor.fetchone()[0]
            logger.info(f"CV {cv_info['filename']} insere avec ID {resume_id}")
            
            # Insérer les URLs
            if cv_info.get('urls'):
                for url in cv_info['urls']:
                    try:
                        url_type = 'linkedin' if 'linkedin' in url.lower() else 'github' if 'github' in url.lower() else 'other'
                        url_query = sql.SQL("""
                            INSERT INTO onet.resume_urls (resume_id, url, url_type)
                            VALUES (%s, %s, %s)
                            ON CONFLICT (resume_id, url) DO NOTHING
                        """)
                        cursor.execute(url_query, (resume_id, url, url_type))
                    except psycopg2.Error as e:
                        logger.warning(f"Erreur insertion URL {url}: {e}")
            
            skills = cv_info.get('skills_detailed') or cv_info.get('skills') or []
            for skill in skills:
                try:
                    if isinstance(skill, dict):
                        skill_name = skill.get('name')
                        skill_type = skill.get('skill_type', 'hard_skill')
                        confidence = skill.get('confidence')
                    else:
                        skill_name = skill
                        skill_type = 'hard_skill'
                        confidence = None
                    if not skill_name:
                        continue
                    skill_query = sql.SQL("""
                        INSERT INTO onet.resume_skills (resume_id, skill_name, skill_type, confidence_score)
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT (resume_id, skill_name)
                        DO UPDATE SET skill_type = EXCLUDED.skill_type,
                                      confidence_score = EXCLUDED.confidence_score
                    """)
                    cursor.execute(skill_query, (resume_id, skill_name, skill_type, confidence))
                except psycopg2.Error as e:
                    logger.warning(f"Erreur insertion competence {skill}: {e}")
            
            # Insérer les sections
            if cv_info.get('sections'):
                for section_name, section_content in cv_info['sections'].items():
                    try:
                        section_query = sql.SQL("""
                            INSERT INTO onet.resume_sections (resume_id, section_name, section_content)
                            VALUES (%s, %s, %s)
                            ON CONFLICT (resume_id, section_name) 
                            DO UPDATE SET section_content = EXCLUDED.section_content
                        """)
                        cursor.execute(section_query, (resume_id, section_name, section_content))
                    except psycopg2.Error as e:
                        logger.warning(f"Erreur insertion section {section_name}: {e}")
            
            self.conn.commit()
            cursor.close()
            
            return resume_id
            
        except psycopg2.Error as e:
            logger.error(f"Erreur insertion CV {cv_info['filename']}: {e}")
            self.conn.rollback()
            cursor.close()
            return None
    
    def load_from_json(self, json_file):
        """Charge les CV depuis un fichier JSON"""
        logger.info(f"Chargement de {json_file.name}...")
        
        with open(json_file, 'r', encoding='utf-8') as f:
            cv_list = json.load(f)
        
        loaded_count = 0
        for cv_info in cv_list:
            resume_id = self.load_resume(cv_info)
            if resume_id:
                loaded_count += 1
        
        logger.info(f"{json_file.name}: {loaded_count} CV charges")
        return loaded_count
    
    def load_all_json_files(self):
        """Charge tous les fichiers JSON du repertoire output"""
        logger.info("="*60)
        logger.info("CHARGEMENT DES CV")
        logger.info("="*60)
        
        if not INPUT_DIR.exists():
            logger.error(f"Repertoire {INPUT_DIR} non trouve")
            return False
        
        json_files = list(INPUT_DIR.glob("cv_extracted_*.json"))
        
        if not json_files:
            logger.warning("Aucun fichier JSON trouve")
            return False
        
        logger.info(f"{len(json_files)} fichiers JSON trouves")
        
        total_loaded = 0
        
        for json_file in json_files:
            loaded = self.load_from_json(json_file)
            total_loaded += loaded
        
        logger.info("="*60)
        logger.info(f"TOTAL: {total_loaded} CV charges")
        logger.info("="*60)
        
        return True

def main():
    """Fonction principale"""
    loader = CVLoader(DB_CONFIG)
    
    if not loader.connect():
        return
    
    try:
        loader.load_all_json_files()
        
    except Exception as e:
        logger.error(f"Erreur lors du chargement: {e}")
        loader.conn.rollback()
    finally:
        loader.close()

if __name__ == "__main__":
    main()
