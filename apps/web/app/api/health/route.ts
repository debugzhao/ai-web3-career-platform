import { getSql } from "@/lib/db";

// Health endpoint for uptime checks: the search page renders a friendly message with
// HTTP 200 when the database is down, so monitoring must probe this route instead.
export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const sql = getSql();
    const [row] = await sql<{ open_jobs: number; last_success_at: Date | null }[]>`
      select
        (select count(*)::int from jobs where status = 'open') as open_jobs,
        -- company runs only: community sources (company_id null) must not mask a failing ATS sync
        (select max(finished_at) from crawl_runs where status = 'succeeded' and company_id is not null) as last_success_at
    `;
    const ageHours = row.last_success_at
      ? (Date.now() - new Date(row.last_success_at).getTime()) / 3_600_000
      : null;
    return Response.json(
      {
        ok: true,
        open_jobs: row.open_jobs,
        last_success_at: row.last_success_at,
        last_success_age_hours: ageHours === null ? null : Math.round(ageHours * 10) / 10,
      },
      { headers: { "Cache-Control": "no-store" } },
    );
  } catch (error) {
    // Log only an error code/message, never the connection string.
    const reason = (error as { code?: string })?.code || (error instanceof Error && error.message) || "unknown error";
    console.error("health check failed:", reason);
    return Response.json({ ok: false }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }
}
