import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { CareerCard } from "../components/CareerCard";
import { JobCard, type JobOffer } from "../components/JobCard";
import { MemberNav } from "../components/MemberNav";
import {
  NO_FILTERS,
  OfferFilters,
  distinctSites,
  distinctValues,
  filtersAreActive,
  matchesFilters,
  type OfferFilterState,
} from "../components/OfferFilters";
import { authHeaders } from "../auth";
import { SearchBar } from "../components/SearchBar";

type ApiJob = {
  title: string;
  company: string;
  location: string;
  url?: string;
  logo?: string;
  published?: string;
  workplace?: string;
  contract?: string;
  salary?: string;
  description?: string;
  score: number | null;
  percentile?: number;
  common_skills?: string[];
};

type OfferPayload = {
  ready?: boolean;
  jobs?: ApiJob[];
  detail?: string;
  location?: string;
  remote?: string;
  contract?: string;
};

function percent(score: number | null) {
  return Math.round(Math.min(1, Math.max(0, Number(score) || 0)) * 100);
}

function toOffer(job: ApiJob): JobOffer {
  const company = job.company || "Entreprise non indiquée";
  return {
    title: job.title,
    company,
    place: job.location || "Lieu non indiqué",
    workplace: job.workplace || "",
    contract: job.contract || "",
    published: job.published || "",
    salary: job.salary || "",
    description: job.description || "",
    match: percent(job.score),
    skills: job.common_skills || [],
    mark: company.slice(0, 1).toUpperCase(),
    color: "bg-brand text-white",
    url: job.url || "",
    logo: job.logo || "",
  };
}

function Shell({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="min-h-screen bg-[#fbfaff]">
      <MemberNav />
      <main className="mx-auto max-w-6xl px-5 py-10">
        <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
        <div className="mt-6">{children}</div>
      </main>
    </div>
  );
}

const IMPORTED_KEY = "jobmatch-imported-offers";

// CV du profil, et CV déposé dans cette page : s'il existe, il sert au match et au scraping à la place du profil.
type OffersCv = {
  profile: { filename: string; stamp?: string } | null;
  external: { filename: string; stamp?: string } | null;
  active_stamp?: string;
};

// Avec quel CV les annonces importées ont été notées (pour les recalculer si le CV actif a changé).
const SCORED_WITH_KEY = "jobmatch-imported-scored-with";
const SOURCES_KEY = "jobmatch-imported-sources";
const CV_CHANGED_EVENT = "jobmatch-cv-changed";

function cvSignature(state: OffersCv): string {
  if (state.active_stamp) {
    return state.active_stamp;
  }
  if (state.external) {
    return `externe:${state.external.stamp || state.external.filename}`;
  }
  return `profil:${state.profile?.stamp || state.profile?.filename || ""}`;
}
// Une annonce importée en dessous de ce pourcentage du catalogue (pour ton CV) est « éloignée ».
const FAR_BELOW_PERCENT = 50;

function savedImports(): ApiJob[] {
  try {
    const saved = JSON.parse(localStorage.getItem(IMPORTED_KEY) || "[]");
    return Array.isArray(saved) ? (saved as ApiJob[]) : [];
  } catch {
    return [];
  }
}

function savedSources(): string[] {
  try {
    const saved = JSON.parse(localStorage.getItem(SOURCES_KEY) || "[]");
    return Array.isArray(saved) ? saved.filter((item): item is string => typeof item === "string" && item.length > 0) : [];
  } catch {
    return [];
  }
}

function rememberSource(url: string) {
  const next = [url, ...savedSources().filter((item) => item !== url)].slice(0, 8);
  localStorage.setItem(SOURCES_KEY, JSON.stringify(next));
}

function upsertJob(list: ApiJob[], job: ApiJob): ApiJob[] {
  const url = job.url || "";
  const without = url ? list.filter((item) => item.url !== url) : list;
  return [job, ...without].sort((a, b) => (b.score || 0) - (a.score || 0));
}

type ImportMeta = { site?: string; method?: string; found?: number };

