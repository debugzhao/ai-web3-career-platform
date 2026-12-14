import "server-only";

import { unstable_cache } from "next/cache";

import { getSql } from "./db";
import { PAGE_SIZE, type Industry, type SearchFilters } from "./search-params";
import { CATEGORIES, SENIORITIES, THIRD_PARTY_SOURCES } from "./taxonomy";

/** One posting inside a merged row: same company, title and status, but its own location and apply page. */
export interface JobVariant {
  job_id: string;
  location_raw: string | null;
  city: string | null;
  country: string | null;
  work_mode: JobListItem["work_mode"];
  remote_scope: string | null;
  apply_url: string;
  /** Job source, so outbound links follow that source's terms (e.g. Web3.career keeps the referrer). */
  source: string;
  /** ISO timestamp (the list comes from a JSON aggregate). */
  published_at: string | null;
}

// List rows carry structured fields only; the JD text is loaded per job by getJobDetail().
// Companies often post one opening per location or headcount under the same title, each with its own
// posting id. Those are merged into one row: the row shows the posting that sorts first, and
// `variants` lists every posting in the group (including the shown one).
export interface JobListItem {
  job_id: string;
  title: string;
  source: string;
  department: string | null;
  location_raw: string | null;
  city: string | null;
  country: string | null;
  /** ISO alpha-2 codes of every place the posting names; empty when unknown. */
  countries: string[];
  work_mode: "remote" | "hybrid" | "onsite" | "unknown";
  employment_type: string | null;
  salary_min: string | null;
  salary_max: string | null;
  currency: string | null;
  salary_period: string | null;
  apply_url: string;
  status: "open" | "unverified" | "closed";
  job_category: string | null;
  seniority: string | null;
  visa_sponsorship: "yes" | "no" | "unknown";
  remote_scope: string | null;
  published_at: Date | null;
  first_seen_at: Date;
  last_seen_at: Date;
  /** For closed jobs: when the closing sync ran. */
  updated_at: Date;
  company_name: string;
  /** Stable company id used in URLs (e.g. the `exclude` filter). */
  company_slug: string;
  company_website: string | null;
  industry: Industry;
  sub_industry: string | null;
  company_open: number;
  /** Postings merged into this row that match the current filters; 1 when nothing was merged. */
  variant_count: number;
  /** Every posting in the group, newest first; null when variant_count is 1. */
  variants: JobVariant[] | null;
}

export interface JobSearchResult {
  jobs: JobListItem[];
  /** Rows after merging same-title postings; drives pagination. */
  total: number;
  /** Individual postings behind those rows. */
  postings: number;
}

export interface SourceHealth {
  source: string;
  jobs: number;
  /** Companies whose latest sync on this source failed. */
  failed: number;
  failedCompanies: string[];
}

export interface JobSource {
  kind: "official" | "platform" | "community";
  source: string;
  label: string;
  url: string | null;
  first_seen_at: Date;
  last_seen_at: Date;
}

export interface JobDetail {
  description_text: string | null;
  skills: string[];
  /** Extra sightings beyond the job's own source, newest first. */
  sources: JobSource[];
}

export interface PayBand {
  p25: number;
  p75: number;
  n: number;
}

export interface Overview {
  open: number;
  unverified: number;
  closed: number;
  companies: number;
  closedLast24h: number;
  publishedLast24h: number;
  industry: Record<Industry, number>;
  modes: Record<"remote" | "hybrid" | "onsite", number>;
  withSalary: number;
  visaYes: number;
  /** Open + unverified jobs per category / seniority label. */
  categories: Record<string, number>;
  seniorities: Record<string, number>;
  /** Open + unverified jobs per ISO country code, largest first (top 12). */
  countries: { code: string; count: number }[];
  /** Annualised USD midpoint median across open jobs with a USD salary. */
  medianPayUSD: number | null;
  /** Jobs published per UTC day, oldest first, last 7 days including today. */
  week: { day: string; count: number }[];
  lastSyncAt: Date | null;
  sources: SourceHealth[];
  /** Annualised USD salary band per sub-industry (`AI · 基础模型`), open jobs only. */
  payBands: Record<string, PayBand>;
}

/** Escape LIKE/ILIKE wildcards so user input is matched literally (default escape char is `\`). */
export function escapeLike(value: string): string {
  return value.replace(/[\\%_]/g, (ch) => `\\${ch}`);
}

type Sql = ReturnType<typeof getSql>;

