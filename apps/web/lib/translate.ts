import "server-only";

import { createHash } from "node:crypto";

// Machine translation of job descriptions into Chinese, used lazily by /api/jobs/[id]/translation.
//
// The provider is Google Translate's free web endpoint. It is not an official API: there is no key,
// no quota contract and no SLA, and it answers 429 when it decides a caller is automated. We call it
// as ourselves (no browser disguise) and treat every failure as "translation unavailable" so the
// drawer falls back to the original text. To switch provider, replace `translateChunk`.

const ENDPOINT = "https://translate.googleapis.com/translate_a/single";
const USER_AGENT = "career-platform/0.1 (+https://ai-web3-career-platform.vercel.app)";
/** The text travels in the query string, so chunks stay well under URL length limits once encoded. */
const MAX_CHUNK_CHARS = 1500;
const REQUEST_TIMEOUT_MS = 8000;
const MAX_PARALLEL = 3;
export const MAX_TRANSLATION_CHARS = 12000;
const TOTAL_TIMEOUT_MS = 20000;
const COOLDOWN_MS = 60000;
const MAX_ACTIVE_TRANSLATIONS = 2;
const MAX_TRANSLATIONS_PER_MINUTE = 20;

// Process-wide admission control. The route also caches failures across instances for 60s.
const inFlight = new Map<string, Promise<string>>();
let windowStarted = 0;
let admitted = 0;
let cooldownUntil = 0;

export function controlledTranslation(key: string, work: () => Promise<string>): Promise<string> {
  const existing = inFlight.get(key);
  if (existing) return existing;
  const now = Date.now();
  if (now - windowStarted >= 60000) { windowStarted = now; admitted = 0; }
  if (now < cooldownUntil || inFlight.size >= MAX_ACTIVE_TRANSLATIONS || admitted >= MAX_TRANSLATIONS_PER_MINUTE) {
    return Promise.reject(new TranslationError("translation capacity exceeded", 429));
  }
  admitted += 1;
  const task = Promise.resolve().then(work).catch((error) => {
    // An upstream failure cools all new translations, including requests for other jobs.
    cooldownUntil = Date.now() + COOLDOWN_MS;
    throw error;
  }).finally(() => { inFlight.delete(key); });
  inFlight.set(key, task);
  return task;
}

export const TRANSLATION_PROVIDER = "Google 翻译";

export class TranslationError extends Error {
  readonly status?: number;
  constructor(message: string, status?: number) {
    super(message);
    this.status = status;
  }
}

/** Stable key for a description, so a changed JD is translated again. */
export function textHash(text: string): string {
  return createHash("sha256").update(text).digest("hex").slice(0, 16);
}

/** True when the text is already mostly Chinese (community posts often are). */
export function isMostlyChinese(text: string): boolean {
  const letters = text.replace(/[\s\d\p{P}\p{S}]/gu, "");
  if (!letters) return false;
  const cjk = letters.match(/\p{Script=Han}/gu)?.length ?? 0;
  return cjk / letters.length > 0.3;
}

/** Cut one over-long piece at line breaks, then sentence ends, then hard, so every part fits `max`. */
function cutLong(piece: string, max: number): string[] {
  const parts: string[] = [];
  let rest = piece;
  while (rest.length > max) {
    const window = rest.slice(0, max);
    const cut = Math.max(window.lastIndexOf("\n"), window.lastIndexOf(". "), window.lastIndexOf("; "));
    const at = cut > max / 2 ? cut + 1 : max;
    parts.push(rest.slice(0, at).trimEnd());
    rest = rest.slice(at).trimStart();
  }
  if (rest) parts.push(rest);
  return parts;
}

/** Pack paragraphs (blank-line separated) into chunks of at most `max` characters. Chunks rejoin with a blank line. */
export function splitForTranslation(text: string, max = MAX_CHUNK_CHARS): string[] {
  const chunks: string[] = [];
  let current = "";
  for (const paragraph of text.split(/\n{2,}/).flatMap((p) => (p.length > max ? cutLong(p, max) : [p]))) {
    if (!paragraph.trim()) continue;
    if (current && current.length + 2 + paragraph.length > max) {
      chunks.push(current);
      current = "";
    }
    current = current ? `${current}\n\n${paragraph}` : paragraph;
  }
  if (current) chunks.push(current);
  return chunks;
}

async function translateChunk(chunk: string, signal: AbortSignal): Promise<string> {
  if (!chunk.trim()) return chunk;
  const url = `${ENDPOINT}?client=gtx&sl=auto&tl=zh-CN&dt=t&q=${encodeURIComponent(chunk)}`;
  let response: Response;
  try {
    response = await fetch(url, {
      headers: { "User-Agent": USER_AGENT, Accept: "application/json" },
      signal: AbortSignal.any([signal, AbortSignal.timeout(REQUEST_TIMEOUT_MS)]),
      cache: "no-store",
    });
  } catch (err) {
    throw new TranslationError(err instanceof Error ? `${err.name}: ${err.message}` : "request failed");
  }
  if (!response.ok) throw new TranslationError(`HTTP ${response.status}`, response.status);

  let data: unknown;
  try {
    data = await response.json();
  } catch {
    throw new TranslationError("response is not JSON", response.status);
  }
  // Shape: [[["译文", "source", ...], ...], ...]; each inner entry is one sentence.
  const sentences = Array.isArray(data) ? data[0] : null;
  if (!Array.isArray(sentences)) throw new TranslationError("unexpected response shape", response.status);
  const out = sentences.map((s) => (Array.isArray(s) && typeof s[0] === "string" ? s[0] : "")).join("");
  if (!out.trim()) throw new TranslationError("empty translation", response.status);
  return out;
}

/** Translate plain text to Simplified Chinese, keeping its line structure. Throws TranslationError on any failure. */
export async function translateToChinese(text: string): Promise<string> {
  if (text.length > MAX_TRANSLATION_CHARS) throw new TranslationError("description too long", 413);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TOTAL_TIMEOUT_MS);
  try {
    const chunks = splitForTranslation(text);
    const out = new Array<string>(chunks.length);
    for (let i = 0; i < chunks.length; i += MAX_PARALLEL) {
      controller.signal.throwIfAborted();
      const done = await Promise.all(chunks.slice(i, i + MAX_PARALLEL).map((chunk) => translateChunk(chunk, controller.signal)));
      done.forEach((t, j) => (out[i + j] = t.trim()));
    }
    return out.join("\n\n");
  } finally {
    clearTimeout(timer);
    controller.abort();
  }
}
