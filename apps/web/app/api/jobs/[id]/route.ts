import { getJobDetail } from "@/lib/jobs";

// JD text, skills and extra sources for the detail drawer. Loaded on demand so the list stays light.
export const dynamic = "force-dynamic";

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function GET(_request: Request, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  if (!UUID_RE.test(id)) return Response.json({ error: "not found" }, { status: 404 });
  try {
    const detail = await getJobDetail(id);
    if (!detail) return Response.json({ error: "not found" }, { status: 404 });
    return Response.json(detail, { headers: { "Cache-Control": "public, max-age=300" } });
  } catch (error) {
    const reason = (error as { code?: string })?.code || (error instanceof Error && error.message) || "unknown error";
    console.error("job detail failed:", reason);
    return Response.json({ error: "unavailable" }, { status: 503 });
  }
}
