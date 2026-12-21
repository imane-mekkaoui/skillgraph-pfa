"""Comptes et CV déposés, dans PostgreSQL."""

from __future__ import annotations

import hashlib
import json
import os
import secrets

import psycopg2
from psycopg2.errors import UniqueViolation
from psycopg2.extras import RealDictCursor


class AccountError(Exception):
    def __init__(self, message: str) -> None:
        self.message = message


def connect():
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "skillgraph"),
        user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "postgres"),
        connect_timeout=5,
    )


def init_db() -> None:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    profile_json TEXT NOT NULL DEFAULT '{}',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                ALTER TABLE users ADD COLUMN IF NOT EXISTS role TEXT NOT NULL DEFAULT 'candidate';
                DO $migration$
                BEGIN
                    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'users'::regclass
                                   AND conname = 'users_account_role_check') THEN
                        ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
                        ALTER TABLE users ALTER COLUMN role SET DEFAULT 'candidate';
                        UPDATE users SET role = 'candidate' WHERE role IN ('candidate_basic', 'candidate_advanced');
                        ALTER TABLE users ADD CONSTRAINT users_account_role_check CHECK (role IN ('candidate', 'admin'));
                    END IF;
                END $migration$;
                CREATE TABLE IF NOT EXISTS weekly_sites (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    url TEXT NOT NULL,
                    jobs JSONB NOT NULL DEFAULT '[]',
                    updated_at TIMESTAMPTZ,
                    due TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    failed BOOLEAN NOT NULL DEFAULT FALSE,
                    UNIQUE(user_id, url)
                );
                ALTER TABLE weekly_sites ADD COLUMN IF NOT EXISTS days INTEGER NOT NULL DEFAULT 7
                    CHECK (days IN (1, 7));
                ALTER TABLE weekly_sites ADD COLUMN IF NOT EXISTS reserved_until TIMESTAMPTZ;
                ALTER TABLE weekly_sites ADD COLUMN IF NOT EXISTS automatic BOOLEAN NOT NULL DEFAULT TRUE;
                ALTER TABLE weekly_sites ADD COLUMN IF NOT EXISTS manual_refresh BOOLEAN NOT NULL DEFAULT FALSE;
                CREATE TABLE IF NOT EXISTS offer_preferences (
                    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                    settings JSONB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS favorite_offers (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    identity_key TEXT NOT NULL,
                    offer JSONB NOT NULL,
                    UNIQUE(user_id, identity_key)
                );
                CREATE TABLE IF NOT EXISTS member_cvs (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    filename TEXT,
                    full_text TEXT NOT NULL,
                    skills_json TEXT NOT NULL DEFAULT '[]',
                    onet_skills_json TEXT NOT NULL DEFAULT '[]',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS external_cvs (
                    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                    filename TEXT,
                    full_text TEXT NOT NULL,
                    skills_json TEXT NOT NULL DEFAULT '[]',
                    onet_skills_json TEXT NOT NULL DEFAULT '[]',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS pending_cvs (
                    id TEXT PRIMARY KEY,
                    filename TEXT,
                    full_text TEXT NOT NULL,
                    skills_json TEXT NOT NULL DEFAULT '[]',
                    onet_skills_json TEXT NOT NULL DEFAULT '[]',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS scrape_conditions (
                    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                    keywords TEXT NOT NULL DEFAULT '',
                    location TEXT NOT NULL DEFAULT '',
                    remote TEXT NOT NULL DEFAULT 'indifferent',
                    contract TEXT NOT NULL DEFAULT 'indifferent',
                    jobs_json TEXT NOT NULL DEFAULT '[]',
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                ALTER TABLE scrape_conditions ADD COLUMN IF NOT EXISTS contract TEXT NOT NULL DEFAULT 'indifferent';
                """
            )
        conn.commit()


def _hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"{salt.hex()}${digest.hex()}"


def _password_ok(password: str, stored: str) -> bool:
    salt_hex, _digest = stored.split("$", 1)
    return secrets.compare_digest(_hash_password(password, bytes.fromhex(salt_hex)), stored)


def password_problem(password: str) -> str:
    if len(password) < 8 or not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        return "Le mot de passe doit contenir 8 caractères, une lettre et un chiffre."
    return ""


def _public_user(row: dict, token: str) -> dict:
    return {"name": row["name"], "email": row["email"], "role": row["role"], "token": token}


def create_admin(name: str, email: str, password: str) -> None:
    name = name.strip()
    email = email.strip().lower()
    if not name or not email:
        raise AccountError("Le nom et l'e-mail sont nécessaires.")
    problem = password_problem(password)
    if problem:
        raise AccountError(problem)
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO users (name, email, password_hash, role)
            VALUES (%s, %s, %s, 'admin') ON CONFLICT (email) DO NOTHING
            """,
            (name, email, _hash_password(password)),
        )
        if not cur.rowcount:
            raise AccountError("Cet e-mail est déjà utilisé. Choisissez une adresse dédiée à l'administration.")


def list_candidates() -> list[dict]:
    with connect() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT id, name, email, role FROM users
            WHERE role = 'candidate'
            ORDER BY lower(name), id
            """
        )
        return cur.fetchall()


def save_candidate(name: str, email: str, role: str, *, user_id: int | None = None,
                   password: str | None = None) -> dict | None:
    if role != "candidate":
        raise AccountError("Rôle candidat invalide.")
    email = email.strip().lower()
    profile = json.dumps({"name": name, "email": email})
    try:
        with connect() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            if user_id is None:
                problem = password_problem(password or "")
                if problem:
                    raise AccountError(problem)
                cur.execute(
                    """INSERT INTO users (name, email, role, profile_json, password_hash)
                       VALUES (%s, %s, %s, %s, %s) RETURNING id, name, email, role""",
                    (name, email, role, profile, _hash_password(password)),
                )
            else:
                cur.execute(
                    """UPDATE users SET name = %s, email = %s, role = %s,
                       profile_json = (profile_json::jsonb || %s::jsonb)::text
                       WHERE id = %s AND role = 'candidate'
                       RETURNING id, name, email, role""",
                    (name, email, role, profile, user_id),
                )
            return cur.fetchone()
    except UniqueViolation as exc:
        raise AccountError("Cet e-mail est déjà utilisé.") from exc


def delete_candidate(user_id: int) -> bool:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "DELETE FROM users WHERE id = %s AND role = 'candidate'",
            (user_id,),
        )
        return cur.rowcount == 1


def register(
    name: str,
    email: str,
    password: str,
    profile: dict | None = None,
    cv: dict | None = None,
    deposit_id: str | None = None,
) -> dict:
    clean_name = (name or "").strip()
    clean_email = (email or "").strip().lower()
    if not clean_name or not clean_email:
        raise AccountError("Le nom et l'e-mail sont nécessaires.")
    problem = password_problem(password or "")
    if problem:
        raise AccountError(problem)
    with connect() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT id, name, email, password_hash, role FROM users WHERE email = %s",
                (clean_email,),
            )
            existing = cur.fetchone()
            if existing:
                if existing["role"] == "admin":
                    raise AccountError("Cet e-mail est déjà inscrit. Utilisez la page de connexion.")
                if not _password_ok(password, existing["password_hash"]):
                    raise AccountError("Cet e-mail est déjà inscrit. Connectez-vous avec le mot de passe de ce compte.")
                cur.execute("UPDATE users SET name = %s WHERE id = %s", (clean_name, existing["id"]))
                user = {**existing, "name": clean_name}
                token = secrets.token_urlsafe(32)
                cur.execute("INSERT INTO sessions (token, user_id) VALUES (%s, %s)", (token, user["id"]))
                stored = _claim_cv(cur, user["id"], cv, deposit_id)
                conn.commit()
                if stored:
                    refresh_profile_from_cv(user["id"])
                return _public_user(user, token)
            cur.execute(
                """
                INSERT INTO users (name, email, password_hash, profile_json)
                VALUES (%s, %s, %s, %s)
                RETURNING id, name, email, role
                """,
                (clean_name, clean_email, _hash_password(password), json.dumps(profile or {}, ensure_ascii=False)),
            )
            user = cur.fetchone()
            token = secrets.token_urlsafe(32)
            cur.execute("INSERT INTO sessions (token, user_id) VALUES (%s, %s)", (token, user["id"]))
            stored = _claim_cv(cur, user["id"], cv, deposit_id)
        conn.commit()
    if stored:
        refresh_profile_from_cv(user["id"])
    return _public_user(user, token)


def login(email: str, password: str, deposit_id: str | None = None) -> dict:
    clean_email = (email or "").strip().lower()
    with connect() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT id, name, email, password_hash, role FROM users WHERE email = %s", (clean_email,))
            user = cur.fetchone()
            if user is None or not _password_ok(password or "", user["password_hash"]):
                raise AccountError("E-mail ou mot de passe incorrect.")
            token = secrets.token_urlsafe(32)
            cur.execute("INSERT INTO sessions (token, user_id) VALUES (%s, %s)", (token, user["id"]))
            stored = user["role"] != "admin" and _claim_cv(cur, user["id"], None, deposit_id)
        conn.commit()
    if stored:
        refresh_profile_from_cv(user["id"])
    return _public_user(user, token)


def user_from_header(authorization: str | None) -> dict | None:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    if not token:
        return None
    with connect() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT users.id, users.name, users.email, users.role
                FROM sessions JOIN users ON users.id = sessions.user_id WHERE sessions.token = %s
                """,
                (token,),
            )
            return cur.fetchone()


def user_id_from_header(authorization: str | None) -> int | None:
    user = user_from_header(authorization)
    return user["id"] if user and user["role"] != "admin" else None


def hold_cv(cv: dict) -> str:
    """Garde le fichier déposé jusqu'à l'inscription ou la connexion."""
    deposit_id = secrets.token_urlsafe(24)
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pending_cvs (id, filename, full_text, skills_json, onet_skills_json)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    deposit_id,
                    cv.get("filename") or "",
                    cv.get("full_text") or "",
                    json.dumps(cv.get("skills") or [], ensure_ascii=False),
                    json.dumps(cv.get("onet_skills") or [], ensure_ascii=False),
                ),
            )
        conn.commit()
    return deposit_id


def _claim_cv(cur, user_id: int, cv: dict | None, deposit_id: str | None) -> None:
    """Enregistre le fichier déposé. Le formulaire seul ne devient jamais un CV."""
    chosen = None
    if deposit_id:
        cur.execute(
            """
            SELECT filename, full_text, skills_json, onet_skills_json
            FROM pending_cvs
            WHERE id = %s
            """,
            (deposit_id,),
        )
        row = cur.fetchone()
        if row:
            chosen = {
                "filename": row["filename"] if isinstance(row, dict) else row[0],
                "full_text": row["full_text"] if isinstance(row, dict) else row[1],
                "skills": json.loads((row["skills_json"] if isinstance(row, dict) else row[2]) or "[]"),
                "onet_skills": json.loads((row["onet_skills_json"] if isinstance(row, dict) else row[3]) or "[]"),
            }
            cur.execute("DELETE FROM pending_cvs WHERE id = %s", (deposit_id,))
    if chosen is None and cv and (cv.get("full_text") or "").strip():
        chosen = cv
    if chosen and (chosen.get("full_text") or "").strip():
        _insert_cv(cur, user_id, chosen)
        return True
    return False


def _insert_cv(cur, user_id: int, cv: dict) -> None:
    cur.execute(
        """
        INSERT INTO member_cvs (user_id, filename, full_text, skills_json, onet_skills_json)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (
            user_id,
            cv.get("filename") or "",
            cv.get("full_text") or "",
            json.dumps(cv.get("skills") or [], ensure_ascii=False),
            json.dumps(cv.get("onet_skills") or [], ensure_ascii=False),
        ),
    )


def save_cv(user_id: int, cv: dict) -> None:
    if not (cv.get("full_text") or "").strip():
        return
    with connect() as conn:
        with conn.cursor() as cur:
            _insert_cv(cur, user_id, cv)
        conn.commit()
    refresh_profile_from_cv(user_id)


def latest_cv(user_id: int) -> dict | None:
    with connect() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT filename, full_text, skills_json, onet_skills_json
                FROM member_cvs
                WHERE user_id = %s
                  AND coalesce(filename, '') <> 'profil.txt'
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (user_id,),
            )
            row = cur.fetchone()
            if row is None:
                return None
            cur.execute("SELECT email FROM users WHERE id = %s", (user_id,))
            email_row = cur.fetchone()
    return {
        "filename": row["filename"] or "",
        "full_text": row["full_text"] or "",
        "skills": json.loads(row["skills_json"] or "[]"),
        "onet_skills": json.loads(row["onet_skills_json"] or "[]"),
        "email": (email_row or {}).get("email") or "",
        "phone": "",
    }


def save_external_cv(user_id: int, cv: dict) -> None:
    """CV déposé dans la page des offres : un seul par compte, il remplace le précédent.

    Il n'est jamais écrit dans `member_cvs` : le profil et le CV du profil ne bougent pas.
    """
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO external_cvs (user_id, filename, full_text, skills_json, onet_skills_json)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (user_id) DO UPDATE SET
                    filename = EXCLUDED.filename,
                    full_text = EXCLUDED.full_text,
                    skills_json = EXCLUDED.skills_json,
                    onet_skills_json = EXCLUDED.onet_skills_json,
                    created_at = NOW()
                """,
                (
                    user_id,
                    cv.get("filename") or "",
                    cv.get("full_text") or "",
                    json.dumps(cv.get("skills") or [], ensure_ascii=False),
                    json.dumps(cv.get("onet_skills") or [], ensure_ascii=False),
                ),
            )
        conn.commit()


def external_cv(user_id: int) -> dict | None:
    """CV déposé dans la page des offres, ou None s'il est vide."""
    with connect() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT filename, full_text, skills_json, onet_skills_json FROM external_cvs WHERE user_id = %s",
                (user_id,),
            )
            row = cur.fetchone()
    if row is None or not (row["full_text"] or "").strip():
        return None
    return {
        "filename": row["filename"] or "",
        "full_text": row["full_text"] or "",
        "skills": json.loads(row["skills_json"] or "[]"),
        "onet_skills": json.loads(row["onet_skills_json"] or "[]"),
        "email": "",
        "phone": "",
    }


