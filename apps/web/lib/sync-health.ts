export const MAX_SYNC_AGE_HOURS = 4;
export const MIN_SYNC_COVERAGE = 0.9;

export interface SyncHealthInput {
  total: number;
  fresh: number;
  failed: number;
  last_batch: { status: string; finished_at: Date | string | null } | null;
  stalled: boolean;
}

export function evaluateSyncHealth(input: SyncHealthInput, now = Date.now()) {
  const coverage = input.total ? input.fresh / input.total : 0;
  const failureRate = input.total ? input.failed / input.total : 1;
  const finished = input.last_batch?.finished_at;
  const ageHours = finished ? (now - new Date(finished).getTime()) / 3_600_000 : null;
  const ok = input.total > 0 && coverage >= MIN_SYNC_COVERAGE && failureRate <= 1 - MIN_SYNC_COVERAGE + 1e-9
    && input.last_batch?.status === "succeeded" && ageHours !== null && ageHours >= 0
    && ageHours <= MAX_SYNC_AGE_HOURS && !input.stalled;
  return { ok, coverage, total_companies: input.total, fresh_companies: input.fresh,
    failed_companies: input.failed, last_batch_age_hours: ageHours, stalled: input.stalled };
}
