import { useEffect, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { authHeaders, passwordProblems, registerAccount, rememberDeposit, type DepositedCv } from "../auth";
import { Navbar } from "../components/Navbar";

const PROFILE_KEY = "jobmatch-profile";

type Profile = {
  name: string;
  email: string;
  phone: string;
  about: string;
  skills: string;
  photo: string;
  age: string;
  sexe: string;
  situation_familiale: string;
  motorise: string;
  permis: string;
};

const EMPTY_PROFILE: Profile = {
  name: "",
  email: "",
  phone: "",
  about: "",
  skills: "",
  photo: "",
  age: "",
  sexe: "",
  situation_familiale: "",
  motorise: "",
  permis: "",
};

function readProfile(): Profile {
  try {
    const saved = JSON.parse(localStorage.getItem(PROFILE_KEY) || "null") as Partial<Profile> | null;
    return saved ? { ...EMPTY_PROFILE, ...saved } : { ...EMPTY_PROFILE };
  } catch {
    return { ...EMPTY_PROFILE };
  }
}

export default function Register() {
  const [profile, setProfile] = useState<Profile>(readProfile);
  const [found, setFound] = useState<Partial<Record<keyof Profile, boolean>>>({});
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [deposit, setDeposit] = useState<DepositedCv | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    localStorage.setItem(PROFILE_KEY, JSON.stringify(profile));
  }, [profile]);

  function setField(name: keyof Profile, value: string) {
    setProfile((current) => ({ ...current, [name]: value }));
    setFound((current) => ({ ...current, [name]: false }));
  }

  async function onCv(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) {
      return;
    }
    setLoading(true);
    setError("");
    setMessage("");
    const body = new FormData();
    body.append("file", file);
    try {
      const response = await fetch("/profile/cv", { method: "POST", headers: authHeaders(), body });
      const payload = (await response.json()) as Partial<Profile> & {
        skills?: string[] | string;
        detail?: string;
        deposit?: DepositedCv;
      };
      if (!response.ok) {
        throw new Error(payload.detail || "Le CV n'a pas pu être lu.");
      }
      const { deposit: received, ...fields } = payload;
      setDeposit(received?.full_text ? received : null);
      if (received?.deposit_id) {
        rememberDeposit(received.deposit_id);
      }
      const next: Profile = {
        ...EMPTY_PROFILE,
        ...fields,
        skills: Array.isArray(fields.skills) ? fields.skills.join(", ") : fields.skills || "",
      };
      setProfile(next);
      const marks: Partial<Record<keyof Profile, boolean>> = {};
      (Object.keys(EMPTY_PROFILE) as (keyof Profile)[]).forEach((key) => {
        marks[key] = Boolean(next[key]);
      });
      setFound(marks);
      setMessage("Profil rempli avec le CV. Les champs vides sont à saisir à la main.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impossible de joindre l'API.");
    } finally {
      setLoading(false);
    }
  }

  function onPhoto(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    const reader = new FileReader();
    reader.onload = () => setField("photo", String(reader.result || ""));
    reader.readAsDataURL(file);
  }

  return (
    <div className="min-h-screen bg-[#f6f4fb]">
      <Navbar />
      <main className="mx-auto max-w-4xl px-5 py-10">
        <h1 className="text-3xl font-semibold tracking-tight">S'inscrire</h1>
        <p className="mt-2 text-sm text-slate-500">Remplissez le formulaire, ou déposez un CV pour le remplir.</p>
        <label className="mt-6 inline-flex cursor-pointer rounded-full bg-brand px-4 py-3 text-sm font-semibold text-white">
          {loading ? "Lecture du CV…" : "Déposer un CV"}
          <input className="hidden" type="file" accept=".pdf,.docx,.txt,application/pdf,text/plain" onChange={onCv} disabled={loading} />
        </label>
        {message ? <p className="mt-3 text-sm text-slate-500">{message}</p> : null}
        {error ? <p className="mt-3 text-sm text-red-700">{error}</p> : null}
        <form
          className="mt-6 grid gap-6 rounded-3xl border border-slate-100 bg-white p-6 md:grid-cols-[200px_1fr]"
          onSubmit={async (event: FormEvent) => {
            event.preventDefault();
            const problem = await registerAccount(profile, password, deposit);
            if (problem) {
              setError(problem);
              return;
            }
            navigate("/accueil");
          }}
        >
          <div className="text-center">
            {profile.photo ? (
              <img src={profile.photo} alt="Photo de profil" className="mx-auto h-32 w-32 rounded-3xl object-cover" />
            ) : (
              <span className="mx-auto grid h-32 w-32 place-items-center rounded-3xl bg-brand-soft font-semibold text-brand">Photo</span>
            )}
            <label className="mt-3 block cursor-pointer text-sm font-semibold text-brand">
              {profile.photo ? "Changer la photo" : "Ajouter une photo"}
              <input className="hidden" type="file" accept="image/png,image/jpeg,image/webp" onChange={onPhoto} />
            </label>
            <p className="mt-1 text-xs text-slate-500">{found.photo ? "Trouvée dans le CV" : "Absente du CV : ajoutez-la ici"}</p>
          </div>
          <div className="grid gap-3">
            <TextField label="Nom" name="name" value={profile.name} found={found.name} onChange={setField} />
            <TextField label="E-mail" name="email" value={profile.email} found={found.email} onChange={setField} />
            <label className="text-sm">
              Mot de passe
              <input
                type="password"
                required
                minLength={8}
                className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-3"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </label>
            <ul className="grid gap-1 text-xs text-slate-500">
              {["8 caractères minimum", "une lettre", "un chiffre"].map((label) => {
                const ok = password.length > 0 && !passwordProblems(password).includes(label);
                return (
                  <li key={label} className={ok ? "text-emerald-700" : ""}>
                    {ok ? "✓" : "•"} {label}
                  </li>
                );
              })}
            </ul>
            <TextField label="Téléphone" name="phone" value={profile.phone} found={found.phone} onChange={setField} />
            <label className="text-sm">
              À propos
              {found.about ? <span className="ml-2 text-xs font-semibold text-brand">Trouvé dans le CV</span> : null}
              <textarea className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-3" rows={4} value={profile.about} onChange={(event) => setField("about", event.target.value)} />
            </label>
            <TextField label="Compétences" name="skills" value={profile.skills} found={found.skills} onChange={setField} placeholder="Excel, SAP, comptabilité" />
            <h2 className="mt-2 text-base font-semibold">Conditions personnelles</h2>
            <p className="text-sm text-slate-500">Remplies seulement si elles sont écrites dans le CV. Sinon, saisissez-les.</p>
            <TextField label="Âge" name="age" value={profile.age} found={found.age} onChange={setField} />
            <Choice label="Sexe" name="sexe" value={profile.sexe} found={found.sexe} onChange={setField} options={[["", "Non renseigné"], ["femme", "Femme"], ["homme", "Homme"]]} />
            <Choice label="Situation familiale" name="situation_familiale" value={profile.situation_familiale} found={found.situation_familiale} onChange={setField} options={[["", "Non renseigné"], ["célibataire", "Célibataire"], ["marié(e)", "Marié(e)"], ["non marié(e)", "Non marié(e)"]]} />
            <Choice label="Motorisé" name="motorise" value={profile.motorise} found={found.motorise} onChange={setField} options={[["", "Non renseigné"], ["oui", "Oui"], ["non", "Non"]]} />
            <Choice label="Permis" name="permis" value={profile.permis} found={found.permis} onChange={setField} options={[["", "Non renseigné"], ["oui", "Oui"], ["non", "Non"]]} />
            <button type="submit" className="mt-2 rounded-full bg-brand px-5 py-3 text-sm font-semibold text-white">
              S'inscrire
            </button>
            <Link to="/" className="text-sm font-semibold text-brand">
              Retour à l'accueil
            </Link>
          </div>
        </form>
      </main>
    </div>
  );
}

function TextField({
  label,
  name,
  value,
  found,
  onChange,
  placeholder,
}: {
  label: string;
  name: keyof Profile;
  value: string;
  found?: boolean;
  onChange: (name: keyof Profile, value: string) => void;
  placeholder?: string;
}) {
  return (
    <label className="text-sm">
      {label}
      {found ? <span className="ml-2 text-xs font-semibold text-brand">Trouvé dans le CV</span> : null}
      <input className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-3" value={value} placeholder={placeholder} onChange={(event) => onChange(name, event.target.value)} />
    </label>
  );
}

function Choice({
  label,
  name,
  value,
  found,
  onChange,
  options,
}: {
  label: string;
  name: keyof Profile;
  value: string;
  found?: boolean;
  onChange: (name: keyof Profile, value: string) => void;
  options: [string, string][];
}) {
  return (
    <label className="text-sm">
      {label}
      {found ? <span className="ml-2 text-xs font-semibold text-brand">Trouvé dans le CV</span> : null}
      <select className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-3" value={value} onChange={(event) => onChange(name, event.target.value)}>
        {options.map(([option, text]) => (
          <option key={option || "vide"} value={option}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}