def clear_external_cv(user_id: int) -> None:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM external_cvs WHERE user_id = %s", (user_id,))
        conn.commit()


def active_cv(user_id: int) -> dict | None:
    """CV des offres et du scraping : le CV déposé dans la page des offres s'il y en a un, sinon le CV du profil."""
    return external_cv(user_id) or latest_cv(user_id)


def _profile_document(user_id: int) -> dict:
    with connect() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT name, profile_json FROM users WHERE id = %s", (user_id,))
            user = cur.fetchone()
    if user is None:
        return {}
    try:
        saved = json.loads(user["profile_json"] or "{}")
    except json.JSONDecodeError:
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    saved.setdefault("name", user["name"] or "")
    return saved


def _write_profile(user_id: int, profile: dict) -> None:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET name = %s, profile_json = %s WHERE id = %s",
                (profile.get("name") or "", json.dumps(profile, ensure_ascii=False), user_id),
            )
        conn.commit()


def refresh_profile_from_cv(user_id: int) -> None:
    """Reprend les champs affichés depuis le fichier déposé, pas depuis le formulaire."""
    from cv_processing.profile_fields import (
        build_profile,
        detect_education,
        detect_experiences,
        detect_headline,
        detect_location,
        detect_phone,
    )

    cv = latest_cv(user_id)
    if cv is None:
        return
    previous = _profile_document(user_id)
    built = build_profile(cv, previous.get("photo") or "")
    text = cv.get("full_text") or ""
    profile = {
        "source": "cv",
        "edited": False,
        "name": built.get("name") or previous.get("name") or "",
        "headline": detect_headline(text),
        "location": detect_location(text),
        "about": built.get("about") or "",
        "skills": built.get("skills") or [],
        "photo": previous.get("photo") or built.get("photo") or "",
        "experiences": detect_experiences(text),
        "education": detect_education(text),
        "phone": detect_phone(text) or previous.get("phone") or "",
        "cv_filename": cv.get("filename") or "",
    }
    _write_profile(user_id, profile)


