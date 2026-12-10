import { expect, test } from "@playwright/test";

// The "长期招聘" mark: open jobs published more than 90 days ago. Data-agnostic, like search.spec.ts.

const DAY = 86400e3;

async function rows(page: import("@playwright/test").Page, path: string) {
  const response = await page.goto(path);
  expect(response?.status()).toBe(200);
  return page.getByTestId("job-item").evaluateAll((els) =>
    els.map((el) => ({
      status: el.getAttribute("data-status") ?? "",
      published: el.getAttribute("data-published") ?? "—",
      long: el.getAttribute("data-long-running") === "1",
      tag: Boolean(el.querySelector('[data-testid="long-running"]')),
    })),
  );
}

test("only open jobs published over 90 days ago are marked as long-running", async ({ page }) => {
  // Oldest first, across every status, so both marked and unmarked rows show up.
  const list = [
    ...(await rows(page, "/?sort=published&dir=asc&status=open,unverified,closed")),
    ...(await rows(page, "/")),
  ];
  expect(list.length).toBeGreaterThan(0);
  const now = Date.now();
  for (const r of list) {
    expect(r.tag).toBe(r.long);
    const age = r.published === "—" ? 0 : (now - new Date(r.published).getTime()) / DAY;
    // A day of slack on each side: data-published is a date, the rule uses the exact timestamp.
    if (r.long) expect(r.status === "open" && age > 89).toBe(true);
    if (r.status === "open" && age > 92) expect(r.long).toBe(true);
    if (r.status !== "open") expect(r.long).toBe(false);
  }
});
