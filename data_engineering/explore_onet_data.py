"""
Script d'exploration des datasets O*NET pour le projet SkillGraph
Analyse la structure, les relations et les statistiques des données
"""

import pandas as pd
import os
from pathlib import Path

# Configuration
DATA_DIR = Path("dataset_projetPFA")
OUTPUT_DIR = Path("data_engineering/analysis")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def load_dataset(filename):
    """Charge un dataset CSV depuis le dossier dataset_projetPFA"""
    filepath = DATA_DIR / filename
    if not filepath.exists():
        print(f"⚠️  Fichier non trouvé: {filename}")
        return None
    try:
        df = pd.read_csv(filepath)
        print(f"✅ {filename}: {len(df)} lignes, {len(df.columns)} colonnes")
        return df
    except Exception as e:
        print(f"❌ Erreur lors du chargement de {filename}: {e}")
        return None

def analyze_dataframe(df, name):
    """Analyse un DataFrame et retourne les statistiques"""
    if df is None:
        return None
    
    analysis = {
        'name': name,
        'rows': len(df),
        'columns': len(df.columns),
        'column_names': list(df.columns),
        'dtypes': df.dtypes.to_dict(),
        'null_counts': df.isnull().sum().to_dict(),
        'memory_usage_mb': df.memory_usage(deep=True).sum() / (1024 * 1024),
        'sample': df.head(3).to_dict()
    }
    
    return analysis

def explore_relationships():
    """Explore les relations entre les datasets"""
    print("\n" + "="*60)
    print("EXPLORATION DES RELATIONS")
    print("="*60)
    
    # Relations identifiées
    relationships = {
        'occupation_data': {
            'key': 'O*NET-SOC Code',
            'linked_to': ['job_titles', 'related_occupations']
        },
        'job_titles': {
            'key': 'O*NET-SOC Code',
            'linked_to': ['occupation_data']
        },
        'related_occupations': {
            'key': 'O*NET-SOC Code',
            'linked_to': ['occupation_data']
        },
        'content_model_reference': {
            'key': 'Element ID',
            'linked_to': ['essential_skills_to_work_activities', 'essential_skills_to_work_context',
                         'transferable_skills_to_work_activities', 'transferable_skills_to_work_context']
        }
    }
    
    for table, info in relationships.items():
        print(f"\n📊 {table}")
        print(f"   Clé primaire: {info['key']}")
        print(f"   Lié à: {', '.join(info['linked_to'])}")

def main():
    """Fonction principale d'exploration"""
    print("="*60)
    print("EXPLORATION DES DATASETS O*NET")
    print("="*60)
    
    # Liste des fichiers à analyser
    datasets = [
        'occupation_data.csv',
        'job_titles.csv',
        'content_model_reference.csv',
        'related_occupations.csv',
        'essential_skills_to_work_activities.csv',
        'essential_skills_to_work_context.csv',
        'transferable_skills_to_work_activities.csv',
        'transferable_skills_to_work_context.csv'
    ]
    
    # Chargement des datasets
    print("\n📂 CHARGEMENT DES DATASETS")
    print("-" * 60)
    data = {}
    for dataset in datasets:
        df = load_dataset(dataset)
        if df is not None:
            data[dataset.replace('.csv', '')] = df
    
    # Analyse de chaque dataset
    print("\n📊 ANALYSE DES DONNÉES")
    print("-" * 60)
    analyses = {}
    for name, df in data.items():
        analysis = analyze_dataframe(df, name)
        analyses[name] = analysis
        
        if analysis:
            print(f"\n📋 {name}")
            print(f"   Lignes: {analysis['rows']:,}")
            print(f"   Colonnes: {analysis['columns']}")
            print(f"   Taille: {analysis['memory_usage_mb']:.2f} MB")
            print(f"   Colonnes: {', '.join(analysis['column_names'][:5])}{'...' if len(analysis['column_names']) > 5 else ''}")
            
            # Vérifier les valeurs manquantes
            null_cols = [col for col, count in analysis['null_counts'].items() if count > 0]
            if null_cols:
                print(f"   ⚠️  Colonnes avec valeurs manquantes: {len(null_cols)}")
    
    # Exploration des relations
    explore_relationships()
    
    # Analyse spécifique de occupation_data
    if 'occupation_data' in data:
        print("\n" + "="*60)
        print("ANALYSE SPÉCIFIQUE: OCCUPATION_DATA")
        print("="*60)
        df = data['occupation_data']
        print(f"\nNombre de métiers uniques: {df['O*NET-SOC Code'].nunique()}")
        print(f"Exemple de codes O*NET-SOC:")
        print(df['O*NET-SOC Code'].head(10).tolist())
    
    # Analyse spécifique de content_model_reference
    if 'content_model_reference' in data:
        print("\n" + "="*60)
        print("ANALYSE SPÉCIFIQUE: CONTENT_MODEL_REFERENCE")
        print("="*60)
        df = data['content_model_reference']
        print(f"\nNombre d'éléments: {len(df)}")
        print(f"Niveaux de hiérarchie (Element ID):")
        # Analyser la profondeur de la hiérarchie
        depths = df['Element ID'].str.count('\.')
        print(f"   Profondeur min: {depths.min()}")
        print(f"   Profondeur max: {depths.max()}")
        print(f"   Profondeur moyenne: {depths.mean():.2f}")
    
    # Analyse spécifique de related_occupations
    if 'related_occupations' in data:
        print("\n" + "="*60)
        print("ANALYSE SPÉCIFIQUE: RELATED_OCCUPATIONS")
        print("="*60)
        df = data['related_occupations']
        print(f"\nNombre de relations: {len(df)}")
        print(f"Distribution par tier:")
        print(df['Relatedness Tier'].value_counts())
    
    print("\n" + "="*60)
    print("✅ EXPLORATION TERMINÉE")
    print("="*60)
    
    return data, analyses

if __name__ == "__main__":
    data, analyses = main()
