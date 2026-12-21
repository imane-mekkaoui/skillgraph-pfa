import { useEffect, useState } from "react";
import { ArrowRight, Briefcase } from "lucide-react";
import { Link } from "react-router-dom";
import { currentSession, logoutAccount, workspacePath, type Session } from "../auth";

const links = [
  { href: "/#accueil", label: "Accueil" },
  { href: "/#how-it-works", label: "Comment ça marche" },
  { href: "/#faq", label: "FAQ" },
];

export function Navbar() {
  const [session, setSession] = useState<Session | null>(() => currentSession());

  useEffect(() => {
    const refresh = () => setSession(currentSession());
    window.addEventListener("jobmatch-auth", refresh);
    window.addEventListener("storage", refresh);
    return () => {
      window.removeEventListener("jobmatch-auth", refresh);
      window.removeEventListener("storage", refresh);
    };
  }, []);

  return (
    <header className="sticky top-0 z-20 border-b border-slate-100 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-3 px-5 py-4">
        <Link to="/" className="flex items-center gap-2.5 font-semibold tracking-tight">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-brand text-white">
            <Briefcase size={18} strokeWidth={2.2} />
          </span>
          JobMatch AI
        </Link>
        <nav className="order-last flex w-full items-center justify-center gap-6 text-sm text-slate-500 md:order-none md:w-auto md:justify-start">
          {links.map((link) => (
            <a key={link.href} href={link.href} className="transition-colors hover:text-ink">
              {link.label}
            </a>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-2">
          {session ? (
            <>
              <Link to={workspacePath(session)} className="text-sm font-semibold text-brand">
                {session.role === "admin" ? "Administration" : "Mon espace"}
              </Link>
              <button type="button" className="rounded-full border border-slate-200 px-4 py-2 text-sm hover:bg-slate-50" onClick={logoutAccount}>
                Se déconnecter
              </button>
            </>
          ) : (
            <>
              <Link to="/login" className="rounded-full border border-slate-200 px-4 py-2 text-sm hover:bg-slate-50">
                Se connecter
              </Link>
              <Link
                to="/register"
                className="inline-flex items-center gap-1 rounded-full bg-brand px-4 py-2 text-sm font-semibold text-white hover:bg-[#5b3cf0]"
              >
                S'inscrire
                <ArrowRight size={16} />
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
