import { FavoritesProvider } from "./components/Favorites";
import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { currentSession, refreshSession, workspacePath, type Role } from "./auth";
import Admin from "./pages/Admin";
import Assistant from "./pages/Assistant";
import Dashboard from "./pages/Dashboard";
import Home from "./pages/Home";
import Login from "./pages/Login";
import { CareersPage, FavoritesPage, OffersPage } from "./pages/MemberPages";
import OfferDetail from "./pages/OfferDetail";
import Profile from "./pages/Profile";
import Register from "./pages/Register";

function RequireRole({ role }: { role: Role }) {
  const [checking, setChecking] = useState(() => Boolean(currentSession()));
  const [error, setError] = useState("");
  const [session, setSession] = useState(currentSession);
  const location = useLocation();

  useEffect(() => {
    let active = true;
    const sync = () => setSession(currentSession());
    const check = () => {
      setError("");
      void refreshSession()
        .catch(() => {
          if (active) setError("Impossible de vérifier votre session.");
        })
        .finally(() => {
          if (active) setChecking(false);
        });
    };
    check();
    window.addEventListener("jobmatch-auth", sync);
    window.addEventListener("storage", sync);
    window.addEventListener("focus", check);
    return () => {
      active = false;
      window.removeEventListener("jobmatch-auth", sync);
      window.removeEventListener("storage", sync);
      window.removeEventListener("focus", check);
    };
  }, [location.pathname]);

  if (!session) return <Navigate to="/login" replace />;
  if (checking) return <p className="p-6 text-slate-600" role="status">Vérification de la session…</p>;
  if (error) return <p className="p-6 text-red-700" role="alert">{error}</p>;
  const allowed = session.role === role;
  if (allowed && role === "candidate") return <FavoritesProvider key={session.token}><Outlet /></FavoritesProvider>;
  return allowed ? <Outlet key={`${session.token}:${session.role}`} /> : <Navigate to={workspacePath(session)} replace />;
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route element={<RequireRole role="candidate" />}>
          <Route path="/accueil" element={<Dashboard />} />
          <Route path="/offres" element={<OffersPage />} />
          <Route path="/offres/detail" element={<OfferDetail />} />
          <Route path="/metiers" element={<CareersPage />} />
          <Route path="/favoris" element={<FavoritesPage />} />
          <Route path="/profil" element={<Profile />} />
          <Route path="/assistant" element={<Assistant />} />
        </Route>
        <Route element={<RequireRole key="admin" role="admin" />}>
          <Route path="/admin" element={<Admin />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
