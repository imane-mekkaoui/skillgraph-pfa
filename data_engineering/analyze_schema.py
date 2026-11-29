"""
Analyse détaillée du schéma de données pour SkillGraph
Définit la structure de la base de données PostgreSQL et les relations
"""

import pandas as pd
from pathlib import Path

DATA_DIR = Path("dataset_projetPFA")

def analyze_occupations():
    """Analyse la table occupation_data"""
    df = pd.read_csv(DATA_DIR / "occupation_data.csv")
    
    print("="*60)
    print("TABLE: OCCUPATIONS")
    print("="*60)
    print(f"Colonnes: {list(df.columns)}")
    print(f"Nombre de métiers: {len(df)}")
    print(f"Codes uniques: {df['O*NET-SOC Code'].nunique()}")
    print("\nExemple de données:")
    print(df.head(2).to_string(index=False))
    
    return {
        'table_name': 'occupations',
        'columns': [
            {'name': 'onet_soc_code', 'type': 'VARCHAR(20)', 'primary_key': True},
            {'name': 'title', 'type': 'VARCHAR(255)', 'not_null': True},
            {'name': 'description', 'type': 'TEXT'}
        ]
    }

def analyze_job_titles():
    """Analyse la table job_titles"""
    df = pd.read_csv(DATA_DIR / "job_titles.csv")
    
    print("\n" + "="*60)
    print("TABLE: JOB_TITLES")
    print("="*60)
    print(f"Colonnes: {list(df.columns)}")
    print(f"Nombre de titres: {len(df)}")
    print(f"Codes uniques: {df['O*NET-SOC Code'].nunique()}")
    print(f"Titres par code (moyenne): {len(df) / df['O*NET-SOC Code'].nunique():.1f}")
    print("\nExemple de données:")
    print(df.head(3).to_string(index=False))
    
    return {
        'table_name': 'job_titles',
        'columns': [
            {'name': 'id', 'type': 'SERIAL', 'primary_key': True},
            {'name': 'onet_soc_code', 'type': 'VARCHAR(20)', 'foreign_key': 'occupations(onet_soc_code)'},
            {'name': 'title', 'type': 'VARCHAR(255)', 'not_null': True},
            {'name': 'job_title', 'type': 'VARCHAR(255)'},
            {'name': 'short_title', 'type': 'VARCHAR(100)'},
            {'name': 'sources', 'type': 'VARCHAR(50)'}
        ]
    }

def analyze_content_model():
    """Analyse la table content_model_reference"""
    df = pd.read_csv(DATA_DIR / "content_model_reference.csv")
    
    print("\n" + "="*60)
    print("TABLE: CONTENT_MODEL_REFERENCE")
    print("="*60)
    print(f"Colonnes: {list(df.columns)}")
    print(f"Nombre d'éléments: {len(df)}")
    print(f"IDs uniques: {df['Element ID'].nunique()}")
    
    # Analyser la hiérarchie
    df['depth'] = df['Element ID'].str.count(r'\.')
    print(f"\nProfondeur de hiérarchie:")
    print(df['depth'].describe())
    
    print("\nExemple de données:")
    print(df.head(3).to_string(index=False))
    
    return {
        'table_name': 'content_model_reference',
        'columns': [
            {'name': 'element_id', 'type': 'VARCHAR(50)', 'primary_key': True},
            {'name': 'element_name', 'type': 'VARCHAR(255)', 'not_null': True},
            {'name': 'description', 'type': 'TEXT'},
            {'name': 'depth', 'type': 'INTEGER'},
            {'name': 'parent_id', 'type': 'VARCHAR(50)'}  # Pour la hiérarchie
        ]
    }

def analyze_related_occupations():
    """Analyse la table related_occupations"""
    df = pd.read_csv(DATA_DIR / "related_occupations.csv")
    
    print("\n" + "="*60)
    print("TABLE: RELATED_OCCUPATIONS")
    print("="*60)
    print(f"Colonnes: {list(df.columns)}")
    print(f"Nombre de relations: {len(df)}")
    print(f"Distribution par tier:")
    print(df['Relatedness Tier'].value_counts())
    
    print("\nExemple de données:")
    print(df.head(3).to_string(index=False))
    
    return {
        'table_name': 'related_occupations',
        'columns': [
            {'name': 'id', 'type': 'SERIAL', 'primary_key': True},
            {'name': 'onet_soc_code', 'type': 'VARCHAR(20)', 'foreign_key': 'occupations(onet_soc_code)'},
            {'name': 'related_onet_soc_code', 'type': 'VARCHAR(20)', 'foreign_key': 'occupations(onet_soc_code)'},
            {'name': 'relatedness_tier', 'type': 'VARCHAR(20)'},
            {'name': 'index', 'type': 'INTEGER'}
        ]
    }

