import type { JobOffer } from "./components/JobCard";

export type ApiJob = {
  title: string;
  company: string;
  location: string;
  url?: string;
  logo?: string;
  published?: string;
  workplace?: string;
  contract?: string;
  salary?: string;
  description?: string;
  score: number | null;
  percentile?: number;
  common_skills?: string[];
  sources?: string[];
  origins?: string[];
};

export function plain(text?: string) {
  return (text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
}

export function percent(score: number | null) {
  return Math.round(Math.min(1, Math.max(0, Number(score) || 0)) * 100);
}

export function urlKey(value?: string) {
  if (!value || !/^https?:\/\//i.test(value)) return "";
  try {
    const url = new URL(value);
    for (const key of Array.from(url.searchParams.keys())) {
      if (/^(utm_.*|gclid|fbclid|trk|trackingId|refId)$/i.test(key)) url.searchParams.delete(key);
    }
    url.searchParams.sort();
    return url.host.replace(/^www\./, "") + url.pathname.replace(/\/$/, "") + url.search + url.hash;
  } catch {
    return "";
  }
}

function similar(a: ApiJob, b: ApiJob) {
  if (!a.company || !a.location || /non indiqu|inconnu/i.test(a.company + a.location)) return false;
  if (a.contract && b.contract && plain(a.contract) !== plain(b.contract)) return false;
  if (a.workplace && b.workplace && plain(a.workplace) !== plain(b.workplace)) return false;
  const words = (job: ApiJob) => new Set(plain(job.description).match(/[\p{L}\d]+/gu));
  const left = words(a);
  const right = words(b);
  if (Math.min(left.size, right.size) < 12) return false;
  const overlap = [...left].filter(word => right.has(word)).length;
  return overlap / (left.size + right.size - overlap) >= 0.85;
}

// Conserver l'annonce la mieux classée et tous les liens distincts pour postuler.
export function groupJobs(jobs: ApiJob[]) {
  const byUrl = new Map<string, ApiJob>();
  const byTitle = new Map<string, ApiJob[]>();
  const result: ApiJob[] = [];
  for (const job of [...jobs].sort((a, b) => (b.score ?? -1) - (a.score ?? -1))) {
    const key = JSON.stringify([job.title, job.company, job.location].map(plain));
    const matches = byTitle.get(key) || [];
    const link = urlKey(job.url);
    let item = (link && byUrl.get(link)) || matches.find(other => similar(job, other));
    if (!item) {
      item = { ...job, url: link ? job.url : "", sources: [], origins: [] };
      result.push(item);
      matches.push(item);
      byTitle.set(key, matches);
    }
    if (link && !byUrl.has(link)) {
      item.url ||= job.url;
      item.sources!.push(job.url!);
      byUrl.set(link, item);
    }
    item.origins = [...new Set([...item.origins!, ...(job.origins || [])])];
    item.description ||= job.description;
    item.contract ||= job.contract;
    item.workplace ||= job.workplace;
    item.logo ||= job.logo;
  }
  return result;
}

export function toOffer(job: ApiJob): JobOffer {
  return {
    title: job.title,
    company: job.company || "Entreprise non indiquée",
    place: job.location || "Lieu non indiqué",
    workplace: job.workplace || "",
    contract: job.contract || "",
    published: job.published || "",
    salary: job.salary || "",
    description: job.description || "",
    match: job.score == null ? null : percent(job.score),
    skills: job.common_skills || [],
    url: job.url || "",
    sources: job.sources,
    logo: job.logo || "",
  };
}
