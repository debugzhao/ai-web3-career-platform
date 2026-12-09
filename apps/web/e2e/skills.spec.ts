import { expect, test, type Page } from "@playwright/test";

// End-to-end checks for the skills profile page. Assertions are data-agnostic: they hold on
// database/seed_dev.sql and on real crawled data.

interface Row {
  skill: string;
  n: number;
  share: number;
}

async function open(page: Page, path: string): Promise<{ roles: number; rows: Row[] }> {
  const response = await page.goto(path);
  expect(response?.status(), `status for ${path}`).toBe(200);
  await expect(page.getByTestId("db-error")).toHaveCount(0);
  const roles = Number(await page.getByTestId("skill-roles").getAttribute("data-roles"));
  const rows = await page.getByTestId("skill-row").evaluateAll((els) =>
    els.map((el) => ({
      skill: el.getAttribute("data-skill") ?? "",
      n: Number(el.getAttribute("data-n")),
      share: Number(el.getAttribute("data-share")),
    })),
  );
  return { roles, rows };
}

test("nav links the job board and the skills page", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("nav-skills").click();
  await expect(page).toHaveURL(/\/skills$/);
  await expect(page.getByTestId("skill-cat-eng")).toHaveAttribute("aria-pressed", "true");
});

test("shares are sorted, bounded and consistent with counts", async ({ page }) => {
  const { roles, rows } = await open(page, "/skills?cat=all");
  expect(rows.length).toBeLessThanOrEqual(30);
  for (const [i, r] of rows.entries()) {
    expect(r.n).toBeGreaterThan(0);
    expect(r.n).toBeLessThanOrEqual(roles);
    expect(r.share).toBeCloseTo(r.n / roles, 3);
    if (i > 0) expect(r.n).toBeLessThanOrEqual(rows[i - 1].n);
  }
  expect(new Set(rows.map((r) => r.skill)).size).toBe(rows.length);
});

test("narrowing the scope never adds roles", async ({ page }) => {
  const all = await open(page, "/skills?cat=all");
  const eng = await open(page, "/skills");
  const engAi = await open(page, "/skills?industry=ai");
  expect(eng.roles).toBeLessThanOrEqual(all.roles);
  expect(engAi.roles).toBeLessThanOrEqual(eng.roles);
});

test("filters toggle through links and keep each other", async ({ page }) => {
  await open(page, "/skills?q=engineer");
  await page.getByTestId("skill-industry-AI").click();
  await expect(page).toHaveURL(/industry=AI/);
  await expect(page).toHaveURL(/q=engineer/);
  await expect(page.getByTestId("skill-industry-AI")).toHaveAttribute("aria-pressed", "true");
  await page.getByTestId("skill-cat-all").click();
  await expect(page).toHaveURL(/cat=all/);
  await expect(page).toHaveURL(/industry=AI/);
});

test("unknown parameters fall back to the default view", async ({ page }) => {
  const bogus = await open(page, "/skills?cat=bogus&level=nope&industry=xyz");
  const def = await open(page, "/skills");
  expect(bogus.roles).toBe(def.roles);
});

test("a title nobody uses shows the empty state", async ({ page }) => {
  const { roles, rows } = await open(page, "/skills?q=zzqqxxnotatitle");
  expect(roles).toBe(0);
  expect(rows).toHaveLength(0);
  await expect(page.getByTestId("skill-empty")).toBeVisible();
});
