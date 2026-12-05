import { expect, test } from "@playwright/test";

test.describe("app shell smoke", () => {
  test("unauthenticated home shows Keycloak sign-in and no domain screens", async ({
    page,
  }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();
    await expect(page.getByRole("link", { name: "Sign in with Keycloak" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Health" })).toBeVisible();
    await expect(page.getByText(/not Grafana/i).first()).toBeVisible();
    await expect(page.getByRole("link", { name: /incident/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: /problem/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: /change/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: /cmdb/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Desk" })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "NOC" })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Catalog" })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Admin" })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Knowledge" })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Reporting" })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Offerings" })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Articles" })).toHaveCount(0);
    await expect(page.getByTestId("tenant-name")).toHaveCount(0);
  });

  test("unauthenticated noc is a sign-in wall", async ({ page }) => {
    await page.goto("/noc");
    await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();
    await expect(page.getByRole("link", { name: "Sign in with Keycloak" })).toBeVisible();
    await expect(page.getByRole("button", { name: /execute/i })).toHaveCount(0);
    await expect(page.getByText(/not Grafana/i).first()).toBeVisible();
  });

  test("unauthenticated desk is a sign-in wall", async ({ page }) => {
    await page.goto("/desk");
    await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();
    await expect(page.getByRole("link", { name: "Sign in with Keycloak" })).toBeVisible();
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
    test(`unauthenticated ${path} is a sign-in wall`, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();
      await expect(page.getByRole("link", { name: "Sign in with Keycloak" })).toBeVisible();
      await expect(page.getByRole("button", { name: /execute/i })).toHaveCount(0);
    });
  }

  test("health page renders probe status", async ({ page }) => {
    await page.goto("/health");
    await expect(page.getByRole("heading", { name: "Health" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "API status" })).toBeVisible();
    await expect(page.getByTestId("health-status")).toBeVisible();
    await expect(page.getByText("GET /health")).toBeVisible();
    await expect(page.getByText("GET /ready")).toBeVisible();
    await expect(page.getByText(/not Grafana/i).first()).toBeVisible();
  });

  test("sign-in starts the Keycloak authorization-code redirect", async ({
    request,
  }) => {
    const response = await request.get("/api/auth/login", { maxRedirects: 0 });
    expect([302, 303, 307]).toContain(response.status());
    const location = response.headers()["location"] ?? "";
    expect(location).toContain("/realms/itsm/protocol/openid-connect/auth");
    expect(location).toContain("client_id=itsm-web");
    expect(location).toContain("code_challenge_method=S256");
    expect(location).toContain("response_type=code");
    expect(location).toContain("redirect_uri=");
  });
});

const live = process.env.ITSM_LIVE_WEB === "1";

