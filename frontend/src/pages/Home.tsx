import { Shield, Target, Zap } from "lucide-react";
import { BenefitCard } from "../components/BenefitCard";
import { Hero } from "../components/Hero";
import { Navbar } from "../components/Navbar";

const benefits = [
  { icon: Zap, title: "Analyse intelligente", text: "de vos compétences" },
  { icon: Target, title: "Offres ciblées", text: "selon votre profil" },
  { icon: Shield, title: "En toute confiance", text: "vos données sont sécurisées" },
];

const questions = [
  {
    ask: "Que se passe-t-il après l'inscription ?",
    answer: "Vous déposez un CV ou vous remplissez votre profil. Les offres compatibles arrivent ensuite, avec un score.",
  },
  {
    ask: "Faut-il tout écrire à la main ?",
    answer: "Le CV remplit ce qu'il contient. L'âge et les autres conditions se saisissent si elles ne sont pas écrites.",
  },
];

export default function Home() {
  return (
    <div className="min-h-screen bg-[radial-gradient(circle_at_82%_18%,#f4efff_0,transparent_28%),linear-gradient(#fff,#fbfaff)]">
      <Navbar />
      <main>
        <Hero />
        <section id="how-it-works" className="mx-auto grid max-w-4xl gap-8 px-5 py-12 sm:grid-cols-3">
          {benefits.map((benefit) => (
            <BenefitCard key={benefit.title} {...benefit} />
          ))}
        </section>
        <section id="faq" className="mx-auto max-w-2xl px-5 pt-2 pb-20">
          <h2 className="text-lg font-semibold">FAQ</h2>
          <div className="mt-4 space-y-4">
            {questions.map((item) => (
              <article key={item.ask}>
                <h3 className="text-sm font-semibold">{item.ask}</h3>
                <p className="mt-1 text-sm leading-relaxed text-slate-500">{item.answer}</p>
              </article>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
