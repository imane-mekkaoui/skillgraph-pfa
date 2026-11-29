"""
Exploration du dataset CV depuis HuggingFace
Dataset: opensporks/resumes
"""

import logging
import requests
from pathlib import Path

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def explore_dataset():
    """Explore le dataset CV de HuggingFace via API"""
    logger.info("="*60)
    logger.info("EXPLORATION DU DATASET CV HUGGINGFACE")
    logger.info("="*60)
    
    try:
        # Utiliser l'API HuggingFace pour obtenir les métadonnées
        logger.info("Récupération des métadonnées via API HuggingFace...")
        
        # Récupérer les infos du dataset
        dataset_info_url = "https://datasets-server.huggingface.co/info?dataset=opensporks/resumes"
        response = requests.get(dataset_info_url)
        response.raise_for_status()
        info = response.json()
        
        logger.info(f"Dataset: opensporks/resumes")
        logger.info(f"Splits disponibles: {list(info.get('splits', {}).keys())}")
        
        # Récupérer les infos du split train
        splits_info = info.get('splits', {})
        if 'train' in splits_info:
            train_info = splits_info['train']
            logger.info(f"Nombre de CV dans train: {train_info.get('num_examples', 'N/A')}")
        
        logger.info("\nStructure du dataset:")
        logger.info("- Les CV sont organisés par catégories (ACCOUNTANT, etc.)")
        logger.info("- Chaque CV est un fichier PDF")
        logger.info("- Les métadonnées incluent la catégorie et le nom du fichier")
        logger.info("- URL directe: https://huggingface.co/datasets/opensporks/resumes/tree/main/data")
        
        logger.info("\nPour télécharger manuellement:")
        logger.info("1. Visitez: https://huggingface.co/datasets/opensporks/resumes/tree/main/data")
        logger.info("2. Téléchargez quelques fichiers PDF")
        logger.info("3. Placez-les dans cv_processing/input/")
        
        logger.info("="*60)
        logger.info("EXPLORATION TERMINÉE")
        logger.info("="*60)
        
        return info
        
    except Exception as e:
        logger.error(f"Erreur lors de l'exploration: {e}")
        import traceback
        traceback.print_exc()
        return None

if __name__ == "__main__":
    explore_dataset()