/** Annualised USD upper bound of the salary range; NULL for other currencies or unknown periods. Mirrors annualUSD() in format.ts. */
function annualPayMax(sql: Sql) {
  return sql`(CASE WHEN upper(j.currency) = 'USD' THEN coalesce(j.salary_max, j.salary_min) * ${annualFactor(sql)} END)`;
}
function annualPayMid(sql: Sql) {
  return sql`(CASE WHEN upper(j.currency) = 'USD'
    THEN (coalesce(j.salary_min, j.salary_max) + coalesce(j.salary_max, j.salary_min)) / 2 * ${annualFactor(sql)} END)`;
}
function annualFactor(sql: Sql) {
  return sql`(CASE lower(j.salary_period)
    WHEN 'year' THEN 1 WHEN 'yearly' THEN 1 WHEN 'annual' THEN 1
    WHEN 'month' THEN 12 WHEN 'monthly' THEN 12
    WHEN 'week' THEN 52 WHEN 'weekly' THEN 52
    WHEN 'day' THEN 260 WHEN 'daily' THEN 260
    WHEN 'hour' THEN 2080 WHEN 'hourly' THEN 2080 END)`;
}

export async function searchJobs(filters: SearchFilters): Promise<JobSearchResult> {
  const sql = getSql();

  // Every value below is sent as a bind parameter; fragments are composed, never string-concatenated.
  const conditions = [sql`j.status IN ${sql(filters.statuses)}`];
  if (filters.q) {
    const pattern = `%${escapeLike(filters.q)}%`;
    conditions.push(sql`(j.title ILIKE ${pattern} OR c.name ILIKE ${pattern})`);
  }
  if (filters.industry) {
    conditions.push(sql`c.industry = ${filters.industry}`);
  }
  if (filters.modes.length) {
    conditions.push(sql`j.work_mode IN ${sql(filters.modes)}`);
  }
  if (filters.location) {
    const pattern = `%${escapeLike(filters.location)}%`;
    conditions.push(
      sql`(j.location_raw ILIKE ${pattern} OR j.city ILIKE ${pattern} OR j.country ILIKE ${pattern})`,
    );
  }
  if (filters.countries.length) {
    conditions.push(sql`j.countries && ${filters.countries}::text[]`);
  }
  if (filters.excluded.length) {
    conditions.push(sql`NOT (c.slug = ANY(${filters.excluded}::text[]))`);
  }
  if (filters.categories.length) {
    conditions.push(sql`j.job_category IN ${sql(filters.categories.map((k) => CATEGORIES[k]))}`);
  }
  if (filters.seniorities.length) {
    conditions.push(sql`j.seniority IN ${sql(filters.seniorities.map((k) => SENIORITIES[k]))}`);
  }
  if (filters.salaryOnly) {
    conditions.push(sql`(j.salary_min IS NOT NULL OR j.salary_max IS NOT NULL)`);
  }
  if (filters.visaOnly) {
    conditions.push(sql`j.visa_sponsorship = 'yes'`);
  }
  const where = conditions.reduce((acc, cond) => sql`${acc} AND ${cond}`);
  const offset = (filters.page - 1) * PAGE_SIZE;

  // `j` is the `matched` CTE below, so the same ordering picks the posting shown for each merged
  // group and then orders the groups.
  const dir = filters.dir === "asc" ? sql`ASC` : sql`DESC`;
  const orderBy =
    filters.sort === "seen"
      ? sql`j.last_seen_at ${dir}, j.job_id`
      : filters.sort === "pay"
        ? sql`${annualPayMax(sql)} ${dir} NULLS LAST, j.published_at DESC NULLS LAST, j.job_id`
        : filters.sort === "company"
          ? sql`j.company_name ${dir}, j.published_at DESC NULLS LAST, j.job_id`
          : sql`j.published_at ${dir} NULLS LAST, j.job_id`;
  // Same company, same title (ignoring case and spacing) and same status = one row.
  const titleKey = sql`lower(regexp_replace(btrim(j.title), '\\s+', ' ', 'g'))`;
  const matched = sql`
    SELECT j.job_id, j.company_id, j.title, j.source, j.department, j.location_raw, j.city, j.country, j.countries,
           j.work_mode, j.employment_type, j.salary_min, j.salary_max, j.currency, j.salary_period,
           j.apply_url, j.status, j.published_at, j.first_seen_at, j.last_seen_at, j.updated_at,
           j.job_category, j.seniority, j.visa_sponsorship, j.remote_scope,
           c.name AS company_name, c.slug AS company_slug, c.website AS company_website, c.industry, c.sub_industry,
           ${titleKey} AS title_key
    FROM jobs j
    JOIN companies c ON c.id = j.company_id
    WHERE ${where}
  `;

  const [rows, countRows] = await Promise.all([
    sql<JobListItem[]>`
      WITH matched AS (${matched}),
      ranked AS (
        SELECT j.*,
               row_number() OVER (PARTITION BY j.company_id, j.status, j.title_key ORDER BY ${orderBy}) AS rn,
               count(*) OVER (PARTITION BY j.company_id, j.status, j.title_key)::int AS variant_count
        FROM matched j
      )
      SELECT j.job_id, j.title, j.source, j.department, j.location_raw, j.city, j.country, j.countries, j.work_mode,
             j.employment_type, j.salary_min, j.salary_max, j.currency, j.salary_period,
             j.apply_url, j.status, j.published_at, j.first_seen_at, j.last_seen_at, j.updated_at,
             j.job_category, j.seniority, j.visa_sponsorship, j.remote_scope,
             j.company_name, j.company_slug, j.company_website, j.industry, j.sub_industry,
             (SELECT count(*)::int FROM jobs o WHERE o.company_id = j.company_id AND o.status = 'open') AS company_open,
             j.variant_count,
             CASE WHEN j.variant_count > 1 THEN (
               SELECT jsonb_agg(jsonb_build_object(
                        'job_id', v.job_id, 'location_raw', v.location_raw, 'city', v.city, 'country', v.country,
                        'work_mode', v.work_mode, 'remote_scope', v.remote_scope, 'apply_url', v.apply_url, 'source', v.source,
                        'published_at', v.published_at)
                      ORDER BY v.published_at DESC NULLS LAST, v.job_id)
               FROM matched v
               WHERE v.company_id = j.company_id AND v.status = j.status AND v.title_key = j.title_key
             ) END AS variants
      FROM ranked j
      WHERE j.rn = 1
      ORDER BY ${orderBy}
      LIMIT ${PAGE_SIZE} OFFSET ${offset}
    `,
    sql<{ total: number; postings: number }[]>`
      SELECT count(DISTINCT (j.company_id, j.status, ${titleKey}))::int AS total, count(*)::int AS postings
      FROM jobs j
      JOIN companies c ON c.id = j.company_id
      WHERE ${where}
    `,
  ]);

  return { jobs: rows, total: countRows[0]?.total ?? 0, postings: countRows[0]?.postings ?? 0 };
}

