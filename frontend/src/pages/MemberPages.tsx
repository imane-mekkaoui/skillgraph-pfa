import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { CareerCard } from "../components/CareerCard";
import { Link, useSearchParams } from "react-router-dom";
import { Plus, RefreshCw, SlidersHorizontal } from "lucide-react";
import { groupJobs, offerSite, percent, savedOffersBySite, toOffer, urlKey, type ApiJob } from "../offers";
import { useFavorites } from "../components/Favorites";
import { PreferencesDialog, type Preferences, type WeeklySite } from "../components/PreferencesDialog";
import { JobCard } from "../components/JobCard";
import { MemberNav } from "../components/MemberNav";
import {
  NO_FILTERS,
  OfferFilters,
  distinctSites,
  distinctValues,
  matchesFilters,
  type OfferFilterState,
} from "../components/OfferFilters";
import { authHeaders, currentSession } from "../auth";
import { SearchBar } from "../components/SearchBar";

function Shell({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="min-h-screen bg-[#fbfaff]">
      <MemberNav />
      <main className="mx-auto max-w-6xl px-4 py-5 sm:px-5 sm:py-10">
        <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
        <div className="mt-3 sm:mt-6">{children}</div>
      </main>
    </div>
  );
}

function accountKey(key: string) {
  return key + ":" + currentSession()?.email;
}

const IMPORTED_KEY = "jobmatch-imported-offers";

const SCORED_WITH_KEY = "jobmatch-imported-scored-with";
const CV_CHANGED_EVENT = "jobmatch-cv-changed";

function savedImports(): ApiJob[] {
  try {
    const saved = JSON.parse(localStorage.getItem(accountKey(IMPORTED_KEY)) || "[]");
    return Array.isArray(saved) ? (saved as ApiJob[]) : [];
  } catch {
    return [];
  }
}

