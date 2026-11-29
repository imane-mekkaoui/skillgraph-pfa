"""
Création de CV de test pour le prétraitement
Comme le téléchargement depuis HuggingFace échoue, on crée des CV de test
"""

from pathlib import Path
import logging
from datetime import datetime

# Configuration
INPUT_DIR = Path("cv_processing/input")
INPUT_DIR.mkdir(parents=True, exist_ok=True)

LOG_DIR = Path("cv_processing/logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_DIR / f'create_test_cv_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def create_test_cv_files():
    """Crée des fichiers CV de test en texte brut"""
    logger.info("="*60)
    logger.info("CREATION DE CV DE TEST")
    logger.info("="*60)
    
    # CV de test 1 - Data Scientist
    cv1_content = """
JOHN DOE
Email: john.doe@email.com
Phone: +33 6 12 34 56 78
LinkedIn: linkedin.com/in/johndoe
GitHub: github.com/johndoe

SUMMARY
Experienced Data Scientist with 5 years of experience in machine learning, 
data analysis, and predictive modeling. Skilled in Python, SQL, and various 
ML frameworks.

EXPERIENCE
Senior Data Scientist | TechCorp | 2020 - Present
- Developed machine learning models for customer churn prediction
- Implemented deep learning solutions using TensorFlow and PyTorch
- Analyzed large datasets using pandas and numpy
- Collaborated with cross-functional teams

Data Analyst | DataInc | 2018 - 2020
- Created data visualizations using matplotlib and seaborn
- Built SQL queries for data extraction
- Automated reporting processes

EDUCATION
Master in Data Science | University of Paris | 2018
Bachelor in Computer Science | University of Lyon | 2016

SKILLS
Python, SQL, Machine Learning, Deep Learning, TensorFlow, PyTorch, 
Pandas, NumPy, Scikit-learn, Docker, AWS, Git, Agile, Scrum
"""

    # CV de test 2 - Software Developer
    cv2_content = """
JANE SMITH
Email: jane.smith@email.com
Phone: +33 6 98 76 54 32
LinkedIn: linkedin.com/in/janesmith
GitHub: github.com/janesmith

SUMMARY
Full-stack developer with 4 years of experience in web development. 
Proficient in JavaScript, React, Node.js, and cloud technologies.

EXPERIENCE
Full-stack Developer | WebTech | 2021 - Present
- Developed RESTful APIs using Node.js and Express
- Built responsive web applications with React
- Deployed applications on AWS and Docker
- Implemented CI/CD pipelines

Junior Developer | StartUp Inc | 2019 - 2021
- Contributed to frontend development using Vue.js
- Worked with PostgreSQL databases
- Participated in agile development processes

EDUCATION
Bachelor in Computer Engineering | Polytechnique | 2019

SKILLS
JavaScript, React, Node.js, Python, SQL, Docker, Kubernetes, AWS, 
Git, Agile, Scrum, REST APIs, PostgreSQL, MongoDB
"""

    # CV de test 3 - Project Manager
    cv3_content = """
MICHEL DUPONT
Email: michel.dupont@email.com
Phone: +33 6 55 44 33 22
LinkedIn: linkedin.com/in/micheldupont

SUMMARY
Project Manager with 7 years of experience in IT project management. 
PMP certified with strong leadership and communication skills.

EXPERIENCE
Senior Project Manager | IT Solutions | 2019 - Present
- Managed multi-million dollar projects
- Led cross-functional teams of 15+ members
- Implemented Agile and Scrum methodologies
- Delivered projects on time and within budget

Project Manager | TechConsult | 2016 - 2019
- Coordinated software development projects
- Managed stakeholder relationships
- Created project plans and timelines

EDUCATION
MBA in Project Management | HEC Paris | 2016
Bachelor in Business Administration | Sorbonne | 2014

SKILLS
Project Management, Agile, Scrum, Leadership, Communication, 
Teamwork, Risk Management, Budget Planning, JIRA, Microsoft Project
"""

    # Sauvegarder les fichiers
    test_cvs = [
        ("cv_test_data_scientist.txt", cv1_content),
        ("cv_test_software_developer.txt", cv2_content),
        ("cv_test_project_manager.txt", cv3_content)
    ]
    
    saved_count = 0
    for filename, content in test_cvs:
        output_path = INPUT_DIR / filename
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)
        logger.info(f"Sauvegarde: {output_path}")
        saved_count += 1
    
    logger.info("="*60)
    logger.info(f"CREATION TERMINEE: {saved_count} fichiers de test")
    logger.info("="*60)
    logger.info("NOTE: Ces sont des fichiers texte pour tester l'extraction.")
    logger.info("Pour des vrais CV PDF, placez-les manuellement dans cv_processing/input/")
    
    return saved_count

def main():
    """Fonction principale"""
    create_test_cv_files()

if __name__ == "__main__":
    main()