/** Site-wide numbers for the ticker tape, stats band, filter counts and salary comparison. */
async function loadOverview(): Promise<Overview> {
  const sql = getSql();

  const [counts, week, pay, bands, sync, sources, facets, community, countries] = await Promise.all([
    sql<
      {
        open: number; unverified: number; closed: number; companies: number; visa_yes: number; closed_24h: number; published_24h: number;
        ai: number; web3: number; remote: number; hybrid: number; onsite: number; with_salary: number;
      }[]
    >`
      SELECT count(*) FILTER (WHERE j.status = 'open')::int AS open,
             count(*) FILTER (WHERE j.status = 'unverified')::int AS unverified,
             count(*) FILTER (WHERE j.status = 'closed')::int AS closed,
             count(*) FILTER (WHERE j.status = 'open' AND j.visa_sponsorship = 'yes')::int AS visa_yes,
             (SELECT count(*)::int FROM companies WHERE enabled) AS companies,
             count(*) FILTER (WHERE j.status = 'closed' AND j.updated_at > now() - interval '24 hours')::int AS closed_24h,
             count(*) FILTER (WHERE j.status = 'open' AND j.published_at > now() - interval '24 hours')::int AS published_24h,
             count(*) FILTER (WHERE j.status = 'open' AND c.industry = 'AI')::int AS ai,
             count(*) FILTER (WHERE j.status = 'open' AND c.industry = 'Web3')::int AS web3,
             count(*) FILTER (WHERE j.status = 'open' AND j.work_mode = 'remote')::int AS remote,
             count(*) FILTER (WHERE j.status = 'open' AND j.work_mode = 'hybrid')::int AS hybrid,
             count(*) FILTER (WHERE j.status = 'open' AND j.work_mode = 'onsite')::int AS onsite,
             count(*) FILTER (WHERE j.status = 'open' AND (j.salary_min IS NOT NULL OR j.salary_max IS NOT NULL))::int AS with_salary
      FROM jobs j JOIN companies c ON c.id = j.company_id
    `,
    sql<{ day: string; count: number }[]>`
      SELECT to_char(d, 'MM/DD') AS day, count(j.job_id)::int AS count
      FROM generate_series((now() AT TIME ZONE 'UTC')::date - 6, (now() AT TIME ZONE 'UTC')::date, interval '1 day') AS d
      LEFT JOIN jobs j ON j.status = 'open' AND (j.published_at AT TIME ZONE 'UTC')::date = d::date
      GROUP BY d ORDER BY d
    `,
    sql<{ median: string | null }[]>`
      SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY ${annualPayMid(sql)}) AS median
      FROM jobs j WHERE j.status = 'open' AND ${annualPayMid(sql)} IS NOT NULL
    `,
    sql<{ industry: Industry; sub_industry: string | null; p25: string; p75: string; n: number }[]>`
      SELECT c.industry, c.sub_industry,
             percentile_cont(0.25) WITHIN GROUP (ORDER BY ${annualPayMid(sql)}) AS p25,
             percentile_cont(0.75) WITHIN GROUP (ORDER BY ${annualPayMid(sql)}) AS p75,
             count(*)::int AS n
      FROM jobs j JOIN companies c ON c.id = j.company_id
      WHERE j.status = 'open' AND ${annualPayMid(sql)} IS NOT NULL
      GROUP BY c.industry, c.sub_industry
    `,
    // Official (per-company) runs only, so a community sync does not make stale ATS data look fresh.
    sql<{ last_sync: Date | null }[]>`SELECT max(finished_at) AS last_sync FROM crawl_runs WHERE status = 'succeeded' AND company_id IS NOT NULL`,
    // Latest run per company, so a company that failed earlier but recovered is not reported.
    sql<{ source: string; jobs: number; failed: number; failed_companies: string[] | null }[]>`
      WITH latest AS (
        SELECT DISTINCT ON (r.company_id) r.company_id, r.source, r.status
        FROM crawl_runs r
        WHERE r.company_id IS NOT NULL
        ORDER BY r.company_id, r.started_at DESC
      ), per_source AS (
        SELECT j.source, count(*)::int AS jobs FROM jobs j WHERE j.status = 'open' GROUP BY j.source
      )
      SELECT s.source, s.jobs,
             count(l.company_id) FILTER (WHERE l.status = 'failed')::int AS failed,
             (array_agg(c.name ORDER BY c.name) FILTER (WHERE l.status = 'failed'))[1:3] AS failed_companies
      FROM per_source s
      LEFT JOIN latest l ON l.source = s.source
      LEFT JOIN companies c ON c.id = l.company_id
      GROUP BY s.source, s.jobs
      ORDER BY s.jobs DESC
    `,
    sql<{ kind: "category" | "seniority"; label: string | null; count: number }[]>`
      SELECT 'category' AS kind, job_category AS label, count(*)::int AS count
      FROM jobs WHERE status IN ('open', 'unverified') GROUP BY job_category
      UNION ALL
      SELECT 'seniority', seniority, count(*)::int FROM jobs WHERE status IN ('open', 'unverified') GROUP BY seniority
    `,
    // Third-party sources have no company; report their latest run and how many posts they contribute.
    sql<{ source: string; status: string | null; jobs: number }[]>`
      SELECT s.source,
             (SELECT status FROM crawl_runs WHERE source = s.source ORDER BY started_at DESC LIMIT 1) AS status,
             ((SELECT count(*) FROM jobs WHERE source = s.source AND status = 'unverified')
              + (SELECT count(*) FROM job_sources WHERE source = s.source))::int AS jobs
      FROM unnest(${[...THIRD_PARTY_SOURCES]}::text[]) AS s(source)
    `,
    sql<{ code: string; count: number }[]>`
      SELECT code, count(*)::int AS count
      FROM jobs, unnest(countries) AS code
      WHERE status IN ('open', 'unverified')
      GROUP BY code ORDER BY count DESC, code LIMIT 12
    `,
  ]);

  const c = counts[0];
  const payBands: Record<string, PayBand> = {};
  for (const b of bands) {
    payBands[`${b.industry} · ${b.sub_industry ?? "其他"}`] = { p25: Number(b.p25), p75: Number(b.p75), n: b.n };
  }

  const categories: Record<string, number> = {};
  const seniorities: Record<string, number> = {};
  for (const f of facets) {
    if (f.label) (f.kind === "category" ? categories : seniorities)[f.label] = f.count;
  }
  const communityHealth: SourceHealth[] = community
    .filter((s) => s.status !== null)
    .map((s) => ({ source: s.source, jobs: s.jobs, failed: s.status === "failed" ? 1 : 0, failedCompanies: [] }));

  return {
    open: c.open,
    unverified: c.unverified,
    closed: c.closed,
    visaYes: c.visa_yes,
    categories,
    seniorities,
    countries: [...countries],
    companies: c.companies,
    closedLast24h: c.closed_24h,
    publishedLast24h: c.published_24h,
    industry: { AI: c.ai, Web3: c.web3 },
    modes: { remote: c.remote, hybrid: c.hybrid, onsite: c.onsite },
    withSalary: c.with_salary,
    medianPayUSD: pay[0]?.median === null || pay[0]?.median === undefined ? null : Number(pay[0].median),
    week,
    lastSyncAt: sync[0]?.last_sync ?? null,
    sources: [
      ...sources.map((s) => ({ source: s.source, jobs: s.jobs, failed: s.failed, failedCompanies: s.failed_companies ?? [] })),
      ...communityHealth,
    ],
    payBands,
  };
}