function upsertJob(list: ApiJob[], job: ApiJob): ApiJob[] {
  const url = urlKey(job.url);
  const without = url ? list.filter(item => urlKey(item.url) !== url) : list;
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

function defaults(prefs: Preferences | null): OfferFilterState {
  if (!prefs) return NO_FILTERS;
  return {
    ...NO_FILTERS,
    sites: [...new Set(prefs.sites.map(offerSite).filter(Boolean))],
    contracts: prefs.contracts,
    workplaces: prefs.workplaces,
    place: prefs.locations.join(", "),
  };
}

async function request<T>(path: string, method = "GET"): Promise<T> {
  const response = await fetch("/offers/" + path, { method, headers: authHeaders() });
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Service indisponible.");
  return data;
}

const pageSize = 18;
const grid = "grid gap-4 md:grid-cols-2 xl:grid-cols-3";
const action = "inline-flex items-center justify-center gap-2 rounded-full border border-brand/20 bg-white px-4 py-2.5 text-sm font-semibold text-brand hover:bg-brand/5 disabled:opacity-60";

export function OffersPage() {
  const [offers, setOffers] = useState<ApiJob[]>([]);
  const [ready, setReady] = useState(false);
  const [link, setLink] = useState("");
  const [stamp, setStamp] = useState("");
  const lastStamp = useRef<string | undefined>(undefined);
  const [params] = useSearchParams();
  const [prefsLoading, setPrefsLoading] = useState(true);
  const [importing, setImporting] = useState(false);
  const [importError, setImportError] = useState("");
  const [importNote, setImportNote] = useState("");
  const [imported, setImported] = useState<ApiJob[]>(savedImports);
  const importsKey = useRef(accountKey(IMPORTED_KEY)).current;
  const [prefs, setPrefs] = useState<Preferences | null>(null);
  const [weekly, setWeekly] = useState<WeeklySite[]>([]);
  const [editing, setEditing] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [personal, setPersonal] = useState(params.get("vue") !== "toutes");
  const [onlyImports, setOnlyImports] = useState(false);
  const [filters, setFilters] = useState<OfferFilterState>(NO_FILTERS);
  const [limit, setLimit] = useState(pageSize);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [prefsError, setPrefsError] = useState("");
  const [weeklyError, setWeeklyError] = useState("");
  const [weeklyVersion, setWeeklyVersion] = useState(0);
  const [notice, setNotice] = useState("");
  const pending = weekly.some(site => site.pending);

  function selectView(forYou: boolean, preferences = prefs) {
    setPersonal(forYou);
    setOnlyImports(false);
    setFilters(forYou ? defaults(preferences) : NO_FILTERS);
    setLimit(pageSize);
  }

  const all = useMemo(() => {
    const collected = weekly.flatMap(site => site.jobs.map(job => ({ ...job, origins: [site.url] })));
    const merged = groupJobs([...offers, ...collected, ...imported]);
    return ready ? merged : merged.map(job => ({ ...job, score: null, common_skills: [] }));
  }, [offers, weekly, imported, ready]);
  const importsByUrl = useMemo(() => new Set(imported.map(job => urlKey(job.url)).filter(Boolean)), [imported]);
  const { sections, savedCount, visible } = useMemo(() => {
    const matches = all.filter(job => (!onlyImports || job.sources?.some(url => importsByUrl.has(urlKey(url))))
      && (!personal || !ready || (job.percentile ?? 100) >= 50) && matchesFilters(job, filters));
    const failed = onlyImports ? [] : weekly.filter(site => site.failed && !site.pending
      && (!filters.sites.length || filters.sites.includes(offerSite(site.url))));
    const { sections, remaining, savedCount } = savedOffersBySite(matches, failed.map(site => site.url), personal);
    return { sections, savedCount, visible: personal && ready ? remaining.slice(0, 30) : remaining };
  }, [all, filters, personal, ready, onlyImports, importsByUrl, weekly]);

  useEffect(() => {
    try {
      localStorage.setItem(importsKey, JSON.stringify(imported));
    } catch {
      setImportError("Stockage local plein. Les derniers imports ne seront pas conservés après fermeture.");
    }
  }, [importsKey, imported]);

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
        setImported((prev) => upsertJob(prev, job));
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
      if (count) {
        selectView(false);
        setOnlyImports(true);
        if (stamp) localStorage.setItem(accountKey(SCORED_WITH_KEY), stamp);
      }
      const plural = count > 1 ? "s" : "";
      setImportNote(count + " annonce" + plural + " trouvée" + plural + " sur " + (meta.site || "ce site") + ".");
      setLink("");
    } catch (error) {
      setImportError(error instanceof Error ? error.message : "Ce site n'a pas pu être lu.");
    } finally {
      setImporting(false);
    }
  }

  async function loadOffers() {
    setError("");
    try {
      const data = await request<{ ready: boolean; jobs: ApiJob[] }>("results?all_jobs=true");
      setReady(data.ready);
      setOffers(data.jobs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Catalogue indisponible.");
    } finally {
      setLoading(false);
    }
  }

  function checkCv() {
    request<{ active_stamp?: string }>("cv-source")
      .then(cv => {
        const next = cv?.active_stamp || "";
        if (lastStamp.current !== undefined && lastStamp.current !== next) void loadOffers();
        lastStamp.current = next;
        setStamp(next);
      })
      .catch(() => setImportError("Impossible de vérifier le CV utilisé pour les imports."));
  }

  useEffect(() => {
    void loadOffers();
    checkCv();
    request<Preferences>("preferences").then(data => {
      setPrefs(data);
      if (personal) setFilters(defaults(data));
    }).catch(() => setPrefsError("Préférences indisponibles. Recharge la page pour réessayer."))
      .finally(() => setPrefsLoading(false));
    window.addEventListener("focus", checkCv);
    window.addEventListener(CV_CHANGED_EVENT, checkCv);
    return () => {
      window.removeEventListener("focus", checkCv);
      window.removeEventListener(CV_CHANGED_EVENT, checkCv);
    };
  }, []);

  useEffect(() => {
    let active = true;
    let timer: number;
    async function update() {
      let delay = 300000;
      try {
        const rows = await request<WeeklySite[]>("weekly");
        if (!active) return;
        setWeekly(rows);
        setWeeklyError("");
        if (rows.some(site => site.pending)) delay = 3000;
      } catch {
        if (active) setWeeklyError("Suivi des sites indisponible. Nouvelle tentative dans 30 secondes.");
        delay = 30000;
      }
      if (active) timer = window.setTimeout(update, delay);
    }
    void update();
    return () => { active = false; window.clearTimeout(timer); };
  }, [weeklyVersion]);

  async function refresh() {
    setRefreshing(true);
    setNotice("");
    const catalog = loadOffers();
    try {
      if (prefs?.sites.length) {
        await request("refresh", "POST");
        setWeeklyVersion(value => value + 1);
      }
      await catalog;
      setNotice(prefs?.sites.length ? "Mise à jour des sites demandée." : "Catalogue rechargé.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Actualisation impossible.");
    } finally {
      await catalog;
      setRefreshing(false);
    }
  }

  // Les annonces déjà importées gardent leur texte : seuls leurs scores sont recalculés avec le CV actuel.
  async function rescoreImports(signature: string) {
    if (imported.length === 0) {
      return;
    }
    const rescored: ApiJob[] = [];
    for (let offset = 0; offset < imported.length; offset += 200) {
      const response = await fetch("/offers/rescore", {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({
          jobs: imported.slice(offset, offset + 200).map((job) => ({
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
      rescored.push(...(payload.jobs || []));
    }
    setImported(rescored);
    localStorage.setItem(accountKey(SCORED_WITH_KEY), signature);
    setImportNote("Les annonces importées ont été recalculées avec le CV actuel.");
  }

  useEffect(() => {
    if (!stamp || localStorage.getItem(accountKey(SCORED_WITH_KEY)) === stamp) return;
    if (!imported.length) {
      localStorage.setItem(accountKey(SCORED_WITH_KEY), stamp);
      return;
    }
    setImporting(true);
    rescoreImports(stamp).catch(() => setImportError("Recalcul des annonces impossible."))
      .finally(() => setImporting(false));
  }, [stamp]);

  function removeImports(next: ApiJob[]) {
    setImported(next);
    if (!next.length) {
      setOnlyImports(false);
      setImportNote("");
      localStorage.removeItem(accountKey("jobmatch-imported-sources"));
    }
  }

  return (
    <Shell title="Mes offres">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-4 text-sm font-semibold">
          {["Pour vous", "Toutes les offres"].map((name, index) =>
            <button key={name} disabled={prefsLoading} aria-pressed={personal === (index === 0)} onClick={() => selectView(index === 0)}
              className={personal === (index === 0) ? "border-b-2 border-brand py-2 text-brand" : "py-2 text-slate-500"}>{name}</button>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button className={action} disabled={!prefs} onClick={() => setEditing(true)}><SlidersHorizontal size={16} />Mes préférences</button>
          <button aria-label="Actualiser mes offres" title="Actualiser mes offres" className={action} disabled={prefsLoading || pending || refreshing || loading} onClick={refresh}>
            <RefreshCw size={16} className={pending || refreshing ? "animate-spin" : ""} />
            <span className="hidden sm:inline">{pending || refreshing ? "Actualisation…" : "Actualiser mes offres"}</span>
          </button>
          <button aria-label="Analyser une offre" className="inline-flex items-center gap-1 py-2 text-sm font-semibold text-brand" aria-expanded={analyzing}
            onClick={() => setAnalyzing(!analyzing)}><Plus size={16} />Analyser<span className="hidden sm:inline"> une offre</span></button>
        </div>
      </div>
      {editing && prefs && <PreferencesDialog initial={prefs} weekly={weekly} close={() => setEditing(false)} onSave={data => {
        setPrefs(data);
        selectView(true, data);
        setEditing(false);
        setWeekly(rows => rows.filter(row => data.sites.includes(row.url)));
        setWeeklyVersion(value => value + 1);
        setNotice(data.sites.length && !data.days ? "Préférences enregistrées. Utilise « Actualiser mes offres » pour lancer une collecte." : "Préférences enregistrées.");
      }} />}
      {analyzing && (
        <form onSubmit={importLink} className="mb-4 rounded-2xl border border-slate-100 bg-white p-4 text-sm">
          <label htmlFor="offer-link">Lien d’une annonce ou d’une page d’offres à comparer à ton CV. Cet import reste sur cet appareil.</label>
          <div className="mt-3 flex flex-wrap gap-2">
            <input id="offer-link" type="url" value={link} required placeholder="https://…" onChange={event => setLink(event.target.value)}
              className="min-w-0 flex-1 rounded-xl border border-slate-200 px-3 py-2" />
            <button type="submit" disabled={importing} className="rounded-full bg-brand px-5 py-2 font-semibold text-white">{importing ? "Analyse…" : "Analyser"}</button>
          </div>
          {!!imported.length && <div className="mt-3 flex flex-wrap justify-between gap-2 text-xs">
            <button type="button" className="font-semibold text-brand" onClick={() => { selectView(false); setOnlyImports(true); }}>Voir mes imports ({imported.length})</button>
            <button type="button" className="text-red-700" disabled={importing} onClick={() => removeImports([])}>Effacer mes imports</button>
          </div>}
        </form>
      )}
      {[prefsError, error, weeklyError, importError].filter(Boolean).map(message => <p key={message} role="alert" className="mb-3 text-sm text-red-700">{message}</p>)}
      {notice && !pending && !error && <p role="status" className="mb-2 text-sm text-slate-600">{notice}</p>}
      {(analyzing || importing) && importNote && <p role="status" className="mb-2 text-sm text-slate-600">{importNote}</p>}
      {!loading && !ready && !error && <p className="mb-4 text-sm"><Link to="/profil" className="font-semibold text-brand">Ajoute ton CV</Link> pour classer les offres par compatibilité.</p>}
      {onlyImports && <button className="mb-3 rounded-full bg-brand/10 px-3 py-1.5 text-sm text-brand" onClick={() => setOnlyImports(false)}>Mes imports uniquement ×</button>}
      {prefsLoading || (loading && !all.length) ? <p role="status">Chargement des offres…</p> : <>
        <OfferFilters value={filters} onChange={next => { setFilters(next); setLimit(pageSize); }}
          contracts={distinctValues(all, "contract")} workplaces={distinctValues(all, "workplace")}
          sites={distinctSites(all)} shown={savedCount + visible.length} scored={ready} />
        {sections.map(({ url, jobs }) => {
          const name = prefs?.sources[url] || offerSite(url);
          if (!jobs.length) return <p key={url} className="mb-3 text-sm text-slate-600">
            {name} · Actualisation indisponible. Aucune offre enregistrée à afficher avec ces filtres.
          </p>;
          return <details key={url} open className="mb-6" aria-label={name}>
            <summary className="cursor-pointer font-semibold text-slate-900">
              {name} · {jobs.length} offre{jobs.length > 1 ? "s" : ""} enregistrée{jobs.length > 1 ? "s" : ""}
            </summary>
            <p className="mb-4 mt-1 text-sm text-slate-600">
              Actualisation indisponible. {jobs.some(job => job.published)
                ? "Les annonces datées les plus récentes apparaissent en premier."
                : "Les dates de publication sont inconnues."}
            </p>
            <div className={grid}>
              {jobs.map((job, index) => <JobCard key={job.url || index} offer={toOffer(job)} />)}
            </div>
          </details>;
        })}
        {!!savedCount && !!visible.length && <h2 className="mb-3 font-semibold">Autres offres</h2>}
        {!savedCount && !visible.length && !error && <p className="py-6 text-center text-slate-600">
          {all.length ? "Aucune offre ne correspond à ces critères. " : "Aucune offre disponible pour le moment. "}
          {!!all.length && <button className="font-semibold text-brand" onClick={() => selectView(false)}>Voir toutes les offres</button>}
        </p>}
        <div className={grid}>
          {visible.slice(0, limit).map((job, index) => (
            <div className="flex min-w-0 flex-col gap-1" key={job.url || job.title + job.company + index}>
              <JobCard offer={toOffer(job)} />
              {onlyImports && <button disabled={importing} className="self-start p-1 text-xs text-slate-500" onClick={() =>
                removeImports(imported.filter(item => !job.sources?.some(url => urlKey(item.url) === urlKey(url))))}>Retirer de mes imports</button>}
            </div>
          ))}
        </div>
        {limit < visible.length && <div className="mt-6 text-center"><button className={action} onClick={() => setLimit(limit + pageSize)}>Voir plus d’offres</button></div>}
      </>}
    </Shell>
  );
}

export function FavoritesPage() {
  const { items, busy, error } = useFavorites();
  return (
    <Shell title="Favoris">
      {!items.length && !error && (busy ? <p>Chargement…</p> :
        <p>Utilise le cœur d’une offre pour la retrouver ici. <Link to="/offres" className="font-semibold text-brand">Explorer les offres</Link></p>)}
      {!!items.length && <p className="mb-4 text-sm text-slate-500">Les annonces et leurs scores sont conservés tels qu’ils étaient au moment de l’ajout.</p>}
      <div className={grid}>{items.map(item => <JobCard key={item.id} offer={item.offer} />)}</div>
    </Shell>
  );
}

type ApiOccupation = {
  title: string;
  score: number | null;
  common_skills?: string[];
  missing_skills?: string[];
};

export function CareersPage() {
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
    <Shell title="Métiers recommandés">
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
