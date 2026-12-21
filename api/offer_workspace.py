"""Préférences et favoris privés. Les tâches de collecte restent dans weekly_sites."""

import hashlib
import json
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, StringConstraints

SOURCES = {
    "https://afterdata.teamtailor.com/jobs": "AfterData",
    "https://emploi.fhf.fr/": "Emploi FHF",
    "https://www.hellowork.com/fr-fr/emploi/recherche.html": "HelloWork",
    "https://fr.jooble.org/": "Jooble France",
    "https://fr.linkedin.com/jobs/": "LinkedIn France",
    "https://ma.linkedin.com/jobs/": "LinkedIn Maroc",
    "https://job.lookahr.com/#/17dzbc4mlkufx": "LookaHR · BROME",
    "https://maremploi.com/": "Maremploi",
    "https://jobs.smartrecruiters.com/": "SmartRecruiters",
    "https://www.stagiaires.ma/stage-emploi-maroc": "Stagiaires.ma",
    "https://jobs.trustedadvisors-group.com/jobs": "Trusted Advisors",
}

Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
Site = Annotated[str, StringConstraints(max_length=2000)]
Link = Annotated[str, StringConstraints(pattern=r"^https?://[^\s]+$", max_length=4096)]


class Preferences(BaseModel, extra="forbid"):
    sites: list[Site] = Field(max_length=8)
    previous_sites: list[Site] = Field(max_length=8)
    locations: list[Label] = Field(max_length=12)
    contracts: list[Label] = Field(max_length=16)
    workplaces: list[Label] = Field(max_length=8)
    days: Literal[0, 1, 7]


def preferences(cur, user_id):
    cur.execute("SELECT settings FROM offer_preferences WHERE user_id = %s", (user_id,))
    saved = cur.fetchone()
    cur.execute(
        "SELECT url, days, automatic FROM weekly_sites WHERE user_id = %s ORDER BY id",
        (user_id,),
    )
    rows = cur.fetchall()
    settings = (
        saved[0] if saved else dict(locations=[], contracts=[], workplaces=[], days=0)
    )
    if rows:
        settings["days"] = rows[0][1] if rows[0][2] else 0
    return dict(**settings, sites=[row[0] for row in rows], sources=SOURCES)


def save_preferences(cur, user_id, payload):
    # Verrou commun avec POST /offers/weekly pour appliquer la limite par compte.
    cur.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (user_id,))
    cur.execute(
        "SELECT url FROM weekly_sites WHERE user_id = %s FOR UPDATE", (user_id,)
    )
    previous = {row[0] for row in cur.fetchall()}
    requested = set(payload.sites)
    if previous != set(payload.previous_sites):
        raise HTTPException(
            409, "Les sites ont changé dans une autre fenêtre. Recharge la page."
        )
    if len(requested) != len(payload.sites) or requested - previous - SOURCES.keys():
        raise HTTPException(422, "Choisis des sites différents dans la liste.")
    settings = payload.model_dump(exclude={"sites", "previous_sites"})
    cur.execute(
        """INSERT INTO offer_preferences(user_id, settings) VALUES (%s, %s)
                   ON CONFLICT (user_id) DO UPDATE SET settings = EXCLUDED.settings""",
        (user_id, json.dumps(settings)),
    )
    for url in previous - requested:
        cur.execute(
            "DELETE FROM weekly_sites WHERE user_id = %s AND url = %s", (user_id, url)
        )
    # Conserver les annonces et les réservations des sites déjà suivis.
    for url in payload.sites:
        cur.execute(
            """INSERT INTO weekly_sites(user_id, url, days, automatic) VALUES (%s, %s, %s, %s)
                       ON CONFLICT (user_id, url) DO UPDATE SET
                       days = EXCLUDED.days, automatic = EXCLUDED.automatic,
                       due = CASE WHEN weekly_sites.updated_at IS NULL OR weekly_sites.failed
                                  OR weekly_sites.days = EXCLUDED.days THEN weekly_sites.due
                                  ELSE weekly_sites.updated_at + EXCLUDED.days * INTERVAL '1 day' END""",
            (user_id, url, payload.days or 7, bool(payload.days)),
        )


class Favorite(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    company: str = Field(max_length=500)
    place: str = Field(max_length=500)
    workplace: str = Field(default="", max_length=100)
    contract: str = Field(default="", max_length=100)
    published: str = Field(default="", max_length=100)
    salary: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=20000)
    match: int | None = Field(default=None, ge=0, le=100)
    skills: list[Label] = Field(default_factory=list, max_length=100)
    url: Link | Literal[""] = ""
    sources: list[Link] = Field(default_factory=list, max_length=100)


def save_favorite(cur, user_id, payload):
    identity = payload.url or json.dumps(
        [payload.title, payload.company, payload.place, payload.description]
    )
    key = hashlib.sha256(identity.encode()).hexdigest()
    cur.execute(
        """INSERT INTO favorite_offers(user_id, identity_key, offer) VALUES (%s, %s, %s)
                   ON CONFLICT (user_id, identity_key) DO UPDATE SET offer = EXCLUDED.offer
                   RETURNING id, offer""",
        (user_id, key, payload.model_dump_json()),
    )
    fid, offer = cur.fetchone()
    return {"id": fid, "offer": offer}