async function readImportStream(
  response: Response,
  onMeta: (meta: ImportMeta) => void,
  onJob: (job: ApiJob) => void,
): Promise<number> {
  if (!response.body) {
    throw new Error("Réponse de scraping vide.");
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let count = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    let newline = buffer.indexOf("\n");
    while (newline >= 0) {
      const line = buffer.slice(0, newline).trim();
      buffer = buffer.slice(newline + 1);
      newline = buffer.indexOf("\n");
      if (!line) {
        continue;
      }
      const event = JSON.parse(line) as {
        type?: string;
        site?: string;
        method?: string;
        found?: number;
        job?: ApiJob;
        count?: number;
        detail?: string;
      };
      if (event.type === "meta") {
        onMeta({ site: event.site, method: event.method, found: event.found });
      } else if (event.type === "job" && event.job) {
        count += 1;
        onJob(event.job);
      } else if (event.type === "done") {
        return event.count ?? count;
      }
    }
  }
  return count;
}

export function OffersPage() {
  const [offers, setOffers] = useState<ApiJob[]>([]);
  const [ready, setReady] = useState(false);
  const [link, setLink] = useState("");
  const [cvState, setCvState] = useState<OffersCv | null>(null);
  const [importing, setImporting] = useState(false);
  const [importError, setImportError] = useState("");
  const [importNote, setImportNote] = useState("");
  const [imported, setImported] = useState<ApiJob[]>(savedImports);
  const [showFar, setShowFar] = useState(false);
  const closeImports = imported.filter((job) => (job.percentile ?? 100) >= FAR_BELOW_PERCENT);
  const farImports = imported.filter((job) => (job.percentile ?? 100) < FAR_BELOW_PERCENT);
  const [filters, setFilters] = useState<OfferFilterState>(NO_FILTERS);
  const pool = showFar ? imported : closeImports;
  const visibleImports = pool.filter((job) => matchesFilters(job, filters));
  const visibleOffers = offers.filter((job) => matchesFilters(job, filters));
  const everything = [...offers, ...imported];
  const totalOffers = offers.length + pool.length;
  const shownOffers = visibleOffers.length + visibleImports.length;

  function keepImports(next: ApiJob[] | ((prev: ApiJob[]) => ApiJob[])) {
    setImported((prev) => {
      const resolved = typeof next === "function" ? next(prev) : next;
      localStorage.setItem(IMPORTED_KEY, JSON.stringify(resolved));
      return resolved;
    });
  }

  async function streamSite(url: string, onProgress?: (count: number, meta: ImportMeta) => void) {
    const response = await fetch("/offers/import", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ url }),
    });
    if (!response.ok) {
      const payload = (await response.json().catch(() => ({}))) as { detail?: string };
      throw new Error(payload.detail || "Ce site n'a pas pu être lu.");
    }
    let meta: ImportMeta = {};
    let seen = 0;
    await readImportStream(
      response,
      (nextMeta) => {
        meta = nextMeta;
        onProgress?.(seen, meta);
      },
      (job) => {
        seen += 1;
        keepImports((prev) => upsertJob(prev, job));
        onProgress?.(seen, meta);
      },
    );
    return { meta, count: seen };
  }

  async function importLink(event: FormEvent) {
    event.preventDefault();
    const url = link.trim();
    if (!url || importing) {
      return;
    }
    setImporting(true);
    setImportError("");
    setImportNote("Lecture du site…");
    try {
      const { meta, count } = await streamSite(url, (seen, current) => {
        const site = current.site || "ce site";
        setImportNote(
          seen === 0
            ? `Site lu (${site}) : notation des annonces…`
            : `${seen} annonce${seen > 1 ? "s" : ""} affichée${seen > 1 ? "s" : ""} depuis ${site}…`,
        );
      });
      rememberSource(url);
      if (cvState) {
        localStorage.setItem(SCORED_WITH_KEY, cvSignature(cvState));
      }
      const plural = count > 1 ? "s" : "";
      const via = meta.method ? ` (${meta.method})` : "";
      setImportNote(`${count} annonce${plural} trouvée${plural} sur ${meta.site || "ce site"}${via}.`);
      setLink("");
    } catch (error) {
      setImportError(error instanceof Error ? error.message : "Ce site n'a pas pu être lu.");
    } finally {
      setImporting(false);
    }
  }

  function loadOffers() {
    fetch("/offers/results?top_jobs=30", { headers: authHeaders() })
      .then((response) => response.json())
      .then((payload: OfferPayload) => {
        setReady(Boolean(payload.ready));
        setOffers(payload.jobs || []);
      })
      .catch(() => setReady(false));
  }

  // Les annonces déjà importées gardent leur texte : seuls leurs scores sont recalculés avec le CV actuel.
  async function rescoreImports(signature: string) {
    if (imported.length === 0) {
      return;
    }
    const response = await fetch("/offers/rescore", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({
        jobs: imported.map((job) => ({
          title: job.title,
          company: job.company || "",
          location: job.location || "",
          url: job.url || "",
          description: job.description || "",
          salary: job.salary || "",
          published: job.published || "",
          workplace: job.workplace || "",
          contract: job.contract || "",
        })),
      }),
    });
    const payload = (await response.json().catch(() => ({}))) as { jobs?: ApiJob[]; detail?: string };
    if (!response.ok) {
      throw new Error(payload.detail || "Les annonces importées n'ont pas pu être recalculées.");
    }
    keepImports(payload.jobs || []);
    localStorage.setItem(SCORED_WITH_KEY, signature);
    setImportNote("Les annonces importées ont été recalculées avec le CV actuel.");
  }

  // Relit les sites mémorisés : chaque carte s'affiche dès qu'elle est notée.
  async function rescrapeSources(signature?: string) {
    const sources = savedSources();
    if (sources.length === 0 || importing) {
      return;
    }
    setImporting(true);
    setImportError("");
    let total = 0;
    let failures = 0;
    for (let index = 0; index < sources.length; index += 1) {
      const url = sources[index];
      const label = `Site ${index + 1}/${sources.length}`;
      setImportNote(`${label} : lecture…`);
      try {
        const { count } = await streamSite(url, (seen, meta) => {
          const site = meta.site || "site";
          setImportNote(
            seen === 0
              ? `${label} (${site}) : notation…`
              : `${label} : ${seen} carte${seen > 1 ? "s" : ""} affichée${seen > 1 ? "s" : ""}…`,
          );
        });
        total += count;
      } catch {
        failures += 1;
      }
    }
    if (signature) {
      localStorage.setItem(SCORED_WITH_KEY, signature);
    } else if (cvState) {
      localStorage.setItem(SCORED_WITH_KEY, cvSignature(cvState));
    }
    if (total > 0) {
      const failNote = failures > 0 ? ` (${failures} site${failures > 1 ? "s" : ""} en échec)` : "";
      setImportNote(`${total} annonce${total > 1 ? "s" : ""} mise${total > 1 ? "s" : ""} à jour${failNote}.`);
    } else {
      setImportError("Aucun site n'a pu être relu.");
    }
    setImporting(false);
  }

  function refreshCvSource() {
    return fetch("/offers/cv-source", { headers: authHeaders() })
      .then((response) => (response.ok ? response.json() : null))
      .then((payload: OffersCv | null) => setCvState(payload))
      .catch(() => setCvState(null));
  }

  // Nouveau CV : scores tout de suite, puis re-scrape avec cartes au fur et à mesure.
  useEffect(() => {
    if (!cvState) {
      return;
    }
    const signature = cvSignature(cvState);
    if (localStorage.getItem(SCORED_WITH_KEY) === signature) {
      return;
    }
    const sources = savedSources();
    if (imported.length === 0 && sources.length === 0) {
      localStorage.setItem(SCORED_WITH_KEY, signature);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        if (imported.length > 0) {
          setImportNote("Nouveau CV : recalcul des scores…");
          await rescoreImports(signature);
        }
        if (cancelled || sources.length === 0) {
          return;
        }
        await rescrapeSources(signature);
      } catch (error) {
        if (!cancelled) {
          setImportError(error instanceof Error ? error.message : "Adaptation du CV impossible.");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [cvState]);

  // Au montage, au retour sur la page, ou après un dépôt de CV ailleurs : tout se recalcule.
  useEffect(() => {
    function refresh() {
      refreshCvSource();
      loadOffers();
    }
    refresh();
    window.addEventListener(CV_CHANGED_EVENT, refresh);
    window.addEventListener("focus", refresh);
    return () => {
      window.removeEventListener(CV_CHANGED_EVENT, refresh);
      window.removeEventListener("focus", refresh);
    };
  }, []);

  return (
    <Shell title="Mes offres">
      <form
        onSubmit={importLink}
        className="mb-6 rounded-2xl border border-slate-100 bg-white p-4 shadow-[0_8px_24px_rgba(55,35,110,0.04)]"
      >
        <label htmlFor="offer-link" className="text-sm font-semibold">
          Scraper un site d'offres
        </label>
        <p className="mt-1 text-xs text-slate-500">
          Colle le lien d'un site ou d'une page de résultats : les annonces trouvées sont lues une par une puis
          comparées à ton CV. Lecture directe, puis navigateur Playwright et Firecrawl si le site est trop dynamique
          ou bloque : cela peut prendre quelques minutes.
        </p>
        <div className="mt-3 flex flex-col gap-2 sm:flex-row">
          <input
            id="offer-link"
            type="url"
            value={link}
            onChange={(event) => setLink(event.target.value)}
            placeholder="https://..."
            required
            className="min-w-0 flex-1 rounded-xl border border-slate-200 px-4 py-2.5 text-sm outline-none focus:border-brand"
          />
          <button
            type="submit"
            disabled={importing}
            className="rounded-full bg-brand px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-60"
          >
            {importing ? "Scraping en cours..." : "Scraper"}
          </button>
        </div>
        {importing ? (
          <p className="mt-2 text-xs text-slate-500">
            Si le site demande une connexion, une fenêtre de navigateur s'ouvre : connecte-toi toi-même, puis le
            scraping continue tout seul (5 minutes maximum).
          </p>
        ) : null}
        {savedSources().length > 0 ? (
          <button
            type="button"
            disabled={importing}
            onClick={() => rescrapeSources().catch((error: Error) => setImportError(error.message))}
            className="mt-3 text-xs font-semibold text-brand hover:underline disabled:opacity-60"
          >
            Relire les {savedSources().length} site{savedSources().length > 1 ? "s" : ""} déjà scrapé
            {savedSources().length > 1 ? "s" : ""}
          </button>
        ) : null}
        {importNote ? <p className="mt-2 text-sm text-emerald-700">{importNote}</p> : null}
        {importError ? (
          <p role="alert" className="mt-2 text-sm text-red-600">
            {importError}
          </p>
        ) : null}
      </form>
      {everything.length > 0 ? (
        <OfferFilters
          value={filters}
          onChange={setFilters}
          contracts={distinctValues(everything, "contract")}
          workplaces={distinctValues(everything, "workplace")}
          sites={distinctSites(everything)}
          shown={shownOffers}
          total={totalOffers}
        />
      ) : null}
      {imported.length > 0 ? (
        <section className="mb-8">
          <div className="mb-3 flex items-center justify-between gap-3">
            <h2 className="text-lg font-semibold">
              Annonces du site ({closeImports.length}
              {farImports.length > 0 && !showFar ? ` sur ${imported.length}` : ""})
            </h2>
            <button
              type="button"
              className="text-xs text-slate-400 hover:text-red-600"
              onClick={() => {
                keepImports([]);
                setImportNote("");
              }}
            >
              Tout effacer
            </button>
          </div>
          {farImports.length > 0 ? (
            <button
              type="button"
              className="mb-3 text-xs font-semibold text-brand hover:underline"
              onClick={() => setShowFar((value) => !value)}
            >
              {showFar
                ? "Masquer les annonces éloignées de ton CV"
                : `Afficher les ${farImports.length} annonce${farImports.length > 1 ? "s" : ""} éloignée${farImports.length > 1 ? "s" : ""} de ton CV`}
            </button>
          ) : null}
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {visibleImports.map((offer) => (
              <div key={`import-${offer.url || offer.title}`}>
                <JobCard offer={toOffer(offer)} />
                {offer.percentile !== undefined ? (
                  <p className="mt-1 text-xs text-slate-500">
                    Meilleure que {offer.percentile} % des offres du catalogue pour ton CV
                  </p>
                ) : null}                <button
                  type="button"
                  className="mt-1 text-xs text-slate-400 hover:text-red-600"
                  onClick={() => keepImports(imported.filter((item) => item !== offer))}
                >
                  Retirer cette annonce
                </button>
              </div>
            ))}
          </div>
        </section>
      ) : null}
      {!ready ? <p className="text-sm text-slate-500">Dépose un CV pour classer les offres.</p> : null}
      {ready && offers.length === 0 ? <p className="text-sm text-slate-500">Aucune offre pour le moment.</p> : null}
      {everything.length > 0 && shownOffers === 0 && filtersAreActive(filters) ? (
        <p className="mb-4 text-sm text-slate-500">
          Aucune offre ne correspond à ces filtres. Assouplis-les ou réinitialise-les.
        </p>
      ) : null}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {visibleOffers.map((offer) => (
          <JobCard key={`${offer.url || offer.title}-${offer.company}`} offer={toOffer(offer)} />
        ))}
      </div>
    </Shell>
  );
}

type ApiOccupation = {
  title: string;
  score: number | null;
  common_skills?: string[];
  missing_skills?: string[];
};

export function FavoritesPage() {
  const [occupations, setOccupations] = useState<ApiOccupation[]>([]);
  const [ready, setReady] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [applied, setApplied] = useState("");
  const [usedCv, setUsedCv] = useState<{ filename: string; external: boolean } | null>(null);

  useEffect(() => {
    setLoading(true);
    setError("");
    fetch("/cv/results?top_occupations=20&top_jobs=1", { headers: authHeaders() })
      .then(async (response) => {
        const payload = await response.json();
        if (!response.ok) {
          throw new Error(payload.detail || "Le classement des métiers n'est pas disponible.");
        }
        setReady(Boolean(payload.ready));
        setOccupations(payload.occupations || []);
        setUsedCv(payload.cv || null);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const needle = applied.trim().toLowerCase();
  const visible = useMemo(
    () => occupations.filter((item) => !needle || item.title.toLowerCase().includes(needle)),
    [occupations, needle],
  );

  return (
    <Shell title="Métiers qui me matchent">
      <p className="mb-4 text-sm text-slate-500">
        Classement des métiers O*NET selon ton CV
        {usedCv?.filename ? (
          <>
            {" "}
            (<strong>{usedCv.filename}</strong>
            {usedCv.external ? ", CV à part" : ", CV du profil"})
          </>
        ) : null}
        .
      </p>
      <SearchBar value={query} onChange={setQuery} onSearch={() => setApplied(query)} />
      {loading ? <p className="mt-4 text-sm font-medium text-brand">Classement en cours…</p> : null}
      {error ? (
        <p role="alert" className="mt-4 text-sm text-red-600">
          {error}
        </p>
      ) : null}
      {!loading && !ready && !error ? (
        <p className="mt-4 text-sm text-slate-500">Dépose un CV sur ton profil pour voir les métiers compatibles.</p>
      ) : null}
      <div className="mt-6 grid gap-4 md:grid-cols-2">
        {loading
          ? [0, 1, 2, 3].map((slot) => (
              <div key={`occ-skel-${slot}`} className="h-28 animate-pulse rounded-2xl bg-white/80 shadow-[0_8px_24px_rgba(55,35,110,0.04)]" />
            ))
          : visible.map((career) => (
              <div key={career.title} className="space-y-2">
                <CareerCard title={career.title} match={percent(career.score)} />
                {(career.common_skills?.length || career.missing_skills?.length) ? (
                  <div className="px-1 text-xs text-slate-500">
                    {career.common_skills && career.common_skills.length > 0 ? (
                      <p>
                        <span className="font-semibold text-emerald-700">En commun :</span>{" "}
                        {career.common_skills.slice(0, 6).join(", ")}
                      </p>
                    ) : null}
                    {career.missing_skills && career.missing_skills.length > 0 ? (
                      <p className="mt-1">
                        <span className="font-semibold text-amber-700">À renforcer :</span>{" "}
                        {career.missing_skills.slice(0, 6).join(", ")}
                      </p>
                    ) : null}
                  </div>
                ) : null}
              </div>
            ))}
      </div>
      {!loading && ready && visible.length === 0 ? (
        <p className="mt-4 text-sm text-slate-500">Aucun métier pour cette recherche.</p>
      ) : null}
    </Shell>
  );
}
