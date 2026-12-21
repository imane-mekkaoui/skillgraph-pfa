"""Lecture PDF, DOCX et TXT avec OCR local pour les pages PDF sans texte."""

import pdfplumber
import re
from pathlib import Path
import logging
from datetime import datetime
from typing import Dict, List, Optional
import json
import sys
import subprocess

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nlp.pipeline import NLPPipeline

# Configuration
INPUT_DIR = Path("cv_processing/input")
INPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_DIR = Path("cv_processing/output")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

LOG_DIR = Path("cv_processing/logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_DIR / f'extract_cv_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class CVExtractor:
    """Classe pour extraire les informations des CV"""
    
    def __init__(self, nlp=None):
        self.email_pattern = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')
        self.phone_pattern = re.compile(r'[\+\(]?[0-9][\d \-\(\)]{8,15}[0-9]')
        self.url_pattern = re.compile(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+')
        self.nlp = nlp or NLPPipeline()
    
    def extract_text_from_file(self, file_path: Path) -> str:
        """Extrait tout le texte d'un fichier (PDF ou TXT)"""
        try:
            if file_path.suffix.lower() == '.pdf':
                return self.extract_text_from_pdf(file_path)
            elif file_path.suffix.lower() == '.txt':
                return self.extract_text_from_txt(file_path)
            elif file_path.suffix.lower() == '.docx':
                return self.extract_text_from_docx(file_path)
            else:
                logger.warning(f"Format non supporte: {file_path.suffix}")
                return ""
        except Exception as e:
            logger.error(f"Erreur extraction {file_path.name}: {e}")
            return ""
    
    @staticmethod
    def _ocr_page(page) -> str:
        try:
            if sys.platform == "win32":
                scale = min(200 / 72, 3000 / max(page.rect.width, page.rect.height))
                import pymupdf
                image = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale))
                result = subprocess.run(
                    [sys.executable, str(Path(__file__).with_name("ocr_windows.py"))],
                    input=image.tobytes("png"), capture_output=True, timeout=30, check=True,
                )
                return result.stdout.decode("utf-8-sig").strip()
            return page.get_text(textpage=page.get_textpage_ocr(full=True, dpi=200, language="fra+eng"))
        except Exception as exc:
            logger.warning("OCR indisponible pour la page %s : %s", page.number + 1, exc)
            return ""

    def extract_text_from_pdf(self, pdf_path: Path) -> str:
        """Extrait tout le texte d'un fichier PDF"""
        try:
            text = ""
            from contextlib import ExitStack
            with ExitStack() as stack:
                pdf = stack.enter_context(pdfplumber.open(pdf_path))
                scan = None
                for index, page in enumerate(pdf.pages):
                    page_text = page.extract_text(x_tolerance=2, y_tolerance=3) or ""
                    if not page_text.strip() and page.images:
                        if scan is None:
                            import pymupdf
                            scan = stack.enter_context(pymupdf.open(pdf_path))
                        page_text = self._ocr_page(scan[index])
                    if page_text:
                        text += page_text + "\n"
            return text
        except Exception as e:
            logger.error(f"Erreur extraction PDF {pdf_path.name}: {e}")
            return ""
    
    def extract_text_from_docx(self, docx_path: Path) -> str:
        """Extrait le texte d'un fichier Word (.docx)."""
        try:
            from zipfile import ZipFile
            import xml.etree.ElementTree as ET

            with ZipFile(docx_path) as archive:
                xml_bytes = archive.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            texts = [
                node.text
                for node in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")
                if node.text
            ]
            return "\n".join(texts)
        except Exception as e:
            logger.error(f"Erreur extraction DOCX {docx_path.name}: {e}")
            return ""

    def extract_text_from_txt(self, txt_path: Path) -> str:
        """Extrait tout le texte d'un fichier TXT"""
        try:
            with open(txt_path, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception as e:
            logger.error(f"Erreur extraction TXT {txt_path.name}: {e}")
            return ""
    
    def extract_email(self, text: str) -> Optional[str]:
        """Extrait l'email du texte"""
        emails = self.email_pattern.findall(text)
        return emails[0] if emails else None
    
    def extract_phone(self, text: str) -> Optional[str]:
        """Extrait le numéro de téléphone"""
        phones = self.phone_pattern.findall(text)
        return phones[0] if phones else None
    
    def extract_urls(self, text: str) -> List[str]:
        """Extrait les URLs (LinkedIn, GitHub, etc.)"""
        return self.url_pattern.findall(text)
    
    def extract_skills(self, text: str) -> List[str]:
        """Extrait les compétences (approche basique par mots-clés)"""
        # Liste de compétences courantes (à enrichir)
        common_skills = [
            'python', 'java', 'javascript', 'c++', 'c#', 'sql', 'nosql',
            'machine learning', 'deep learning', 'nlp', 'data science',
            'tensorflow', 'pytorch', 'keras', 'scikit-learn', 'pandas',
            'numpy', 'docker', 'kubernetes', 'aws', 'azure', 'gcp',
            'react', 'angular', 'vue', 'node.js', 'django', 'flask',
            'git', 'agile', 'scrum', 'project management', 'leadership',
            'communication', 'teamwork', 'problem solving', 'analytical'
        ]
        
        text_lower = text.lower()
        found_skills = []
        
        for skill in common_skills:
            if skill.lower() in text_lower:
                found_skills.append(skill)
        
        return found_skills
    
    def extract_sections(self, text: str) -> Dict[str, str]:
        """Extrait les sections principales du CV"""
        sections = {}
        
        # Patterns pour les sections courantes
        section_patterns = {
            'experience': r'(?:experience|work history|employment|professional experience)[:\s\n]+(.*?)(?:\n\s*\n|\n[A-Z][a-z]+(?:\s+[a-z]+)*:|$)',
            'education': r'(?:education|academic background|qualifications)[:\s\n]+(.*?)(?:\n\s*\n|\n[A-Z][a-z]+(?:\s+[a-z]+)*:|$)',
            'skills': r'(?:skills|technical skills|competencies|technologies)[:\s\n]+(.*?)(?:\n\s*\n|\n[A-Z][a-z]+(?:\s+[a-z]+)*:|$)',
            'summary': r'(?:summary|profile|objective|about me)[:\s\n]+(.*?)(?:\n\s*\n|\n[A-Z][a-z]+(?:\s+[a-z]+)*:|$)'
        }
        
        for section_name, pattern in section_patterns.items():
            match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
            if match:
                sections[section_name] = match.group(1).strip()
        
        return sections
    
    def extract_cv_info(self, file_path: Path) -> Dict:
        """Extrait toutes les informations d'un CV"""
        logger.info(f"Extraction de {file_path.name}...")
        
        # Extraire le texte
        text = self.extract_text_from_file(file_path)
        
        if not text:
            logger.warning(f"Aucun texte extrait de {file_path.name}")
            return None
        
        cv_info = {
            'filename': file_path.name,
            'file_path': str(file_path),
            'full_text': text,
            'email': self.extract_email(text),
            'phone': self.extract_phone(text),
            'urls': self.extract_urls(text),
            'extracted_at': datetime.now().isoformat()
        }
        cv_info = self.nlp.analyze_cv_record(cv_info)
        
        logger.info(
            "Extraction reussie: %s competences, %s O*NET, %s metiers",
            len(cv_info.get('skills') or []),
            len(cv_info.get('onet_skills') or []),
            len(cv_info.get('occupations') or []),
        )
        return cv_info
    
    def process_directory(self, input_dir: Path = INPUT_DIR) -> List[Dict]:
        """Traite tous les fichiers (PDF et TXT) d'un répertoire"""
        logger.info("="*60)
        logger.info("EXTRACTION DES CV")
        logger.info(f"Repertoire: {input_dir}")
        logger.info("="*60)
        
        # Chercher les fichiers PDF et TXT
        pdf_files = list(input_dir.glob("*.pdf"))
        txt_files = list(input_dir.glob("*.txt"))
        all_files = pdf_files + txt_files
        
        if not all_files:
            logger.warning(f"Aucun fichier PDF ou TXT trouve dans {input_dir}")
            return []
        
        logger.info(f"{len(all_files)} fichiers trouves ({len(pdf_files)} PDF, {len(txt_files)} TXT)")
        
        all_cv_info = []
        
        for file_path in all_files:
            cv_info = self.extract_cv_info(file_path)
            if cv_info:
                all_cv_info.append(cv_info)
        
        logger.info(f"Extraction terminee: {len(all_cv_info)} CV traites")
        
        # Sauvegarder en JSON
        output_file = OUTPUT_DIR / f"cv_extracted_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(all_cv_info, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Resultats sauvegardes dans {output_file}")
        
        return all_cv_info

def main():
    """Fonction principale"""
    extractor = CVExtractor()
    extractor.process_directory()

if __name__ == "__main__":
    main()