def _account_email(user_id: int) -> str:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT email FROM users WHERE id = %s", (user_id,))
            row = cur.fetchone()
    return (row[0] if row else "") or ""


def member_profile(user_id: int) -> dict:
    saved = _profile_document(user_id)
    if saved.get("source") != "cv":
        refresh_profile_from_cv(user_id)
        saved = _profile_document(user_id)
    phone = saved.get("phone") or ""
    if not phone:
        cv = latest_cv(user_id)
        phone = detect_phone_from_cv(cv)
        if phone:
            saved["phone"] = phone
            _write_profile(user_id, saved)
    return {
        "name": saved.get("name") or "",
        "headline": saved.get("headline") or "",
        "location": saved.get("location") or "",
        "about": saved.get("about") or "",
        "email": _account_email(user_id),
        "phone": phone,
        "skills": [skill for skill in (saved.get("skills") or []) if skill],
        "photo": saved.get("photo") or "",
        "experiences": saved.get("experiences") or [],
        "education": saved.get("education") or [],
        "cv_filename": saved.get("cv_filename") or "",
    }


def detect_phone_from_cv(cv: dict | None) -> str:
    from cv_processing.profile_fields import detect_phone

    if not cv:
        return ""
    return detect_phone(cv.get("full_text") or "")


def update_member_profile(user_id: int, fields: dict) -> dict:
    saved = _profile_document(user_id)
    if saved.get("source") != "cv":
        refresh_profile_from_cv(user_id)
        saved = _profile_document(user_id)
    for key in ("name", "headline", "location", "about", "photo", "phone"):
        if key in fields and fields[key] is not None:
            saved[key] = str(fields[key]).strip()
    new_email = str(fields.get("email") or "").strip().lower()
    if new_email:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM users WHERE email = %s AND id <> %s", (new_email, user_id))
                if cur.fetchone():
                    raise AccountError("Cet e-mail est déjà utilisé.")
                cur.execute("UPDATE users SET email = %s WHERE id = %s", (new_email, user_id))
            conn.commit()
    new_password = str(fields.get("password") or "")
    if new_password:
        problem = password_problem(new_password)
        if problem:
            raise AccountError(problem)
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE users SET password_hash = %s WHERE id = %s", (_hash_password(new_password), user_id))
            conn.commit()
    if isinstance(fields.get("skills"), list):
        saved["skills"] = [str(skill).strip() for skill in fields["skills"] if str(skill).strip()]
    for key in ("experiences", "education"):
        if isinstance(fields.get(key), list):
            cleaned = []
            for item in fields[key]:
                if not isinstance(item, dict):
                    continue
                title = str(item.get("title") or "").strip()
                organization = str(item.get("organization") or "").strip()
                period = str(item.get("period") or "").strip()
                if title or organization or period:
                    cleaned.append({"title": title, "organization": organization, "period": period})
            saved[key] = cleaned
    saved["source"] = "cv"
    saved["edited"] = True
    _write_profile(user_id, saved)
    return member_profile(user_id)


