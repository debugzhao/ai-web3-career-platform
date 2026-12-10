import { expect, test, type Page } from "@playwright/test";
import postgres from "postgres";

// End-to-end checks for the job search page (M0-WEB-01 acceptance criteria 2-9, plus the
// terminal redesign: category / seniority / visa / status filters and the detail drawer).
// Assertions are data-agnostic: they hold on database/seed_dev.sql and on real crawled data.
// Run against a live site: WEB_URL=http://localhost:3000 pnpm --dir apps/web exec playwright test

const WEB_URL = process.env.WEB_URL ?? "http://localhost:3000";
const WEB_ORIGIN = new URL(WEB_URL).origin;
const IS_LOCAL = ["localhost", "127.0.0.1", "[::1]"].includes(new URL(WEB_URL).hostname);
// DB access is only used to pick closed jobs to look for; falls back to the local default when testing locally.
const DB_URL =
  process.env.DATABASE_URL_READONLY ??
  (IS_LOCAL ? "postgresql://career_readonly:career_readonly@localhost:5432/career" : undefined);

const PAGE_SIZE = 20;

interface Item {
  id: string;
  industry: string;
  workMode: string;
  countries: string[];
  status: string;
  category: string;
  seniority: string;
  visa: string;
  published: string;
  title: string;
  company: string;
  href: string | null;
}

async function readItems(page: Page): Promise<Item[]> {
  return page.getByTestId("job-item").evaluateAll((els) =>
    els.map((el) => ({
      id: el.getAttribute("data-job-id") ?? "",
      industry: el.getAttribute("data-industry") ?? "",
      workMode: el.getAttribute("data-work-mode") ?? "",
      countries: (el.getAttribute("data-countries") ?? "").split(",").filter(Boolean),
      status: el.getAttribute("data-status") ?? "",
      category: el.getAttribute("data-category") ?? "",
      seniority: el.getAttribute("data-seniority") ?? "",
      visa: el.getAttribute("data-visa") ?? "",
      published: el.getAttribute("data-published") ?? "",
      title: el.querySelector('[data-testid="job-title"]')?.textContent ?? "",
      company: el.querySelector('[data-testid="job-company"]')?.textContent ?? "",
      href: el.getAttribute("data-apply-url") || null,
    })),
  );
}

/** Load a URL and assert the page rendered results or the empty state, never an error. */
async function open(page: Page, path: string): Promise<Item[]> {
  const response = await page.goto(path);
  expect(response?.status(), `status for ${path}`).toBe(200);
  await expect(page.getByTestId("db-error")).toHaveCount(0);
  await expect(page.getByTestId("job-list").or(page.getByTestId("empty-state"))).toBeVisible();
  return readItems(page);
}

async function totalOnPage(page: Page): Promise<number> {
  const count = page.getByTestId("result-count");
  if ((await count.count()) === 0) return 0;
  return Number(await count.getAttribute("data-total"));
}

function qs(params: Record<string, string>): string {
  return `/?${new URLSearchParams(params).toString()}`;
}

/** Click a filter option; options live in dropdown menus, so open the menu first. */
async function pick(page: Page, testId: string): Promise<void> {
  const option = page.getByTestId(testId);
  await option.locator("xpath=ancestor::details[1]/summary").click();
  await option.click();
}

/** Open the detail drawer for the n-th row and wait for its JD/sources request to finish. */
async function openDrawer(page: Page, n = 0) {
  const done = page.waitForResponse((r) => r.url().includes("/api/jobs/"));
  await page.getByTestId("job-title").nth(n).click();
  await done;
  await expect(page.getByRole("dialog")).toBeVisible();
}

