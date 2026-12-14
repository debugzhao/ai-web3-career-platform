import { getSql } from "@/lib/db";
import { evaluateSyncHealth, MAX_SYNC_AGE_HOURS } from "@/lib/sync-health";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const sql = getSql();
    const [row] = await sql`
      WITH active AS (SELECT id FROM companies WHERE enabled AND ats IS NOT NULL),
      freshness AS (
        SELECT c.id,
          (SELECT max(finished_at) FROM crawl_runs r
           WHERE r.company_id = c.id AND r.status = 'succeeded' AND r.is_full_sync) AS last_full,
          (SELECT status FROM crawl_runs r WHERE r.company_id = c.id ORDER BY started_at DESC, id DESC LIMIT 1) AS status
        FROM active c
      )
      SELECT (SELECT count(*)::int FROM jobs WHERE status = 'open') AS open_jobs,
        count(*)::int AS total,
        count(*) FILTER (WHERE last_full >= now() - ${MAX_SYNC_AGE_HOURS} * interval '1 hour')::int AS fresh,
        count(*) FILTER (WHERE status = 'failed')::int AS failed,
        max(last_full) AS last_success_at,
        (SELECT json_build_object('status', status, 'finished_at', finished_at) FROM sync_batches
         WHERE finished_at IS NOT NULL ORDER BY started_at DESC, id DESC LIMIT 1) AS last_batch,
        coalesce((SELECT status = 'running' AND started_at < now() - interval '1 hour'
                  FROM sync_batches ORDER BY started_at DESC, id DESC LIMIT 1), false) AS stalled
      FROM freshness
    `;
    const sync = evaluateSyncHealth({ total: row.total, fresh: row.fresh, failed: row.failed,
      last_batch: row.last_batch, stalled: row.stalled });
    const ageHours = row.last_success_at ? (Date.now() - new Date(row.last_success_at).getTime()) / 3_600_000 : null;
    return Response.json({ ok: sync.ok, database_ok: true, sync, open_jobs: row.open_jobs,
      last_success_at: row.last_success_at,
      last_success_age_hours: ageHours === null ? null : Math.round(ageHours * 10) / 10,
    }, { status: sync.ok ? 200 : 503, headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    console.error("health check failed:", (error as { code?: string })?.code || "database unavailable");
    return Response.json({ ok: false, database_ok: false }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }
}
