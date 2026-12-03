import { expect, test } from "@playwright/test";

test.describe("app shell smoke", () => {
  test("unauthenticated home shows Keycloak sign-in and no domain screens", async ({
    page,
  }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Sign in with Keycloak" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Health" })).toBeVisible();
    await expect(page.getByRole("link", { name: /incident/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: /problem/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: /change/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Desk" })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "NOC" })).toHaveCount(0);
    await expect(page.getByTestId("tenant-name")).toHaveCount(0);
  });

  test("unauthenticated noc is a sign-in wall", async ({ page }) => {
    await page.goto("/noc");
    await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();
    await expect(page.getByRole("link", { name: "Sign in with Keycloak" })).toBeVisible();
    await expect(page.getByRole("button", { name: /execute/i })).toHaveCount(0);
    await expect(page.getByText(/not Grafana/i)).toBeVisible();
  });

  test("unauthenticated desk is a sign-in wall", async ({ page }) => {
    await page.goto("/desk");
    await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();
    await expect(page.getByRole("link", { name: "Sign in with Keycloak" })).toBeVisible();
    await expect(page.getByRole("button", { name: /execute/i })).toHaveCount(0);
  });

  test("health page renders probe status", async ({ page }) => {
    await page.goto("/health");
    await expect(page.getByRole("heading", { name: "API status" })).toBeVisible();
    await expect(page.getByTestId("health-status")).toBeVisible();
    await expect(page.getByText("GET /health")).toBeVisible();
    await expect(page.getByText("GET /ready")).toBeVisible();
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
    await page.waitForURL("http://127.0.0.1:3000/");
    await expect(page.getByTestId("tenant-name")).toHaveText("Tenant Alpha");
    await expect(page.getByTestId("tenant-id")).toHaveText(
      "a1fa0000-0000-4000-8000-000000000001",
    );
    const email = (await page.getByTestId("me-email").innerText()).trim();
    expect(["alpha.agent@lab.itsm.local", "—"]).toContain(email);
    await expect(page.getByRole("link", { name: "Desk" })).toBeVisible();
    await expect(page.getByRole("link", { name: "NOC" })).toBeVisible();
    await expect(page.getByRole("button", { name: /execute/i })).toHaveCount(0);
  });
});
