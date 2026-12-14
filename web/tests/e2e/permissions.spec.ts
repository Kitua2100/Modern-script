import { test, expect, Page } from "@playwright/test";

async function mockAPI(page: Page, role: "administrator" | "operator" | "viewer", mfa = true) {
  await page.route("**/api/v1/**", async route => {
    const req = route.request();
    const url = new URL(req.url());
    const path = url.pathname;
    if (path === "/api/v1/auth/login" && req.method() === "POST") {
      await route.fulfill({
        status: 200,
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ administrator: { id: 1, username: "test-user", role }, expires_at: new Date(Date.now()+3600000).toISOString(), csrf_token: "test-csrf" })
      });
      return;
    }
    if (path === "/api/v1/auth/me") {
      await route.fulfill({ json: { administrator: { id: 1, username: "test-user", role }, mfa_enabled: mfa } });
      return;
    }
    if (path === "/api/v1/host") {
      await route.fulfill({ json: { id: "ubuntu", name: "Ubuntu", version: "24.04", version_id: "24.04", pretty_name: "Ubuntu 24.04", architecture: "x86_64", supported: true } });
      return;
    }
    if (path === "/api/v1/admins") {
      await route.fulfill({ json: { administrators: [] } });
      return;
    }
    if (path === "/api/v1/audit" && url.search === "?limit=50") {
      await route.fulfill({ json: { events: [] } });
      return;
    }
    if (path === "/api/v1/operations/plan") {
      await route.fulfill({ json: { type: "managed-file.replace", path: "managed/test.conf", exists: false, current_sha256: "e3b0c442", proposed_sha256: "12345678", bytes: 4 } });
      return;
    }
    if (path === "/api/v1/operations/apply") {
      await route.fulfill({ status: 201, json: { operation_id: "op-test", status: "applied" } });
      return;
    }
    await route.fulfill({ status: 204, body: "" });
  });
}
async function signIn(page: Page, role: "administrator" | "operator" | "viewer", mfa = true) {
  await mockAPI(page, role, mfa);
  await page.context().addCookies([
    { name: "modern_script_session", value: "test-session", url: "http://127.0.0.1:4173" },
    { name: "modern_script_csrf", value: "test-csrf", url: "http://127.0.0.1:4173" }
  ]);
  await page.goto("/");
  await page.getByLabel("Username").fill("test-user");
  await page.getByLabel("Password").fill("password");
  await page.getByRole("button", { name: "Sign in securely" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
}

test("viewer can inspect but cannot apply managed changes", async ({ page }) => {
  await signIn(page, "viewer");
  await page.getByLabel("Replacement content").fill("test");
  await page.getByRole("button", { name: "Generate dry-run plan" }).click();
  await expect(page.getByText("Review proposed change")).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirm and apply" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Security" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Administrators" })).toHaveCount(0);
});

test("operator can apply after reviewing a dry-run", async ({ page }) => {
  await signIn(page, "operator");
  await page.getByLabel("Replacement content").fill("test");
  await page.getByRole("button", { name: "Generate dry-run plan" }).click();
  await expect(page.getByRole("button", { name: "Confirm and apply" })).toBeVisible();
  page.on("dialog", dialog => dialog.accept());
  await page.getByRole("button", { name: "Confirm and apply" }).click();
  await expect(page.getByText(/Applied\. Operation ID:/)).toBeVisible();
});

test("administrator sees administrator and audit controls", async ({ page }) => {
  await signIn(page, "administrator");
  await expect(page.getByRole("link", { name: "Administrators" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Audit trail" })).toBeVisible();
});

test("MFA enrollment remains accessible before MFA is enabled", async ({ page }) => {
  await signIn(page, "viewer", false);
  await expect(page.getByRole("link", { name: "Security" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Multi-factor authentication" })).toBeVisible();
});
