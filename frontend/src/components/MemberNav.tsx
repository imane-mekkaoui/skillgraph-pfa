import { useEffect, useState } from "react";
import { Bell, Bot, Briefcase, ChevronDown, Heart, Home, UserRound } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { candidateRoleLabels, currentSession, logoutAccount } from "../auth";

const links = [
  { to: "/accueil", label: "Accueil", icon: Home },
  { to: "/offres", label: "Mes offres", icon: Briefcase },
  { to: "/favoris", label: "Favoris", icon: Heart },
  { to: "/assistant", label: "Assistant IA", icon: Bot },
  { to: "/profil", label: "Mon profil", icon: UserRound },
];

export function displayName() {
  const session = currentSession();
  const full = session?.name?.trim() || "Imane";
  return full.split(/\s+/)[0];
}

export function MemberNav() {
  const location = useLocation();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState(displayName);
  const role = currentSession()?.role;

  useEffect(() => {
    const refresh = () => setName(displayName());
    window.addEventListener("jobmatch-auth", refresh);
    return () => window.removeEventListener("jobmatch-auth", refresh);
  }, []);

  const initials = name.slice(0, 2).toUpperCase();

  return (
    <header className="sticky top-0 z-20 border-b border-slate-100 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-3 px-5 py-3">
        <Link to="/accueil" className="flex items-center gap-2.5 font-semibold tracking-tight">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-brand text-white">
            <Briefcase size={18} />
          </span>
          JobMatch AI
        </Link>
        <nav className="order-last flex w-full flex-wrap justify-center gap-x-4 gap-y-2 text-sm text-slate-500 md:order-none md:w-auto">
          {links.map((link) => {
            const Icon = link.icon;
            const active = location.pathname === link.to || location.pathname.startsWith(link.to + "/");
            return (
              <Link key={link.to} to={link.to} className={`inline-flex items-center gap-1.5 pb-1 ${active ? "border-b-2 border-brand font-semibold text-ink" : "hover:text-ink"}`}>
                <Icon size={15} />
                {link.label}
              </Link>
            );
          })}
        </nav>
        <div className="relative ml-auto flex items-center gap-3">
          <button type="button" className="grid h-9 w-9 place-items-center rounded-full text-slate-500 hover:bg-slate-50" aria-label="Notifications">
            <Bell size={18} />
          </button>
          <button type="button" className="inline-flex items-center gap-2" onClick={() => setOpen((value) => !value)}>
            <span className="grid h-9 w-9 place-items-center rounded-full bg-brand text-xs font-semibold text-white">{initials}</span>
            <span className="text-left text-sm font-medium">
              {name}
              {role && role !== "admin" ? (
                <span className="block text-xs font-normal text-slate-500">{candidateRoleLabels[role]}</span>
              ) : null}
            </span>
            <ChevronDown size={16} className="text-slate-400" />
          </button>
          {open ? (
            <button type="button" className="absolute top-11 right-0 rounded-xl border border-slate-100 bg-white px-4 py-2 text-sm shadow-lg" onClick={logoutAccount}>
              Se déconnecter
            </button>
          ) : null}
        </div>
      </div>
    </header>
  );
}
