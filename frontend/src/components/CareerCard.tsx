import { ArrowRight, Brain, ChartColumn, Database } from "lucide-react";
import type { LucideIcon } from "lucide-react";

const icons: Record<string, LucideIcon> = {
  "Data Scientist": ChartColumn,
  "Data Engineer": Database,
  "ML Engineer": Brain,
};

type CareerCardProps = {
  title: string;
  match: number;
  explanation?: string;
  onet_url?: string;
  common_skills?: string[];
  missing_skills?: string[];
};

export function CareerCard({ title, match, explanation, onet_url, common_skills, missing_skills }: CareerCardProps) {
  const Icon = icons[title] ?? ChartColumn;
  return (
    <article className="flex items-center gap-4 rounded-2xl border border-slate-100 bg-white px-4 py-4 shadow-[0_8px_24px_rgba(55,35,110,0.04)]">
      <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-brand-soft text-brand">
        <Icon size={20} />
      </span>
      <div className="min-w-0 flex-1">
        <h3 className="font-semibold">{title}</h3>
        <span className="mt-1 inline-flex rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700">
          {explanation ? `Score de pertinence · ${match}/100` : `${match}% Match`}
        </span>
        {explanation && (
          <details className="mt-2 text-sm leading-relaxed text-slate-600">
            <summary className="cursor-pointer font-medium text-brand">Pourquoi ce métier ?</summary>
            <p className="mt-2">{explanation}</p>
            {!!common_skills?.length && <p className="mt-2"><strong>En commun</strong> · {common_skills.join(", ")}</p>}
            {!!missing_skills?.length && <p className="mt-2"><strong>Non repérés dans ce CV</strong> · {missing_skills.join(", ")}</p>}
            <p className="my-2 text-xs">Le score sert à classer les métiers. Il ne prédit pas une embauche.</p>
            {onet_url && <a className="text-brand underline" href={onet_url} target="_blank" rel="noopener noreferrer">Consulter la fiche O*NET</a>}
          </details>
        )}
      </div>
      <ArrowRight size={18} className="text-slate-300" />
    </article>
  );
}
