import { useEffect, useRef, useState, type FormEvent } from "react";
import { X } from "lucide-react";
import { authHeaders } from "../auth";
import type { ApiJob } from "../offers";
import { offerSite } from "./OfferFilters";

export type Preferences = {
  sites: string[];
  sources: Record<string, string>;
  contracts: string[];
  workplaces: string[];
  locations: string[];
  days: 0 | 1 | 7;
};

export type WeeklySite = {
  url: string;
  pending: boolean;
  updated: string | null;
  failed: boolean;
  jobs: ApiJob[];
};

function toggle(values: string[], item: string) {
  return values.includes(item) ? values.filter(value => value !== item) : [...values, item];
}

function Choices({ label, options, value, change }: {
  label: string; options: string[]; value: string[]; change: (values: string[]) => void;
}) {
  return (
    <fieldset>
      <legend className="mb-2 font-semibold">{label}</legend>
      <div className="flex flex-wrap gap-2">
        {[...new Set([...options, ...value])].map(option =>
          <label key={option} className="flex cursor-pointer items-center gap-2 rounded-full border border-slate-200 px-3 py-2 has-checked:border-brand has-checked:bg-brand/5">
            <input type="checkbox" className="accent-brand" checked={value.includes(option)} onChange={() => change(toggle(value, option))} />
            {option}
          </label>
        )}
      </div>
    </fieldset>
  );
}

export function PreferencesDialog({ initial, weekly, onSave, close }: {
  initial: Preferences; weekly: WeeklySite[]; onSave: (prefs: Preferences) => void; close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [sites, setSites] = useState(initial.sites);
  const [contracts, setContracts] = useState(initial.contracts);
  const [workplaces, setWorkplaces] = useState(initial.workplaces);
  const [locations, setLocations] = useState(initial.locations.join(", "));
  const [days, setDays] = useState(initial.days);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const cities = [...new Set(locations.split(",").map(city => city.trim()).filter(Boolean))];
    if (cities.length > 12 || cities.some(city => city.length > 120)) {
      setError("Indique jusqu’à 12 lieux de 120 caractères chacun.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/offers/preferences", {
        method: "PUT",
        headers: { ...authHeaders(), "Content-Type": "application/json" },
        body: JSON.stringify({ sites, previous_sites: initial.sites, contracts, workplaces, locations: cities, days: sites.length ? days : 0 }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Vérifie tes choix.");
      onSave(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Enregistrement impossible.");
      setBusy(false);
    }
  }

  return (
    <dialog ref={dialog} aria-labelledby="prefs-title" onCancel={event => { event.preventDefault(); if (!busy) close(); }}
      className="m-auto max-h-[90dvh] w-[94vw] max-w-2xl rounded-2xl bg-white text-ink shadow-xl backdrop:bg-slate-950/40">
      <form onSubmit={submit} className="flex max-h-[90dvh] flex-col text-sm">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
          <h2 id="prefs-title" className="text-xl font-semibold">Mes préférences</h2>
          <button type="button" disabled={busy} aria-label="Fermer" className="p-2" onClick={close}><X size={20} /></button>
        </div>
        <div className="space-y-5 overflow-y-auto overscroll-contain p-5">
          <p className="text-slate-600">Ces choix s’appliquent à « Pour vous ». Laisse un critère vide pour tout inclure.</p>
          <label className="block font-semibold">Villes ou régions
            <input value={locations} onChange={event => setLocations(event.target.value)}
              placeholder="Rabat, Casablanca, Paris" className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal" />
            <span className="text-xs font-normal text-slate-500">Sépare les lieux par des virgules.</span>
          </label>
          <Choices label="Contrats" options={["Stage", "Alternance", "CDI", "CDD", "Freelance", "Temps plein", "Temps partiel"]} value={contracts} change={setContracts} />
          <Choices label="Mode de travail" options={["Sur site", "Hybride", "Télétravail"]} value={workplaces} change={setWorkplaces} />
          <fieldset>
            <legend className="mb-2 font-semibold">Sites à suivre · {sites.length} / 8</legend>
            <div className="grid gap-2 sm:grid-cols-2">
              {[...new Set([...Object.keys(initial.sources), ...initial.sites])].map(url => {
                const status = weekly.find(item => item.url === url);
                return (
                  <label key={url} title={url} className="flex cursor-pointer items-center gap-2 rounded-xl border border-slate-200 p-2.5 has-checked:border-brand has-disabled:opacity-50">
                    <input type="checkbox" className="size-4 shrink-0 accent-brand" checked={sites.includes(url)}
                      disabled={sites.length >= 8 && !sites.includes(url)} onChange={() => setSites(toggle(sites, url))} />
                    <span className="min-w-0 break-words">{initial.sources[url] || offerSite(url)}
                      <span className="block text-xs text-slate-500">{status?.pending ? "Actualisation…" : status?.failed ? "Échec de la dernière collecte" : status?.updated
                        ? status.jobs.length + " offre(s) · " + new Date(status.updated).toLocaleDateString("fr-FR") : initial.sources[url] ? offerSite(url) : url}</span>
                    </span>
                  </label>
                );
              })}
            </div>
            {initial.sites.some(url => !sites.includes(url)) && <p className="mt-2 text-amber-800">En enregistrant, tu retireras les offres collectées sur les sites décochés. Tes favoris seront conservés.</p>}
          </fieldset>
          <label className="block font-semibold">Actualisation automatique des sites
            <select value={sites.length ? days : 0} disabled={!sites.length} onChange={event => setDays(Number(event.target.value) as Preferences["days"])}
              className="mt-2 block w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal">
              <option value={0}>Désactivée</option><option value={1}>Chaque jour</option><option value={7}>Chaque semaine</option>
            </select>
          </label>
        </div>
        <div className="border-t border-slate-100 p-4">
          {error && <p role="alert" className="mb-2 text-red-700">{error}</p>}
          <div className="flex justify-end gap-4">
            <button type="button" disabled={busy} onClick={close}>Annuler</button>
            <button disabled={busy} className="rounded-full bg-brand px-5 py-2.5 font-semibold text-white">{busy ? "Enregistrement…" : "Enregistrer"}</button>
          </div>
        </div>
      </form>
    </dialog>
  );
}
