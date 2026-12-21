import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { ArrowRight, ExternalLink } from "lucide-react";

import { currentSession } from "../auth";
import { FavoriteButton } from "./Favorites";
import { urlKey } from "../offers";

export const selectedOfferKey = () => "jobmatch-offer:" + currentSession()?.email;

export type JobOffer = {
  title: string;
  company: string;
  place: string;
  workplace: string;
  contract: string;
  published: string;
  salary: string;
  description?: string;
  match: number | null;
  sources?: string[];
  skills: string[];
  url?: string;
  logo?: string;
};

export function siteName(url?: string) {
  if (!urlKey(url)) return "";
  const host = new URL(url!).hostname.replace(/^www\./, "");
  if (host === "ma.linkedin.com") return "LinkedIn Maroc";
  if (host === "fr.linkedin.com") return "LinkedIn France";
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
  return host;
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
  return <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-brand/10 text-sm font-bold text-brand">{offer.company.slice(0, 1).toUpperCase()}</span>;
}

export function OfferSources({ offer }: { offer: JobOffer }) {
  const links = (offer.sources?.length ? offer.sources : [offer.url || ""]).filter(urlKey);
  return (
    <div className="flex min-w-0 flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600">
      {links.map(url => (
        <a key={url} href={url} target="_blank" rel="noreferrer" title={url}
          className="inline-flex max-w-full items-center gap-1 break-all hover:text-brand hover:underline">
          {siteName(url)} <ExternalLink size={12} className="shrink-0" />
        </a>
      ))}
    </div>
  );
}

export function JobCard({ offer }: { offer: JobOffer }) {
  const location = useLocation();
  return (
    <article className="flex h-full min-w-0 flex-col gap-3 rounded-2xl border border-slate-100 bg-white p-4 shadow-sm [overflow-wrap:anywhere]">
      <div className="flex items-start gap-3">
        <CompanyLogo offer={offer} />
        <div className="min-w-0 flex-1">
          <h3 className="font-semibold">{offer.title}</h3>
          <p className="mt-1 text-sm text-slate-500">{offer.company} · {offer.place}</p>
        </div>
        <FavoriteButton offer={offer} />
      </div>
      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
        {offer.match != null && <span className="rounded-full bg-emerald-50 px-2.5 py-1 font-semibold text-emerald-700">{offer.match} % compatible</span>}
        {[offer.contract, offer.workplace, offer.salary, offer.published].filter(Boolean).join(" · ")}
      </div>
      {!!offer.skills.length && <p className="text-xs text-slate-500">{offer.skills.slice(0, 4).join(" · ")}</p>}
      <div className="mt-auto flex items-center justify-between gap-3 border-t border-slate-100 pt-3">
        <OfferSources offer={offer} />
        <Link to="/offres/detail" state={{ offer, owner: selectedOfferKey(), from: location.pathname + location.search }}
          onClick={() => sessionStorage.setItem(selectedOfferKey(), JSON.stringify(offer))}
          aria-label={"Voir le détail de l’offre " + offer.title}
          className="inline-flex shrink-0 items-center gap-1 text-sm font-semibold text-brand">
          Détails <ArrowRight size={16} />
        </Link>
      </div>
    </article>
  );
}
