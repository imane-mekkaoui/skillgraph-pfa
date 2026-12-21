const SESSION_KEY = "jobmatch-session";

export type CandidateRole = "candidate";
export type Role = CandidateRole | "admin";

export const candidateRoleLabels: Record<CandidateRole, string> = {
  candidate: "Candidat",
};

export type Session = {
  name: string;
  email: string;
  token: string;
  role: Role;
};

export type DepositedCv = {
  deposit_id?: string;
  filename: string;
  full_text: string;
  skills: string[];
  onet_skills: unknown[];
};

const DEPOSIT_KEY = "jobmatch-deposit";

export function rememberDeposit(id: string) {
  if (id) {
    sessionStorage.setItem(DEPOSIT_KEY, id);
  }
}

function readJson<T>(key: string): T | null {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

export function currentSession(): Session | null {
  const session = readJson<Session>(SESSION_KEY);
  if (!session?.token) {
    return null;
  }
  return { ...session, role: session.role === "admin" ? "admin" : "candidate" };
}

export function workspacePath(session = currentSession()) {
  return session?.role === "admin" ? "/admin" : "/accueil";
}

export function authHeaders(): HeadersInit {
  const session = currentSession();
  return session ? { Authorization: `Bearer ${session.token}` } : {};
}

export function passwordProblems(password: string): string[] {
  const missing: string[] = [];
  if (password.length < 8) {
    missing.push("8 caractères minimum");
  }
  if (!/[A-Za-zÀ-ÖØ-öø-ÿ]/.test(password)) {
    missing.push("une lettre");
  }
  if (!/\d/.test(password)) {
    missing.push("un chiffre");
  }
  return missing;
}

function saveSession(session: Session) {
  localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  window.dispatchEvent(new Event("jobmatch-auth"));
}

async function postAuth(path: string, body: unknown): Promise<string> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = (await response.json()) as Session & { detail?: string };
  if (!response.ok || !payload.token) {
    return payload.detail || "Impossible d'enregistrer le compte.";
  }
  saveSession({ name: payload.name, email: payload.email, token: payload.token, role: payload.role });
  sessionStorage.removeItem(DEPOSIT_KEY);
  return "";
}

export async function refreshSession() {
  const session = currentSession();
  if (!session) {
    return;
  }
  const response = await fetch("/auth/session", { headers: { Authorization: `Bearer ${session.token}` } });
  if (response.status === 401) {
    if (currentSession()?.token === session.token) {
      logoutAccount();
    }
    return;
  }
  if (!response.ok) {
    throw new Error("Impossible de vérifier votre session.");
  }
  const { name, email, role } = (await response.json()) as Omit<Session, "token">;
  const latest = currentSession();
  if (latest?.token === session.token && (latest.role !== role || latest.name !== name || latest.email !== email)) {
    saveSession({ name, email, role, token: session.token });
  }
}

export function registerAccount(
  profile: Record<string, string>,
  password: string,
  cv: DepositedCv | null,
): Promise<string> {
  const name = profile.name.trim();
  const email = profile.email.trim().toLowerCase();
  if (!name || !email) {
    return Promise.resolve("Le nom et l'e-mail sont nécessaires.");
  }
  const missing = passwordProblems(password);
  if (missing.length > 0) {
    return Promise.resolve(`Le mot de passe doit contenir : ${missing.join(", ")}.`);
  }
  return postAuth("/auth/register", {
    name,
    email,
    password,
    profile: { ...profile, name, email },
    cv,
    deposit_id: sessionStorage.getItem(DEPOSIT_KEY) || cv?.deposit_id || "",
  });
}

export function loginAccount(email: string, password: string): Promise<string> {
  return postAuth("/auth/login", {
    email: email.trim().toLowerCase(),
    password,
    deposit_id: sessionStorage.getItem(DEPOSIT_KEY) || "",
  });
}

export function logoutAccount() {
  localStorage.removeItem(SESSION_KEY);
  window.dispatchEvent(new Event("jobmatch-auth"));
}
