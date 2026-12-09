import { unstable_cache } from "next/cache";

import { getJobDetail } from "@/lib/jobs";
import { TRANSLATION_PROVIDER, TranslationError, isMostlyChinese, textHash, translateToChinese } from "@/lib/translate";

// Chinese translation of one job description, requested by the drawer only when it is opened.
// A successful translation is kept in the Next.js data cache (it survives deployments), keyed by
// job id and a hash of the description, so each JD version is translated once.
export const dynamic = "force-dynamic";
// Long descriptions need several upstream requests.
export const maxDuration = 30;

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// The hash is part of the cache key; the text itself is read again inside so it is not.
// Throwing keeps a failed attempt out of the cache.
const cachedTranslation = unstable_cache(
  async (jobId: string, hash: string): Promise<string> => {
    const detail = await getJobDetail(jobId);
    const text = detail?.description_text;
    if (!text || textHash(text) !== hash) throw new TranslationError("description changed while translating");
    return translateToChinese(text);
  },
  ["jd-zh-v1"],
  { revalidate: false },
);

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
    return Response.json({ error: "unavailable" }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }
}
