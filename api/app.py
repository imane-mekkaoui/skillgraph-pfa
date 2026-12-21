"""
API backend SkillGraph.

Reçoit un CV, extrait le profil, classe les métiers et les offres.
Les conditions d'annonce (âge, sexe, situation familiale, véhicule, permis)
sont celles déjà calculées sur chaque offre. Elles ne changent pas le score.

Lancement, depuis la racine du projet :

    python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import logging
from bisect import bisect_left
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

from api.accounts import connect
from api import offer_workspace as workspace
from api.offer_import import normalize_url, check_public
from ml.recommend import preload

from api.accounts import (
    AccountError,
    hold_cv,
    active_cv,
    clear_external_cv,
    external_cv,
    init_db,
    latest_cv,
    list_candidates,
    save_candidate,
    delete_candidate,
    login,
    member_profile,
    register,
    save_cv,
    save_external_cv,
    save_scrape_conditions,
    scrape_conditions,
    update_member_profile,
    user_from_header,
    user_id_from_header,
)
from cv_processing.extract_cv_text import CVExtractor
from cv_processing.extract_photo import extract_photo
from cv_processing.profile_fields import build_profile
from ml.matching_engine import JOBS_PATH, MatchingEngine
from nlp.pipeline import NLPPipeline
from api.offer_facts import offer_facts
from api.offer_import import OfferImportError, read_site
from api.rag import AssistantError, answer_question, conversational_reply, profile_requested

READY_JOBS = ROOT / "scraping" / "output" / "jobs_all.json"
ALLOWED_SUFFIXES = {".pdf", ".docx", ".txt"}


def jobs_file() -> Path:
    if READY_JOBS.exists():
        return READY_JOBS
    return JOBS_PATH


def _catalog_refresh_skipped() -> bool:
    flag = (os.environ.get("SKIP_CATALOG_REFRESH") or "").strip().lower()
    return flag in {"1", "true", "yes", "on"}


def _refresh_catalog_if_needed() -> None:
    """Met à jour jobs_all.json via Apify avant de charger le moteur.

    Désactiver avec SKIP_CATALOG_REFRESH=1 dans .env (démarrage plus rapide, ancien catalogue).
    En cas d'échec Apify, on garde le fichier déjà présent et on continue.
    """
    if _catalog_refresh_skipped():
        print("Catalogue Apify : ignoré (SKIP_CATALOG_REFRESH).", flush=True)
        return
    try:
        from scraping.collect_apify import refresh_on_startup

        refresh_on_startup()
    except Exception as exc:
        print(f"Catalogue Apify : échec ({exc}). Ancien jobs_all.json conservé.", flush=True)


_CATALOG_LOCK = threading.Lock()
_CATALOG_SCORE_CACHE: dict[str, list[float]] = {}
_PAGE_SKILL_CACHE: dict[str, dict] = {}
_CV_RESULT_CACHE: dict[str, dict] = {}


def _reload_engine_jobs() -> None:
    """Recharge le catalogue dans le moteur déjà démarré (après une collecte Apify)."""
    engine = getattr(app.state, "engine", None)
    if engine is None:
        return
    path = jobs_file()
    engine.load_jobs(path)
    engine.fit_vectorizers()
    if getattr(engine, "recommender", None) is not None:
        preload(engine)
    app.state.jobs_path = str(path)
    _CATALOG_SCORE_CACHE.clear()
    _CV_RESULT_CACHE.clear()


def schedule_catalog_refresh(reason: str) -> None:
    """Lance Apify en arrière-plan après un changement de CV (sans bloquer la réponse HTTP)."""
    _CV_RESULT_CACHE.clear()
    _CATALOG_SCORE_CACHE.clear()
    if _catalog_refresh_skipped():
        return
    if not _CATALOG_LOCK.acquire(blocking=False):
        print(f"Catalogue Apify : déjà en cours ({reason} ignoré).", flush=True)
        return

    def run() -> None:
        try:
            print(f"Catalogue Apify : mise à jour après {reason}…", flush=True)
            from scraping.collect_apify import refresh_on_startup

            refresh_on_startup()
            _reload_engine_jobs()
            print("Catalogue Apify : moteur rechargé.", flush=True)
        except Exception as exc:
            print(f"Catalogue Apify : échec après {reason} ({exc}).", flush=True)
        finally:
            _CATALOG_LOCK.release()

    threading.Thread(target=run, daemon=True, name="apify-catalog-refresh").start()


def load_services(app: FastAPI) -> None:
    """Charge le NLP et le classement une seule fois."""
    _refresh_catalog_if_needed()
    pipeline = NLPPipeline()
    engine = MatchingEngine(nlp=pipeline)
    engine.load_occupations()
    path = jobs_file()
    engine.load_jobs(path)
    engine.fit_vectorizers()
    engine.load_supervised()
    engine.load_job_model()
    preload(engine)
    _CV_RESULT_CACHE.clear()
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
        **{key: item[key] for key in ("explanation", "onet_url", "signals") if key in item},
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


def occupation_results(engine, cv, limit):
    recommender = getattr(engine, "recommender", None)
    if recommender is not None:
        return [public_occupation(item) for item in recommender.recommend(cv, limit)]
    scored = engine.score_occupations(cv)
    method = engine.apply_loaded_model(scored) if hasattr(engine, "apply_loaded_model") else "semantic"
    return [public_occupation(item) for item in engine._rank(scored, method, limit)]


def rank_cv(cv: dict, engine: MatchingEngine, top_occupations: int = 10, top_jobs: int = 5) -> dict:
    """Les offres conservent leur modèle distinct du classement des métiers."""
    return {
        "profile": profile_from_cv(cv),
        "occupations": occupation_results(engine, cv, top_occupations),
        "jobs": [public_offer(item) for item in engine.match_jobs(cv, top_jobs=top_jobs)],
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not getattr(app.state, "skip_load", False):
        load_services(app)
        stop = threading.Event()
        worker = threading.Thread(target=_weekly_loop, args=(stop,), daemon=True, name="weekly-sites")
        worker.start()
        try:
            yield
        finally:
            stop.set()
            _sites_changed.set()
    else:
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


AssistantQuestion = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]


class AssistantBody(BaseModel):
    question: AssistantQuestion
    previous_questions: list[AssistantQuestion] = Field(default_factory=list, max_length=3)


def _member_id(authorization: str | None) -> int | None:
    try:
        return user_id_from_header(authorization)
    except Exception:
        return None


def _require_user(authorization: str | None, role: str | None = None) -> dict:
    user = user_from_header(authorization)
    if user is None:
        raise HTTPException(status_code=401, detail="Connectez-vous pour continuer.")
    if role is not None and user["role"] != role:
        detail = (
            "Cette fonctionnalité est réservée aux candidats."
            if role == "candidate"
            else "Cet espace est réservé à l’administration."
        )
        raise HTTPException(status_code=403, detail=detail)
    return user


class CandidateDetails(BaseModel, extra="forbid"):
    role: Literal["candidate"] = "candidate"
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]


class CandidateCreate(CandidateDetails):
    password: str = Field(max_length=256)


@app.get("/auth/session")
def read_session(authorization: str | None = Header(default=None)):
    return _require_user(authorization)


@app.get("/api/admin/candidates")
def admin_candidates(authorization: str | None = Header(default=None)):
    _require_user(authorization, "admin")
    return list_candidates()


@app.post("/api/admin/candidates", status_code=201)
def admin_create_candidate(payload: CandidateCreate, authorization: str | None = Header(default=None)):
    _require_user(authorization, "admin")
    try:
        return save_candidate(**payload.model_dump())
    except AccountError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc


@app.put("/api/admin/candidates/{user_id}")
def admin_edit_candidate(user_id: int, payload: CandidateDetails, authorization: str | None = Header(default=None)):
    _require_user(authorization, "admin")
    try:
        candidate = save_candidate(user_id=user_id, **payload.model_dump())
    except AccountError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidat introuvable.")
    return candidate


@app.delete("/api/admin/candidates/{user_id}", status_code=204)
def admin_delete_candidate(user_id: int, authorization: str | None = Header(default=None)):
    _require_user(authorization, "admin")
    if not delete_candidate(user_id):
        raise HTTPException(status_code=404, detail="Candidat introuvable.")


def _remember_cv(cv: dict, authorization: str | None) -> None:
    app.state.last_cv = cv
    user_id = _member_id(authorization)
    if user_id:
        save_cv(user_id, cv)


@app.post("/rag/chat")
def assistant_chat(body: AssistantBody, authorization: str | None = Header(default=None)):
    user_id = _require_user(authorization, "candidate")["id"]
    reply = conversational_reply(body.question)
    if reply:
        return {"answer": reply, "sources": []}
    engine = getattr(app.state, "engine", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Les données de SkillGraph sont en cours de chargement.")

    skills = []
    recommendations = {}
    if profile_requested(body.question):
        skills = [skill[:100] for skill in member_profile(user_id)["skills"][:60]]
        cv = latest_cv(user_id)
        if cv:
            recommendations = rank_cv(cv, engine, top_occupations=3, top_jobs=3)
    try:
        return answer_question(engine, body.question, body.previous_questions, skills, recommendations)
    except AssistantError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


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


class RescoredOffer(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    company: str = Field(default="", max_length=500)
    location: str = Field(default="", max_length=500)
    url: str = Field(default="", max_length=2000)
    description: str = Field(default="", max_length=20000)
    salary: str = Field(default="", max_length=200)
    published: str = Field(default="", max_length=100)
    workplace: str = Field(default="", max_length=100)
    contract: str = Field(default="", max_length=100)


class RescorePayload(BaseModel):
    jobs: list[RescoredOffer] = Field(max_length=200)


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
        "occupation_ranker": getattr(getattr(engine, "recommender", None), "name", "legacy"),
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
    """Métiers : CV à part s'il existe, sinon profil. Offres : toujours le CV du profil."""
    engine = getattr(app.state, "engine", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Le classement n'est pas encore chargé.")
    user_id = _member_id(authorization)
    outside = external_cv(user_id) if user_id else None
    profile_cv = latest_cv(user_id) if user_id else None
    if profile_cv is None and user_id is None:
        profile_cv = getattr(app.state, "last_cv", None)
    occupations_cv = outside or profile_cv
    if not occupations_cv:
        return {"ready": False, "occupations": [], "jobs": []}
    top_occupations = min(max(top_occupations, 1), 20)
    top_jobs = min(max(top_jobs, 1), 20)
    cache_key = (
        f"{user_id}:{getattr(getattr(engine, 'recommender', None), 'name', 'legacy')}|"
        f"occ:{_cv_stamp(occupations_cv)}|jobs:{_cv_stamp(profile_cv)}|"
        f"{int(outside is not None)}:{top_occupations}:{top_jobs}"
    )
    cached = _CV_RESULT_CACHE.get(cache_key)
    if cached is not None:
        return cached
    jobs = []
    if profile_cv:
        jobs = [public_offer(item) for item in engine.match_jobs(profile_cv, top_jobs=top_jobs)]
    result = {
        "profile": profile_from_cv(occupations_cv),
        "occupations": occupation_results(engine, occupations_cv, top_occupations),
        "jobs": jobs,
        "ready": True,
        "cv": {
            "filename": occupations_cv.get("filename") or "",
            "external": outside is not None,
            "offers_from": "profile",
        },
    }
    _CV_RESULT_CACHE[cache_key] = result
    if len(_CV_RESULT_CACHE) > 16:
        _CV_RESULT_CACHE.pop(next(iter(_CV_RESULT_CACHE)), None)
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
    schedule_catalog_refresh("dépôt CV profil")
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
    jobs = engine.match_jobs(cv, top_jobs=limit)
    return [public_offer(item) for item in jobs if item.get("source") != "jeu_de_test"]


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
def member_offer_results(top_jobs: int = 30, authorization: str | None = Header(default=None), all_jobs: bool = False):
    engine = getattr(app.state, "engine", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Le classement n'est pas encore chargé.")
    user_id = _member_id(authorization)
    if not user_id:
        raise HTTPException(status_code=401, detail="Connectez-vous pour voir les offres.")
    # Les offres du catalogue suivent uniquement le CV du profil.
    cv = latest_cv(user_id)
    if all_jobs:
        catalog = engine.match_jobs(cv, top_jobs=len(engine.jobs), candidate_cap=None) if cv else engine.jobs
        return {
            "ready": bool(cv),
            "jobs": [public_offer(job) for job in catalog if job.get("source") not in {"jeu_de_test", "exemple"}],
        }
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
    cache_key = f"{page.get('url') or ''}|{page.get('title') or ''}|{len(description)}|{hash(description)}"
    analyzed = _PAGE_SKILL_CACHE.get(cache_key)
    if analyzed is None:
        analyzed = engine.nlp.analyze_job_text(page["title"], description)
        _PAGE_SKILL_CACHE[cache_key] = analyzed
        if len(_PAGE_SKILL_CACHE) > 400:
            _PAGE_SKILL_CACHE.pop(next(iter(_PAGE_SKILL_CACHE)), None)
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
    result = public_offer(scored)
    # Annonce déjà affichée (recalcul avec un autre CV) : on garde ses informations, seul le score change.
    for key in ("published", "workplace", "contract"):
        if page.get(key):
            result[key] = page[key]
    return result


def _cv_stamp(cv: dict | None) -> str:
    """Deux documents de même longueur ne doivent pas partager leur classement."""
    if not cv:
        return ""
    payload = json.dumps(cv, sort_keys=True, default=str, ensure_ascii=False).encode()
    return f"{cv.get('filename') or ''}:{hashlib.sha256(payload).hexdigest()}"


def _offers_cv_state(user_id: int) -> dict:
    """CV du profil (base des offres), CV à part (métiers seulement), empreinte pour rescore des offres."""
    outside = external_cv(user_id)
    own = latest_cv(user_id)
    return {
        "profile": {"filename": own["filename"], "stamp": _cv_stamp(own)} if own else None,
        "external": {"filename": outside["filename"], "stamp": _cv_stamp(outside)} if outside else None,
        # Rescore / scraping : uniquement le CV du profil.
        "active_stamp": _cv_stamp(own),
    }


def _member_for_cv(authorization: str | None) -> int:
    user_id = _member_id(authorization)
    if not user_id:
        raise HTTPException(status_code=401, detail="Connectez-vous pour gérer vos CV.")
    return user_id


@app.get("/offers/cv-source")
def offers_cv_source(authorization: str | None = Header(default=None)):
    return _offers_cv_state(_member_for_cv(authorization))


@app.post("/offers/external-cv")
async def upload_offers_cv(file: UploadFile = File(...), authorization: str | None = Header(default=None)):
    """CV déposé dans la page des offres : sert au match et au scraping, sans toucher au profil."""
    user_id = _member_for_cv(authorization)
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
    finally:
        tmp_path.unlink(missing_ok=True)
    if not cv or not (cv.get("full_text") or "").strip():
        raise HTTPException(status_code=422, detail="Aucun texte lisible dans ce CV.")

    cv["filename"] = file.filename or cv.get("filename") or "cv"
    init_db()
    save_external_cv(user_id, cv)  # volontairement pas _remember_cv : le profil ne change pas
    schedule_catalog_refresh("dépôt CV à part")
    return _offers_cv_state(user_id)


@app.delete("/offers/external-cv")
def empty_offers_cv(authorization: str | None = Header(default=None)):
    """Vide ce CV : le match et le scraping reviennent sur le CV du profil."""
    user_id = _member_for_cv(authorization)
    clear_external_cv(user_id)
    schedule_catalog_refresh("retour au CV du profil")
    return _offers_cv_state(user_id)


def _catalog_scores_for(engine: MatchingEngine, cv: dict) -> list[float]:
    """Scores du catalogue pour un CV, mis en cache le temps de plusieurs imports."""
    stamp = _cv_stamp(cv)
    catalog = _CATALOG_SCORE_CACHE.get(stamp)
    if catalog is None:
        catalog = sorted(
            item["score"]
            for item in engine.match_jobs(cv, top_jobs=max(len(engine.jobs), 1), candidate_cap=None)
        )
        _CATALOG_SCORE_CACHE[stamp] = catalog
        if len(_CATALOG_SCORE_CACHE) > 8:
            oldest = next(iter(_CATALOG_SCORE_CACHE))
            if oldest != stamp:
                _CATALOG_SCORE_CACHE.pop(oldest, None)
    return catalog


_sites_changed = threading.Event()


@app.get("/offers/preferences")
def get_offer_preferences(authorization: str | None = Header(default=None)):
    user_id = _require_user(authorization, "candidate")["id"]
    with connect() as conn, conn.cursor() as cur:
        return workspace.preferences(cur, user_id)


@app.put("/offers/preferences")
def set_offer_preferences(payload: workspace.Preferences, authorization: str | None = Header(default=None)):
    user_id = _require_user(authorization, "candidate")["id"]
    if payload.sites and payload.days and not latest_cv(user_id):
        raise HTTPException(400, "Dépose un CV pour activer les mises à jour automatiques.")
    with connect() as conn, conn.cursor() as cur:
        workspace.save_preferences(cur, user_id, payload)
        result = workspace.preferences(cur, user_id)
    _sites_changed.set()
    return result


@app.post("/offers/refresh", status_code=202)
def refresh_offers(authorization: str | None = Header(default=None)):
    user_id = _require_user(authorization, "candidate")["id"]
    if not latest_cv(user_id):
        raise HTTPException(400, "Dépose un CV avant de lancer la collecte.")
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE weekly_sites SET manual_refresh = TRUE WHERE user_id = %s", (user_id,))
        count = cur.rowcount
    _sites_changed.set()
    return {"count": count}


@app.get("/offers/favorites")
def favorite_offers(authorization: str | None = Header(default=None)):
    user_id = _require_user(authorization, "candidate")["id"]
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id, offer FROM favorite_offers WHERE user_id = %s ORDER BY id DESC", (user_id,))
        return [{"id": key, "offer": offer} for key, offer in cur.fetchall()]


@app.post("/offers/favorites")
def favorite_offer(payload: workspace.Favorite, authorization: str | None = Header(default=None)):
    user_id = _require_user(authorization, "candidate")["id"]
    with connect() as conn, conn.cursor() as cur:
        return workspace.save_favorite(cur, user_id, payload)


@app.delete("/offers/favorites/{favorite_id}", status_code=204)
def remove_favorite(favorite_id: int, authorization: str | None = Header(default=None)):
    user_id = _require_user(authorization, "candidate")["id"]
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM favorite_offers WHERE user_id = %s AND id = %s", (user_id, favorite_id))


class SiteFrequency(BaseModel):
    days: Literal[1, 7]


class FollowSite(ImportedLink):
    days: Literal[1, 7] = 7


@app.get("/offers/weekly")
def weekly_sites(authorization: str | None = Header(default=None)):
    user_id = _require_user(authorization, "candidate")["id"]
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id, url, jobs, updated_at, due, failed, days,
                              manual_refresh OR (automatic AND due <= NOW()) FROM weekly_sites
                       WHERE user_id = %s ORDER BY id DESC""", (user_id,))
        return [dict(zip(("id", "url", "jobs", "updated", "due", "failed", "days", "pending"), row)) for row in cur.fetchall()]


@app.post("/offers/weekly")
def follow_site(payload: FollowSite, authorization: str | None = Header(default=None)):
    user_id = _require_user(authorization, "candidate")["id"]
    if not latest_cv(user_id):
        raise HTTPException(400, "Dépose d’abord ton CV pour recevoir des offres.")
    try:
        url = normalize_url(payload.url)
        check_public(url)
    except OfferImportError as exc:
        raise HTTPException(422, str(exc)) from exc
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (user_id,))
        cur.execute("SELECT count(*) FROM weekly_sites WHERE user_id = %s", (user_id,))
        if cur.fetchone()[0] >= 8:
            raise HTTPException(400, "Tu peux suivre jusqu’à huit sites.")
        cur.execute("""INSERT INTO weekly_sites(user_id, url, days) VALUES (%s, %s, %s)
                       ON CONFLICT DO NOTHING""", (user_id, url, payload.days))
        if not cur.rowcount:
            raise HTTPException(409, "Tu suis déjà ce site.")
    _sites_changed.set()
    return {"url": url}


@app.patch("/offers/weekly/{site_id}", status_code=204)
def change_frequency(site_id: int, payload: SiteFrequency, authorization: str | None = Header(default=None)):
    user_id = _require_user(authorization, "candidate")["id"]
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE weekly_sites SET days = %s,
                       due = CASE WHEN due <= NOW() OR failed OR updated_at IS NULL THEN due
                                  ELSE updated_at + %s * INTERVAL '1 day' END
                       WHERE id = %s AND user_id = %s""", (payload.days, payload.days, site_id, user_id))
        if not cur.rowcount:
            raise HTTPException(404, "Site introuvable.")
    _sites_changed.set()


@app.post("/offers/weekly/{site_id}/refresh", status_code=202)
def refresh_site(site_id: int, authorization: str | None = Header(default=None)):
    user_id = _require_user(authorization, "candidate")["id"]
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE weekly_sites SET manual_refresh = TRUE WHERE id = %s AND user_id = %s", (site_id, user_id))
        if not cur.rowcount:
            raise HTTPException(404, "Site introuvable.")
    _sites_changed.set()
    return {"pending": True}


@app.delete("/offers/weekly/{site_id}", status_code=204)
def unfollow_site(site_id: int, authorization: str | None = Header(default=None)):
    user_id = _require_user(authorization, "candidate")["id"]
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM weekly_sites WHERE id = %s AND user_id = %s", (site_id, user_id))


def _refresh_due_site():
    # Réserver une source sans garder la transaction ouverte pendant la collecte.
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE weekly_sites SET reserved_until = NOW() + INTERVAL '1 hour'
                       WHERE id = (SELECT id FROM weekly_sites WHERE (manual_refresh OR (automatic AND due <= NOW()))
                                   AND (reserved_until IS NULL OR reserved_until <= NOW())
                                   ORDER BY due LIMIT 1 FOR UPDATE SKIP LOCKED)
                       RETURNING id, user_id, url""")
        site = cur.fetchone()
    if not site:
        return False
    site_id, user_id, url = site
    try:
        cv = latest_cv(user_id)
        if not cv:
            raise ValueError("CV indisponible")
        jobs = [score_scraped_page(app.state.engine, cv, page) for page in read_site(url)["pages"]]
        jobs.sort(key=lambda job: job.get("score") or 0, reverse=True)
        data = json.dumps(jobs)
    except Exception:
        logging.exception("Échec de la collecte du site %s", site_id)
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""UPDATE weekly_sites SET reserved_until = NULL, manual_refresh = FALSE, failed = TRUE, due = NOW() + INTERVAL '1 day'
                           WHERE id = %s""", (site_id,))
    else:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""UPDATE weekly_sites SET reserved_until = NULL, manual_refresh = FALSE, failed = FALSE, jobs = %s, updated_at = NOW(),
                           due = NOW() + days * INTERVAL '1 day' WHERE id = %s""", (data, site_id))
    return True


def _weekly_loop(stop):
    while not stop.is_set():
        try:
            if _refresh_due_site():
                continue
        except Exception:
            logging.exception("Suivi des sites indisponible")
        _sites_changed.wait(15)
        _sites_changed.clear()


@app.post("/offers/import")
def import_offers_from_site(payload: ImportedLink, authorization: str | None = Header(default=None)):
    """Lit un site puis envoie chaque annonce notée en NDJSON (cartes affichables au fur et à mesure)."""
    user_id = _require_user(authorization, "candidate")["id"]
    engine = getattr(app.state, "engine", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Le classement n'est pas encore chargé.")
    cv = latest_cv(user_id)
    if not cv:
        raise HTTPException(status_code=400, detail="Dépose d'abord un CV sur ton profil.")
    try:
        result = read_site(payload.url)
    except OfferImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    def events():
        catalog = _catalog_scores_for(engine, cv)
        median = round(catalog[len(catalog) // 2], 4) if catalog else None
        yield (
            json.dumps(
                {
                    "type": "meta",
                    "site": result["site"],
                    "found": result["links_found"],
                    "method": result["method"],
                    "catalog_median": median,
                },
                ensure_ascii=False,
            )
            + "\n"
        )
        count = 0
        for page in result["pages"]:
            job = score_scraped_page(engine, cv, page)
            job["percentile"] = percentile_rank(catalog, job["score"] or 0.0)
            count += 1
            yield json.dumps({"type": "job", "job": job}, ensure_ascii=False) + "\n"
        yield json.dumps({"type": "done", "count": count}, ensure_ascii=False) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson")


@app.post("/offers/rescore")
def rescore_imported_offers(payload: RescorePayload, authorization: str | None = Header(default=None)):
    """Recalcule les annonces déjà importées avec le CV du profil, sans relire les sites."""
    user_id = _require_user(authorization, "candidate")["id"]
    engine = getattr(app.state, "engine", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Le classement n'est pas encore chargé.")
    cv = latest_cv(user_id)
    if not cv:
        raise HTTPException(status_code=400, detail="Dépose d'abord un CV sur ton profil.")
    pages = [
        {
            "title": item.title,
            "company": item.company,
            "location": item.location,
            "url": item.url,
            "description": item.description,
            "salary": item.salary,
            "posted_date": "",
            "job_type": "",
            "remote": None,
            "published": item.published,
            "workplace": item.workplace,
            "contract": item.contract,
        }
        for item in payload.jobs
    ]
    jobs, median = rank_pages(engine, cv, pages) if pages else ([], None)
    return {"catalog_median": median, "jobs": jobs}


def rank_pages(engine: MatchingEngine, cv: dict, pages: list[dict]) -> tuple[list[dict], float | None]:
    """Note les annonces importées, les situe par rapport au catalogue (même CV), et les trie."""
    catalog = _catalog_scores_for(engine, cv)
    jobs = [score_scraped_page(engine, cv, page) for page in pages]
    for job in jobs:
        job["percentile"] = percentile_rank(catalog, job["score"] or 0.0)
    jobs.sort(key=lambda job: job["score"] or 0, reverse=True)
    median = round(catalog[len(catalog) // 2], 4) if catalog else None
    return jobs, median


def percentile_rank(sorted_scores: list[float], value: float) -> int:
    """Pourcentage des offres du catalogue notées en dessous de `value` (0 à 100)."""
    if not sorted_scores:
        return 0
    return round(100 * bisect_left(sorted_scores, value) / len(sorted_scores))


@app.post("/offers/paste")
def score_pasted_offer(payload: PastedOffer, authorization: str | None = Header(default=None)):
    """Évalue une annonce dont le texte a été collé, avec le CV du membre connecté.

    Renvoie la même note et la même position par rapport au catalogue que les annonces scrapées.
    """
    engine = getattr(app.state, "engine", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Le classement n'est pas encore chargé.")
    user_id = _member_id(authorization)
    cv = latest_cv(user_id) if user_id else getattr(app.state, "last_cv", None)
    if not cv:
        raise HTTPException(status_code=400, detail="Dépose d'abord un CV sur ton profil.")

    page = {
        "title": payload.title.strip(),
        "company": payload.company.strip(),
        "location": payload.location.strip(),
        "url": "",
        "description": payload.description.strip()[:6000],
        "posted_date": "",
        "job_type": "",
        "remote": None,
        "salary": "",
    }
    jobs, _ = rank_pages(engine, cv, [page])
    return jobs[0]

