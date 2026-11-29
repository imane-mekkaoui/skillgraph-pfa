import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, MapPin } from "lucide-react";

export const SELECTED_OFFER_KEY = "jobmatch-offer";

export type JobOffer = {
  title: string;
  company: string;
  place: string;
  workplace: string;
  contract: string;
  published: string;
  salary: string;
  description?: string;
  match: number;
  skills: string[];
  mark: string;
  color: string;
  url?: string;
  logo?: string;
};

export function siteName(url?: string) {
  const host = (url || "").toLowerCase();
  if (!host) {
    return "";
  }
  if (host.includes("linkedin")) return "LinkedIn";
  if (host.includes("indeed")) return "Indeed";
  if (host.includes("glassdoor")) return "Glassdoor";
  if (host.includes("hellowork")) return "HelloWork";
  if (host.includes("francetravail")) return "France Travail";
  if (host.includes("stepstone")) return "Stepstone";
  if (host.includes("bayt")) return "Bayt";
  if (host.includes("talent.com")) return "Talent.com";
  if (host.includes("jooble")) return "Jooble";
  if (host.includes("infojobs")) return "InfoJobs";
  if (host.includes("ziprecruiter")) return "ZipRecruiter";
  if (host.includes("reed.co.uk")) return "Reed";
  if (host.includes("remotive")) return "Remotive";
  if (host.includes("arbeitnow")) return "Arbeitnow";
  try {
    return new URL(url || "").hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

export function CompanyLogo({ offer }: { offer: JobOffer }) {
  const [failed, setFailed] = useState(false);
  if (offer.logo && !failed) {
    return (
      <img
        src={offer.logo}
        alt=""
        className="h-11 w-11 shrink-0 rounded-xl border border-slate-100 bg-white object-contain p-1"
        onError={() => setFailed(true)}
      />
    );
  }
  return <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-xl text-sm font-bold ${offer.color}`}>{offer.mark}</span>;
}

export function JobCard({ offer }: { offer: JobOffer }) {
  const [saved, setSaved] = useState(false);
  return (
    <article className="rounded-2xl border border-slate-100 bg-white p-4 shadow-[0_8px_24px_rgba(55,35,110,0.04)]">
      <div className="flex items-start gap-3">
        <CompanyLogo offer={offer} />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <h3 className="font-semibold">{offer.title}</h3>
            <span className="shrink-0 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700">{offer.match}% Match</span>
          </div>
          <p className="mt-1 text-sm text-slate-500">{offer.company}</p>
          {siteName(offer.url) ? <p className="mt-1 text-xs text-slate-400">Source : {siteName(offer.url)}</p> : null}
          <p className="mt-2 flex items-center gap-1 text-xs text-slate-600">
            <MapPin size={12} />
            Localisation : {offer.place}
          </p>
          <p className="mt-1 text-xs text-slate-600">Mode : {offer.workplace || "Non indiqué"}</p>
          <p className="mt-1 text-xs text-slate-600">Contrat : {offer.contract || "Non indiqué"}</p>
          <p className="mt-1 text-xs text-slate-600">Date de publication : {offer.published || "Non indiquée"}</p>
          <p className="mt-1 text-xs text-slate-600">Salaire : {offer.salary || "Non indiqué"}</p>
        </div>
      </div>
      <div className="mt-4 flex items-center justify-between gap-3">
        <ul className="flex flex-wrap gap-1.5">
          {offer.skills.map((skill) => (
            <li key={skill} className="rounded-full bg-slate-50 px-2 py-0.5 text-xs text-slate-500">
              {skill}
            </li>
          ))}
        </ul>
        <div className="flex shrink-0 items-center gap-3">
          <button type="button" className="text-xs font-semibold text-brand" onClick={() => setSaved((value) => !value)}>
            {saved ? "Retirer des favoris" : "Ajouter aux favoris"}
          </button>
          <Link
            to="/offres/detail"
            state={{ offer }}
            onClick={() => sessionStorage.setItem(SELECTED_OFFER_KEY, JSON.stringify(offer))}
            aria-label={`Voir le détail de l'offre ${offer.title}`}
            className="text-brand"
          >
            <ArrowRight size={18} />
          </Link>
        </div>
      </div>
    </article>
  );
}
