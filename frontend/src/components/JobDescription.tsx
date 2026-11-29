type Field = { label: string; value: string };

export type DescriptionBlock =
  | { type: "heading"; text: string }
  | { type: "paragraph"; text: string }
  | { type: "list"; ordered: boolean; items: string[] }
  | { type: "fields"; items: Field[] };

type Token =
  | { kind: "blank" }
  | { kind: "bullet"; ordered: boolean; text: string }
  | { kind: "heading"; text: string }
  | { kind: "field"; label: string; value: string }
  | { kind: "text"; text: string };

const BOLD_LINE = /^\*\*[^*]{1,80}\*\*:?$/;
const BULLET = /^[-•·▪●*]\s+(.*)$/;
const NUMBERED = /^\d+[.)]\s+(.*)$/;
const HASH = /^#{1,6}\s+/;

// Étiquettes et lignes de métadonnées ajoutées par les scrapers (déjà affichées ailleurs).
const BARE_LABEL =
  /^(job industry|job function|seniority level|employment type|experience requirements|education requirements|applicant locations|employer links|job type|industries)$/i;
const META_LINE = /^(no requirements$|type d'emploi\s*:|publié le\s)/i;

// Libellés « clé / valeur » (ex. Date, Direction, Contrat, Localisation) sur deux lignes.
const FIELD_LABEL =
  /^(date|date de publication|date limite|direction|contrat|type de contrat|localisation|lieu|fonction|secteur|salaire|r[ée]mun[ée]ration|niveau d'[ée]tudes?|exp[ée]rience|dur[ée]e|poste|r[ée]f[ée]rence|d[ée]partement|statut|cat[ée]gorie|entreprise|location|contract|contract type|salary|department|experience|job title|sector|function|reference|employment type|job type|company)$/i;

// Titres de section courants, même sans deux-points ni saut de ligne autour.
const SECTION_KEYWORD =
  /^(profil|missions?\b|responsabilit|comp[ée]tences|qualifications|avantages|description|contexte|key responsibilities|requirements|nice to have|what we offer|we offer|who we are|about us|your profile|job description|vos missions|votre profil|ce que|pourquoi|le poste|your role|benefits|pr[ée]requis|formation|exp[ée]rience)/i;

// Retire le markdown brut (gras, liens, astérisques) pour ne garder que le texte.
function clean(text: string): string {
  return text
    .replace(/\u00a0/g, " ")
    .replace(/\[([^\]]+)\]\(https?:\/\/[^)]+\)/g, "$1")
    .replace(/\*/g, "")
    .replace(/\s{2,}/g, " ")
    .trim();
}

function stripMetadata(lines: string[]): string[] {
  const out = [...lines];
  for (let i = 0; i < out.length; i++) {
    const bare = out[i].replace(HASH, "").replace(/\*/g, "").trim();
    if (META_LINE.test(bare)) {
      out[i] = "";
    } else if (BARE_LABEL.test(bare)) {
      out[i] = "";
      // La valeur suivante (courte, sans point final) appartient à l'étiquette.
      for (let j = i + 1; j < out.length && out[j] !== ""; j++) {
        if (out[j].length > 80 || /[.!?]$/.test(out[j])) break;
        out[j] = "";
      }
    }
  }
  return out;
}

function isFieldLabel(text: string): boolean {
  return FIELD_LABEL.test(text.replace(/\s*:$/, ""));
}

function titleLike(text: string): boolean {
  const words = text.split(" ").length;
  return text.endsWith(":") || text.endsWith("?") || (/^[A-ZÀ-Ý0-9]/.test(text) && words <= 6);
}

function tokenize(lines: string[]): Token[] {
  const tokens: Token[] = [];
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (!line) {
      tokens.push({ kind: "blank" });
      continue;
    }

    const bullet = BULLET.exec(line);
    const numbered = NUMBERED.exec(line);
    if (bullet || numbered) {
      const text = clean(bullet ? bullet[1] : numbered ? numbered[1] : "");
      if (text) tokens.push({ kind: "bullet", ordered: Boolean(numbered), text });
      continue;
    }

    const plain = clean(line.replace(HASH, ""));
    if (!plain || /^[\W_]+$/.test(plain)) {
      tokens.push({ kind: "blank" });
      continue;
    }

    // Paire libellé / valeur : la valeur est la ligne suivante si elle n'est pas un autre libellé.
    if (isFieldLabel(plain)) {
      const next = lines[i + 1] ?? "";
      const value = clean(next.replace(HASH, ""));
      if (value && value.length <= 160 && !isFieldLabel(value) && !/^[\W_]+$/.test(value)) {
        tokens.push({ kind: "field", label: plain.replace(/\s*:$/, ""), value });
        i++;
      }
      continue;
    }

    const prevBlank = i === 0 || lines[i - 1] === "";
    const nextBlank = i === lines.length - 1 || lines[i + 1] === "";
    const words = plain.split(" ").length;
    const short = plain.length <= 80;
    const isHeading =
      HASH.test(line) ||
      BOLD_LINE.test(line) ||
      (short && plain.endsWith(":")) ||
      (short && words <= 8 && SECTION_KEYWORD.test(plain) && !/[.!?]$/.test(plain)) ||
      (prevBlank && nextBlank && plain.length <= 60 && titleLike(plain) && !/[.,;!]$/.test(plain));

    if (isHeading) {
      tokens.push({ kind: "heading", text: plain.replace(/\s*:$/, "") });
    } else {
      tokens.push({ kind: "text", text: plain });
    }
  }
  return tokens;
}

