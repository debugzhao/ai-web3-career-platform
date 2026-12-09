// Parse and normalise the home page query string. Pure functions, safe to import anywhere.
// Invalid values are ignored (fall back to defaults) instead of raising errors.

export const PAGE_SIZE = 20;
export const MAX_KEYWORD_LENGTH = 500;
export const MAX_LOCATION_LENGTH = 200;
// Deep offsets are pointless for a job board and expensive for the database.
export const MAX_PAGE = 500;

export type Industry = "AI" | "Web3";

export interface SearchFilters {
  q: string;
  industry: Industry | null;
  remote: boolean;
  location: string;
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

export function parseSearchParams(raw: RawSearchParams): SearchFilters {
  const industryRaw = first(raw.industry).trim().toLowerCase();
  const industry: Industry | null =
    industryRaw === "ai" ? "AI" : industryRaw === "web3" ? "Web3" : null;

  const remoteRaw = first(raw.remote).trim().toLowerCase();
  const remote = remoteRaw === "1" || remoteRaw === "true" || remoteRaw === "on";

  const pageRaw = first(raw.page).trim();
  let page = 1;
  if (/^\d{1,6}$/.test(pageRaw)) {
    const n = Number.parseInt(pageRaw, 10);
    if (n >= 1) page = Math.min(n, MAX_PAGE);
  }

  return {
    q: cleanText(first(raw.q), MAX_KEYWORD_LENGTH),
    industry,
    remote,
    location: cleanText(first(raw.location), MAX_LOCATION_LENGTH),
    page,
  };
}

/** Build a home page href for the given filters; default values are omitted. */
export function buildHref(filters: SearchFilters, overrides: Partial<SearchFilters> = {}): string {
  const f = { ...filters, ...overrides };
  const params = new URLSearchParams();
  if (f.q) params.set("q", f.q);
  if (f.industry) params.set("industry", f.industry);
  if (f.remote) params.set("remote", "1");
  if (f.location) params.set("location", f.location);
  if (f.page > 1) params.set("page", String(f.page));
  const qs = params.toString();
  return qs ? `/?${qs}` : "/";
}

export function hasActiveFilters(f: SearchFilters): boolean {
  return Boolean(f.q || f.industry || f.remote || f.location);
}
