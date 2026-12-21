import { FavoriteButton } from "../components/Favorites";
import { Link, useLocation } from "react-router-dom";
import { ArrowLeft, MapPin } from "lucide-react";
import { CompanyLogo, selectedOfferKey, OfferSources, type JobOffer } from "../components/JobCard";
import { JobDescription } from "../components/JobDescription";
import { MemberNav } from "../components/MemberNav";

function selectedOffer(state: unknown): JobOffer | null {
  const fromState = (state as { offer?: JobOffer } | null)?.offer;
  if (fromState && (state as { owner?: string }).owner === selectedOfferKey()) {
    return fromState;
  }
  try {
    const saved = sessionStorage.getItem(selectedOfferKey());
    return saved ? (JSON.parse(saved) as JobOffer) : null;
  } catch {
    return null;
  }
}

function Line({ label, value, empty }: { label: string; value: string; empty: string }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-slate-400">{label}</dt>
      <dd className="mt-1 text-sm text-slate-700">{value || empty}</dd>
    </div>
  );
}

export default function OfferDetail() {
  const location = useLocation();
  const offer = selectedOffer(location.state);
  const origin = location.state?.from;
  const from = origin === "/favoris" || origin === "/accueil" || origin === "/offres?vue=toutes" ? origin : "/offres";

  return (
    <div className="min-h-screen bg-[#fbfaff]">
      <MemberNav />
      <main className="mx-auto max-w-4xl px-5 py-10">
        <Link to={from} className="inline-flex items-center gap-2 text-sm font-semibold text-brand">
          <ArrowLeft size={16} />
          {from === "/favoris" ? "Retour aux favoris" : from === "/accueil" ? "Retour à l’accueil" : "Retour aux offres"}
        </Link>

        {!offer ? (
          <p className="mt-6 text-sm text-slate-500">Aucune offre sélectionnée. Choisis une offre dans la liste.</p>
        ) : (
          <article className="mt-6 rounded-2xl border border-slate-100 bg-white p-6 shadow-[0_8px_24px_rgba(55,35,110,0.04)]">
            <div className="flex items-start gap-4">
              <CompanyLogo offer={offer} />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h1 className="text-2xl font-semibold tracking-tight">{offer.title}</h1>
                  <FavoriteButton offer={offer} />
                </div>
                <p className="mt-1 text-slate-500">{offer.company}</p>
                {offer.match != null && <p className="text-sm font-semibold text-emerald-700">{offer.match} % compatible</p>}
              </div>
            </div>

            <dl className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Localisation</dt>
                <dd className="mt-1 flex items-center gap-1 text-sm text-slate-700">
                  <MapPin size={14} />
                  {offer.place}
                </dd>
              </div>
              <Line label="Mode" value={offer.workplace} empty="Non indiqué" />
              <Line label="Contrat" value={offer.contract} empty="Non indiqué" />
              <Line label="Date de publication" value={offer.published} empty="Non indiquée" />
              <Line label="Salaire" value={offer.salary} empty="Non indiqué" />
            </dl>

            {offer.skills.length > 0 ? (
              <section className="mt-6">
                <h2 className="text-sm font-semibold">Compétences en commun avec ton CV</h2>
                <ul className="mt-2 flex flex-wrap gap-1.5">
                  {offer.skills.map((skill) => (
                    <li key={skill} className="rounded-full bg-slate-50 px-2.5 py-1 text-xs text-slate-600">
                      {skill}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}

            <section className="mt-6">
              <h2 className="text-sm font-semibold">Description de l'annonce</h2>
              <JobDescription text={offer.description} />
            </section>

            <div className="mt-8">
              {offer.url ? <><h2 className="mb-2 font-semibold">Consulter l’annonce et postuler</h2><OfferSources offer={offer} /></> : null}
            </div>
          </article>
        )}
      </main>
    </div>
  );
}
