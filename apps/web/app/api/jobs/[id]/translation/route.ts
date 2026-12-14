import { unstable_cache } from "next/cache";

import { getJobDetail } from "@/lib/jobs";
import { TRANSLATION_PROVIDER, TranslationError, isMostlyChinese, textHash, translateToChinese, controlledTranslation, MAX_TRANSLATION_CHARS } from "@/lib/translate";

// Chinese translation of one job description, requested by the drawer only when it is opened.
// A successful translation is kept in the Next.js data cache (it survives deployments), keyed by
// job id and a hash of the description, so each JD version is translated once.
export const dynamic = "force-dynamic";
// Long descriptions need several upstream requests.
export const maxDuration = 30;

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// Cache failures briefly too, so cold instances share the retry cooldown.
const cachedAttempt = unstable_cache(async (jobId: string, hash: string) => {
  try {
    const detail = await getJobDetail(jobId);
    const text = detail?.description_text;
    if (!text || textHash(text) !== hash) throw new TranslationError("description changed while translating");
    const textOut = await controlledTranslation(hash, () => translateToChinese(text));
    return { text: textOut, error: false as const };
  } catch {
    return { text: null, error: true as const };
  }
}, ["jd-zh-attempt-v2"], { revalidate: 60 });

const cachedTranslation = unstable_cache(async (jobId: string, hash: string): Promise<string> => {
  const result = await cachedAttempt(jobId, hash);
  if (result.error || result.text === null) throw new TranslationError("translation cooling down");
  return result.text;
}, ["jd-zh-v2"], { revalidate: false });

export async function GET(_request: Request, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  if (!UUID_RE.test(id)) return Response.json({ error: "not found" }, { status: 404 });

  let text: string | null;
  try {
    const detail = await getJobDetail(id);
    if (!detail) return Response.json({ error: "not found" }, { status: 404 });
    text = detail.description_text;
  } catch (error) {
    const reason = (error as { code?: string })?.code || (error instanceof Error && error.message) || "unknown error";
    console.error("job translation lookup failed:", reason);
    return Response.json({ error: "unavailable" }, { status: 503 });
  }

  // Nothing to translate: tell the drawer to keep what it has.
  if (!text) return Response.json({ text: null, reason: "no_description" });
  if (isMostlyChinese(text)) return Response.json({ text: null, reason: "already_chinese" });

  if (text.length > MAX_TRANSLATION_CHARS) {
    return Response.json({ text: null, reason: "description_too_long" }, { headers: { "Cache-Control": "public, max-age=300" } });
  }

  try {
    const translated = await cachedTranslation(id, textHash(text));
    return Response.json(
      { text: translated, provider: TRANSLATION_PROVIDER },
      { headers: { "Cache-Control": "public, max-age=3600" } },
    );
  } catch (error) {
    // The free endpoint rate-limits; this is expected sometimes and the drawer shows the original.
    const status = error instanceof TranslationError ? error.status : undefined;
    console.warn(`job translation unavailable${status ? ` (upstream ${status})` : ""}:`, error instanceof Error ? error.message : error);
    return Response.json({ error: "unavailable" }, { status: 503, headers: { "Cache-Control": "no-store", "Retry-After": "60" } });
  }
}
