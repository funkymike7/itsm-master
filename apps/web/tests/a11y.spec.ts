import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

async function expectNoSeriousAxe(page: Page, path: string): Promise<void> {
  await page.goto(path);
  await expect(page.locator("main#main")).toBeVisible();
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag22aa"])
    .analyze();
  const blocking = results.violations.filter(
    (violation) => violation.impact === "serious" || violation.impact === "critical",
  );
  expect(blocking, JSON.stringify(blocking, null, 2)).toEqual([]);
}

test.describe("unauthenticated axe WCAG 2.2 AA", () => {
  test("home has no serious or critical violations", async ({ page }) => {
    await expectNoSeriousAxe(page, "/");
    await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();
    await expect(page.getByRole("link", { name: /incident/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: /problem/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: /change/i })).toHaveCount(0);
  });

  test("health has no serious or critical violations", async ({ page }) => {
    await expectNoSeriousAxe(page, "/health");
    await expect(page.getByRole("heading", { name: "API status" })).toBeVisible();
  });

  test("desk sign-in wall has no serious or critical violations", async ({ page }) => {
    await expectNoSeriousAxe(page, "/desk");
    await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /execute/i })).toHaveCount(0);
  });

  test("desk create sign-in wall has no serious or critical violations", async ({ page }) => {
    await expectNoSeriousAxe(page, "/desk/new");
    await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();
  });

  test("noc sign-in wall has no serious or critical violations", async ({ page }) => {
    await expectNoSeriousAxe(page, "/noc");
    await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /execute/i })).toHaveCount(0);
  });

  for (const path of [
    "/catalog",
    "/catalog/requests",
    "/catalog/00000000-0000-4000-8000-000000000001",
    "/catalog/requests/00000000-0000-4000-8000-000000000001",
    "/admin",
    "/admin/tenants",
    "/admin/tenants/00000000-0000-4000-8000-000000000001",
    "/admin/connectors",
    "/admin/connectors/00000000-0000-4000-8000-000000000001",
    "/admin/targets",
    "/admin/targets/00000000-0000-4000-8000-000000000001",
    "/admin/policies",
    "/admin/policies/00000000-0000-4000-8000-000000000001",
    "/admin/forms",
    "/admin/forms/00000000-0000-4000-8000-000000000001",
    "/admin/forms/00000000-0000-4000-8000-000000000001/1",
    "/admin/audit",
    "/knowledge",
    "/knowledge/00000000-0000-4000-8000-000000000001",
    "/reports",
    "/reporting",
    "/desk/problems",
    "/desk/problems/new",
    "/desk/problems/00000000-0000-4000-8000-000000000001",
    "/desk/changes",
    "/desk/changes/new",
    "/desk/changes/00000000-0000-4000-8000-000000000001",
    "/desk/changes/00000000-0000-4000-8000-000000000001/edit",
    "/cmdb",
    "/cmdb/new",
    "/cmdb/00000000-0000-4000-8000-000000000001",
    "/cmdb/00000000-0000-4000-8000-000000000001/edit",
  ]) {
    test(`${path} sign-in wall has no serious or critical violations`, async ({ page }) => {
      await expectNoSeriousAxe(page, path);
      await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();
      await expect(page.getByRole("button", { name: /execute/i })).toHaveCount(0);
    });
  }

  test("home axe pass at 390x844", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await expectNoSeriousAxe(page, "/");
  });
});

test.describe("keyboard", () => {
  test("tab reaches Health and Sign in with visible focus", async ({ page }) => {
    await page.goto("/");
    await page.keyboard.press("Tab");
    await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("link", { name: "ITSM Master" })).toBeFocused();
    const health = page.getByRole("navigation", { name: "Utility" }).getByRole("link", {
      name: "Health",
    });
    await page.keyboard.press("Tab");
    await expect(health).toBeFocused();
    const outline = await health.evaluate((el) => getComputedStyle(el).boxShadow);
    expect(outline).not.toEqual("none");
    await page.keyboard.press("Tab");
    await expect(
      page.getByRole("navigation", { name: "Utility" }).getByRole("link", { name: "Sign in" }),
    ).toBeFocused();
  });
});
