"""
Création du référentiel consolidé O*NET
Effectue les jointures entre les fichiers et crée un référentiel unifié
"""

import pandas as pd
from pathlib import Path
import logging
from datetime import datetime

# Configuration
DATA_DIR = Path("dataset_projetPFA_cleaned")
OUTPUT_DIR = Path("dataset_projetPFA_consolidated")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

LOG_DIR = Path("data_engineering/logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_DIR / f'consolidated_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class ONETConsolidator:
    """Classe pour créer le référentiel consolidé O*NET"""
    
    def __init__(self):
        self.data = {}
    
    def load_data(self):
        """Charge tous les datasets nettoyés"""
        logger.info("📂 Chargement des datasets...")
        
        self.data['occupations'] = pd.read_csv(DATA_DIR / "occupation_data.csv")
        self.data['job_titles'] = pd.read_csv(DATA_DIR / "job_titles.csv")
        self.data['content_model'] = pd.read_csv(DATA_DIR / "content_model_reference.csv")
        self.data['related_occupations'] = pd.read_csv(DATA_DIR / "related_occupations.csv")
        self.data['essential_skills_activities'] = pd.read_csv(DATA_DIR / "essential_skills_to_work_activities.csv")
        self.data['essential_skills_context'] = pd.read_csv(DATA_DIR / "essential_skills_to_work_context.csv")
        self.data['transferable_skills_activities'] = pd.read_csv(DATA_DIR / "transferable_skills_to_work_activities.csv")
        self.data['transferable_skills_context'] = pd.read_csv(DATA_DIR / "transferable_skills_to_work_context.csv")
        
        logger.info(f"✅ {len(self.data)} datasets chargés")
    
    def create_occupations_with_titles(self):
        """Jointure occupations + job_titles"""
        logger.info("🔗 Jointure occupations + job_titles...")
        
        # Agréger les job titles par occupation
        job_titles_agg = self.data['job_titles'].groupby('O*NET-SOC Code').agg({
            'Job Title': lambda x: list(filter(None, x)),
            'Short Title': lambda x: list(filter(None, x))
        }).reset_index()
        
        # Jointure
        df = self.data['occupations'].merge(
            job_titles_agg,
            on='O*NET-SOC Code',
            how='left'
        )
        
        logger.info(f"✅ {len(df)} métiers avec titres consolidés")
        return df
    
    def create_skills_reference(self):
        """Crée le référentiel de compétences consolidé"""
        logger.info("🔗 Création du référentiel de compétences...")
        
        # Filtrer les compétences (sections 2.A et 2.B)
        skills_df = self.data['content_model'][
            self.data['content_model']['Element ID'].str.startswith('2.')
        ].copy()
        
        # Ajouter le type de compétence
        skills_df['skill_type'] = skills_df['Element ID'].apply(
            lambda x: 'ESSENTIAL' if x.startswith('2.A') else 'TRANSFERABLE'
        )
        
        # Calculer la profondeur et le parent
        skills_df['depth'] = skills_df['Element ID'].str.count(r'\.')
        skills_df['parent_id'] = skills_df['Element ID'].apply(
            lambda x: '.'.join(x.split('.')[:-1]) if '.' in x else None
        )
        
        logger.info(f"✅ {len(skills_df)} compétences identifiées")
        return skills_df
    
    def create_occupation_skills_mapping(self):
        """Crée le mapping métiers-compétences (basé sur les activités et contexte)"""
        logger.info("🔗 Création du mapping métiers-compétences...")
        
        # Pour l'instant, on crée une structure vide car les données O*NET
        # ne contiennent pas directement le lien métier-compétence
        # Ce sera à compléter avec les données détaillées d'O*NET
        
        # On peut inférer des relations via les related occupations
        # mais cela nécessiterait plus de données
        
        logger.info("⚠️  Mapping métiers-compétences nécessite des données O*NET supplémentaires")
        
        # Créer un DataFrame vide avec la structure attendue
        df = pd.DataFrame(columns=[
            'onet_soc_code',
            'skill_element_id',
            'skill_element_name',
            'skill_type',
            'relevance_score'
        ])
        
        return df
    
    def create_consolidated_occupations(self):
        """Crée le fichier consolidé des métiers avec toutes leurs informations"""
        logger.info("🔗 Création du référentiel consolidé des métiers...")
        
        # Occupation de base avec titres
        occupations_df = self.create_occupations_with_titles()
        
        # Ajouter les métiers liés
        related_agg = self.data['related_occupations'].groupby('O*NET-SOC Code').agg({
            'Related O*NET-SOC Code': list,
            'Related Title': list,
            'Relatedness Tier': list
        }).reset_index()
        
        related_agg.columns = ['O*NET-SOC Code', 'related_codes', 'related_titles', 'related_tiers']
        
        # Jointure
        df = occupations_df.merge(related_agg, on='O*NET-SOC Code', how='left')
        
        logger.info(f"✅ {len(df)} métiers consolidés")
        return df
    
    def create_consolidated_skills(self):
        """Crée le fichier consolidé des compétences avec leurs relations"""
        logger.info("🔗 Création du référentiel consolidé des compétences...")
        
        skills_df = self.create_skills_reference()
        
        # Ajouter les activités liées
        essential_activities = self.data['essential_skills_activities'][[
            'Essential Skills Element ID', 'Work Activities Element ID', 'Work Activities Element Name'
        ]].copy()
        essential_activities.columns = ['skill_id', 'activity_id', 'activity_name']
        essential_activities['skill_type'] = 'ESSENTIAL'
        
        transferable_activities = self.data['transferable_skills_activities'][[
            'Transferable Skills Element ID', 'Work Activities Element ID', 'Work Activities Element Name'
        ]].copy()
        transferable_activities.columns = ['skill_id', 'activity_id', 'activity_name']
        transferable_activities['skill_type'] = 'TRANSFERABLE'
        
        activities_df = pd.concat([essential_activities, transferable_activities], ignore_index=True)
        
        # Agréger les activités par compétence
        activities_agg = activities_df.groupby('skill_id').agg({
            'activity_id': list,
            'activity_name': list,
            'skill_type': 'first'
        }).reset_index()
        
        # Jointure
        df = skills_df.merge(
            activities_agg,
            left_on='Element ID',
            right_on='skill_id',
            how='left'
        )
        
        logger.info(f"✅ {len(df)} compétences consolidées")
        return df
    
    def create_master_reference(self):
        """Crée le référentiel maître consolidé"""
        logger.info("🔗 Création du référentiel maître...")
        
        # Charger les données
        self.load_data()
        
        # Créer les différents référentiels
        occupations = self.create_consolidated_occupations()
        skills = self.create_consolidated_skills()
        occupation_skills = self.create_occupation_skills_mapping()
        
        # Sauvegarder
        occupations.to_csv(OUTPUT_DIR / "occupations_consolidated.csv", index=False)
        skills.to_csv(OUTPUT_DIR / "skills_consolidated.csv", index=False)
        occupation_skills.to_csv(OUTPUT_DIR / "occupation_skills_mapping.csv", index=False)
        
        # Créer un fichier de métadonnées
        metadata = {
            'occupations_count': len(occupations),
            'skills_count': len(skills),
            'occupation_skills_count': len(occupation_skills),
            'created_at': datetime.now().isoformat()
        }
        
        import json
        with open(OUTPUT_DIR / "metadata.json", 'w') as f:
            json.dump(metadata, f, indent=2)
        
        logger.info("="*60)
        logger.info("✅ RÉFÉRENTIEL CONSOLIDÉ CRÉÉ")
        logger.info("="*60)
        logger.info(f"📊 Statistiques:")
        logger.info(f"   Métiers: {len(occupations)}")
        logger.info(f"   Compétences: {len(skills)}")
        logger.info(f"   Mapping métiers-compétences: {len(occupation_skills)}")
        logger.info(f"📁 Sauvegardé dans: {OUTPUT_DIR}")
        
        return occupations, skills, occupation_skills

def main():
    """Fonction principale"""
    consolidator = ONETConsolidator()
    consolidator.create_master_reference()

if __name__ == "__main__":
    main()
