import { useCallback, useEffect, useMemo, useState } from "react";
import type { ChangeEvent } from "react";
import { Link } from "react-router-dom";
import { Briefcase, Star } from "lucide-react";
import { authHeaders } from "../auth";
import { CareerCard } from "../components/CareerCard";
import { HeroIllustration } from "../components/HeroIllustration";
import { JobCard, type JobOffer } from "../components/JobCard";
import { MemberNav, displayName } from "../components/MemberNav";
import { SearchBar } from "../components/SearchBar";

type ApiOccupation = { title: string; score: number | null };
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

export default function Dashboard() {
  const [query, setQuery] = useState("");
  const [applied, setApplied] = useState("");
  const [occupations, setOccupations] = useState<ApiOccupation[]>([]);
  const [offers, setOffers] = useState<ApiJob[]>([]);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [moreCareers, setMoreCareers] = useState(false);
  // CV qui a servi au classement ; "external" = CV à part, à la place de celui du profil.
  const [usedCv, setUsedCv] = useState<{ filename: string; external: boolean } | null>(null);
  const [loading, setLoading] = useState(true);
  const name = displayName();

  const loadResults = useCallback(() => {
    setLoading(true);
    setError("");
    // Accueil n'affiche que 3 offres : inutile d'en classer 30 (lent).
    return fetch("/cv/results?top_occupations=10&top_jobs=6", { headers: authHeaders() })
      .then(async (response) => {
        const payload = await response.json();
        if (!response.ok) {
          throw new Error(payload.detail || "Le classement n'est pas disponible.");
        }
        setReady(Boolean(payload.ready));
        setOccupations(payload.occupations || []);
        setOffers(payload.jobs || []);
        setUsedCv(payload.cv || null);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadResults();
  }, [loadResults]);

  async function onCv(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) {
      return;
    }
    setLoading(true);
    setError("");
    const body = new FormData();
    body.append("file", file);
    try {
      const response = await fetch("/profile/cv", { method: "POST", headers: authHeaders(), body });
      const payload = (await response.json()) as { detail?: string };
      if (!response.ok) {
        throw new Error(payload.detail || "Le CV n'a pas pu être lu.");
      }
      await loadResults();
      window.dispatchEvent(new Event("jobmatch-cv-changed"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impossible de joindre l'API.");
      setLoading(false);
    }
  }

  async function backToProfileCv() {
    setLoading(true);
    setError("");
    try {
      const response = await fetch("/offers/external-cv", { method: "DELETE", headers: authHeaders() });
      if (!response.ok) {
        const payload = (await response.json().catch(() => ({}))) as { detail?: string };
        throw new Error(payload.detail || "Le CV du profil n'a pas pu être rétabli.");
      }
      await loadResults();
      window.dispatchEvent(new Event("jobmatch-cv-changed"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impossible de joindre l'API.");
      setLoading(false);
    }
  }

  // CV à part : il sert au match, au scraping et aux métiers. Le profil et son CV ne sont pas modifiés.
  async function onOtherCv(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) {
      return;
    }
    setLoading(true);
    setError("");
    const body = new FormData();
    body.append("file", file);
    try {
      const response = await fetch("/offers/external-cv", { method: "POST", headers: authHeaders(), body });
      const payload = (await response.json().catch(() => ({}))) as { detail?: string };
      if (!response.ok) {
        throw new Error(payload.detail || "Le CV n'a pas pu être lu.");
      }
      await loadResults();
      window.dispatchEvent(new Event("jobmatch-cv-changed"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impossible de joindre l'API.");
      setLoading(false);
    }
  }

  const needle = applied.trim().toLowerCase();
  const careers = useMemo(
    () => occupations.filter((item) => !needle || item.title.toLowerCase().includes(needle)),
    [occupations, needle],
  );
  const visibleCareers = moreCareers ? careers : careers.slice(0, 3);

  return (
    <div className="min-h-screen bg-[radial-gradient(circle_at_82%_12%,#f3edff_0,transparent_32%),linear-gradient(#fbfaff,#fff)]">
      <MemberNav />
      <main className="mx-auto max-w-6xl px-5 pt-8 pb-16">
        <section className="grid items-center gap-4 lg:grid-cols-[1fr_220px]">
          <div>
            <h1 className="text-4xl font-semibold tracking-tight text-ink">Bonjour {name} 👋</h1>
            <p className="mt-2 text-slate-500">Découvrez les opportunités qui correspondent à votre profil.</p>
            {loading ? <p className="mt-3 text-sm font-medium text-brand">Classement en cours…</p> : null}
            {usedCv?.external ? (
              <p className="mt-3 text-sm text-slate-600">
                Métiers calculés avec ton CV à part : <strong>{usedCv.filename}</strong>. Les offres restent
                matchées au CV du profil.{" "}
                <button type="button" className="font-semibold text-brand hover:underline" onClick={() => void backToProfileCv()} disabled={loading}>
                  Revenir au CV du profil
                </button>
              </p>
            ) : null}
            {ready ? (
              <label className="mt-4 inline-flex cursor-pointer text-sm font-semibold text-brand">
                Déposer un autre CV (métiers seulement)
                <input className="hidden" type="file" accept=".pdf,.docx,.txt,application/pdf,text/plain" onChange={onOtherCv} disabled={loading} />
              </label>
            ) : null}
          </div>
          <HeroIllustration className="mx-auto hidden w-full max-w-[220px] lg:block" />
        </section>
        <div className="mt-8">
          <SearchBar value={query} onChange={setQuery} onSearch={() => setApplied(query)} />
        </div>
        <section className="mt-10">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="inline-flex items-center gap-2 text-lg font-semibold">
              <Star size={18} className="text-amber-400" />
              Métiers recommandés pour vous
            </h2>
            {careers.length > 3 ? (
              <button type="button" className="text-sm font-medium text-brand" onClick={() => setMoreCareers((value) => !value)}>
                {moreCareers ? "Voir moins" : "Voir plus →"}
              </button>
            ) : null}
          </div>
          {!loading && !ready && !error ? (
            <div className="mb-4">
              <p className="text-sm text-slate-500">Dépose un CV pour obtenir le classement.</p>
              <label className="mt-3 inline-flex cursor-pointer rounded-full bg-brand px-4 py-3 text-sm font-semibold text-white">
                Déposer un CV
                <input className="hidden" type="file" accept=".pdf,.docx,.txt,application/pdf,text/plain" onChange={onCv} />
              </label>
            </div>
          ) : null}
          {error ? <p className="text-sm text-red-700">{error}</p> : null}
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {loading
              ? [0, 1, 2].map((slot) => (
                  <div key={`career-skel-${slot}`} className="h-28 animate-pulse rounded-2xl bg-white/80 shadow-[0_8px_24px_rgba(55,35,110,0.04)]" />
                ))
              : visibleCareers.map((career) => (
                  <CareerCard key={career.title} title={career.title} match={percent(career.score)} />
                ))}
          </div>
          {ready && careers.length === 0 ? <p className="mt-3 text-sm text-slate-500">Aucun métier pour cette recherche.</p> : null}
        </section>
        <section className="mt-10">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="inline-flex items-center gap-2 text-lg font-semibold">
              <Briefcase size={18} className="text-brand" />
              Offres recommandées pour vous
            </h2>
            <Link to="/offres" className="text-sm font-medium text-brand">
              Voir toutes les offres →
            </Link>
          </div>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {loading
              ? [0, 1, 2].map((slot) => (
                  <div key={`offer-skel-${slot}`} className="h-40 animate-pulse rounded-2xl bg-white/80 shadow-[0_8px_24px_rgba(55,35,110,0.04)]" />
                ))
              : offers.slice(0, 3).map((offer) => (
                  <JobCard key={`${offer.title}-${offer.company}`} offer={toOffer(offer)} />
                ))}
          </div>
          {ready && offers.length === 0 ? <p className="mt-3 text-sm text-slate-500">Aucune offre pour le moment.</p> : null}
          {!loading && !ready && !error ? <p className="text-sm text-slate-500">Dépose un CV pour classer les offres.</p> : null}
        </section>
      </main>
    </div>
  );
}
