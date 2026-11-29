"""
API backend SkillGraph.

Reçoit un CV, extrait le profil, classe les métiers et les offres.
Les conditions d'annonce (âge, sexe, situation familiale, véhicule, permis)
sont celles déjà calculées sur chaque offre. Elles ne changent pas le score.

Lancement, depuis la racine du projet :

    python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from dotenv import load_dotenv
from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

from api.accounts import (
    AccountError,
    hold_cv,
    init_db,
    latest_cv,
    login,
    member_profile,
    register,
    save_cv,
    save_scrape_conditions,
    scrape_conditions,
    update_member_profile,
    user_id_from_header,
)
from cv_processing.extract_cv_text import CVExtractor
from cv_processing.extract_photo import extract_photo
from cv_processing.profile_fields import build_profile
from ml.matching_engine import JOBS_PATH, MatchingEngine
from nlp.pipeline import NLPPipeline
from api.offer_facts import offer_facts
from api.offer_import import OfferImportError, read_site

READY_JOBS = ROOT / "scraping" / "output" / "jobs_all.json"
ALLOWED_SUFFIXES = {".pdf", ".docx", ".txt"}


def jobs_file() -> Path:
    if READY_JOBS.exists():
        return READY_JOBS
    return JOBS_PATH


def load_services(app: FastAPI) -> None:
    """Charge le NLP et le classement une seule fois."""
    pipeline = NLPPipeline()
    engine = MatchingEngine(nlp=pipeline)
    engine.load_occupations()
    path = jobs_file()
    engine.load_jobs(path)
    engine.fit_vectorizers()
    engine.load_supervised()
    engine.load_job_model()
    init_db()
    app.state.pipeline = pipeline
    app.state.extractor = CVExtractor(nlp=pipeline)
    app.state.engine = engine
    app.state.jobs_path = str(path)
    app.state.ready = True


def profile_from_cv(cv: dict) -> dict:
    return {
        "email": cv.get("email") or "",
        "phone": cv.get("phone") or "",
        "skills": cv.get("skills") or [],
    }


def _labels(values) -> list:
    return [item for item in (values or []) if item]


def _condition_labels(conditions) -> list:
    if not conditions:
        return []
    return _labels(conditions.get("texte"))


def public_occupation(item: dict) -> dict:
    """Ce que la page affiche pour un métier. Les codes et scores partiels restent dans le moteur."""
    return {
        "title": item.get("title") or "",
        "score": item.get("score"),
        "common_skills": _labels(item.get("common_skills")),
        "missing_skills": _labels(item.get("missing_skills")),
    }


def public_offer(item: dict) -> dict:
    """Ce que la page affiche pour une offre. Source, date et détails de calcul restent dans le moteur."""
    url = item.get("url") or ""
    if "example.com" in url:
        url = ""
    logo = item.get("logo") or ""
    if not str(logo).startswith("http"):
        logo = ""
    facts = offer_facts(item)
    return {
        "title": item.get("title") or "",
        "company": item.get("company") or "",
        "location": item.get("location") or "",
        "url": url,
        "logo": logo,
        "published": facts["published"],
        "workplace": facts["workplace"],
        "contract": facts["contract"],
        "salary": item.get("salary") or "",
        "description": str(item.get("description") or "")[:6000],
        "score": item.get("score"),
        "conditions": _condition_labels(item.get("conditions")),
        "common_skills": _labels(item.get("common_skills")),
        "missing_skills": _labels(item.get("missing_skills")),
    }


def rank_cv(cv: dict, engine: MatchingEngine, top_occupations: int = 10, top_jobs: int = 5) -> dict:
    """Classe les métiers avec le modèle entraîné s'il est chargé, sinon la similarité sémantique."""
    scored = engine.score_occupations(cv)
    method = engine.apply_loaded_model(scored) if hasattr(engine, "apply_loaded_model") else "semantic"
    matched = engine.match_cv(cv, scored=scored, top_occupations=top_occupations, top_jobs=top_jobs)
    return {
        "profile": profile_from_cv(cv),
        "occupations": [public_occupation(item) for item in engine._rank(scored, method, top_occupations)],
        "jobs": [public_offer(item) for item in matched["jobs"]],
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not getattr(app.state, "skip_load", False):
        load_services(app)
    yield


app = FastAPI(title="SkillGraph", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class RegisterBody(BaseModel):
    name: str = ""
    email: str = ""
    password: str = ""
    profile: dict = Field(default_factory=dict)
    cv: dict | None = None
    deposit_id: str = ""


class LoginBody(BaseModel):
    email: str = ""
    password: str = ""
    deposit_id: str = ""


def _member_id(authorization: str | None) -> int | None:
    try:
        return user_id_from_header(authorization)
    except Exception:
        return None


def _remember_cv(cv: dict, authorization: str | None) -> None:
    app.state.last_cv = cv
    user_id = _member_id(authorization)
    if user_id:
        save_cv(user_id, cv)


class ProfileUpdate(BaseModel):
    name: str = ""
    headline: str = ""
    location: str = ""
    about: str = ""
    photo: str = ""
    email: str = ""
    phone: str = ""
    password: str = ""
    skills: list[str] = Field(default_factory=list)
    experiences: list[dict] = Field(default_factory=list)
    education: list[dict] = Field(default_factory=list)


class SearchConditions(BaseModel):
    keywords: str = ""
    location: str = ""
    remote: str = "indifferent"
    contract: str = "indifferent"


class ImportedLink(BaseModel):
    url: str = Field(min_length=4, max_length=2000)


class PastedOffer(BaseModel):
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    company: str = ""
    location: str = ""


@app.get("/health")
def health():
    engine = getattr(app.state, "engine", None)
    return {
        "ready": bool(getattr(app.state, "ready", False)),
        "occupations": len(engine.occupations) if engine else 0,
        "jobs": len(engine.jobs) if engine else 0,
        "jobs_file": getattr(app.state, "jobs_path", ""),
    }


@app.get("/jobs")
def list_jobs():
    engine = getattr(app.state, "engine", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Le classement n'est pas encore chargé.")
    offers = []
    for job in engine.jobs:
        offers.append(public_offer(job))
    return {"count": len(offers), "jobs": offers}


@app.post("/auth/register")
def register_member(payload: RegisterBody):
    try:
        init_db()
        return register(payload.name, payload.email, payload.password, payload.profile, payload.cv, payload.deposit_id)
    except AccountError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc


@app.post("/auth/login")
def login_member(payload: LoginBody):
    try:
        init_db()
        return login(payload.email, payload.password, payload.deposit_id)
    except AccountError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc


@app.post("/cv")
async def match_uploaded_cv(
    file: UploadFile = File(...),
    top_occupations: int = 10,
    top_jobs: int = 5,
    authorization: str | None = Header(default=None),
):
    engine = getattr(app.state, "engine", None)
    extractor = getattr(app.state, "extractor", None)
    if engine is None or extractor is None:
        raise HTTPException(status_code=503, detail="Le classement n'est pas encore chargé.")

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=400, detail="Format accepté : pdf, docx ou txt.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Le fichier est vide.")

    with NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        cv = extractor.extract_cv_info(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)

    if not cv or not (cv.get("full_text") or "").strip():
        raise HTTPException(status_code=422, detail="Aucun texte lisible dans ce CV.")

    cv["filename"] = file.filename or cv.get("filename")
    _remember_cv(cv, authorization)
    top_occupations = min(max(top_occupations, 1), 20)
    top_jobs = min(max(top_jobs, 1), 20)
    return rank_cv(cv, engine, top_occupations=top_occupations, top_jobs=top_jobs)


@app.get("/cv/results")
def last_cv_results(
    top_occupations: int = 10,
    top_jobs: int = 10,
    authorization: str | None = Header(default=None),
):
    """Classe le CV du membre connecté. Sans CV, les listes restent vides."""
    engine = getattr(app.state, "engine", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Le classement n'est pas encore chargé.")
    user_id = _member_id(authorization)
    cv = latest_cv(user_id) if user_id else None
    if cv is None and user_id is None:
        cv = getattr(app.state, "last_cv", None)
    if not cv:
        return {"ready": False, "occupations": [], "jobs": []}
    top_occupations = min(max(top_occupations, 1), 20)
    top_jobs = min(max(top_jobs, 1), 20)
    result = rank_cv(cv, engine, top_occupations=top_occupations, top_jobs=top_jobs)
    result["ready"] = True
    return result


@app.post("/profile/cv")
async def profile_from_uploaded_cv(
    file: UploadFile = File(...),
    authorization: str | None = Header(default=None),
):
    """Remplit le profil avec le CV. Les champs absents restent vides pour une saisie manuelle."""
    extractor = getattr(app.state, "extractor", None)
    if extractor is None:
        raise HTTPException(status_code=503, detail="Le classement n'est pas encore chargé.")

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=400, detail="Format accepté : pdf, docx ou txt.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Le fichier est vide.")

    with NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        cv = extractor.extract_cv_info(tmp_path)
        photo = extract_photo(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)

    if not cv or not (cv.get("full_text") or "").strip():
        raise HTTPException(status_code=422, detail="Aucun texte lisible dans ce CV.")

    cv["filename"] = file.filename or cv.get("filename")
    _remember_cv(cv, authorization)
    profile = build_profile(cv, photo)
    profile["deposit"] = {
        "deposit_id": hold_cv(cv),
        "filename": cv.get("filename") or "",
        "full_text": cv.get("full_text") or "",
        "skills": cv.get("skills") or [],
        "onet_skills": cv.get("onet_skills") or [],
    }
    return profile


@app.get("/profile")
def read_member_profile(authorization: str | None = Header(default=None)):
    user_id = _member_id(authorization)
    if not user_id:
        raise HTTPException(status_code=401, detail="Connectez-vous pour voir le profil.")
    return member_profile(user_id)


@app.put("/profile")
def write_member_profile(payload: ProfileUpdate, authorization: str | None = Header(default=None)):
    user_id = _member_id(authorization)
    if not user_id:
        raise HTTPException(status_code=401, detail="Connectez-vous pour modifier le profil.")
    try:
        return update_member_profile(user_id, payload.model_dump())
    except AccountError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc


def offers_for_member(engine: MatchingEngine, cv: dict, conditions: dict | None = None, limit: int = 30) -> list[dict]:
    """Catalogue classé. Les essais ne sont pas montrés."""
    limit = min(max(limit, 1), 30)
    matched = engine.match_cv(cv, top_occupations=1, top_jobs=limit)
    return [public_offer(item) for item in matched["jobs"] if item.get("source") != "jeu_de_test"]


@app.get("/offers/conditions")
def read_scrape_conditions(authorization: str | None = Header(default=None)):
    user_id = _member_id(authorization)
    if not user_id:
        raise HTTPException(status_code=401, detail="Connectez-vous pour gérer les conditions.")
    init_db()
    conditions = scrape_conditions(user_id)
    conditions.pop("jobs", None)
    return conditions


@app.put("/offers/conditions")
def write_scrape_conditions(payload: SearchConditions, authorization: str | None = Header(default=None)):
    user_id = _member_id(authorization)
    if not user_id:
        raise HTTPException(status_code=401, detail="Connectez-vous pour gérer les conditions.")
    init_db()
    keywords = payload.keywords.strip()
    location = payload.location.strip()
    saved = save_scrape_conditions(
        user_id,
        keywords,
        location,
        payload.remote,
        [] if not keywords and not location else None,
        payload.contract,
    )
    saved.pop("jobs", None)
    return saved


@app.get("/offers/results")
def member_offer_results(top_jobs: int = 30, authorization: str | None = Header(default=None)):
    engine = getattr(app.state, "engine", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Le classement n'est pas encore chargé.")
    user_id = _member_id(authorization)
    if not user_id:
        raise HTTPException(status_code=401, detail="Connectez-vous pour voir les offres.")
    cv = latest_cv(user_id)
    if not cv:
        return {"ready": False, "jobs": []}
    init_db()
    conditions = scrape_conditions(user_id)
    return {
        "ready": True,
        "keywords": conditions["keywords"],
        "location": conditions["location"],
        "remote": conditions["remote"],
        "contract": conditions["contract"],
        "jobs": offers_for_member(engine, cv, conditions, top_jobs),
    }


def score_scraped_page(engine: MatchingEngine, cv: dict, page: dict) -> dict:
    """Une annonce lue sur un site, classée avec le même score que les autres offres."""
    description = page["description"][:3000]
    analyzed = engine.nlp.analyze_job_text(page["title"], description)
    job = {
        "id": "offre-importee",
        "title": page["title"],
        "company": page["company"],
        "location": page["location"],
        "url": page["url"],
        "logo": "",
        "posted_date": page["posted_date"],
        "description": page["description"],
        "job_type": page["job_type"],
        "remote": page["remote"],
        "source": "site_importe",
        "skills": analyzed["skill_names"],
        "onet_skills": analyzed["onet_skills"],
        "conditions": analyzed.get("conditions") or {"texte": []},
        "text": f"{page['title']}. {description}",
    }
    scored = engine.score_offer(cv, job)
    scored["salary"] = page["salary"]
    return public_offer(scored)


@app.post("/offers/import")
def import_offers_from_site(payload: ImportedLink, authorization: str | None = Header(default=None)):
    """Lit les annonces d'un site à partir de son lien et calcule leur match avec le CV du membre."""
    engine = getattr(app.state, "engine", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Le classement n'est pas encore chargé.")
    user_id = _member_id(authorization)
    if not user_id:
        raise HTTPException(status_code=401, detail="Connectez-vous pour lire les annonces d'un site.")
    cv = latest_cv(user_id)
    if not cv:
        raise HTTPException(status_code=400, detail="Dépose d'abord un CV.")
    try:
        result = read_site(payload.url)
    except OfferImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    jobs = [score_scraped_page(engine, cv, page) for page in result["pages"]]
    jobs.sort(key=lambda job: job["score"] or 0, reverse=True)
    return {"site": result["site"], "found": result["links_found"], "method": result["method"], "jobs": jobs}


@app.post("/offers/paste")
def score_pasted_offer(payload: PastedOffer):
    """Évalue une annonce dont le texte a été collé, sans ouvrir le site d'origine."""
    engine = getattr(app.state, "engine", None)
    cv = getattr(app.state, "last_cv", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Le classement n'est pas encore chargé.")
    if cv is None:
        raise HTTPException(status_code=400, detail="Dépose d'abord un CV.")

    description = payload.description.strip()[:1200]
    analyzed = engine.nlp.analyze_job_text(payload.title.strip(), description)
    job = {
        "id": "offre-collee",
        "title": payload.title.strip(),
        "company": payload.company.strip(),
        "location": payload.location.strip(),
        "skills": analyzed["skill_names"],
        "onet_skills": analyzed["onet_skills"],
        "conditions": analyzed.get("conditions") or {"texte": []},
        "text": f"{payload.title.strip()}. {description}",
    }
    return public_offer(engine.score_offer(cv, job))

