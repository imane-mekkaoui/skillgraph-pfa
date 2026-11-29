import type { LucideIcon } from "lucide-react";

type BenefitCardProps = {
  icon: LucideIcon;
  title: string;
  text: string;
};

export function BenefitCard({ icon: Icon, title, text }: BenefitCardProps) {
  return (
    <article className="px-4 text-center">
      <span className="mx-auto grid h-11 w-11 place-items-center rounded-full bg-brand-soft text-brand">
        <Icon size={18} />
      </span>
      <h2 className="mt-3 text-base font-semibold">{title}</h2>
      <p className="mt-1 text-sm text-slate-500">{text}</p>
    </article>
  );
}
