import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

/**
 * The platform journey in a real browser:
 * sign up → upload CV → career preferences → choose a role → complete an interview →
 * read the report → progress → create a roadmap → job recommendations page →
 * ask the career companion → switch to Arabic (RTL) → log out and back in → the report is
 * still there → delete the account.
 *
 * Runs against the default configuration (LLM_PROVIDER=mock): every answer path is
 * deterministic, and generated text is labelled as template feedback. With a local model the
 * same journey works, but takes several minutes because of evaluation.
 */

async function openAccountMenu(page: Page) {
  await page.getByLabel("Account").click();
}

test("a candidate goes from CV to interview report, roadmap, jobs and the companion", async ({ page }) => {
  test.setTimeout(300_000);
  const email = `e2e-${Date.now()}@example.com`;
  const password = "e2e test passphrase";

  // Sign up
  await page.goto("/register");
  await page.getByLabel("Name").fill("E2E Candidate");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Welcome, E2E Candidate" })).toBeVisible();

  // Upload a CV and see the extracted skills
  await page.goto("/cv");
  const chooser = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Upload your CV" }).click();
  await (await chooser).setFiles(path.join(__dirname, "..", "fixtures", "sample-cv.docx"));
  await expect(page.getByRole("heading", { name: "Check what we found" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove Python" })).toBeVisible();

  // Career preferences: a target role and a remote preference
  await page.getByLabel("Target roles").fill("Backend Engineer");
  await page.getByLabel("Target roles").press("Enter");
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(page.getByText("Preferences saved.")).toBeVisible();

  // Choose a predefined job and see the CV comparison
  await page.goto("/jobs");
  await page.getByText("Software Engineer (Backend)", { exact: true }).click();
  await page.getByRole("button", { name: "Use this role" }).click();
  await expect(page.getByText(/required skills appear in your CV/)).toBeVisible();

  // Configure and start a technical text interview (default: 5 questions)
  await page.getByRole("link", { name: "Practise for this job" }).click();
  await page.getByRole("radio", { name: /^Technical/ }).check();
  await page.getByRole("button", { name: "Start interview" }).click();

  // Answer until the interview is complete (follow-up questions may be added)
  const answer =
    "An index is a sorted b-tree so lookups avoid a full table scan, but every insert and " +
    "update must maintain it and it needs extra storage. For example, at my last job a slow " +
    "query went from 3 seconds to 40 ms after adding the right index.";
  const done = page.getByRole("heading", { name: "Interview complete" });
  const box = page.getByLabel("Your answer", { exact: true });
  for (let i = 0; i < 12; i++) {
    await expect(done.or(box)).toBeVisible();
    if (await done.isVisible()) break;
    await box.fill(answer);
    await page.getByRole("button", { name: "Submit answer" }).click();
    await expect(async () => {
      if (await done.isVisible()) return;
      expect(await box.inputValue()).toBe("");
    }).toPass();
  }
  await expect(done).toBeVisible();

  // The report shows every evaluation layer, clearly labelled
  await page.getByRole("link", { name: "View your report" }).click();
  await expect(page.getByRole("heading", { name: /Report: Software Engineer \(Backend\)/ })).toBeVisible({ timeout: 120_000 });
  await expect(page.getByText("Question by question")).toBeVisible();
  for (const layer of ["Measured", "Language analysis", "ML estimate"]) {
    await expect(page.getByText(layer, { exact: true }).first()).toBeVisible();
  }
  await expect(page.getByText(/^(Template feedback|Generated feedback)$/).first()).toBeVisible();
  const reportUrl = page.url();

  // The progress page reflects the completed interview
  await page.goto("/progress");
  await expect(page.getByRole("img", { name: "Key points covered per interview" })).toBeVisible();

  // A career roadmap for the predefined role
  await page.goto("/roadmap");
  await page.getByLabel("Or choose a predefined role").selectOption({ label: "Software Engineer (Backend)" });
  await page.getByRole("button", { name: "Create roadmap" }).click();
  await expect(page.getByRole("heading", { name: "Milestones" })).toBeVisible();
  await expect(page.getByText(/of \d+ done/)).toBeVisible();

  // Job recommendations: the page knows the profile and lists its sources
  await page.goto("/opportunities");
  await expect(page.getByRole("heading", { name: "Recommended jobs" })).toBeVisible();
  await expect(page.getByText("Add a target role or upload your CV")).toHaveCount(0);
  await page.getByText("Job sources").click();
  await expect(page.getByText(/LinkedIn isn't included/)).toBeVisible();

  // The career companion answers from the user's data and offers a safe action
  await page.goto("/assistant");
  await page.getByLabel("Ask anything about your career practice…").fill("How complete is my CV profile?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(/% complete/)).toBeVisible({ timeout: 60_000 });

  // Switch to Arabic: right-to-left layout and translated navigation, then back
  await page.getByRole("combobox", { name: "Language", exact: true }).selectOption("ar");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.getByRole("link", { name: "لوحة التحكم" })).toBeVisible();
  await page.getByRole("combobox", { name: "اللغة", exact: true }).selectOption("en");
  await expect(page.locator("html")).toHaveAttribute("dir", "ltr");

  // Log out, log back in, and the report is still there
  await openAccountMenu(page);
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page.getByRole("heading", { name: "Log in" })).toBeVisible();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("heading", { name: "Welcome, E2E Candidate" })).toBeVisible();
  await page.goto(reportUrl);
  await expect(page.getByText("Question by question")).toBeVisible();

  // Clean up: delete the test account and everything in it
  await page.goto("/settings");
  await page.getByLabel("I understand that my data will be permanently deleted.").check();
  await page.getByLabel("Confirm with your password").fill(password);
  await page.getByRole("button", { name: "Delete my account" }).click();
  await expect(page).toHaveURL(/\/$/);
});

test("pages send security headers", async ({ request }) => {
  const response = await request.get("/");
  const headers = response.headers();
  expect(headers["content-security-policy"]).toContain("default-src 'self'");
  expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");
  expect(headers["x-frame-options"]).toBe("DENY");
  expect(headers["x-content-type-options"]).toBe("nosniff");
  expect(headers["permissions-policy"]).toContain("microphone=(self)");
  expect(headers["x-powered-by"]).toBeUndefined();
});
