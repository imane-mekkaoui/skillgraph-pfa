import { ArrowRight, CloudUpload } from "lucide-react";
import { Link } from "react-router-dom";
import { HeroIllustration } from "./HeroIllustration";

export function Hero() {
  return (
    <section id="accueil" className="mx-auto grid max-w-6xl items-center gap-10 px-5 pt-14 pb-8 lg:grid-cols-[1.05fr_0.95fr] lg:pt-20">
      <div>
        <p className="inline-flex items-center rounded-full bg-brand-soft px-3 py-1 text-sm font-medium text-[#5b46b8]">
          Votre carrière, notre priorité ✨
        </p>
        <h1 className="mt-5 text-4xl leading-[1.08] font-semibold tracking-tight text-ink sm:text-5xl">
          Trouvez le métier
          <br />
          qui vous correspond
          <br />
          <span className="text-brand underline decoration-[#cfc3ff] decoration-4 underline-offset-8">vraiment</span>
        </h1>
        <p className="mt-5 max-w-md text-base leading-relaxed text-slate-500">
          Déposez votre CV et découvrez les offres d'emploi qui matchent vos compétences.
        </p>
        <div className="mt-8 flex flex-col items-start gap-3 sm:flex-row sm:items-center">
          <Link
            to="/register"
            className="flex min-w-[230px] items-center gap-3 rounded-2xl border border-dashed border-[#d9d0f5] bg-white px-4 py-3 shadow-[0_8px_24px_rgba(55,35,110,0.04)]"
          >
            <span className="grid h-10 w-10 place-items-center rounded-full bg-brand-soft text-brand">
              <CloudUpload size={18} />
            </span>
            <span>
              <strong className="block text-sm">Déposer mon CV</strong>
              <span className="text-xs text-slate-500">ou s'inscrire</span>
            </span>
          </Link>
          <Link
            to="/register"
            className="inline-flex items-center gap-1 rounded-full bg-brand px-5 py-3 text-sm font-semibold text-white hover:bg-[#5b3cf0]"
          >
            Commencer
            <ArrowRight size={16} />
          </Link>
        </div>
      </div>
      <HeroIllustration />
    </section>
  );
}
