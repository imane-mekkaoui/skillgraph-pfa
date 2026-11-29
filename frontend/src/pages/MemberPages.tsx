import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { JobCard, type JobOffer } from "../components/JobCard";
import { MemberNav } from "../components/MemberNav";
import { authHeaders } from "../auth";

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

function savedImports(): ApiJob[] {
  try {
    const saved = JSON.parse(localStorage.getItem(IMPORTED_KEY) || "[]");
    return Array.isArray(saved) ? (saved as ApiJob[]) : [];
  } catch {
    return [];
  }
}

export function OffersPage() {
  const [offers, setOffers] = useState<ApiJob[]>([]);
  const [ready, setReady] = useState(false);
  const [link, setLink] = useState("");
  const [importing, setImporting] = useState(false);
  const [importError, setImportError] = useState("");
  const [importNote, setImportNote] = useState("");
  const [imported, setImported] = useState<ApiJob[]>(savedImports);

  function keepImports(next: ApiJob[]) {
    setImported(next);
    localStorage.setItem(IMPORTED_KEY, JSON.stringify(next));
  }

  async function importLink(event: FormEvent) {
    event.preventDefault();
    const url = link.trim();
    if (!url || importing) {
      return;
    }
    setImporting(true);
    setImportError("");
    setImportNote("");
    try {
      const response = await fetch("/offers/import", {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ url }),
      });
      const payload = (await response.json().catch(() => ({}))) as {
        detail?: string;
        site?: string;
        method?: string;
        jobs?: ApiJob[];
      };
      if (!response.ok) {
        throw new Error(payload.detail || "Ce site n'a pas pu être lu.");
      }
      const found = payload.jobs || [];
      const known = new Set(found.map((job) => job.url));
      keepImports([...found, ...imported.filter((item) => !known.has(item.url))]);
      const plural = found.length > 1 ? "s" : "";
      const via = payload.method ? ` (${payload.method})` : "";
      setImportNote(`${found.length} annonce${plural} trouvée${plural} sur ${payload.site || "ce site"}${via}.`);
      setLink("");
    } catch (error) {
      setImportError(error instanceof Error ? error.message : "Ce site n'a pas pu être lu.");
    } finally {
      setImporting(false);
    }
  }

  useEffect(() => {
    fetch("/offers/results?top_jobs=30", { headers: authHeaders() })
      .then((response) => response.json())
      .then((payload: OfferPayload) => {
        setReady(Boolean(payload.ready));
        setOffers(payload.jobs || []);
      })
      .catch(() => setReady(false));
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
        {importNote ? <p className="mt-2 text-sm text-emerald-700">{importNote}</p> : null}
        {importError ? (
          <p role="alert" className="mt-2 text-sm text-red-600">
            {importError}
          </p>
        ) : null}
      </form>
      {imported.length > 0 ? (
        <section className="mb-8">
          <div className="mb-3 flex items-center justify-between gap-3">
            <h2 className="text-lg font-semibold">Annonces du site ({imported.length})</h2>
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
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {imported.map((offer) => (
              <div key={`import-${offer.url || offer.title}`}>
                <JobCard offer={toOffer(offer)} />
                <button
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
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {offers.map((offer) => (
          <JobCard key={`${offer.url || offer.title}-${offer.company}`} offer={toOffer(offer)} />
        ))}
      </div>
    </Shell>
  );
}

export function FavoritesPage() {
  return (
    <Shell title="Mes favoris">
      <p className="text-sm text-slate-500">Aucune offre enregistrée.</p>
    </Shell>
  );
}
