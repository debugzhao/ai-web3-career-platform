import "server-only";

import { getSql } from "./db";
import { PAGE_SIZE, type Industry, type SearchFilters } from "./search-params";

// Structured fields only: the JD body (`description`) is deliberately not selected (decision D-03).
export interface JobListItem {
  job_id: string;
  title: string;
  source: string;
  location_raw: string | null;
  city: string | null;
  country: string | null;
  work_mode: "remote" | "hybrid" | "onsite" | "unknown";
  employment_type: string | null;
  salary_min: string | null;
  salary_max: string | null;
  currency: string | null;
  salary_period: string | null;
  apply_url: string;
  published_at: Date | null;
  last_seen_at: Date;
  company_name: string;
  industry: Industry;
  sub_industry: string | null;
}

export interface JobSearchResult {
  jobs: JobListItem[];
  total: number;
}

/** Escape LIKE/ILIKE wildcards so user input is matched literally (default escape char is `\`). */
export function escapeLike(value: string): string {
  return value.replace(/[\\%_]/g, (ch) => `\\${ch}`);
}

export async function searchJobs(filters: SearchFilters): Promise<JobSearchResult> {
  const sql = getSql();

  // Every value below is sent as a bind parameter; fragments are composed, never string-concatenated.
  const conditions = [sql`j.status = 'open'`];
  if (filters.q) {
    const pattern = `%${escapeLike(filters.q)}%`;
    conditions.push(sql`(j.title ILIKE ${pattern} OR c.name ILIKE ${pattern})`);
  }
  if (filters.industry) {
    conditions.push(sql`c.industry = ${filters.industry}`);
  }
  if (filters.remote) {
    conditions.push(sql`j.work_mode = 'remote'`);
  }
  if (filters.location) {
    const pattern = `%${escapeLike(filters.location)}%`;
    conditions.push(
      sql`(j.location_raw ILIKE ${pattern} OR j.city ILIKE ${pattern} OR j.country ILIKE ${pattern})`,
    );
  }
  const where = conditions.reduce((acc, cond) => sql`${acc} AND ${cond}`);
  const offset = (filters.page - 1) * PAGE_SIZE;

  const [rows, countRows] = await Promise.all([
    sql<JobListItem[]>`
      SELECT j.job_id, j.title, j.source, j.location_raw, j.city, j.country, j.work_mode,
             j.employment_type, j.salary_min, j.salary_max, j.currency, j.salary_period,
             j.apply_url, j.published_at, j.last_seen_at,
             c.name AS company_name, c.industry, c.sub_industry
      FROM jobs j
      JOIN companies c ON c.id = j.company_id
      WHERE ${where}
      ORDER BY j.published_at DESC NULLS LAST, j.job_id
      LIMIT ${PAGE_SIZE} OFFSET ${offset}
    `,
    sql<{ total: number }[]>`
      SELECT count(*)::int AS total
      FROM jobs j
      JOIN companies c ON c.id = j.company_id
      WHERE ${where}
    `,
  ]);

  return { jobs: rows, total: countRows[0]?.total ?? 0 };
}