CONTRACTS = {"indifferent", "CDI", "CDD", "Stage", "Freelance", "Temps plein", "Temps partiel", "Alternance"}


def _mode(value: str) -> str:
    cleaned = {"oui": "télétravail", "non": "sur site"}.get(value or "", value or "indifferent")
    return cleaned if cleaned in {"indifferent", "télétravail", "hybride", "sur site"} else "indifferent"


def scrape_conditions(user_id: int) -> dict:
    with connect() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT keywords, location, remote, contract, jobs_json FROM scrape_conditions WHERE user_id = %s",
                (user_id,),
            )
            row = cur.fetchone()
    if row is None:
        return {"keywords": "", "location": "", "remote": "indifferent", "contract": "indifferent", "jobs": []}
    try:
        jobs = json.loads(row["jobs_json"] or "[]")
    except json.JSONDecodeError:
        jobs = []
    contract = row.get("contract") or "indifferent"
    return {
        "keywords": row["keywords"] or "",
        "location": row["location"] or "",
        "remote": _mode(row["remote"] or "indifferent"),
        "contract": contract if contract in CONTRACTS else "indifferent",
        "jobs": jobs if isinstance(jobs, list) else [],
    }


def save_scrape_conditions(
    user_id: int,
    keywords: str,
    location: str,
    remote: str,
    jobs: list | None = None,
    contract: str = "indifferent",
) -> dict:
    clean_remote = _mode(remote)
    clean_contract = contract if contract in CONTRACTS else "indifferent"
    current = scrape_conditions(user_id)
    stored_jobs = current["jobs"] if jobs is None else jobs
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO scrape_conditions (user_id, keywords, location, remote, contract, jobs_json, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (user_id) DO UPDATE
                SET keywords = EXCLUDED.keywords,
                    location = EXCLUDED.location,
                    remote = EXCLUDED.remote,
                    contract = EXCLUDED.contract,
                    jobs_json = EXCLUDED.jobs_json,
                    updated_at = NOW()
                """,
                (
                    user_id,
                    (keywords or "").strip(),
                    (location or "").strip(),
                    clean_remote,
                    clean_contract,
                    json.dumps(stored_jobs, ensure_ascii=False),
                ),
            )
        conn.commit()
    return scrape_conditions(user_id)
