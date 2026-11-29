"""
Script de nettoyage complet des datasets O*NET
Supprime les doublons, gère les valeurs manquantes, normalise les données
"""

import pandas as pd
import re
from pathlib import Path
import logging
from datetime import datetime

# Configuration
DATA_DIR = Path("dataset_projetPFA")
CLEANED_DIR = Path("dataset_projetPFA_cleaned")
CLEANED_DIR.mkdir(parents=True, exist_ok=True)

LOG_DIR = Path("data_engineering/logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_DIR / f'clean_data_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class ONETDataCleaner:
    """Classe pour nettoyer les données O*NET"""
    
    def __init__(self):
        self.stats = {}
    
    def clean_text(self, text):
        """Nettoie un texte : trim, supprime les espaces multiples"""
        if pd.isna(text):
            return None
        if isinstance(text, str):
            # Supprimer les espaces multiples et trim
            text = re.sub(r'\s+', ' ', text).strip()
            return text if text else None
        return text
    
    def validate_onet_code(self, code):
        """Valide le format d'un code O*NET-SOC (XX-XXXX.XX)"""
        if pd.isna(code):
            return False
        pattern = r'^\d{2}-\d{4}\.\d{2}$'
        return bool(re.match(pattern, str(code)))
    
    def clean_occupation_data(self):
        """Nettoie occupation_data.csv"""
        logger.info("🧹 Nettoyage de occupation_data.csv...")
        
        df = pd.read_csv(DATA_DIR / "occupation_data.csv")
        original_count = len(df)
        
        # Nettoyage des colonnes
        df.columns = [col.strip() for col in df.columns]
        
        # Nettoyage des textes
        df['Title'] = df['Title'].apply(self.clean_text)
        df['Description'] = df['Description'].apply(self.clean_text)
        
        # Suppression des doublons
        df = df.drop_duplicates(subset=['O*NET-SOC Code'])
        
        # Validation des codes O*NET
        invalid_codes = df[~df['O*NET-SOC Code'].apply(self.validate_onet_code)]
        if len(invalid_codes) > 0:
            logger.warning(f"⚠️  {len(invalid_codes)} codes O*NET invalides détectés")
        
        # Suppression des lignes avec titre manquant
        df = df.dropna(subset=['Title'])
        
        cleaned_count = len(df)
        removed = original_count - cleaned_count
        
        # Sauvegarde
        df.to_csv(CLEANED_DIR / "occupation_data.csv", index=False)
        
        self.stats['occupation_data'] = {
            'original': original_count,
            'cleaned': cleaned_count,
            'removed': removed
        }
        
        logger.info(f"✅ occupation_data: {cleaned_count} lignes (supprimé: {removed})")
        return df
    
    def clean_job_titles(self):
        """Nettoie job_titles.csv"""
        logger.info("🧹 Nettoyage de job_titles.csv...")
        
        df = pd.read_csv(DATA_DIR / "job_titles.csv")
        original_count = len(df)
        
        # Nettoyage des colonnes
        df.columns = [col.strip() for col in df.columns]
        
        # Nettoyage des textes
        df['Title'] = df['Title'].apply(self.clean_text)
        df['Job Title'] = df['Job Title'].apply(self.clean_text)
        df['Short Title'] = df['Short Title'].apply(self.clean_text)
        
        # Suppression des doublons
        df = df.drop_duplicates()
        
        # Validation des codes O*NET
        invalid_codes = df[~df['O*NET-SOC Code'].apply(self.validate_onet_code)]
        if len(invalid_codes) > 0:
            logger.warning(f"⚠️  {len(invalid_codes)} codes O*NET invalides détectés")
        
        # Remplacer NaN par None pour les colonnes optionnelles
        df['Job Title'] = df['Job Title'].where(pd.notna(df['Job Title']), None)
        df['Short Title'] = df['Short Title'].where(pd.notna(df['Short Title']), None)
        df['Source(s)'] = df['Source(s)'].where(pd.notna(df['Source(s)']), None)
        
        cleaned_count = len(df)
        removed = original_count - cleaned_count
        
        # Sauvegarde
        df.to_csv(CLEANED_DIR / "job_titles.csv", index=False)
        
        self.stats['job_titles'] = {
            'original': original_count,
            'cleaned': cleaned_count,
            'removed': removed
        }
        
        logger.info(f"✅ job_titles: {cleaned_count} lignes (supprimé: {removed})")
        return df
    
    def clean_content_model_reference(self):
        """Nettoie content_model_reference.csv"""
        logger.info("🧹 Nettoyage de content_model_reference.csv...")
        
        df = pd.read_csv(DATA_DIR / "content_model_reference.csv")
        original_count = len(df)
        
        # Nettoyage des colonnes
        df.columns = [col.strip() for col in df.columns]
        
        # Nettoyage des textes
        df['Element Name'] = df['Element Name'].apply(self.clean_text)
        df['Description'] = df['Description'].apply(self.clean_text)
        
        # Suppression des doublons
        df = df.drop_duplicates(subset=['Element ID'])
        
        # Suppression des lignes avec Element ID manquant
        df = df.dropna(subset=['Element ID'])
        
        # Remplacer NaN par None pour la description
        df['Description'] = df['Description'].where(pd.notna(df['Description']), None)
        
        cleaned_count = len(df)
        removed = original_count - cleaned_count
        
        # Sauvegarde
        df.to_csv(CLEANED_DIR / "content_model_reference.csv", index=False)
        
        self.stats['content_model_reference'] = {
            'original': original_count,
            'cleaned': cleaned_count,
            'removed': removed
        }
        
        logger.info(f"✅ content_model_reference: {cleaned_count} lignes (supprimé: {removed})")
        return df
    
    def clean_related_occupations(self):
        """Nettoie related_occupations.csv"""
        logger.info("🧹 Nettoyage de related_occupations.csv...")
        
        df = pd.read_csv(DATA_DIR / "related_occupations.csv")
        original_count = len(df)
        
        # Nettoyage des colonnes
        df.columns = [col.strip() for col in df.columns]
        
        # Nettoyage des textes
        df['Title'] = df['Title'].apply(self.clean_text)
        df['Related Title'] = df['Related Title'].apply(self.clean_text)
        
        # Validation des codes O*NET
        invalid_codes_source = df[~df['O*NET-SOC Code'].apply(self.validate_onet_code)]
        invalid_codes_target = df[~df['Related O*NET-SOC Code'].apply(self.validate_onet_code)]
        
        if len(invalid_codes_source) > 0:
            logger.warning(f"⚠️  {len(invalid_codes_source)} codes O*NET source invalides")
        if len(invalid_codes_target) > 0:
            logger.warning(f"⚠️  {len(invalid_codes_target)} codes O*NET target invalides")
        
        # Suppression des doublons
        df = df.drop_duplicates(subset=['O*NET-SOC Code', 'Related O*NET-SOC Code'])
        
        # Normalisation du Relatedness Tier
        df['Relatedness Tier'] = df['Relatedness Tier'].str.strip()
        
        cleaned_count = len(df)
        removed = original_count - cleaned_count
        
        # Sauvegarde
        df.to_csv(CLEANED_DIR / "related_occupations.csv", index=False)
        
        self.stats['related_occupations'] = {
            'original': original_count,
            'cleaned': cleaned_count,
            'removed': removed
        }
        
        logger.info(f"✅ related_occupations: {cleaned_count} lignes (supprimé: {removed})")
        return df
    
    def clean_skill_mappings(self):
        """Nettoie les fichiers de mapping compétences"""
        mappings = [
            'essential_skills_to_work_activities.csv',
            'essential_skills_to_work_context.csv',
            'transferable_skills_to_work_activities.csv',
            'transferable_skills_to_work_context.csv'
        ]
        
        for filename in mappings:
            logger.info(f"🧹 Nettoyage de {filename}...")
            
            df = pd.read_csv(DATA_DIR / filename)
            original_count = len(df)
            
            # Nettoyage des colonnes
            df.columns = [col.strip() for col in df.columns]
            
            # Nettoyage des textes
            for col in df.columns:
                df[col] = df[col].apply(self.clean_text)
            
            # Suppression des doublons
            df = df.drop_duplicates()
            
            # Suppression des lignes avec ID manquant
            id_col = df.columns[0]
            df = df.dropna(subset=[id_col])
            
            cleaned_count = len(df)
            removed = original_count - cleaned_count
            
            # Sauvegarde
            df.to_csv(CLEANED_DIR / filename, index=False)
            
            self.stats[filename.replace('.csv', '')] = {
                'original': original_count,
                'cleaned': cleaned_count,
                'removed': removed
            }
            
            logger.info(f"✅ {filename}: {cleaned_count} lignes (supprimé: {removed})")
    
    def clean_all(self):
        """Nettoie tous les datasets"""
        logger.info("="*60)
        logger.info("DÉBUT DU NETTOYAGE DES DONNÉES")
        logger.info("="*60)
        
        try:
            self.clean_occupation_data()
            self.clean_job_titles()
            self.clean_content_model_reference()
            self.clean_related_occupations()
            self.clean_skill_mappings()
            
            logger.info("="*60)
            logger.info("✅ NETTOYAGE TERMINÉ")
            logger.info("="*60)
            
            # Afficher les statistiques
            self.print_statistics()
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Erreur lors du nettoyage: {e}")
            return False
    
    def print_statistics(self):
        """Affiche les statistiques de nettoyage"""
        logger.info("\n📊 STATISTIQUES DE NETTOYAGE")
        logger.info("-" * 60)
        
        for table, stats in self.stats.items():
            logger.info(f"\n{table}:")
            logger.info(f"   Original: {stats['original']:,}")
            logger.info(f"   Nettoyé: {stats['cleaned']:,}")
            logger.info(f"   Supprimé: {stats['removed']:,} ({stats['removed']/stats['original']*100:.1f}%)")
        
        total_original = sum(s['original'] for s in self.stats.values())
        total_cleaned = sum(s['cleaned'] for s in self.stats.values())
        total_removed = sum(s['removed'] for s in self.stats.values())
        
        logger.info(f"\n📈 TOTAL:")
        logger.info(f"   Original: {total_original:,}")
        logger.info(f"   Nettoyé: {total_cleaned:,}")
        logger.info(f"   Supprimé: {total_removed:,} ({total_removed/total_original*100:.1f}%)")
        logger.info(f"\n📁 Données nettoyées sauvegardées dans: {CLEANED_DIR}")

def main():
    """Fonction principale"""
    cleaner = ONETDataCleaner()
    cleaner.clean_all()

if __name__ == "__main__":
    main()