// Regroupe des lignes de texte consécutives en paragraphes (une phrase qui se termine reste seule).
function paragraphsFrom(lines: string[]): DescriptionBlock[] {
  const out: DescriptionBlock[] = [];
  let current = "";
  for (const line of lines) {
    if (current && !/[.!?:;»)]$/.test(current)) {
      current = `${current} ${line}`;
    } else {
      if (current) out.push({ type: "paragraph", text: current });
      current = line;
    }
  }
  if (current) out.push({ type: "paragraph", text: current });
  return out;
}

/** Découpe une description brute en titres, champs clé/valeur, listes et paragraphes. */
export function parseDescription(raw: string): DescriptionBlock[] {
  const lines = stripMetadata(raw.replace(/\r/g, "").split("\n").map((line) => line.trim()));
  const tokens = tokenize(lines);
  const blocks: DescriptionBlock[] = [];
  let i = 0;

  while (i < tokens.length) {
    const token = tokens[i];

    if (token.kind === "blank") {
      i++;
    } else if (token.kind === "heading") {
      blocks.push({ type: "heading", text: token.text });
      i++;
    } else if (token.kind === "field") {
      const items: Field[] = [];
      for (; i < tokens.length; i++) {
        const cur = tokens[i];
        if (cur.kind !== "field") break;
        items.push({ label: cur.label, value: cur.value });
      }
      blocks.push({ type: "fields", items });
    } else if (token.kind === "bullet") {
      const ordered = token.ordered;
      const items: string[] = [];
      for (; i < tokens.length; i++) {
        const cur = tokens[i];
        if (cur.kind !== "bullet" || cur.ordered !== ordered) break;
        items.push(cur.text);
      }
      blocks.push({ type: "list", ordered, items });
    } else {
      // Suite de lignes de texte (sans ligne vide entre elles).
      const start = i;
      const run: string[] = [];
      for (; i < tokens.length; i++) {
        const cur = tokens[i];
        if (cur.kind !== "text") break;
        run.push(cur.text);
      }
      const afterHeading = start > 0 && tokens[start - 1].kind === "heading";
      const allShort = run.every((line) => line.length <= 160);
      if (allShort && (run.length >= 2 || afterHeading)) {
        blocks.push({ type: "list", ordered: false, items: run });
      } else {
        blocks.push(...paragraphsFrom(run));
      }
    }
  }
  return blocks;
}

export function JobDescription({ text }: { text?: string }) {
  const blocks = parseDescription(text || "");
  if (blocks.length === 0) {
    return <p className="mt-3 text-sm text-slate-500">Description non disponible.</p>;
  }

  return (
    <div className="mt-3 space-y-3 text-sm leading-6 text-slate-600">
      {blocks.map((block, index) => {
        if (block.type === "heading") {
          return (
            <h3 key={index} className="pt-2 font-semibold text-slate-800">
              {block.text}
            </h3>
          );
        }
        if (block.type === "fields") {
          return (
            <dl key={index} className="grid gap-3 rounded-xl bg-slate-50 p-4 sm:grid-cols-2">
              {block.items.map((field, j) => (
                <div key={j}>
                  <dt className="text-xs uppercase tracking-wide text-slate-400">{field.label}</dt>
                  <dd className="mt-0.5 text-sm text-slate-700">{field.value}</dd>
                </div>
              ))}
            </dl>
          );
        }
        if (block.type === "list") {
          const listClass = block.ordered ? "list-decimal space-y-1 pl-5" : "list-disc space-y-1 pl-5";
          return block.ordered ? (
            <ol key={index} className={listClass}>
              {block.items.map((item, j) => (
                <li key={j}>{item}</li>
              ))}
            </ol>
          ) : (
            <ul key={index} className={listClass}>
              {block.items.map((item, j) => (
                <li key={j}>{item}</li>
              ))}
            </ul>
          );
        }
        return <p key={index}>{block.text}</p>;
      })}
    </div>
  );
}
