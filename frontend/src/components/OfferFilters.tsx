export type OfferFilterState = {
  query: string;
  place: string;
  contract: string;
  workplace: string;
  site: string;
  minMatch: number;
};

export const NO_FILTERS: OfferFilterState = {
  query: "",
  place: "",
  contract: "",
  workplace: "",
  site: "",
  minMatch: 0,
};

export type FilterableOffer = {
  title: string;
  company: string;
  location: string;
  url?: string;
  contract?: string;
  workplace?: string;
  description?: string;
  common_skills?: string[];
  score: number | null;
};

const MATCH_STEPS = [0, 50, 60, 70, 80];

// Option du filtre « Mode de travail » : elle filtre sur le contrat, pas sur le mode.
export const FULL_TIME_OPTION = "Temps plein";

// Sans accents ni majuscules : « Télétravail » et « teletravail » sont la même chose.
function plain(text: string | undefined) {
  return (text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
}

export function matchPercent(score: number | null) {
  return Math.round(Math.min(1, Math.max(0, Number(score) || 0)) * 100);
}

export function filtersAreActive(filters: OfferFilterState) {
  return (
    filters.query.trim() !== "" ||
    filters.place.trim() !== "" ||
    filters.contract !== "" ||
    filters.workplace !== "" ||
    filters.site !== "" ||
    filters.minMatch > 0
  );
}

/** Nom de site affiché : hôte sans www (ex. welcometothejungle.com). */
export function offerSite(url: string | undefined) {
  if (!url) {
    return "";
  }
  try {
    const host = new URL(url).hostname.toLowerCase();
    return host.startsWith("www.") ? host.slice(4) : host;
  } catch {
    return "";
  }
}

export function matchesFilters(job: FilterableOffer, filters: OfferFilterState) {
  const query = plain(filters.query);
  if (query) {
    const haystack = plain(
      [job.title, job.company, job.description, ...(job.common_skills || [])].filter(Boolean).join(" "),
    );
    if (!query.split(/\s+/).every((word) => haystack.includes(word))) {
      return false;
    }
  }
  const place = plain(filters.place);
  if (place && !plain(job.location).includes(place)) {
    return false;
  }
  if (filters.contract && plain(job.contract) !== plain(filters.contract)) {
    return false;
  }
  if (filters.workplace === FULL_TIME_OPTION) {
    if (plain(job.contract) !== plain(FULL_TIME_OPTION)) {
      return false;
    }
  } else if (filters.workplace && plain(job.workplace) !== plain(filters.workplace)) {
    return false;
  }
  if (filters.site && offerSite(job.url) !== filters.site) {
    return false;
  }
  return matchPercent(job.score) >= filters.minMatch;
}

export function distinctValues(jobs: FilterableOffer[], key: "contract" | "workplace") {
  const found = new Map<string, string>();
  for (const job of jobs) {
    const value = (job[key] || "").trim();
    if (value && !found.has(plain(value))) {
      found.set(plain(value), value);
    }
  }
  return [...found.values()].sort((a, b) => a.localeCompare(b, "fr"));
}

export function distinctSites(jobs: FilterableOffer[]) {
  const found = new Set<string>();
  for (const job of jobs) {
    const site = offerSite(job.url);
    if (site) {
      found.add(site);
    }
  }
  return [...found].sort((a, b) => a.localeCompare(b, "fr"));
}

const fieldClass =
  "w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm outline-none focus:border-brand";

export function OfferFilters({
  value,
  onChange,
  contracts,
  workplaces,
  sites,
  shown,
  total,
}: {
  value: OfferFilterState;
  onChange: (next: OfferFilterState) => void;
  contracts: string[];
  workplaces: string[];
  sites: string[];
  shown: number;
  total: number;
}) {
  const set = (patch: Partial<OfferFilterState>) => onChange({ ...value, ...patch });
  const active = filtersAreActive(value);

  return (
    <section
      aria-label="Filtrer les offres"
      className="mb-6 rounded-2xl border border-slate-100 bg-white p-4 shadow-[0_8px_24px_rgba(55,35,110,0.04)]"
    >
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="text-sm font-semibold">Filtrer les offres</h2>
        <p className="text-xs text-slate-500">
          {shown} offre{shown > 1 ? "s" : ""} affichée{shown > 1 ? "s" : ""} sur {total}
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <label className="text-xs text-slate-500 xl:col-span-2">
          Mot-clé
          <input
            type="search"
            value={value.query}
            onChange={(event) => set({ query: event.target.value })}
            placeholder="Poste, entreprise, compétence..."
            className={`mt-1 ${fieldClass}`}
          />
        </label>
        <label className="text-xs text-slate-500">
          Lieu
          <input
            type="search"
            value={value.place}
            onChange={(event) => set({ place: event.target.value })}
            placeholder="Paris, Casablanca..."
            className={`mt-1 ${fieldClass}`}
          />
        </label>
        <label className="text-xs text-slate-500">
          Site
          <select
            value={value.site}
            onChange={(event) => set({ site: event.target.value })}
            className={`mt-1 ${fieldClass}`}
          >
            <option value="">Tous</option>
            {sites.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-slate-500">
          Contrat
          <select
            value={value.contract}
            onChange={(event) => set({ contract: event.target.value })}
            className={`mt-1 ${fieldClass}`}
          >
            <option value="">Tous</option>
            {contracts.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-slate-500">
          Mode de travail
          <select
            value={value.workplace}
            onChange={(event) => set({ workplace: event.target.value })}
            className={`mt-1 ${fieldClass}`}
          >
            <option value="">Tous</option>
            {[...workplaces.filter((item) => item !== FULL_TIME_OPTION), FULL_TIME_OPTION].map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-xs text-slate-500">
          Compatibilité avec ton CV
          <select
            value={value.minMatch}
            onChange={(event) => set({ minMatch: Number(event.target.value) })}
            className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-sm outline-none focus:border-brand"
          >
            {MATCH_STEPS.map((step) => (
              <option key={step} value={step}>
                {step === 0 ? "Toutes" : `${step} % minimum`}
              </option>
            ))}
          </select>
        </label>
        {active ? (
          <button
            type="button"
            onClick={() => onChange(NO_FILTERS)}
            className="text-xs font-semibold text-brand hover:underline"
          >
            Réinitialiser les filtres
          </button>
        ) : null}
      </div>
    </section>
  );
}
