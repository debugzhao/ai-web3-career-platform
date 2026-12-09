import "server-only";

import postgres from "postgres";

// The website only ever connects with the read-only role (SELECT on companies/jobs/crawl_runs).
// This module is server-only, so the connection string never reaches the client bundle.

type Sql = ReturnType<typeof postgres>;

const globalForDb = globalThis as unknown as { __careerSql?: Sql };

export class DatabaseConfigError extends Error {}

export function getSql(): Sql {
  if (globalForDb.__careerSql) return globalForDb.__careerSql;
  const url = process.env.DATABASE_URL_READONLY;
  if (!url) throw new DatabaseConfigError("DATABASE_URL_READONLY is not set");
  const sql = postgres(url, {
    max: 5,
    idle_timeout: 20,
    connect_timeout: 5,
    connection: { application_name: "career-web", statement_timeout: 5000 },
    // Keep numeric columns (salary) as strings; we only format them for display.
    onnotice: () => {},
  });
  // Reuse one pool across dev hot reloads and requests.
  globalForDb.__careerSql = sql;
  return sql;
}