test.describe("job search page", () => {
  test("home lists open and unverified jobs, newest first, at most 20 per page", async ({ page }) => {
    const items = await open(page, "/");
    expect(items.length).toBeGreaterThan(0);
    expect(items.length).toBeLessThanOrEqual(PAGE_SIZE);
    for (const item of items) expect(["open", "unverified"]).toContain(item.status);
    // Published dates are YYYY-MM-DD or "—" (unknown); dashes may only appear after all dated rows.
    const published = items.map((i) => i.published);
    for (const p of published) expect(p).toMatch(/^(\d{4}-\d{2}-\d{2}|—)$/);
    const dated = published.filter((p) => p !== "—");
    expect([...dated].sort().reverse()).toEqual(dated);
    const firstDash = published.indexOf("—");
    if (firstDash >= 0) expect(published.slice(firstDash).every((p) => p === "—")).toBe(true);
    // The drawer shows source, last confirmation, and the JD loaded from /api/jobs/[id].
    await openDrawer(page);
    await expect(page.getByTestId("job-source")).toBeVisible();
    await expect(page.getByTestId("job-last-seen")).toBeVisible();
    await expect(page.getByTestId("job-description").or(page.getByText("来源没有提供职位描述"))).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toBeHidden();
  });

  test("job detail API returns JD and sources, 404 for unknown ids", async ({ request, page }) => {
    const [item] = await open(page, "/");
    const res = await request.get(`/api/jobs/${item.id}`);
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(Array.isArray(body.skills)).toBe(true);
    expect(Array.isArray(body.sources)).toBe(true);
    expect((await request.get("/api/jobs/00000000-0000-0000-0000-000000000000")).status()).toBe(404);
    expect((await request.get("/api/jobs/not-a-uuid")).status()).toBe(404);
  });

  test("drawer translates the description lazily and can show the original", async ({ page }) => {
    let calls = 0;
    await page.route("**/api/jobs/*/translation", async (route) => {
      calls += 1;
      await route.fulfill({ json: { text: "这是中文译文。\n\n• 第一条职责", provider: "Google 翻译" } });
    });
    const items = await open(page, qs({ salary: "1" }));
    expect(items.length).toBeGreaterThan(0);
    expect(calls, "no translation before a drawer is opened").toBe(0);

    await openDrawer(page);
    const jd = page.getByTestId("job-description");
    await expect(jd).toHaveText(/这是中文译文/);
    await expect(page.getByTestId("jd-translation")).toHaveAttribute("data-state", "ready");
    await expect(page.getByTestId("jd-translation")).toContainText("机器翻译");
    expect(calls).toBe(1);

    await page.getByRole("button", { name: "看原文" }).click();
    await expect(jd).not.toHaveText(/这是中文译文/);
    await page.getByRole("button", { name: "看中文" }).click();
    await expect(jd).toHaveText(/这是中文译文/);
  });

  test("drawer keeps the original description when translation is unavailable", async ({ page }) => {
    await page.route("**/api/jobs/*/translation", (route) => route.fulfill({ status: 503, json: { error: "unavailable" } }));
    await open(page, qs({ salary: "1" }));
    await openDrawer(page);
    await expect(page.getByTestId("jd-translation")).toHaveAttribute("data-state", "failed");
    await expect(page.getByTestId("jd-translation")).toContainText("显示的是原文");
    await expect(page.getByTestId("job-description")).not.toBeEmpty();
  });

  test("translation API answers with a translation or a clean failure, never a server error", async ({ request, page }) => {
    const [item] = await open(page, qs({ salary: "1" }));
    const res = await request.get(`/api/jobs/${item.id}/translation`);
    // 503 is the documented "provider unavailable" answer (the free endpoint rate-limits).
    expect([200, 503]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      expect(body.text === null || typeof body.text === "string").toBe(true);
    }
    expect((await request.get("/api/jobs/00000000-0000-0000-0000-000000000000/translation")).status()).toBe(404);
    expect((await request.get("/api/jobs/not-a-uuid/translation")).status()).toBe(404);
  });

  test("category, seniority and visa filters narrow results", async ({ page }) => {
    for (const [param, value, field, expected] of [
      ["cat", "eng", "category", "软件工程"],
      ["cat", "ai", "category", "AI / ML 工程"],
      ["level", "senior", "seniority", "高级"],
      ["visa", "1", "visa", "yes"],
    ] as const) {
      const items = await open(page, qs({ [param]: value }));
      expect(items.length, `${param}=${value}`).toBeGreaterThan(0);
      for (const item of items) expect(item[field], `${param}=${value} item ${item.id}`).toBe(expected);
    }
    // Same via the rail.
    await open(page, "/");
    await pick(page, "cat-design");
    await expect(page).toHaveURL(/cat=design/);
    for (const item of await readItems(page)) expect(item.category).toBe("设计");
  });

  test("status filter shows unverified and closed jobs only on request", async ({ page }) => {
    const unverified = await open(page, qs({ status: "unverified" }));
    for (const item of unverified) expect(item.status).toBe("unverified");
    const openOnly = await open(page, qs({ status: "open" }));
    for (const item of openOnly) expect(item.status).toBe("open");
  });

  test("keyword search matches title or company name, case-insensitively", async ({ page }) => {
    for (const q of ["engineer", "ENGINEER"]) {
      const items = await open(page, qs({ q }));
      expect(items.length, `results for ${q}`).toBeGreaterThan(0);
      for (const item of items) {
        const haystack = `${item.title} ${item.company}`.toLowerCase();
        expect(haystack, `item ${item.id}`).toContain("engineer");
      }
    }
  });

  test("search form submits keyword into the URL", async ({ page }) => {
    await open(page, "/");
    await page.getByRole("searchbox").fill("engineer");
    await page.getByRole("button", { name: "搜索" }).click();
    await expect(page).toHaveURL(/[?&]q=engineer(&|$)/);
    const items = await readItems(page);
    expect(items.length).toBeGreaterThan(0);
  });

  test("Web3 filter returns only Web3 companies", async ({ page }) => {
    const items = await open(page, qs({ industry: "Web3" }));
    expect(items.length).toBeGreaterThan(0);
    for (const item of items) expect(item.industry, `item ${item.id}`).toBe("Web3");

    // Same via the rail.
    await open(page, "/");
    await pick(page, "industry-Web3");
    await expect(page).toHaveURL(/industry=Web3/);
    for (const item of await readItems(page)) expect(item.industry).toBe("Web3");
  });

  test("AI filter returns only AI companies", async ({ page }) => {
    const items = await open(page, qs({ industry: "AI" }));
    expect(items.length).toBeGreaterThan(0);
    for (const item of items) expect(item.industry, `item ${item.id}`).toBe("AI");
  });

  test("remote-only filter returns only work_mode=remote", async ({ page }) => {
    const items = await open(page, qs({ remote: "1" }));
    expect(items.length).toBeGreaterThan(0);
    for (const item of items) expect(item.workMode, `item ${item.id}`).toBe("remote");

    await open(page, "/");
    await pick(page, "mode-remote");
    await expect(page).toHaveURL(/mode=remote/);
    for (const item of await readItems(page)) expect(item.workMode).toBe("remote");
  });

  test("country filter returns only jobs that name the country", async ({ page }) => {
    await open(page, "/");
    const pill = page.locator('[data-testid^="country-"]').first();
    test.skip((await pill.count()) === 0, "no job has a parsed country yet (run `make enrich ALL=1`)");
    const code = ((await pill.getAttribute("data-testid")) ?? "").replace("country-", "");
    const all = await totalOnPage(page);

    await pick(page, `country-${code}`);
    await expect(page).toHaveURL(new RegExp(`country=${code.toLowerCase()}`));
    await expect(page.getByTestId(`country-${code}`)).toHaveAttribute("aria-pressed", "true");
    const items = await readItems(page);
    expect(items.length).toBeGreaterThan(0);
    for (const item of items) expect(item.countries, `item ${item.id}`).toContain(code);
    expect(await totalOnPage(page)).toBeLessThanOrEqual(all);

    // Unknown codes are ignored instead of returning an empty page.
    await open(page, qs({ country: "zz,<script>" }));
    expect(await totalOnPage(page)).toBe(all);
  });

  test("postings with the same company and title are merged into one row", async ({ page }) => {
    for (const path of ["/", qs({ sort: "company", dir: "asc" }), qs({ page: "2" })]) {
      const items = await open(page, path);
      const keys = items.map((i) => `${i.company}|${i.status}|${i.title.trim().replace(/\s+/g, " ").toLowerCase()}`);
      expect(new Set(keys).size, `duplicate rows on ${path}`).toBe(keys.length);
    }

    // A merged row lists every posting in the drawer, each with its own apply link.
    test.skip(!DB_URL, "DATABASE_URL_READONLY is not set; cannot look up a merged group");
    const sql = postgres(DB_URL!, { max: 1, connect_timeout: 5 });
    let group: { title: string; n: number } | undefined;
    try {
      [group] = await sql<{ title: string; n: number }[]>`
        SELECT min(j.title) AS title, count(*)::int AS n FROM jobs j
        WHERE j.status = 'open' GROUP BY j.company_id, lower(regexp_replace(btrim(j.title), '\\s+', ' ', 'g'))
        HAVING count(*) BETWEEN 2 AND 10 ORDER BY count(*) DESC, min(j.title) LIMIT 1`;
    } finally {
      await sql.end();
    }
    test.skip(!group, "no company posts the same title twice");
    await open(page, qs({ q: group!.title }));
    const merged = page.locator('[data-testid="job-item"]:not([data-variants="1"])').first();
    await expect(merged).toHaveCount(1);
    const n = Number(await merged.getAttribute("data-variants"));
    const done = page.waitForResponse((r) => r.url().includes("/api/jobs/"));
    await merged.getByTestId("job-title").click();
    await done;
    const links = page.getByTestId("job-variants").locator("li");
    await expect(links).toHaveCount(n);
    const hrefs = await page.getByTestId("variant-link").evaluateAll((els) => els.map((a) => a.getAttribute("href")));
    for (const href of hrefs) expect(href).toMatch(/^https?:\/\//);
    expect(await page.getByTestId("variant-link").first().getAttribute("rel")).toContain("noopener");
  });

  test("closed jobs never appear in results", async ({ page }) => {
    test.skip(!DB_URL, "DATABASE_URL_READONLY is not set; cannot look up closed jobs");
    const sql = postgres(DB_URL!, { max: 1, connect_timeout: 5 });
    try {
      // Same company + title + status postings are merged into one row (lib/jobs.ts).
      const [{ open_total }] = await sql<{ open_total: number }[]>`
        SELECT count(DISTINCT (j.company_id, j.status, lower(regexp_replace(btrim(j.title), '\\s+', ' ', 'g'))))::int AS open_total
        FROM jobs j JOIN companies c ON c.id = j.company_id WHERE j.status IN ('open', 'unverified')`;
      // Closed jobs whose title matches the fewest open jobs, so all result pages can be walked.
      const closed = await sql<{ title: string; apply_url: string; open_matches: number }[]>`
        WITH recent_closed AS (
          SELECT title, apply_url FROM jobs WHERE status = 'closed' ORDER BY last_seen_at DESC LIMIT 200
        )
        SELECT rc.title, rc.apply_url,
               (SELECT count(*)::int FROM jobs o JOIN companies oc ON oc.id = o.company_id
                 WHERE o.status IN ('open', 'unverified')
                   AND (strpos(lower(o.title), lower(rc.title)) > 0
                        OR strpos(lower(oc.name), lower(rc.title)) > 0)) AS open_matches
        FROM recent_closed rc
        ORDER BY open_matches, rc.title
        LIMIT 3`;

      // The unfiltered total equals the number of merged open plus unverified rows.
      await open(page, "/");
      expect(await totalOnPage(page)).toBe(open_total);

      test.skip(closed.length === 0, "no closed jobs in the database yet");
      for (const job of closed) {
        const closedHref = new URL(job.apply_url).toString();
        const seen: string[] = [];
        const maxPages = Math.min(Math.ceil(job.open_matches / PAGE_SIZE) + 1, 25);
        for (let p = 1; p <= maxPages; p++) {
          const items = await open(page, qs({ q: job.title, page: String(p) }));
          if (items.length === 0) break;
          seen.push(...items.map((i) => i.href ?? ""));
        }
        expect(seen, `closed job "${job.title}" must not be listed`).not.toContain(closedHref);
      }
    } finally {
      await sql.end({ timeout: 5 });
    }
  });

  test("odd and invalid input returns 200 without server errors", async ({ page, request }) => {
    const weird = ["'%;--", "a".repeat(500), "x".repeat(2000), "%", "_", "\\", "\"; DROP TABLE jobs; --", "<script>alert(1)</script>", "工程师"];
    for (const q of weird) {
      const items = await open(page, qs({ q }));
      // Wildcards are matched literally, so every hit must contain the raw keyword.
      const needle = q.slice(0, 500).toLowerCase();
      for (const item of items) expect(`${item.title} ${item.company}`.toLowerCase()).toContain(needle);
      // User input is echoed back escaped, never executed.
      await expect(page.getByRole("searchbox")).toHaveValue(q.slice(0, 500));
    }

    const invalid = [
      "/?industry=foo",
      "/?industry=",
      "/?remote=maybe",
      "/?page=-1",
      "/?page=abc",
      "/?page=0",
      "/?page=99999999999999999999",
      "/?page=1.5",
      "/?q=a&q=b&industry=AI&industry=Web3",
      `/?location=${encodeURIComponent("'%;--")}`,
      "/?q=%00",
      "/?q=%E0%A4%A",
    ];
    for (const path of invalid) {
      const res = await request.get(path);
      expect(res.status(), path).toBe(200);
      const html = await res.text();
      expect(html, path).not.toContain('data-testid="db-error"');
    }
    // An unknown industry is ignored: same results as no filter.
    const all = await open(page, "/");
    const ignored = await open(page, "/?industry=foo&remote=maybe&page=abc");
    expect(ignored.map((i) => i.id)).toEqual(all.map((i) => i.id));
  });

  test("page 2 does not overlap page 1", async ({ page }) => {
    const first = await open(page, "/");
    const total = await totalOnPage(page);
    test.skip(total <= PAGE_SIZE, "need more than 20 open jobs to paginate");
    expect(first).toHaveLength(PAGE_SIZE);

    await page.getByTestId("next-page").click();
    await expect(page).toHaveURL(/[?&]page=2(&|$)/);
    const second = await readItems(page);
    expect(second.length).toBeGreaterThan(0);
    const firstIds = new Set(first.map((i) => i.id));
    for (const item of second) expect(firstIds.has(item.id), `item ${item.id} on both pages`).toBe(false);

    // Filters are kept while paginating.
    const filtered = await open(page, qs({ q: "e", page: "2" }));
    if (filtered.length > 0) {
      await expect(page.getByRole("searchbox")).toHaveValue("e");
      await expect(page.getByTestId("prev-page")).toHaveAttribute("href", /q=e/);
    }
  });

  test("filters in the URL survive a reload", async ({ page }) => {
    const path = qs({ q: "engineer", industry: "AI", remote: "1", location: "remote" });
    const before = await open(page, path);
    const checkForm = async () => {
      await expect(page.getByRole("searchbox")).toHaveValue("engineer");
      await expect(page.getByTestId("industry-AI")).toHaveAttribute("aria-pressed", "true");
      await expect(page.getByTestId("mode-remote")).toHaveAttribute("aria-pressed", "true");
      await expect(page.getByLabel("地点")).toHaveValue("remote");
    };
    await checkForm();
    await page.reload();
    await checkForm();
    const after = await readItems(page);
    expect(after.map((i) => i.id)).toEqual(before.map((i) => i.id));
    for (const item of after) {
      expect(item.industry).toBe("AI");
      expect(item.workMode).toBe("remote");
    }
  });

  for (const viewport of [
    { width: 390, height: 844 },
    { width: 1440, height: 900 },
  ]) {
    test(`no page-level horizontal scroll at ${viewport.width}x${viewport.height}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      for (const path of ["/", qs({ q: "engineer", page: "2" }), qs({ q: "a".repeat(500) }), qs({ remote: "1" })]) {
        await open(page, path);
        const { scrollWidth, clientWidth } = await page.evaluate(() => ({
          scrollWidth: document.documentElement.scrollWidth,
          clientWidth: document.documentElement.clientWidth,
        }));
        expect(scrollWidth, `${path} at ${viewport.width}px`).toBeLessThanOrEqual(clientWidth);
      }
    });
  }

  test("apply links open the official page in a new tab with noopener", async ({ page, context }) => {
    const items = await open(page, "/");
    expect(items.length).toBeGreaterThan(0);
    for (const item of items) expect(item.href ?? "", `item ${item.id}`).toMatch(/^https?:\/\//);
    await openDrawer(page);
    const links = page.getByTestId("apply-link");
    const n = await links.count();
    expect(n).toBeGreaterThan(0);
    for (let i = 0; i < n; i++) {
      const link = links.nth(i);
      await expect(link).toHaveAttribute("target", "_blank");
      const rel = (await link.getAttribute("rel")) ?? "";
      const href = (await link.getAttribute("href")) ?? "";
      expect(rel.split(/\s+/)).toContain("noopener");
      expect(rel).not.toContain("nofollow");
      // Web3.career's API terms ask for a followed link that keeps the referrer; every other source hides it.
      if (!href.startsWith("https://web3.career/")) expect(rel.split(/\s+/)).toContain("noreferrer");
      expect(href).toMatch(/^https?:\/\//);
    }

    // Stub every off-site request so the test never depends on third-party pages.
    await context.route(
      (url) => url.origin !== WEB_ORIGIN,
      (route) => route.fulfill({ status: 200, contentType: "text/html", body: "<title>official</title>stub" }),
    );
    const href = await links.first().getAttribute("href");
    const [popup] = await Promise.all([context.waitForEvent("page"), links.first().click()]);
    await popup.waitForLoadState();
    expect(popup.url()).toBe(href);
    expect(await popup.evaluate(() => window.opener)).toBeNull();
  });

  test("main flow: search, filter, paginate, open apply page", async ({ page, context }) => {
    await open(page, "/");
    // Search.
    await page.getByRole("searchbox").fill("engineer");
    await page.getByRole("button", { name: "搜索" }).click();
    await expect(page).toHaveURL(/q=engineer/);
    expect((await readItems(page)).length).toBeGreaterThan(0);

    // Filter.
    await pick(page, "industry-Web3");
    await expect(page).toHaveURL(/industry=Web3/);
    let items = await readItems(page);
    expect(items.length).toBeGreaterThan(0);
    for (const item of items) {
      expect(item.industry).toBe("Web3");
      expect(`${item.title} ${item.company}`.toLowerCase()).toContain("engineer");
    }

    // Paginate (when there is more than one page).
    const next = page.getByTestId("next-page");
    if ((await next.count()) > 0) {
      const firstIds = new Set(items.map((i) => i.id));
      await next.click();
      await expect(page).toHaveURL(/page=2/);
      await expect(page).toHaveURL(/industry=Web3/);
      items = await readItems(page);
      expect(items.length).toBeGreaterThan(0);
      for (const item of items) {
        expect(firstIds.has(item.id)).toBe(false);
        expect(item.industry).toBe("Web3");
      }
    }

    // Open the apply page in a new tab from the detail drawer.
    await openDrawer(page);
    await context.route(
      (url) => url.origin !== WEB_ORIGIN,
      (route) => route.fulfill({ status: 200, contentType: "text/html", body: "<title>official</title>stub" }),
    );
    const link = page.getByTestId("apply-link").first();
    const href = await link.getAttribute("href");
    const [popup] = await Promise.all([context.waitForEvent("page"), link.click()]);
    await popup.waitForLoadState();
    expect(popup.url()).toBe(href);
    // The listing page stays where it was.
    await expect(page).toHaveURL(/industry=Web3/);
  });
});
