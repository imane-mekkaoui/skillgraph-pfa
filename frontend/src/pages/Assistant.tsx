import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowUp, Bot, ExternalLink } from "lucide-react";
import { Link, Navigate } from "react-router-dom";
import { authHeaders, currentSession } from "../auth";
import { MemberNav } from "../components/MemberNav";

type Source = { id: number; title: string; excerpt: string; url: string | null };
type Reply = { answer: string; sources: Source[] };
type Turn = Reply & { question: string };

const suggestions = [
  "Quels métiers correspondent le mieux à mon profil ?",
  "Quelles compétences me manquent pour devenir Data Engineer ?",
  "Quelles compétences sont les plus demandées dans les offres collectées ?",
];

export default function Assistant() {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (turns.length || pending || error) end.current?.scrollIntoView({ block: "end" });
  }, [turns.length, pending, error]);

  if (!currentSession()) return <Navigate to="/login" replace />;

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = question.trim();
    if (!message || pending) return;

    setPending(message);
    setQuestion("");
    setError("");
    try {
      const response = await fetch("/rag/chat", {
        method: "POST",
        headers: { ...authHeaders(), "Content-Type": "application/json" },
        body: JSON.stringify({
          question: message,
          previous_questions: turns.slice(-3).map((turn) => turn.question),
        }),
      });
      const payload = await response.json().catch(() => null) as (Reply & { detail?: string }) | null;
      if (!response.ok || !payload?.answer) {
        const fallback = response.status === 404
          ? "La route de l’assistant est introuvable. Redémarrez l’API SkillGraph avec la dernière version."
          : "L’API SkillGraph ne répond pas correctement. Vérifiez qu’elle a terminé son démarrage, puis réessayez.";
        const detail = payload?.detail;
        throw new Error(response.status !== 404 && typeof detail === "string" ? detail : fallback);
      }
      setTurns((current) => [...current, { question: message, ...payload }]);
    } catch (cause) {
      setQuestion(message);
      setError(cause instanceof Error ? cause.message : "Impossible de joindre l’assistant.");
    } finally {
      setPending("");
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-b from-[#f7f4ff] to-white">
      <MemberNav />
      <main className="mx-auto max-w-4xl px-5 py-8 sm:py-12">
        <header className="mb-7 flex items-start gap-4">
          <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-brand text-white"><Bot size={23} /></span>
          <div>
            <h1 className="text-3xl font-semibold tracking-tight text-ink">Assistant IA</h1>
            <p className="mt-1.5 text-sm text-slate-600">Posez une question générale ou explorez votre profil, les métiers O*NET et les offres.</p>
          </div>
        </header>
        <section aria-label="Conversation" className="overflow-hidden rounded-3xl border border-violet-100 bg-white shadow-sm">
          <div className="min-h-64 space-y-6 p-5 sm:p-7" aria-live="polite" aria-relevant="additions">
            {!turns.length && !pending && !error && (
              <div className="space-y-2.5">
                {suggestions.map((suggestion) => (
                  <button key={suggestion} type="button" onClick={() => setQuestion(suggestion)} className="block rounded-xl border border-violet-100 bg-violet-50 px-4 py-2.5 text-left text-sm text-violet-900 hover:border-violet-300">
                    {suggestion}
                  </button>
                ))}
              </div>
            )}
            {turns.map((turn, index) => (
              <article key={index} className="space-y-3">
                <p className="ml-auto w-fit max-w-[90%] whitespace-pre-wrap break-words rounded-2xl bg-violet-100 px-4 py-3 text-sm text-violet-950">{turn.question}</p>
                <div className="rounded-2xl border border-slate-100 bg-slate-50 p-4 text-sm leading-relaxed text-slate-800">
                  <p className="whitespace-pre-wrap break-words">{turn.answer}</p>
                  {!!turn.sources.length && (
                    <section aria-label="Sources" className="mt-4 border-t border-slate-200 pt-3">
                      <h2 className="mb-2 font-semibold">Sources</h2>
                      {turn.sources.map((source) => (
                        <details key={source.id} className="mb-1 rounded-lg bg-white px-3 py-2">
                          <summary className="cursor-pointer font-medium text-violet-900">[{source.id}] {source.title}</summary>
                          <p className="my-2 whitespace-pre-wrap break-words text-slate-700">{source.excerpt}</p>
                          {source.url?.startsWith("/") ? (
                            <Link className="font-medium text-brand underline" to={source.url}>Ouvrir dans SkillGraph</Link>
                          ) : source.url ? (
                            <a href={source.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-brand underline">Ouvrir la source <ExternalLink size={13} /></a>
                          ) : null}
                        </details>
                      ))}
                    </section>
                  )}
                </div>
              </article>
            ))}
            {pending && (
              <div className="space-y-3">
                <p className="ml-auto w-fit max-w-[90%] whitespace-pre-wrap break-words rounded-2xl bg-violet-100 px-4 py-3 text-sm text-violet-950">{pending}</p>
                <p role="status" className="text-sm text-slate-500">Recherche des sources et préparation de la réponse…</p>
              </div>
            )}
            {error && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800">{error}</p>}
            <div ref={end} />
          </div>
          <form onSubmit={ask} className="flex items-end gap-3 border-t border-slate-100 p-4 sm:p-5">
            <label htmlFor="assistant-question" className="sr-only">Votre question</label>
            <textarea id="assistant-question" rows={2} maxLength={600} value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Posez votre question…" className="w-full resize-y rounded-xl border border-slate-200 px-3 py-2.5 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-violet-100" disabled={!!pending} required />
            <button type="submit" aria-label="Envoyer" title="Envoyer" disabled={!!pending || !question.trim()} className="grid size-11 shrink-0 place-items-center rounded-xl bg-brand text-white disabled:opacity-45">
              <ArrowUp size={20} />
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}
