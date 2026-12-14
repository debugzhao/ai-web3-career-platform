import "server-only";

import { unstable_cache } from "next/cache";

import { getSql } from "./db";
import { escapeLike } from "./jobs";
import type { SkillFilters } from "./skill-params";
import { CATEGORIES, SENIORITIES } from "./taxonomy";

export interface SkillShare {
  skill: string;
  /** Roles in scope whose JD mentions the skill. */
  n: number;
}

export interface SkillStats {
  /** Roles in scope that have JD text: the denominator of every share. */
  roles: number;
  /** Of those, roles where at least one known skill was recognised. */
  withSkills: number;
  /** Every recognised skill, most common first. */
  skills: SkillShare[];
}

export interface SkillProfile {
  scope: SkillStats;
  /** Same numbers over every open role, ignoring the filters, to tell common skills from distinctive ones. */
  site: SkillStats;
}

type Sql = ReturnType<typeof getSql>;

async function skillStats(sql: Sql, filters: SkillFilters | null): Promise<SkillStats> {
  // Only open + unverified roles with a JD: a role without JD text can't mention any skill,
  // so counting it would understate every share.
  const conditions = [sql`j.status IN ('open', 'unverified')`, sql`j.description_text IS NOT NULL`];
  if (filters?.q) conditions.push(sql`j.title ILIKE ${`%${escapeLike(filters.q)}%`}`);
  if (filters?.category) conditions.push(sql`j.job_category = ${CATEGORIES[filters.category]}`);
  if (filters?.industry) conditions.push(sql`c.industry = ${filters.industry}`);
  if (filters?.seniority) conditions.push(sql`j.seniority = ${SENIORITIES[filters.seniority]}`);
  const where = conditions.reduce((acc, cond) => sql`${acc} AND ${cond}`);
  // Same company + same title = one role (as on the job board), so a company posting one opening
  // per city doesn't count its JD twenty times.
  const titleKey = sql`lower(regexp_replace(btrim(j.title), '\\s+', ' ', 'g'))`;

  const [row] = await sql<{ roles: number; with_skills: number; skills: SkillShare[] }[]>`
    WITH roles AS (
      SELECT DISTINCT ON (j.company_id, ${titleKey}) j.skills
      FROM jobs j JOIN companies c ON c.id = j.company_id
      WHERE ${where}
      ORDER BY j.company_id, ${titleKey}, j.published_at DESC NULLS LAST, j.job_id
    )
    SELECT (SELECT count(*) FROM roles)::int AS roles,
           (SELECT count(*) FROM roles WHERE cardinality(skills) > 0)::int AS with_skills,
           coalesce((
             SELECT json_agg(json_build_object('skill', s.skill, 'n', s.n) ORDER BY s.n DESC, s.skill)
             FROM (SELECT skill, count(*)::int AS n FROM roles, unnest(skills) AS skill GROUP BY skill) s
           ), '[]'::json) AS skills
  `;
  return { roles: row?.roles ?? 0, withSkills: row?.with_skills ?? 0, skills: row?.skills ?? [] };
}

/** Skill shares for the roles matching `filters`, plus the site-wide baseline. */
const siteStats = unstable_cache(() => skillStats(getSql(), null), ["site-skill-stats-v1"], { revalidate: 120 });

export async function getSkillProfile(filters: SkillFilters): Promise<SkillProfile> {
  const sql = getSql();
  const [scope, site] = await Promise.all([skillStats(sql, filters), siteStats()]);
  return { scope, site };
}
