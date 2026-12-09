// Parse the skills page query string. Pure functions, safe to import anywhere.
// Invalid values are ignored (fall back to defaults) instead of raising errors.

import { MAX_KEYWORD_LENGTH, type Industry, type RawSearchParams } from "./search-params";
import { CATEGORY_KEYS, SENIORITY_KEYS, type CategoryKey, type SeniorityKey } from "./taxonomy";

export interface SkillFilters {
  /** Title keyword, e.g. "backend"; matched case-insensitively anywhere in the title. */
  q: string;
  /** One function; null = every function. */
  category: CategoryKey | null;
  industry: Industry | null;
  seniority: SeniorityKey | null;
}

/** Landing view: software engineering, the function most people ask about. */
export const DEFAULT_SKILL_FILTERS: SkillFilters = { q: "", category: "eng", industry: null, seniority: null };

function first(value: string | string[] | undefined): string {
  return (Array.isArray(value) ? value[0] : value) ?? "";
}

function oneOf<T extends string>(value: string | string[] | undefined, allowed: readonly T[]): T | null {
  const v = first(value).trim().toLowerCase();
  return allowed.find((a) => a.toLowerCase() === v) ?? null;
}

export function parseSkillParams(raw: RawSearchParams): SkillFilters {
  const industryRaw = first(raw.industry).trim().toLowerCase();
  // `cat=all` explicitly selects every function; a missing or unknown `cat` keeps the default.
  const catRaw = first(raw.cat).trim().toLowerCase();
  const category = catRaw === "all" ? null : (oneOf(catRaw, CATEGORY_KEYS) ?? DEFAULT_SKILL_FILTERS.category);
  return {
    q: first(raw.q)
      .replace(/[\u0000-\u001f\u007f]/g, " ")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, MAX_KEYWORD_LENGTH),
    category,
    industry: industryRaw === "ai" ? "AI" : industryRaw === "web3" ? "Web3" : null,
    seniority: oneOf(raw.level, SENIORITY_KEYS),
  };
}

/** Href for the skills page; default values are omitted. */
export function skillHref(filters: SkillFilters, overrides: Partial<SkillFilters> = {}): string {
  const f = { ...filters, ...overrides };
  const params: [string, string][] = [];
  if (f.q) params.push(["q", f.q]);
  if (f.category !== DEFAULT_SKILL_FILTERS.category) params.push(["cat", f.category ?? "all"]);
  if (f.industry) params.push(["industry", f.industry]);
  if (f.seniority) params.push(["level", f.seniority]);
  const qs = new URLSearchParams(params).toString();
  return qs ? `/skills?${qs}` : "/skills";
}