test.describe("live Keycloak login", () => {
  test.skip(!live, "set ITSM_LIVE_WEB=1 with Keycloak, API, and LAB_ALPHA_AGENT_PASSWORD");

  test("alpha agent sees Tenant Alpha from /me", async ({ page }) => {
    const password = process.env.LAB_ALPHA_AGENT_PASSWORD ?? "";
    expect(password, "LAB_ALPHA_AGENT_PASSWORD is required for live web").not.toEqual("");

    await page.goto("/");
    await page.getByRole("link", { name: "Sign in with Keycloak" }).click();
    await page.waitForURL(/\/realms\/itsm\//, { timeout: 15_000 });
    await page.locator("#username").fill("alpha.agent");
    await page.locator("#password").fill(password);
    await page.locator("#kc-login").click();
    await page.waitForURL("http://127.0.0.1:3100/");
    await expect(page.getByTestId("tenant-name")).toHaveText("Tenant Alpha");
    await expect(page.getByTestId("tenant-id")).toHaveText(
      "a1fa0000-0000-4000-8000-000000000001",
    );
    const email = (await page.getByTestId("me-email").innerText()).trim();
    expect(["alpha.agent@lab.itsm.local", "—"]).toContain(email);
    const sidebar = page.getByRole("navigation", { name: "ITSM Master" });
    await expect(sidebar.getByRole("link", { name: "Incidents" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "CMDB" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "NOC" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "Offerings" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "Articles" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "Tenant metrics" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "Overview" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: /execute/i })).toHaveCount(0);
  });

  test("alpha agent catalog offerings have no execute or internal evidence", async ({
    page,
  }) => {
    const password = process.env.LAB_ALPHA_AGENT_PASSWORD ?? "";
    expect(password, "LAB_ALPHA_AGENT_PASSWORD is required for live web").not.toEqual("");

    await page.goto("/");
    await page.getByRole("link", { name: "Sign in with Keycloak" }).click();
    await page.waitForURL(/\/realms\/itsm\//, { timeout: 15_000 });
    await page.locator("#username").fill("alpha.agent");
    await page.locator("#password").fill(password);
    await page.locator("#kc-login").click();
    await page.waitForURL("http://127.0.0.1:3100/");
    await page.goto("/catalog");
    await expect(page.getByRole("heading", { name: "Offerings" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Knowledge search" })).toBeVisible();
    await expect(page.getByRole("button", { name: /execute/i })).toHaveCount(0);
    await expect(page.getByTestId("catalog-knowledge-hits")).toHaveCount(0);
    await page.goto("/catalog/requests");
    await expect(page.getByRole("heading", { name: "Requests" })).toBeVisible();
    await expect(page.getByRole("button", { name: /execute/i })).toHaveCount(0);
  });

  test("alpha admin sees Admin group and no execute control", async ({ page }) => {
    const password = process.env.LAB_ALPHA_ADMIN_PASSWORD ?? "";
    expect(password, "LAB_ALPHA_ADMIN_PASSWORD is required for live web").not.toEqual("");

    await page.goto("/");
    await page.getByRole("link", { name: "Sign in with Keycloak" }).click();
    await page.waitForURL(/\/realms\/itsm\//, { timeout: 15_000 });
    await page.locator("#username").fill("alpha.admin");
    await page.locator("#password").fill(password);
    await page.locator("#kc-login").click();
    await page.waitForURL("http://127.0.0.1:3100/");
    const sidebar = page.getByRole("navigation", { name: "ITSM Master" });
    await expect(sidebar.getByRole("link", { name: "Overview" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "Tenants" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "Connectors" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "Audit" })).toBeVisible();
    await page.goto("/admin");
    await expect(page.getByRole("heading", { name: "Admin" })).toBeVisible();
    await expect(page.getByRole("button", { name: /execute/i })).toHaveCount(0);
    await expect(page.getByText("alpha.admin")).toBeVisible();
  });

  test("alpha agent changes queue has no execute or tenant field", async ({ page }) => {
    const password = process.env.LAB_ALPHA_AGENT_PASSWORD ?? "";
    expect(password, "LAB_ALPHA_AGENT_PASSWORD is required for live web").not.toEqual("");

    await page.goto("/");
    await page.getByRole("link", { name: "Sign in with Keycloak" }).click();
    await page.waitForURL(/\/realms\/itsm\//, { timeout: 15_000 });
    await page.locator("#username").fill("alpha.agent");
    await page.locator("#password").fill(password);
    await page.locator("#kc-login").click();
    await page.waitForURL("http://127.0.0.1:3100/");
    await page.goto("/desk/changes");
    await expect(page.getByRole("heading", { name: "Changes" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Create change" })).toBeVisible();
    await expect(page.getByRole("button", { name: /execute/i })).toHaveCount(0);
    await expect(page.locator('[name="tenant_id"]')).toHaveCount(0);
    await page.goto("/desk/changes/new");
    await expect(page.getByRole("heading", { name: "Create change" })).toBeVisible();
    await expect(page.getByLabel("Summary")).toBeVisible();
    await expect(page.locator('[name="tenant_id"]')).toHaveCount(0);
  });
});
