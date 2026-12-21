import sys

import pymupdf
import pytest

from cv_processing.extract_cv_text import CVExtractor


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows OCR")
def test_scanned_and_mixed_pdf(tmp_path):
    path = tmp_path / "scan.pdf"
    with pymupdf.open() as original, pymupdf.open() as pdf:
        page = original.new_page()
        page.insert_text((50, 100), "Python SQL Excel", fontsize=26)
        pdf.new_page().insert_image(page.rect, stream=page.get_pixmap(dpi=200).tobytes())
        pdf.save(path)
        reader = CVExtractor(nlp=object())
        assert "Python SQL Excel" in reader.extract_text_from_file(path)
        pdf.new_page().insert_text((50, 100), "Formation")
        mixed = tmp_path / "mixed.pdf"
        pdf.save(mixed)
        assert reader.extract_text_from_file(mixed).split() == ["Python", "SQL", "Excel", "Formation"]
