import { useEffect, useState } from "react";
import type { ChangeEvent, ReactNode } from "react";
import { BarChart3, Briefcase, Check, GraduationCap, Lock, Mail, MapPin, Pencil, Phone, Star, UserRound } from "lucide-react";
import { authHeaders, passwordProblems } from "../auth";
import { MemberNav } from "../components/MemberNav";

type Entry = { title: string; organization: string; period: string };

type MemberProfile = {
  name: string;
  headline: string;
  location: string;
  email: string;
  phone: string;
  about: string;
  skills: string[];
  photo: string;
  experiences: Entry[];
  education: Entry[];
  cv_filename: string;
};

const EMPTY: MemberProfile = {
  name: "",
  headline: "",
  location: "",
  email: "",
  phone: "",
  about: "",
  skills: [],
  photo: "",
  experiences: [],
  education: [],
  cv_filename: "",
};

function completion(profile: MemberProfile) {
  const filled = [
    profile.name,
    profile.headline,
    profile.location,
    profile.about,
    profile.skills.length > 0,
    profile.experiences.length > 0,
    profile.education.length > 0,
    profile.photo,
  ].filter(Boolean).length;
  return Math.round((filled / 8) * 100);
}

function initials(name: string) {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  const letters = parts.slice(0, 2).map((part) => part[0]).join("");
  return (letters || "JM").toUpperCase();
}

function Card({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <section className="rounded-3xl border border-slate-100 bg-white p-6 shadow-[0_10px_30px_rgba(55,35,110,0.04)]">
      <h2 className="flex items-center gap-3 text-lg font-semibold">
        <span className="grid h-9 w-9 place-items-center rounded-xl bg-brand-soft text-brand">{icon}</span>
        {title}
      </h2>
      <div className="mt-4">{children}</div>
    </section>
  );
}

