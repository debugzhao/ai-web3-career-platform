// Parse and normalise the home page query string. Pure functions, safe to import anywhere.
// Invalid values are ignored (fall back to defaults) instead of raising errors.

import { CATEGORY_KEYS, COUNTRY_CODES, SENIORITY_KEYS, type CategoryKey, type SeniorityKey } from "./taxonomy";

export const PAGE_SIZE = 20;
export const MAX_KEYWORD_LENGTH = 500;
export const MAX_LOCATION_LENGTH = 200;
// Deep offsets are pointless for a job board and expensive for the database.
export const MAX_PAGE = 500;
/** Companies a user can exclude at once; more would make URLs unwieldy without real benefit. */
export const MAX_EXCLUDED = 30;
const SLUG_RE = /^[a-z0-9][a-z0-9-]{0,99}$/;

export type Industry = "AI" | "Web3";
export type WorkMode = "remote" | "hybrid" | "onsite";
export type JobStatus = "open" | "unverified" | "closed";
export type SortKey = "published" | "seen" | "pay" | "company";
export type SortDir = "asc" | "desc";

export const WORK_MODES: WorkMode[] = ["remote", "hybrid", "onsite"];
export const STATUSES: JobStatus[] = ["open", "unverified", "closed"];
/** Default status set: open jobs plus unverified community posts, never closed ones. */
export const DEFAULT_STATUSES: JobStatus[] = ["open", "unverified"];
export const SORT_KEYS: SortKey[] = ["published", "seen", "pay", "company"];
/** Direction a column sorts in when first clicked. */
export const DEFAULT_DIR: Record<SortKey, SortDir> = { published: "desc", seen: "desc", pay: "desc", company: "asc" };

export interface SearchFilters {
  q: string;
  industry: Industry | null;
  /** Empty = any work mode. The M0 `remote=1` parameter maps to ["remote"]. */
  modes: WorkMode[];
  categories: CategoryKey[];
  seniorities: SeniorityKey[];
  location: string;
  /** ISO alpha-2 codes, upper case; a job matches when it names any of them. Empty = anywhere. */
  countries: string[];
  /** Company slugs whose jobs are hidden; de-duplicated, in the order they were added. */
  excluded: string[];
  /** Never empty; defaults to DEFAULT_STATUSES. */
  statuses: JobStatus[];
  salaryOnly: boolean;
  visaOnly: boolean;
  sort: SortKey;
  dir: SortDir;
  page: number;
}

export type RawSearchParams = Record<string, string | string[] | undefined>;

function first(value: string | string[] | undefined): string {
  if (Array.isArray(value)) return value[0] ?? "";
  return value ?? "";
}

function cleanText(value: string, maxLength: number): string {
  // Drop control characters (incl. NUL, which Postgres rejects in text) and collapse whitespace.
  return value
    .replace(/[\u0000-\u001f\u007f]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, maxLength);
}

function flag(value: string | string[] | undefined): boolean {
  const v = first(value).trim().toLowerCase();
  return v === "1" || v === "true" || v === "on";
}

/** Comma-separated list restricted to allowed values, de-duplicated, in canonical order. */
function list<T extends string>(value: string | string[] | undefined, allowed: readonly T[]): T[] {
  const parts = new Set(first(value).toLowerCase().split(",").map((s) => s.trim()));
  return allowed.filter((a) => parts.has(a.toLowerCase()));
}

function sameSet<T>(a: T[], b: T[]): boolean {
  return a.length === b.length && a.every((x) => b.includes(x));
}

/** Comma-separated company slugs; malformed entries are dropped, the list is capped at MAX_EXCLUDED. */
export function parseExcluded(value: string | string[] | undefined): string[] {
  const slugs = first(value).toLowerCase().split(",").map((s) => s.trim()).filter((s) => SLUG_RE.test(s));
  return [...new Set(slugs)].slice(0, MAX_EXCLUDED);
}

