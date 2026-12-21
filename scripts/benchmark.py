"""Depuis la racine : python -m scripts.benchmark [--ollama]."""
import argparse
import json
import os
import statistics
import tempfile
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

import pymupdf
import requests

from api import rag
from cv_processing.extract_cv_text import CVExtractor
from nlp.pipeline import NLPPipeline


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def retrieval(generate):
    class Catalog:
        occupations = load("matching/occupation_profiles.json")
        jobs = []
    engine = Catalog()
    ranks, answers = {}, []
    rag.document_index(engine)
    os.environ["RAG_PROVIDER"] = "ollama"
    os.environ["OLLAMA_MODEL"] = "qwen2.5:3b"
    for name, code in load("ml/annotations.json")["occupations"].items():
        for term in (name.replace("_", " "), {
            "data_scientist": "scientifique des données", "software_developer": "développeur logiciel",
            "project_manager": "chef de projet", "accountant": "comptable",
            "civil_engineer": "ingénieur civil", "nurse": "infirmier",
            "lawyer": "avocat", "teacher": "enseignant",
        }[name]):
            question = f"Selon O*NET, quelles sont les missions du métier de {term} ?"
            docs = rag.retrieve(engine, question, [], onet_only=True)
            ranks[term] = next((i for i, d in enumerate(docs, 1) if code in d["title"]), None)
            if generate and term in ("data scientist", "accountant", "nurse", "comptable"):
                start = time.perf_counter()
                try:
                    result = rag.answer_question(engine, question, [], [], {})
                    citations = [d["title"] for d in result["sources"]]
                    row = dict(answer=result["answer"], citations=citations,
                               expected_cited=any(code in title for title in citations))
                except rag.AssistantError as err:
                    row = dict(error=str(err))
                answers.append(dict(term=term, seconds=round(time.perf_counter()-start, 2), **row))
    return dict(ranks=ranks, answers=answers)


def distance(a, b):
    row = list(range(len(b)+1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(new[-1]+1, row[j]+1, row[j-1]+(x != y)))
        row = new
    return row[-1]


def extraction(folder):
    examples = ["Python SQL Excel", "Java Docker Kubernetes", "React TypeScript Git",
                "Power BI SQL Tableau", "Linux AWS Azure", "HTML CSS JavaScript"]
    reader = CVExtractor(nlp=object())
    rows = []
    for i, skills in enumerate(examples):
        lines = ["Sara Amrani", f"sara{i}@example.org", "Compétences", skills, "Formation 2025"]
        ref = " ".join(lines)
        with pymupdf.open() as original:
            page = original.new_page()
            page.insert_text((40, 80), "\n".join(lines), fontsize=12)
            original.save(folder / "cv.pdf")
            (folder / "cv.txt").write_text(ref, encoding="utf8")
            with ZipFile(folder / "cv.docx", "w") as doc:
                doc.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>'+ref+'</w:t></w:r></w:p></w:body></w:document>')
            for dpi in (96, 200):
                with pymupdf.open() as scan:
                    scan.new_page().insert_image(page.rect, stream=page.get_pixmap(dpi=dpi).tobytes())
                    scan.save(folder / f"{dpi}.pdf")
        for path in sorted(folder.iterdir()):
            start = time.perf_counter()
            text = " ".join(reader.extract_text_from_file(path).split())
            rows.append(dict(file=path.name, ms=round(1000*(time.perf_counter()-start), 2),
                             chars=len(ref), words=len(ref.split()), exact=text == ref,
                             edits=distance(ref, text), word_edits=distance(ref.split(), text.split()),
                             email=reader.extract_email(text) == lines[1]))
    pipeline = NLPPipeline()
    gold = []
    for line in examples:
        expected = set(line.lower().replace("power bi", "power_bi").split())
        found = {s.name.lower().replace(" ", "_") for s in pipeline.extractor.extract(line)}
        gold.append(dict(expected=sorted(expected), found=sorted(found)))
    return dict(files=rows, skills=gold)


def api_checks():
    report = {}
    for route in ("health", "jobs", "auth/session", "api/admin/candidates"):
        times, codes = [], Counter()
        for _ in range(10):
            start = time.perf_counter()
            res = requests.get("http://127.0.0.1:8000/"+route, timeout=30)
            times.append(1000*(time.perf_counter()-start))
            codes[res.status_code] += 1
        report[route] = dict(status=codes, median_ms=round(statistics.median(times), 2),
                             max_ms=round(max(times), 2))
        if route == "jobs" and res.ok:
            jobs = res.json()["jobs"]
            report["catalog"] = dict(size=len(jobs), **{
                key: sum(bool(str(j.get(key) or "").strip()) for j in jobs)
                for key in ("title", "company", "location", "url", "description")
            }, unique_urls=len({j["url"] for j in jobs if j.get("url")}))
    return report


def tests(path):
    counts = {}
    for case in ET.parse(path).iter("testcase"):
        key = case.get("classname").split(".")[-1]
        status = next((s for s in ("error", "failure", "skipped") if case.find(s) is not None), "passed")
        counts.setdefault(key, Counter())[status] += 1
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ollama", action="store_true")
    parser.add_argument("--junit", type=Path)
    args = parser.parse_args()
    result = {"rag": retrieval(args.ollama)}
    with tempfile.TemporaryDirectory() as tmp:
        result.update(extraction(Path(tmp)))
    result["api"] = api_checks()
    if args.junit:
        result["tests"] = tests(args.junit)
    print(json.dumps(result, ensure_ascii=True, indent=2))
