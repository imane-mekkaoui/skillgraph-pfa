import { plain, percent } from "../offers";
import { ChevronDown } from "lucide-react";
import { useEffect, useRef, useState } from "react";

export type OfferFilterState = {
  query: string;
  place: string;
  contracts: string[];
  workplaces: string[];
  sites: string[];
  minMatch: number;
};

export const NO_FILTERS: OfferFilterState = {
  query: "",
  place: "",
  contracts: [],
  workplaces: [],
  sites: [],
  minMatch: 0,
};

export type FilterableOffer = {
  title: string;
  company: string;
  location: string;
  url?: string;
  sources?: string[];
  origins?: string[];
  contract?: string;
  workplace?: string;
  description?: string;
  common_skills?: string[];
  score: number | null;
};

const MATCH_STEPS = [0, 50, 60, 70, 80];

export function filtersAreActive(filters: OfferFilterState) {
  return (
    filters.query.trim() !== "" ||
    filters.place.trim() !== "" ||
    filters.contracts.length > 0 ||
    filters.workplaces.length > 0 ||
    filters.sites.length > 0 ||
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
  const places = plain(filters.place).split(",").map(place => place.trim()).filter(Boolean);
  if (places.length && !places.some(place => plain(job.location).includes(place))) return false;
  if (filters.contracts.length && !filters.contracts.some(value => plain(value) === plain(job.contract))) return false;
  if (filters.workplaces.length && !filters.workplaces.some(value => plain(value) === plain(job.workplace))) return false;
  if (filters.sites.length && !jobSites(job).some(site => filters.sites.includes(site))) return false;
  return percent(job.score) >= filters.minMatch;
}

function jobSites(job: FilterableOffer) {
  return [job.url, ...(job.sources || []), ...(job.origins || [])].map(offerSite).filter(Boolean);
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
    jobSites(job).forEach(site => found.add(site));
  }
  return [...found].sort((a, b) => a.localeCompare(b, "fr"));
}

const fieldClass =
  "w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm outline-none focus:border-brand";

function ChoicePicker({
  title, all,
  options,
  selected,
  onChange,
}: {
  title: string;
  all: string;
  options: string[];
  selected: string[];
  onChange: (options: string[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const container = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const label = !selected.length ? all : selected.length === 1 ? selected[0] : title + " (" + selected.length + ")";

  useEffect(() => {
    if (!open) return;
    function closeOutside(event: PointerEvent) {
      if (!container.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, [open]);

  return (
    <div
      ref={container}
      className="relative min-w-0 text-xs text-slate-500"
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(event) => {
        if (open && event.key === "Escape") {
          setOpen(false);
          trigger.current?.focus();
        }
      }}
    >
      {title}
      <button
        ref={trigger}
        type="button"
        aria-expanded={open}
        aria-label={title + " · " + label}
        className={`mt-1 flex items-center justify-between gap-1 ${fieldClass}`}
        onClick={() => setOpen(!open)}
      >
        <span className="truncate">{label}</span>
        <ChevronDown size={15} aria-hidden="true" className={`shrink-0 ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div
          role="group"
          aria-label={title}
          className="absolute left-0 z-30 mt-1 w-full rounded-xl border border-slate-200 bg-white p-1 text-sm text-slate-700 shadow-lg sm:min-w-full"
        >
          <button
            type="button"
            onClick={() => onChange([])}
            className="w-full rounded-lg px-3 py-2 text-left font-semibold text-brand hover:bg-slate-50"
          >
            {all}
          </button>
          <div className="max-h-60 overflow-y-auto overscroll-contain border-t border-slate-100">
            {[...new Set([...options, ...selected])].map((option) => (
              <label key={option} className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 hover:bg-slate-50">
                <input
                  type="checkbox"
                  className="size-4 shrink-0 accent-brand"
                  checked={selected.includes(option)}
                  onChange={(event) =>
                    onChange(event.target.checked ? [...selected, option] : selected.filter((item) => item !== option))
                  }
                />
                <span className="break-all">{option}</span>
              </label>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export function OfferFilters({
  value,
  onChange,
  contracts,
  workplaces,
  sites,
  shown,
  scored,
}: {
  value: OfferFilterState;
  onChange: (next: OfferFilterState) => void;
  contracts: string[];
  workplaces: string[];
  sites: string[];
  shown: number;
  scored: boolean;
}) {
  const set = (patch: Partial<OfferFilterState>) => onChange({ ...value, ...patch });
  const active = filtersAreActive(value);
  const [expanded, setExpanded] = useState(false);
  const count = value.sites.length + value.contracts.length + value.workplaces.length + Number(value.minMatch > 0);

  return (
    <section
      aria-label="Filtrer les offres"
      className="mb-6 rounded-2xl border border-slate-100 bg-white p-4 shadow-[0_8px_24px_rgba(55,35,110,0.04)]"
    >
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="hidden text-sm font-semibold lg:block">Filtres temporaires</h2>
        <button type="button" aria-expanded={expanded} className="inline-flex items-center gap-1 text-sm font-semibold text-brand lg:hidden" onClick={() => setExpanded(!expanded)}>
          Filtres{count ? " (" + count + ")" : ""} <ChevronDown size={16} className={expanded ? "rotate-180" : ""} />
        </button>
        <p className="text-xs text-slate-500" aria-live="polite">
          {shown} offre{shown > 1 ? "s" : ""} trouvée{shown > 1 ? "s" : ""}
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
        <div className={expanded ? "contents" : "hidden lg:contents"}>
        <ChoicePicker title="Sites" all="Tous les sites" options={sites} selected={value.sites} onChange={(sites) => set({ sites })} />
        <ChoicePicker title="Contrats" all="Tous" options={contracts} selected={value.contracts} onChange={(contracts) => set({ contracts })} />
        <ChoicePicker title="Mode de travail" all="Tous" options={workplaces} selected={value.workplaces} onChange={(workplaces) => set({ workplaces })} />
        </div>
      </div>
      <div className={(expanded ? "flex" : "hidden lg:flex") + " mt-3 flex-wrap items-center justify-between gap-3"}>
        {scored && <label className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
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
        </label>}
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