/** JD text, skills and extra sources for one job; null when the id is unknown. */
export async function getJobDetail(jobId: string): Promise<JobDetail | null> {
  const sql = getSql();
  const [job] = await sql<{ description_text: string | null; skills: string[] }[]>`
    SELECT description_text, skills FROM jobs WHERE job_id = ${jobId}
  `;
  if (!job) return null;
  const sources = await sql<JobSource[]>`
    SELECT kind, source, label, url, first_seen_at, last_seen_at FROM job_sources
    WHERE job_id = ${jobId} ORDER BY last_seen_at DESC
  `;
  return { description_text: job.description_text, skills: job.skills ?? [], sources: [...sources] };
}

export interface CompanyRef {
  slug: string;
  name: string;
}

/** Names for the given slugs, in the same order; unknown slugs are left out. */
export async function getCompanies(slugs: string[]): Promise<CompanyRef[]> {
  if (!slugs.length) return [];
  const sql = getSql();
  const rows = await sql<CompanyRef[]>`SELECT slug, name FROM companies WHERE slug = ANY(${slugs}::text[])`;
  const bySlug = new Map(rows.map((r) => [r.slug, r]));
  return slugs.flatMap((s) => bySlug.get(s) ?? []);
}

/**
 * Slugs of the companies a typed name refers to: every company with that exact name (ignoring case and
 * spacing; some names are shared by unrelated companies), else the company with that slug. Empty if none.
 */
