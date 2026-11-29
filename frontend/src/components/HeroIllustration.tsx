import illustration from "../assets/hero-illustration.png";

export function HeroIllustration({ className = "mx-auto w-full max-w-[520px]" }: { className?: string }) {
  return (
    <img
      src={illustration}
      alt="Jeune professionnelle qui consulte des offres correspondant à son profil"
      className={className}
    />
  );
}