export default function Profile() {
  const [profile, setProfile] = useState<MemberProfile>(EMPTY);
  const [draft, setDraft] = useState<MemberProfile>(EMPTY);
  const [editing, setEditing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [moreSkills, setMoreSkills] = useState(false);
  const [moreExperiences, setMoreExperiences] = useState(false);
  const [moreEducation, setMoreEducation] = useState(false);
  const [skillsText, setSkillsText] = useState("");
  const [passwordText, setPasswordText] = useState("");

  function apply(next: MemberProfile) {
    setProfile(next);
    setDraft(next);
  }

  useEffect(() => {
    fetch("/profile", { headers: authHeaders() })
      .then(async (response) => {
        const payload = await response.json();
        if (!response.ok) {
          throw new Error(payload.detail || "Le profil n'est pas disponible.");
        }
        apply({ ...EMPTY, ...payload, skills: payload.skills || [], experiences: payload.experiences || [], education: payload.education || [] });
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  async function save() {
    const missing = passwordProblems(passwordText);
    if (passwordText && missing.length > 0) {
      setError(`Le mot de passe doit contenir : ${missing.join(", ")}.`);
      return;
    }
    const next = {
      ...draft,
      skills: skillsText.split(",").map((skill) => skill.trim()).filter(Boolean),
      password: passwordText,
    };
    setSaving(true);
    setError("");
    try {
      const response = await fetch("/profile", {
        method: "PUT",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify(next),
      });
      const payload = await response.json();
      if (!response.ok) {
        throw new Error(payload.detail || "Le profil n'a pas pu être enregistré.");
      }
      apply({ ...EMPTY, ...payload, skills: payload.skills || [], experiences: payload.experiences || [], education: payload.education || [] });
      setPasswordText("");
      setEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impossible de joindre l'API.");
    } finally {
      setSaving(false);
    }
  }

  async function onCv(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) {
      return;
    }
    setSaving(true);
    setError("");
    const body = new FormData();
    body.append("file", file);
    try {
      const uploaded = await fetch("/profile/cv", { method: "POST", headers: authHeaders(), body });
      if (!uploaded.ok) {
        const uploadPayload = await uploaded.json().catch(() => null);
        const fallback = uploaded.status >= 500
          ? `Le service de dépôt de CV est indisponible (HTTP ${uploaded.status}). Réessayez dans un instant.`
          : "Le CV n'a pas pu être lu.";
        throw new Error(typeof uploadPayload?.detail === "string" ? uploadPayload.detail : fallback);
      }
      const response = await fetch("/profile", { headers: authHeaders() });
      if (!response.ok) {
        const payload = await response.json().catch(() => null);
        throw new Error(typeof payload?.detail === "string" ? payload.detail : "Le profil n'a pas pu être relu.");
      }
      const payload = await response.json();
      apply({ ...EMPTY, ...payload, skills: payload.skills || [], experiences: payload.experiences || [], education: payload.education || [] });
      setEditing(false);
      window.dispatchEvent(new Event("jobmatch-cv-changed"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impossible de joindre l'API.");
    } finally {
      setSaving(false);
    }
  }

  const shown = editing ? draft : profile;
  const percent = completion(shown);
  const skills = moreSkills || editing ? shown.skills : shown.skills.slice(0, 8);
  const experiences = moreExperiences || editing ? shown.experiences : shown.experiences.slice(0, 1);
  const education = moreEducation || editing ? shown.education : shown.education.slice(0, 1);

  function updateEntry(key: "experiences" | "education", index: number, field: keyof Entry, value: string) {
    setDraft((current) => ({
      ...current,
      [key]: current[key].map((item, itemIndex) => (itemIndex === index ? { ...item, [field]: value } : item)),
    }));
  }

  return (
    <div className="min-h-screen bg-[radial-gradient(circle_at_82%_8%,#efe8ff_0,transparent_28%),linear-gradient(#f7f4ff,#fbfaff)]">
      <MemberNav />
      <main className="mx-auto max-w-6xl px-5 py-10">
        <div className="flex flex-wrap items-start justify-between gap-6">
          <div>
            <h1 className="text-4xl font-semibold tracking-tight">Mon profil</h1>
            <p className="mt-2 text-slate-500">Consultez et gérez vos informations professionnelles.</p>
          </div>
          <div className="w-full max-w-xs rounded-full border border-white bg-white px-4 py-3 shadow-[0_10px_30px_rgba(55,35,110,0.06)]">
            <p className="flex items-center gap-2 text-sm font-semibold">
              <BarChart3 size={16} className="text-brand" />
              Profil complété à {percent} %
            </p>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-brand-soft">
              <div className="h-full rounded-full bg-brand" style={{ width: `${percent}%` }} />
            </div>
          </div>
        </div>

        {loading ? <p className="mt-8 text-sm font-medium text-brand">Lecture du profil…</p> : null}
        {error ? <p className="mt-6 text-sm text-red-700">{error}</p> : null}

        <div className="mt-8 grid items-start gap-6 lg:grid-cols-[300px_1fr]">
          <div className="space-y-5">
            <section className="rounded-3xl border border-slate-100 bg-white px-6 py-8 text-center shadow-[0_10px_30px_rgba(55,35,110,0.04)]">
              {shown.photo ? (
                <img src={shown.photo} alt="" className="mx-auto h-28 w-28 rounded-full object-cover" />
              ) : (
                <span className="mx-auto grid h-28 w-28 place-items-center rounded-full bg-brand text-3xl font-semibold text-white">{initials(shown.name)}</span>
              )}
              {editing ? (
                <div className="mt-5 space-y-2 text-left">
                  <input value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" placeholder="Nom" />
                  <input value={draft.headline} onChange={(event) => setDraft({ ...draft, headline: event.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" placeholder="Métier recherché" />
                  <input value={draft.location} onChange={(event) => setDraft({ ...draft, location: event.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" placeholder="Localisation" />
                  <input value={draft.email} onChange={(event) => setDraft({ ...draft, email: event.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" placeholder="E-mail" />
                  <input value={draft.phone} onChange={(event) => setDraft({ ...draft, phone: event.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" placeholder="Téléphone" />
                  <input type="password" value={passwordText} onChange={(event) => setPasswordText(event.target.value)} className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" placeholder="Nouveau mot de passe" />
                </div>
              ) : (
                <>
                  <h2 className="mt-5 text-xl font-semibold">{shown.name || "Nom à compléter"}</h2>
                  <p className="mt-1 text-sm text-slate-500">{shown.headline || "Métier recherché à compléter"}</p>
                  <div className="mt-4 space-y-2 text-left text-sm text-slate-600">
                    <p className="inline-flex items-center gap-1.5">
                      <MapPin size={14} className="text-brand" />
                      {shown.location || "Localisation à compléter"}
                    </p>
                    <p className="flex items-center gap-1.5 break-all">
                      <Mail size={14} className="shrink-0 text-brand" />
                      {shown.email || "E-mail à compléter"}
                    </p>
                    <p className="flex items-center gap-1.5">
                      <Phone size={14} className="text-brand" />
                      {shown.phone || "Téléphone à compléter"}
                    </p>
                    <p className="flex items-center gap-1.5">
                      <Lock size={14} className="text-brand" />
                      Mot de passe · ••••••••
                    </p>
                  </div>
                </>
              )}
              {editing ? (
                <div className="mt-6 grid gap-2">
                  <button type="button" className="rounded-full bg-brand px-4 py-3 text-sm font-semibold text-white" onClick={save} disabled={saving}>
                    {saving ? "Enregistrement…" : "Enregistrer"}
                  </button>
                  <button type="button" className="rounded-full border border-slate-200 px-4 py-3 text-sm font-semibold" onClick={() => { setDraft(profile); setPasswordText(""); setEditing(false); }}>
                    Annuler
                  </button>
                </div>
              ) : (
                <button type="button" className="mt-6 inline-flex w-full items-center justify-center gap-2 rounded-full bg-brand px-4 py-3 text-sm font-semibold text-white" onClick={() => { setSkillsText(profile.skills.join(", ")); setEditing(true); }}>
                  <Pencil size={16} />
                  Modifier mon profil
                </button>
              )}
            </section>

            <section className="rounded-3xl border border-slate-100 bg-white p-5 shadow-[0_10px_30px_rgba(55,35,110,0.04)]">
              <h2 className="flex items-center gap-2 font-semibold">
                <span className="grid h-8 w-8 place-items-center rounded-xl bg-brand-soft text-brand">
                  <UserRound size={16} />
                </span>
                Mon CV
              </h2>
              <p className="mt-4 flex items-start gap-2 rounded-2xl bg-emerald-50 px-3 py-3 text-sm text-emerald-700">
                <Check size={16} className="mt-0.5 shrink-0" />
                <span>
                  {shown.cv_filename ? "CV analysé avec succès" : "Aucun CV déposé"}
                  <span className="mt-1 block text-xs text-emerald-600">{shown.cv_filename || "Déposez le fichier pour remplir la page."}</span>
                </span>
              </p>
              <label className="mt-4 flex cursor-pointer items-center justify-center rounded-full border border-slate-200 px-4 py-3 text-sm font-semibold">
                {saving ? "Lecture du CV…" : "Mettre à jour mon CV"}
                <input className="hidden" type="file" accept=".pdf,.docx,.txt,application/pdf,text/plain" onChange={onCv} disabled={saving} />
              </label>
            </section>
          </div>

          <div className="space-y-5">
            <Card icon={<UserRound size={16} />} title="À propos">
              {editing ? (
                <textarea value={draft.about} onChange={(event) => setDraft({ ...draft, about: event.target.value })} rows={4} className="w-full rounded-2xl border border-slate-200 px-3 py-2 text-sm" />
              ) : (
                <p className="leading-7 text-slate-600">{shown.about || "Le résumé extrait du CV apparaîtra ici."}</p>
              )}
            </Card>

            <Card icon={<Star size={16} />} title="Compétences">
              {editing ? (
                <input
                  value={skillsText}
                  onChange={(event) => setSkillsText(event.target.value)}
                  className="w-full rounded-2xl border border-slate-200 px-3 py-2 text-sm"
                  placeholder="Python, SQL, Docker"
                />
              ) : (
                <div className="flex flex-wrap gap-2">
                  {skills.map((skill) => (
                    <span key={skill} className="rounded-full bg-brand-soft px-3 py-1.5 text-sm text-brand">{skill}</span>
                  ))}
                  {shown.skills.length === 0 ? <p className="text-sm text-slate-500">Aucune compétence extraite.</p> : null}
                </div>
              )}
              {!editing && shown.skills.length > 8 ? (
                <button type="button" className="mt-3 text-sm font-medium text-brand" onClick={() => setMoreSkills((value) => !value)}>
                  {moreSkills ? "Voir moins" : "Voir plus"}
                </button>
              ) : null}
            </Card>

            <Card icon={<Briefcase size={16} />} title="Expériences">
              <div className="space-y-4">
                {experiences.map((item, index) => (
                  <article key={`${item.title}-${index}`} className="flex gap-3">
                    <span className="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full bg-brand" />
                    {editing ? (
                      <div className="grid flex-1 gap-2">
                        <input value={item.title} onChange={(event) => updateEntry("experiences", index, "title", event.target.value)} className="rounded-xl border border-slate-200 px-3 py-2 text-sm" placeholder="Poste" />
                        <input value={item.organization} onChange={(event) => updateEntry("experiences", index, "organization", event.target.value)} className="rounded-xl border border-slate-200 px-3 py-2 text-sm" placeholder="Organisation" />
                        <input value={item.period} onChange={(event) => updateEntry("experiences", index, "period", event.target.value)} className="rounded-xl border border-slate-200 px-3 py-2 text-sm" placeholder="Période" />
                      </div>
                    ) : (
                      <div>
                        <h3 className="font-semibold">{item.title}</h3>
                        <p className="mt-1 text-sm text-slate-500">{[item.organization, item.period].filter(Boolean).join(" · ")}</p>
                      </div>
                    )}
                  </article>
                ))}
                {shown.experiences.length === 0 ? <p className="text-sm text-slate-500">Aucune expérience extraite.</p> : null}
              </div>
              {!editing && shown.experiences.length > 1 ? (
                <button type="button" className="mt-3 text-sm font-medium text-brand" onClick={() => setMoreExperiences((value) => !value)}>
                  {moreExperiences ? "Voir moins" : "Voir les autres expériences"}
                </button>
              ) : null}
            </Card>

            <Card icon={<GraduationCap size={16} />} title="Formation">
              <div className="space-y-4">
                {education.map((item, index) => (
                  <article key={`${item.title}-${index}`} className="flex gap-3">
                    <span className="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full bg-brand" />
                    {editing ? (
                      <div className="grid flex-1 gap-2">
                        <input value={item.title} onChange={(event) => updateEntry("education", index, "title", event.target.value)} className="rounded-xl border border-slate-200 px-3 py-2 text-sm" placeholder="Diplôme" />
                        <input value={item.organization} onChange={(event) => updateEntry("education", index, "organization", event.target.value)} className="rounded-xl border border-slate-200 px-3 py-2 text-sm" placeholder="Établissement" />
                        <input value={item.period} onChange={(event) => updateEntry("education", index, "period", event.target.value)} className="rounded-xl border border-slate-200 px-3 py-2 text-sm" placeholder="Période" />
                      </div>
                    ) : (
                      <div>
                        <h3 className="font-semibold">{item.title}</h3>
                        <p className="mt-1 text-sm text-slate-500">{[item.organization, item.period].filter(Boolean).join(" · ")}</p>
                      </div>
                    )}
                  </article>
                ))}
                {shown.education.length === 0 ? <p className="text-sm text-slate-500">Aucune formation extraite.</p> : null}
              </div>
              {!editing && shown.education.length > 1 ? (
                <button type="button" className="mt-3 text-sm font-medium text-brand" onClick={() => setMoreEducation((value) => !value)}>
                  {moreEducation ? "Voir moins" : "Voir les autres formations"}
                </button>
              ) : null}
            </Card>
          </div>
        </div>
      </main>
    </div>
  );
}
