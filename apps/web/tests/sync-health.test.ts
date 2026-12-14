import test from "node:test";
import assert from "node:assert/strict";
import { evaluateSyncHealth, type SyncHealthInput } from "../lib/sync-health.ts";

const now = Date.now();
const healthy: SyncHealthInput = { total: 100, fresh: 100, failed: 0, stalled: false,
  last_batch: { status: "succeeded", finished_at: new Date(now - 3600000) } };
test("healthy complete sync", () => assert.equal(evaluateSyncHealth(healthy, now).ok, true));
test("one successful company cannot mask a stale fleet", () => {
  assert.equal(evaluateSyncHealth({ ...healthy, fresh: 1 }, now).ok, false);
});
test("failures, partial coverage, missing batches and stalled runs are unhealthy", () => {
  for (const changes of [{ total: 0 }, { failed: 11 }, { fresh: 89 }, { stalled: true }, { last_batch: null },
    { last_batch: { status: "failed", finished_at: new Date(now) } },
    { last_batch: { status: "succeeded", finished_at: new Date(now - 5 * 3600000) } }]) {
    assert.equal(evaluateSyncHealth({ ...healthy, ...changes }, now).ok, false);
  }
});
test("90 percent success boundary is allowed", () => {
  assert.equal(evaluateSyncHealth({ ...healthy, fresh: 90, failed: 10 }, now).ok, true);
});
