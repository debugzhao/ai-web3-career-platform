import { expect, test, type Page } from "@playwright/test";

// "排除公司": hide every job of the chosen companies. Data-agnostic, like search.spec.ts.

async function rows(page: Page) {
  return page.getByTestId("job-item").evaluateAll((els) =>
    els.map((el) => ({
      slug: el.getAttribute("data-company-slug") ?? "",
      company: el.querySelector('[data-testid="job-company"]')?.textContent ?? "",
    })),
  );
}

async function open(page: Page, path: string) {
  const response = await page.goto(path);
  expect(response?.status(), path).toBe(200);
  await expect(page.getByTestId("db-error")).toHaveCount(0);
  return rows(page);
}

async function total(page: Page): Promise<number> {
  return Number(await page.getByTestId("result-count").getAttribute("data-total"));
}

test("excluding a company by URL hides its jobs and shows a removable chip", async ({ page }) => {
  const before = await open(page, "/");
  const target = before[0];
  const all = await total(page);

  const after = await open(page, `/?exclude=${target.slug}`);
  expect(after.length).toBeGreaterThan(0);
  for (const r of after) expect(r.slug).not.toBe(target.slug);
  expect(await total(page)).toBeLessThan(all);

  const chip = page.locator(".chip", { hasText: `排除 ${target.company}` });
  await expect(chip).toBeVisible();
  await chip.click();
  await expect(page).not.toHaveURL(/exclude=/);
  expect(await total(page)).toBe(all);
});

test("typing a company name excludes it and keeps the other filters", async ({ page }) => {
  const before = await open(page, "/?industry=AI");
  const target = before[0];

  await page.getByTestId("menu-exclude").click();
  await page.getByTestId("exclude-input").fill(target.company.toUpperCase());
  await page.getByTestId("exclude-submit").click();

  await expect(page).toHaveURL(new RegExp(`exclude=[^&]*${target.slug}`));
  await expect(page).toHaveURL(/industry=AI/);
  for (const r of await rows(page)) expect(r.company.toLowerCase()).not.toBe(target.company.toLowerCase());
  await expect(page.getByTestId(`exclude-remove-${target.slug}`)).toHaveCount(1);
});

test("the detail drawer can exclude the job's company", async ({ page }) => {
  const before = await open(page, "/");
  await page.getByTestId("job-title").first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByTestId("exclude-company").click();
  await expect(page).toHaveURL(new RegExp(`exclude=${before[0].slug}`));
  for (const r of await rows(page)) expect(r.slug).not.toBe(before[0].slug);
});

test("an unknown company name says so and changes nothing", async ({ page }) => {
  const all = (await open(page, "/"), await total(page));
  await page.goto("/?exclude_name=zz-no-such-company-qq");
  await expect(page).toHaveURL(/exclude_miss=/);
  await expect(page.getByTestId("exclude-miss")).toBeVisible();
  expect(await total(page)).toBe(all);
});

test("malformed exclude values are ignored", async ({ page }) => {
  const all = (await open(page, "/"), await total(page));
  await open(page, `/?exclude=${encodeURIComponent("<script>,,UPPER CASE,'; drop")}`);
  expect(await total(page)).toBe(all);
});

test("typing shows a bounded list of suggestions that can be picked", async ({ page }) => {
  await open(page, "/");
  await page.getByTestId("menu-exclude").click();
  const input = page.getByTestId("exclude-input");
  // Nothing is suggested before typing.
  await input.focus();
  await expect(page.getByTestId("exclude-suggestions")).toHaveCount(0);

  await input.fill("a");
  const list = page.getByTestId("exclude-suggestions");
  await expect(list).toBeVisible();
  const options = list.getByRole("option");
  expect(await options.count()).toBeLessThanOrEqual(50);
  const box = await list.boundingBox();
  expect(box?.height ?? 0).toBeLessThanOrEqual(240);

  const name = (await options.first().textContent()) ?? "";
  await options.first().click();
  await expect(page).toHaveURL(/exclude=/);
  await expect(page.locator(".chip", { hasText: `排除 ${name}` })).toBeVisible();
});

test("suggested names with an s and spaces resolve (regression: SQL regex escaping)", async ({ page }) => {
  await open(page, "/");
  await page.getByTestId("menu-exclude").click();
  await page.getByTestId("exclude-input").fill("s ");
  const option = page.getByTestId("exclude-suggestions").getByRole("option").first();
  test.skip((await option.count()) === 0, "no company name contains 's '");
  await option.click();
  await expect(page).toHaveURL(/exclude=/);
  await expect(page).not.toHaveURL(/exclude_miss=/);
});