def analyze_skill_mappings():
    """Analyse les tables de mapping compétences"""
    mappings = {
        'essential_skills_to_work_activities': 'essential_skills',
        'essential_skills_to_work_context': 'essential_skills',
        'transferable_skills_to_work_activities': 'transferable_skills',
        'transferable_skills_to_work_context': 'transferable_skills'
    }
    
    tables = []
    
    for filename, skill_type in mappings.items():
        df = pd.read_csv(DATA_DIR / f"{filename}.csv")
        
        print("\n" + "="*60)
        print(f"TABLE: {filename.upper()}")
        print("="*60)
        print(f"Colonnes: {list(df.columns)}")
        print(f"Nombre de mappings: {len(df)}")
        
        table_name = filename.replace('_to_', '_')
        tables.append({
            'table_name': table_name,
            'columns': [
                {'name': 'id', 'type': 'SERIAL', 'primary_key': True},
                {'name': 'skill_element_id', 'type': 'VARCHAR(50)'},
                {'name': 'skill_element_name', 'type': 'VARCHAR(255)'},
                {'name': 'target_element_id', 'type': 'VARCHAR(50)'},
                {'name': 'target_element_name', 'type': 'VARCHAR(255)'}
            ]
        })
    
    return tables

def generate_sql_schema(tables):
    """Génère le script SQL pour créer le schéma"""
    sql = "-- Schema de base de données pour SkillGraph (O*NET)\n"
    sql += "-- Généré automatiquement\n\n"
    
    sql += "DROP SCHEMA IF EXISTS onet CASCADE;\n"
    sql += "CREATE SCHEMA onet;\n\n"
    
    # Création des tables
    for table in tables:
        sql += f"-- Table: {table['table_name']}\n"
        sql += f"CREATE TABLE onet.{table['table_name']} (\n"
        
        columns_sql = []
        for col in table['columns']:
            col_sql = f"    {col['name']} {col['type']}"
            if col.get('primary_key'):
                col_sql += " PRIMARY KEY"
            if col.get('not_null'):
                col_sql += " NOT NULL"
            columns_sql.append(col_sql)
        
        sql += ",\n".join(columns_sql)
        sql += "\n);\n\n"
    
    # Ajout des clés étrangères
    sql += "-- Clés étrangères\n"
    for table in tables:
        for col in table['columns']:
            if col.get('foreign_key'):
                fk_table, fk_col = col['foreign_key'].split('(')
                fk_col = fk_col.rstrip(')')
                sql += f"ALTER TABLE onet.{table['table_name']} "
                sql += f"ADD CONSTRAINT fk_{table['table_name']}_{col['name']} "
                sql += f"FOREIGN KEY ({col['name']}) REFERENCES onet.{fk_table}({fk_col});\n"
    
    # Création des index
    sql += "\n-- Index pour optimiser les requêtes\n"
    for table in tables:
        for col in table['columns']:
            if col.get('foreign_key'):
                sql += f"CREATE INDEX idx_{table['table_name']}_{col['name']} "
                sql += f"ON onet.{table['table_name']}({col['name']});\n"
    
    return sql

def main():
    """Fonction principale"""
    print("="*60)
    print("ANALYSE DU SCHÉMA DE DONNÉES")
    print("="*60)
    
    tables = []
    
    # Analyse de chaque table
    tables.append(analyze_occupations())
    tables.append(analyze_job_titles())
    tables.append(analyze_content_model())
    tables.append(analyze_related_occupations())
    tables.extend(analyze_skill_mappings())
    
    # Génération du SQL
    print("\n" + "="*60)
    print("GÉNÉRATION DU SCHÉMA SQL")
    print("="*60)
    
    sql = generate_sql_schema(tables)
    
    # Sauvegarde du SQL
    output_file = Path("data_engineering/schema_onet.sql")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(sql)
    
    print(f"\n✅ Schéma SQL sauvegardé dans: {output_file}")
    print(f"   Nombre de tables: {len(tables)}")
    
    # Afficher un aperçu du SQL
    print("\n" + "="*60)
    print("APERÇU DU SCHÉMA SQL")
    print("="*60)
    print(sql[:1000] + "..." if len(sql) > 1000 else sql)

if __name__ == "__main__":
    main()
