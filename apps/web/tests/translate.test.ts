import test from "node:test";
import assert from "node:assert/strict";
import { controlledTranslation, translateToChinese, splitForTranslation, MAX_TRANSLATION_CHARS } from "../lib/translate.ts";

test("translation chunks stay bounded and retain content", () => {
  const text = "a".repeat(4500);
  const chunks = splitForTranslation(text);
  assert.equal(chunks.length, 3);
  assert.equal(chunks.join(""), text);
  assert.ok(chunks.every((chunk) => chunk.length <= 1500));
});

test("oversized descriptions never reach the provider", async () => {
  await assert.rejects(translateToChinese("a".repeat(MAX_TRANSLATION_CHARS + 1)), /too long/);
});

test("translation requests coalesce and capacity is bounded", async () => {
  let finish!: (text: string) => void;
  let calls = 0;
  const work = () => { calls++; return new Promise<string>((resolve) => { finish = resolve; }); };
  const first = controlledTranslation("same", work);
  assert.equal(controlledTranslation("same", work), first);
  const second = controlledTranslation("other", () => new Promise<string>((resolve) => setTimeout(() => resolve("ok"), 1)));
  await assert.rejects(controlledTranslation("overflow", async () => "unexpected"), /capacity exceeded/);
  await Promise.resolve();
  finish("done");
  assert.equal(await first, "done");
  await second;
  assert.equal(calls, 1);
});

test("whole translation deadline aborts outstanding provider requests", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const originalFetch = globalThis.fetch;
  let aborted = false;
  globalThis.fetch = async (_url, options) => new Promise((_resolve, reject) => {
    options?.signal?.addEventListener("abort", () => { aborted = true; reject(new Error("aborted")); }, { once: true });
  });
  try {
    const pending = translateToChinese("test text");
    const rejection = assert.rejects(pending, /aborted/);
    t.mock.timers.tick(20000);
    await rejection;
    assert.equal(aborted, true);
  } finally {
    globalThis.fetch = originalFetch;
    t.mock.timers.reset();
  }
});

test("upstream failure activates a cooldown for other jobs", async () => {
  await assert.rejects(controlledTranslation("fails", async () => { throw new Error("HTTP 429"); }), /429/);
  await assert.rejects(controlledTranslation("next", async () => "unexpected"), /capacity exceeded/);
});