export async function findCompanySlugs(name: string): Promise<string[]> {
  const sql = getSql();
  const key = name.trim().replace(/\s+/g, " ").toLowerCase();
  if (!key) return [];
  const rows = await sql<{ slug: string }[]>`
    SELECT slug FROM companies
    WHERE lower(regexp_replace(btrim(name), '\\s+', ' ', 'g')) = ${key} OR slug = ${key}
    ORDER BY (lower(regexp_replace(btrim(name), '\\s+', ' ', 'g')) = ${key}) DESC, slug
  `;
  return rows.map((r) => r.slug);
}

/** Names of companies that currently have open or unverified jobs, for the exclude box's suggestions. */
async function loadHiringCompanyNames(): Promise<string[]> {
  const sql = getSql();
  const rows = await sql<{ name: string }[]>`
    SELECT DISTINCT c.name FROM companies c
    WHERE EXISTS (SELECT 1 FROM jobs j WHERE j.company_id = c.id AND j.status IN ('open', 'unverified'))
    ORDER BY c.name
  `;
  return rows.map((r) => r.name);
}

// Global statistics do not depend on search filters. Bound their staleness independently of syncs.
const cachedOverview = unstable_cache(loadOverview, ["overview-v2"], { revalidate: 120 });
export async function getOverview(): Promise<Overview> {
  const overview = await cachedOverview();
  // The persistent cache serialises Date values as strings.
  return { ...overview, lastSyncAt: overview.lastSyncAt ? new Date(overview.lastSyncAt) : null };
}
export const listHiringCompanyNames = unstable_cache(loadHiringCompanyNames, ["hiring-company-names-v2"], { revalidate: 120 });
