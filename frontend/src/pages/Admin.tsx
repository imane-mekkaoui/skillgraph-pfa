import { useEffect, useState } from "react";
import { Plus, Search, ShieldCheck } from "lucide-react";
import { authHeaders, currentSession, logoutAccount, type CandidateRole } from "../auth";

type Candidate = {
  id: number;
  name: string;
  email: string;
  role: CandidateRole;
};

const candidatesUrl = "/api/admin/candidates";

async function readResponse<T>(response: Response, fallback: string): Promise<T> {
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(typeof payload.detail === "string" ? payload.detail : fallback);
  }
  return payload as T;
}

export default function Admin() {
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [pending, setPending] = useState<number | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [editor, setEditor] = useState<Candidate | "new" | null>(null);
  const name = currentSession()?.name;

  useEffect(() => {
    const controller = new AbortController();
    fetch(candidatesUrl, { headers: authHeaders(), signal: controller.signal })
      .then((response) => readResponse<Candidate[]>(response, "Impossible de charger les candidats."))
      .then(setCandidates)
      .catch((problem: Error) => {
        if (!controller.signal.aborted) setError(problem.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, []);

  function openEditor(value: typeof editor) {
    setNotice("");
    setError("");
    setEditor(value);
  }

  async function requestChange(method: "POST" | "PUT" | "DELETE", candidate?: Candidate, body?: object) {
    if (method === "DELETE" && !window.confirm(
      `Supprimer définitivement le compte de ${candidate?.name} (${candidate?.email}) ainsi que ses CV, sessions et préférences ?`
    )) return;
    setPending(candidate?.id ?? 0);
    setNotice("");
    setError("");
    try {
      const response = await fetch(candidate ? `${candidatesUrl}/${candidate.id}` : candidatesUrl, {
        method,
        headers: { ...authHeaders(), "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (method === "DELETE" && response.ok) {
        setCandidates(items => items.filter(item => item.id !== candidate?.id));
        setNotice("Compte supprimé.");
        return;
      }
      const saved = await readResponse<Candidate>(response, "Vérifiez les champs et réessayez.");
      setCandidates(items => [...items.filter(item => item.id !== saved.id), saved]
        .sort((a, b) => a.name.localeCompare(b.name, "fr")));
      if (!candidate) setQuery("");
      setEditor(null);
      setNotice(`${saved.name} · Compte ${candidate ? "modifié" : "créé"}`);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Opération impossible.");
    } finally {
      setPending(null);
    }
  }

  const editing = editor && editor !== "new" ? editor : undefined;
  const busy = pending !== null;
  const needle = query.trim().toLowerCase();
  const visible = candidates.filter(({ name, email }) => `${name} ${email}`.toLowerCase().includes(needle));

  return (
    <div className="min-h-screen bg-[#fbfaff] text-ink">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 py-4">
          <div className="inline-flex items-center gap-2 font-semibold">
            <ShieldCheck size={22} className="text-brand" />
            JobMatch AI
          </div>
          <div className="flex items-center gap-4">
            <span className="text-sm text-slate-600">{name}</span>
            <button type="button" onClick={logoutAccount} className="rounded-full border border-slate-200 px-4 py-2 text-sm hover:bg-slate-50">
              Se déconnecter
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-5 py-10">
        <h1 className="text-3xl font-semibold tracking-tight">Administration</h1>
        <p className="mt-2 text-sm text-slate-600">Gérez les comptes candidats.</p>
        {!loading && (
          <dl className="mt-6 grid gap-3">
            <div className="rounded-2xl border border-slate-200 bg-white p-5">
              <dt className="text-sm text-slate-600">Candidats</dt>
              <dd className="mt-1 text-2xl font-semibold">{candidates.length}</dd>
            </div>
          </dl>
        )}
        <section className="mt-6 rounded-2xl border border-slate-200 bg-white">
          <div className="flex flex-wrap items-center justify-between gap-4 p-5">
            <h2 className="text-lg font-semibold">Comptes candidats</h2>
            <label className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2">
              <Search size={16} className="text-slate-500" />
              <span className="sr-only">Rechercher par nom ou e-mail</span>
              <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Nom ou e-mail" className="w-full text-sm" />
            </label>
            <button disabled={loading || busy || !!editor} onClick={() => openEditor("new")}
              className="inline-flex items-center gap-2 rounded-xl bg-violet-700 px-4 py-2 text-sm font-medium text-white hover:bg-violet-800 disabled:opacity-50">
              <Plus size={16} /> Ajouter un candidat
            </button>
          </div>
          {editor && (
            <form className="mx-5 mb-5 rounded-xl border border-violet-200 bg-violet-50 p-4 text-sm"
              onSubmit={event => {
                event.preventDefault();
                const fields = Object.fromEntries(new FormData(event.currentTarget));
                void requestChange(editing ? "PUT" : "POST", editing, fields);
              }}>
              <h3 className="mb-4 font-semibold">{editing ? "Modifier le candidat" : "Nouveau candidat"}</h3>
              <fieldset disabled={busy} className="grid gap-4 sm:grid-cols-2">
                <label>Nom complet
                  <input autoFocus required name="name" maxLength={120} defaultValue={editing?.name}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white p-2" />
                </label>
                <label>E-mail
                  <input required type="email" name="email" maxLength={254} defaultValue={editing?.email}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white p-2" />
                </label>
                {!editing && <label>Mot de passe initial
                  <input required type="password" name="password" autoComplete="new-password" minLength={8} maxLength={256}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white p-2" />
                  <span className="text-xs text-slate-600">Au moins 8 caractères, dont une lettre et un chiffre.</span>
                </label>}
                <div className="flex gap-4 sm:col-span-2">
                  <button className="rounded-lg bg-violet-700 px-4 py-2 text-white">{editing ? "Enregistrer" : "Créer le compte"}</button>
                  <button type="button" onClick={() => openEditor(null)}>Annuler</button>
                </div>
              </fieldset>
            </form>
          )}
          {notice && <p role="status" className="px-5 pb-3 text-sm text-emerald-700">{notice}</p>}
          {error && <p role="alert" className="px-5 pb-3 text-sm text-red-700">{error}</p>}
          {loading ? (
            <p role="status" className="px-5 pb-5 text-sm text-slate-600">Chargement des candidats…</p>
          ) : visible.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-y border-slate-200 bg-slate-50 text-slate-600">
                  <tr>
                    <th scope="col" className="px-5 py-3">Nom</th>
                    <th scope="col" className="px-5 py-3">E-mail</th>
                    <th scope="col" className="px-5 py-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {visible.map((candidate) => (
                    <tr key={candidate.id}>
                      <td className="px-5 py-3 font-medium">{candidate.name}</td>
                      <td className="px-5 py-3 text-slate-600">{candidate.email}</td>
                      <td className="whitespace-nowrap px-5 py-3">
                        <button disabled={busy || !!editor} onClick={() => openEditor(candidate)}
                          className="mr-4 text-violet-700 hover:underline disabled:opacity-50">Modifier</button>
                        <button disabled={busy || !!editor} onClick={() => void requestChange("DELETE", candidate)}
                          className="text-red-700 hover:underline disabled:opacity-50">Supprimer</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : !error && (
            <p className="px-5 pb-5 text-sm text-slate-600">{needle ? "Aucun candidat trouvé." : "Aucun compte candidat."}</p>
          )}
        </section>
      </main>
    </div>
  );
}
