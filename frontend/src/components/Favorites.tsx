import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { Heart } from "lucide-react";
import { authHeaders } from "../auth";
import { urlKey } from "../offers";
import type { JobOffer } from "./JobCard";

type Favorite = { id: number; offer: JobOffer };

function identities(offer: JobOffer) {
  const urls = [offer.url, ...(offer.sources || [])].map(urlKey).filter(Boolean);
  return urls.length ? urls : [JSON.stringify([offer.title, offer.company, offer.place, offer.description])];
}

function useFavoriteStore() {
  const [items, setItems] = useState<Favorite[]>([]);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const path = "/offers/favorites";
  useEffect(() => {
    let active = true;
    setBusy(true);
    setError("");
    fetch(path, { headers: authHeaders() }).then(async response => {
      if (!response.ok) throw new Error();
      const saved = await response.json();
      if (active) setItems(saved);
    }).catch(() => {
      if (active) setError("Impossible de charger tes favoris.");
    }).finally(() => {
      if (active) setBusy(false);
    });
    return () => { active = false; };
  }, [attempt]);

  const index = new Map(items.flatMap(item => identities(item.offer).map(key => [key, item.id] as const)));
  const find = (offer: JobOffer) => identities(offer).map(key => index.get(key)).find(Boolean);

  async function toggle(offer: JobOffer) {
    if (busy || error) return;
    const id = find(offer);
    setBusy(true);
    try {
      const response = await fetch(id ? path + "/" + id : path, id
        ? { method: "DELETE", headers: authHeaders() }
        : {
            method: "POST",
            headers: { ...authHeaders(), "Content-Type": "application/json" },
            body: JSON.stringify(offer),
          });
      if (!response.ok) throw new Error();
      if (id) setItems(previous => previous.filter(item => item.id !== id));
      else {
        const saved = await response.json();
        setItems(previous => [saved, ...previous]);
      }
    } catch {
      setError("La modification des favoris a échoué.");
    } finally {
      setBusy(false);
    }
  }
  return { items, busy, error, find, toggle, retry: () => setAttempt(value => value + 1) };
}

const Context = createContext<ReturnType<typeof useFavoriteStore> | null>(null);
export function FavoritesProvider({ children }: { children: ReactNode }) {
  const store = useFavoriteStore();
  return (
    <Context.Provider value={store}>
      {store.error && <div role="alert" className="bg-red-50 p-3 text-center text-sm text-red-800">
        {store.error} <button onClick={store.retry} className="underline">Recharger les favoris</button>
      </div>}
      {children}
    </Context.Provider>
  );
}

export function useFavorites() {
  const value = useContext(Context);
  if (!value) throw new Error("FavoritesProvider absent");
  return value;
}

export function FavoriteButton({ offer }: { offer: JobOffer }) {
  const { find, busy, error, toggle } = useFavorites();
  const saved = Boolean(find(offer));
  const label = saved ? "Retirer des favoris" : "Ajouter aux favoris";
  return (
    <button type="button" aria-label={label + " · " + offer.title} aria-pressed={saved}
      title={label} disabled={busy || Boolean(error)} onClick={() => toggle(offer)}
      className="grid size-10 shrink-0 place-items-center rounded-full text-brand hover:bg-brand/10 disabled:opacity-60">
      <Heart size={20} fill={saved ? "currentColor" : "none"} />
    </button>
  );
}