export function parseSearchParams(raw: RawSearchParams): SearchFilters {
  const industryRaw = first(raw.industry).trim().toLowerCase();
  const industry: Industry | null =
    industryRaw === "ai" ? "AI" : industryRaw === "web3" ? "Web3" : null;

  const modes = list(raw.mode, WORK_MODES);
  if (flag(raw.remote) && !modes.includes("remote")) modes.push("remote");

  const statuses = list(raw.status, STATUSES);

  const sortRaw = first(raw.sort).trim().toLowerCase() as SortKey;
  const sort: SortKey = SORT_KEYS.includes(sortRaw) ? sortRaw : "published";
  const dirRaw = first(raw.dir).trim().toLowerCase();
  const dir: SortDir = dirRaw === "asc" || dirRaw === "desc" ? dirRaw : DEFAULT_DIR[sort];

  const pageRaw = first(raw.page).trim();
  let page = 1;
  if (/^\d{1,6}$/.test(pageRaw)) {
    const n = Number.parseInt(pageRaw, 10);
    if (n >= 1) page = Math.min(n, MAX_PAGE);
  }

  return {
    q: cleanText(first(raw.q), MAX_KEYWORD_LENGTH),
    industry,
    modes: WORK_MODES.filter((m) => modes.includes(m)),
    categories: list(raw.cat, CATEGORY_KEYS),
    seniorities: list(raw.level, SENIORITY_KEYS),
    location: cleanText(first(raw.location), MAX_LOCATION_LENGTH),
    countries: list(raw.country, COUNTRY_CODES),
    excluded: parseExcluded(raw.exclude),
    statuses: statuses.length ? statuses : [...DEFAULT_STATUSES],
    salaryOnly: flag(raw.salary),
    visaOnly: flag(raw.visa),
    sort,
    dir,
    page,
  };
}

/** Query-string pairs for the given filters; default values are omitted. Shared by links and hidden form fields. */
export function filterParams(f: SearchFilters): [string, string][] {
  const out: [string, string][] = [];
  if (f.q) out.push(["q", f.q]);
  if (f.industry) out.push(["industry", f.industry]);
  if (f.modes.length) out.push(["mode", f.modes.join(",")]);
  if (f.categories.length) out.push(["cat", f.categories.join(",")]);
  if (f.seniorities.length) out.push(["level", f.seniorities.join(",")]);
  if (f.location) out.push(["location", f.location]);
  if (f.countries.length) out.push(["country", f.countries.join(",").toLowerCase()]);
  if (f.excluded.length) out.push(["exclude", f.excluded.join(",")]);
  if (!sameSet(f.statuses, DEFAULT_STATUSES)) out.push(["status", STATUSES.filter((s) => f.statuses.includes(s)).join(",")]);
  if (f.salaryOnly) out.push(["salary", "1"]);
  if (f.visaOnly) out.push(["visa", "1"]);
  if (f.sort !== "published") out.push(["sort", f.sort]);
  if (f.dir !== DEFAULT_DIR[f.sort]) out.push(["dir", f.dir]);
  if (f.page > 1) out.push(["page", String(f.page)]);
  return out;
}

/** Build a home page href for the given filters. Any filter change resets to page 1 unless `page` is overridden. */
export function buildHref(filters: SearchFilters, overrides: Partial<SearchFilters> = {}): string {
  const f = { ...filters, page: 1, ...overrides };
  const qs = new URLSearchParams(filterParams(f)).toString();
  return qs ? `/?${qs}` : "/";
}

/** Toggle one value in a list filter. */
export function toggled<T>(values: T[], value: T): T[] {
  return values.includes(value) ? values.filter((v) => v !== value) : [...values, value];
}

export function hasActiveFilters(f: SearchFilters): boolean {
  return Boolean(
    f.q || f.industry || f.modes.length || f.categories.length || f.seniorities.length || f.location || f.countries.length ||
      f.excluded.length ||
      f.salaryOnly || f.visaOnly || !sameSet(f.statuses, DEFAULT_STATUSES),
  );
}
