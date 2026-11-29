"""
Pipeline de chargement des données O*NET dans PostgreSQL
Charge les datasets CSV dans la base de données selon le schéma défini
"""

import pandas as pd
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
DATA_DIR = Path("dataset_projetPFA_consolidated")
LOG_DIR = Path("data_engineering/logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)

# Configuration de la base de données depuis .env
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
        logging.FileHandler(LOG_DIR / f'load_data_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class ONETDataLoader:
    """Classe pour charger les données O*NET dans PostgreSQL"""
    
    def __init__(self, db_config):
        self.db_config = db_config
        self.conn = None
        
    def connect(self):
        """Établit la connexion à la base de données"""
        try:
            self.conn = psycopg2.connect(**self.db_config)
            logger.info("✅ Connexion à la base de données réussie")
            return True
        except psycopg2.Error as e:
            logger.error(f"❌ Erreur de connexion: {e}")
            return False
    
    def close(self):
        """Ferme la connexion à la base de données"""
        if self.conn:
            self.conn.close()
            logger.info("🔌 Connexion fermée")
    
    def load_occupations(self):
        """Charge les données consolidées des métiers"""
        logger.info("Chargement des métiers consolidés...")
        
        df = pd.read_csv(DATA_DIR / "occupations_consolidated.csv")
        
        # Nettoyage des colonnes - gérer l'astérisque correctement
        df.columns = [col.lower().replace('*', '').replace('-', '_').replace(' ', '_') for col in df.columns]
        df = df.rename(columns={'o_net_soc_code': 'onet_soc_code'})
        
        # Insertion
        cursor = self.conn.cursor()
        inserted = 0
        
        for _, row in df.iterrows():
            try:
                query = sql.SQL("""
                    INSERT INTO onet.occupations (onet_soc_code, title, description)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (onet_soc_code) DO NOTHING
                """)
                cursor.execute(query, (
                    row['onet_soc_code'],
                    row['title'],
                    row.get('description')
                ))
                inserted += 1
            except psycopg2.Error as e:
                logger.warning(f"Erreur insertion {row['onet_soc_code']}: {e}")
        
        self.conn.commit()
        cursor.close()
        logger.info(f"occupations: {inserted} lignes insérées")
    
    def load_job_titles(self):
        """Charge les données de job_titles.csv"""
        logger.info("📂 Chargement de job_titles...")
        
        df = pd.read_csv(DATA_DIR / "job_titles.csv")
        
        # Nettoyage des colonnes
        df.columns = [col.lower().replace('*', '').replace(' ', '_') for col in df.columns]
        df = df.rename(columns={'o_net-soc_code': 'onet_soc_code'})
        df = df.rename(columns={'source(s)': 'sources'})
        
        # Insertion
        cursor = self.conn.cursor()
        inserted = 0
        
        for _, row in df.iterrows():
            try:
                query = sql.SQL("""
                    INSERT INTO onet.job_titles (onet_soc_code, title, job_title, short_title, sources)
                    VALUES (%s, %s, %s, %s, %s)
                """)
                cursor.execute(query, (
                    row['onet_soc_code'],
                    row['title'],
                    row.get('job_title'),
                    row.get('short_title'),
                    row.get('sources')
                ))
                inserted += 1
            except psycopg2.Error as e:
                logger.warning(f"⚠️  Erreur insertion: {e}")
        
        self.conn.commit()
        cursor.close()
        logger.info(f"✅ job_titles: {inserted} lignes insérées")
    
    def load_content_model_reference(self):
        """Charge les données de content_model_reference.csv"""
        logger.info("📂 Chargement de content_model_reference...")
        
        df = pd.read_csv(DATA_DIR / "content_model_reference.csv")
        
        # Nettoyage des colonnes
        df.columns = [col.lower().replace('*', '').replace(' ', '_') for col in df.columns]
        df = df.rename(columns={'element_id': 'element_id'})
        
        # Calcul de la profondeur et du parent
        df['depth'] = df['element_id'].str.count(r'\.')
        df['parent_id'] = df['element_id'].apply(lambda x: '.'.join(x.split('.')[:-1]) if '.' in x else None)
        
        # Insertion
        cursor = self.conn.cursor()
        inserted = 0
        
        for _, row in df.iterrows():
            try:
                query = sql.SQL("""
                    INSERT INTO onet.content_model_reference (element_id, element_name, description, depth, parent_id)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (element_id) DO NOTHING
                """)
                cursor.execute(query, (
                    row['element_id'],
                    row['element_name'],
                    row.get('description'),
                    row['depth'],
                    row['parent_id']
                ))
                inserted += 1
            except psycopg2.Error as e:
                logger.warning(f"⚠️  Erreur insertion {row['element_id']}: {e}")
        
        self.conn.commit()
        cursor.close()
        logger.info(f"✅ content_model_reference: {inserted} lignes insérées")
    
    def load_related_occupations(self):
        """Charge les données de related_occupations.csv"""
        logger.info("📂 Chargement de related_occupations...")
        
        df = pd.read_csv(DATA_DIR / "related_occupations.csv")
        
        # Nettoyage des colonnes
        df.columns = [col.lower().replace('*', '').replace(' ', '_') for col in df.columns]
        df = df.rename(columns={'o_net-soc_code': 'onet_soc_code'})
        df = df.rename(columns={'related_o_net-soc_code': 'related_onet_soc_code'})
        df = df.rename(columns={'relatedness_tier': 'relatedness_tier'})
        
        # Insertion
        cursor = self.conn.cursor()
        inserted = 0
        
        for _, row in df.iterrows():
            try:
                query = sql.SQL("""
                    INSERT INTO onet.related_occupations (onet_soc_code, related_onet_soc_code, relatedness_tier, index)
                    VALUES (%s, %s, %s, %s)
                """)
                cursor.execute(query, (
                    row['onet_soc_code'],
                    row['related_onet_soc_code'],
                    row['relatedness_tier'],
                    row['index']
                ))
                inserted += 1
            except psycopg2.Error as e:
                logger.warning(f"⚠️  Erreur insertion: {e}")
        
        self.conn.commit()
        cursor.close()
        logger.info(f"✅ related_occupations: {inserted} lignes insérées")
    
    def load_skill_mappings(self):
        """Charge les données de mapping compétences"""
        mappings = [
            ('essential_skills_to_work_activities.csv', 'essential_skills_work_activities'),
            ('essential_skills_to_work_context.csv', 'essential_skills_work_context'),
            ('transferable_skills_to_work_activities.csv', 'transferable_skills_work_activities'),
            ('transferable_skills_to_work_context.csv', 'transferable_skills_work_context')
        ]
        
        for filename, table_name in mappings:
            logger.info(f"📂 Chargement de {filename}...")
            
            df = pd.read_csv(DATA_DIR / filename)
            
            # Nettoyage des colonnes
            df.columns = [col.lower().replace('*', '').replace(' ', '_') for col in df.columns]
            df = df.rename(columns={'element_id': 'target_element_id'})
            
            # Insertion
            cursor = self.conn.cursor()
            inserted = 0
            
            for _, row in df.iterrows():
                try:
                    query = sql.SQL(f"""
                        INSERT INTO onet.{table_name} 
                        (skill_element_id, skill_element_name, target_element_id, target_element_name)
                        VALUES (%s, %s, %s, %s)
                    """)
                    cursor.execute(query, (
                        row.get('essential_skills_element_id') or row.get('transferable_skills_element_id'),
                        row.get('essential_skills_element_name') or row.get('transferable_skills_element_name'),
                        row['target_element_id'],
                        row.get('work_activities_element_name') or row.get('work_context_element_name')
                    ))
                    inserted += 1
                except psycopg2.Error as e:
                    logger.warning(f"⚠️  Erreur insertion: {e}")
            
            self.conn.commit()
            cursor.close()
            logger.info(f"✅ {filename}: {inserted} lignes insérées")
    
    def load_skills(self):
        """Charge les compétences consolidées"""
        logger.info("Chargement des compétences consolidées...")
        
        df = pd.read_csv(DATA_DIR / "skills_consolidated.csv")
        
        # Nettoyage des colonnes
        df.columns = [col.lower().replace('*', '').replace('-', '_').replace(' ', '_') for col in df.columns]
        
        # Insertion
        cursor = self.conn.cursor()
        inserted = 0
        
        for _, row in df.iterrows():
            try:
                query = sql.SQL("""
                    INSERT INTO onet.content_model_reference (element_id, element_name, description, depth, parent_id)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (element_id) DO NOTHING
                """)
                cursor.execute(query, (
                    row['element_id'],
                    row['element_name'],
                    row.get('description'),
                    row.get('depth'),
                    row.get('parent_id')
                ))
                inserted += 1
            except psycopg2.Error as e:
                logger.warning(f"Erreur insertion {row['element_id']}: {e}")
        
        self.conn.commit()
        cursor.close()
        logger.info(f"skills: {inserted} lignes insérées")
    
    def load_all(self):
        """Charge toutes les données consolidées"""
        logger.info("="*60)
        logger.info("DEBUT DU CHARGEMENT DES DONNEES CONSOLIDEES")
        logger.info("="*60)
        
        if not self.connect():
            return False
        
        try:
            self.load_occupations()
            self.load_skills()
            
            logger.info("="*60)
            logger.info("CHARGEMENT TERMINE AVEC SUCCES")
            logger.info("="*60)
            return True
            
        except Exception as e:
            logger.error(f"Erreur lors du chargement: {e}")
            self.conn.rollback()
            return False
        finally:
            self.close()

def main():
    """Fonction principale"""
    loader = ONETDataLoader(DB_CONFIG)
    loader.load_all()

if __name__ == "__main__":
    main()
