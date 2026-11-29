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
};

export function CareerCard({ title, match }: CareerCardProps) {
  const Icon = icons[title] ?? ChartColumn;
  return (
    <article className="flex items-center gap-4 rounded-2xl border border-slate-100 bg-white px-4 py-4 shadow-[0_8px_24px_rgba(55,35,110,0.04)]">
      <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-brand-soft text-brand">
        <Icon size={20} />
      </span>
      <div className="min-w-0 flex-1">
        <h3 className="font-semibold">{title}</h3>
        <span className="mt-1 inline-flex rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700">{match}% Match</span>
      </div>
      <ArrowRight size={18} className="text-slate-300" />
    </article>
  );
}
