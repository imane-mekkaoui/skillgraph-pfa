import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { loginAccount, workspacePath } from "../auth";
import { Navbar } from "../components/Navbar";

export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [notice, setNotice] = useState("");
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-[#fbfaff]">
      <Navbar />
      <main className="mx-auto max-w-md px-5 py-16">
        <h1 className="text-3xl font-semibold tracking-tight">Connexion</h1>
        <p className="mt-2 text-sm text-slate-500">Accédez à votre profil et à vos offres.</p>
        <form
          className="mt-8 space-y-4 rounded-3xl border border-slate-100 bg-white p-6 shadow-[0_10px_30px_rgba(55,35,110,0.04)]"
          onSubmit={async (event) => {
            event.preventDefault();
            const problem = await loginAccount(email, password);
            if (problem) {
              setNotice(problem);
              return;
            }
            navigate(workspacePath());
          }}
        >
          <label className="block text-sm">
            Adresse e-mail
            <input type="email" required value={email} onChange={(event) => setEmail(event.target.value)} className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-3" />
          </label>
          <label className="block text-sm">
            Mot de passe
            <input type="password" required minLength={8} value={password} onChange={(event) => setPassword(event.target.value)} className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-3" />
          </label>
          <button type="submit" className="w-full rounded-full bg-brand py-3 text-sm font-semibold text-white">
            Se connecter
          </button>
          {notice ? <p className="text-sm text-slate-500">{notice}</p> : null}
          <p className="text-center text-sm text-slate-500">
            Pas encore de compte ?{" "}
            <Link to="/register" className="font-semibold text-brand">
              S'inscrire
            </Link>
          </p>
        </form>
      </main>
    </div>
  );
}
