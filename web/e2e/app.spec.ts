import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "@playwright/test";

const PAGES = ["/", "/new", "/display"];
const TABS = ["", "/schedule", "/questions", "/meetings", "/report"];
const LOOKS = [
  { name: "light", display: { theme: "light" } },
  { name: "dark", display: { theme: "dark" } },
  { name: "light, high contrast", display: { theme: "light", contrast: "high" } },
  { name: "dark, high contrast", display: { theme: "dark", contrast: "high" } },
  { name: "light, color-blind safe", display: { theme: "light", colors: "safe" } },
  { name: "dark, color-blind safe", display: { theme: "dark", colors: "safe" } },
  { name: "largest text, legible typeface", display: { text: "150", font: "legible" } },
];

let problems: string[] = [];
test.beforeEach(({ page }) => {
  problems = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
});
test.afterEach(() => expect(problems).toEqual([]));

async function open(page: Page, path: string) {
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForLoadState("networkidle");
}

for (const look of LOOKS) {
  test(`every page is accessible and fits: ${look.name} @every-size`, async ({ page }) => {
    await page.addInitScript((value) => localStorage.setItem("kickoffkit-display", value), JSON.stringify(look.display));
    const id = await booking(page);
    for (const path of [...PAGES, ...TABS.map((tab) => `/projects/${id}${tab}`)]) {
      await open(page, path);
      const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
      expect(result.violations.map((v) => `${path} ${v.id}: ${v.nodes[0]?.target}`)).toEqual([]);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${path} scrolls sideways`).toBeLessThanOrEqual(0);
    }
  });
}

test("display settings are kept after a reload", async ({ page }) => {
  await open(page, "/display");
  await page.getByRole("radio", { name: "Dark" }).check();
  await page.getByRole("radio", { name: "Largest" }).check();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("html")).toHaveAttribute("data-text", "150");
  await page.getByRole("button", { name: "Reset all" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-text", "100");
});

const booking = async (page: Page) => (await page.request.get("/api/projects")).json().then((rows: { id: string; name: string }[]) => rows.find((row) => row.name === "Online booking")?.id ?? "");
const begin = async (page: Page) => {
  await open(page, "/new");
  await page.getByRole("button", { name: "Warehouse packing scanners" }).click();
  await expect(page.getByRole("heading", { name: "The brief" })).toBeVisible();
};

test("choosing a task with the keyboard lights up its words in the brief", async ({ page }) => {
  await begin(page);
  await page.getByRole("button", { name: /^Assess Wi/ }).press("Enter");
  await expect(page.locator("mark.lit")).toContainText("weak spots near the loading doors");
  await page.locator("mark", { hasText: "Managers want a daily report" }).click();
  await expect(page.locator(".chosen")).toContainText(/report/i);
});

test("a draft is approved once, and a change asks for a new version", async ({ page }) => {
  await begin(page);
  await page.getByRole("button", { name: "Approve as version 1" }).click();
  await expect(page.getByText("Version 1 is approved")).toBeVisible();
  await page.getByRole("link", { name: "Schedule" }).click();
  await expect(page.getByRole("heading", { name: "Risks" })).toBeVisible();
  await page.getByRole("button", { name: "Select handheld scanner hardware", exact: true }).click();
  await page.getByLabel("Working days").fill("6");
  await page.getByRole("button", { name: "Save task" }).click();
  await expect(page.getByText(/tasks moved/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Select handheld scanner hardware", exact: true })).toBeFocused();
  await page.getByRole("link", { name: "Brief and plan" }).click();
  await expect(page.getByRole("button", { name: "Approve as version 2" })).toBeVisible();
  await page.getByText("What changed").click();
  await expect(page.getByText("Select handheld scanner hardware: days 3 → 6")).toBeVisible();
});

test("tasks can be added, left out and put back, and loops are explained", async ({ page }) => {
  await begin(page);
  await page.getByRole("button", { name: "Add a task" }).click();
  await page.getByLabel("Task", { exact: true }).fill("Order labels");
  await page.getByRole("dialog").getByRole("checkbox").first().check();
  await page.getByRole("button", { name: "Save task" }).click();
  await page.getByRole("button", { name: /^Order labels/ }).click();
  await page.getByRole("button", { name: "Leave it out" }).click();
  await page.getByText("Left out (1)").click();
  await page.getByRole("button", { name: "Put it back" }).click();
  await expect(page.getByText("Left out (1)")).toHaveCount(0);
  await page.getByRole("button", { name: /^Assess Wi/ }).click();
  await page.getByRole("button", { name: "Edit" }).click();
  await page.getByRole("dialog").getByRole("checkbox", { name: /^Select handheld/ }).check();
  problems = [];
  await page.getByRole("button", { name: "Save task" }).click();
  await expect(page.getByRole("alert")).toContainText("wait for each other");
  problems = problems.filter((text) => !text.includes("409"));
});

test("a question gets an answer and an email is ready to copy", async ({ page }) => {
  await begin(page);
  await page.getByRole("link", { name: /^Questions/ }).click();
  await page.getByRole("button", { name: /Add the answer.*What is the budget/ }).click();
  await page.getByLabel("What the client said").fill("$30,000");
  await page.getByRole("button", { name: "Save answer" }).click();
  await expect(page.getByText("Added by you")).toBeVisible();
  await page.getByText("See the email").click();
  await expect(page.locator(".letter")).not.toContainText("What is the budget");
});

test("a meeting suggestion changes the plan only after it is accepted", async ({ page }) => {
  await open(page, `/projects/${await booking(page)}/meetings`);
  const row = page.getByRole("listitem").filter({ hasText: "Spanish" }).first();
  if (await row.getByRole("button", { name: /^Accept/ }).count()) await row.getByRole("button", { name: /^Accept/ }).click();
  await expect(row).toContainText("Accepted");
  await page.getByRole("link", { name: "Brief and plan" }).click();
  await expect(page.getByRole("button", { name: /Spanish.*From a meeting/ })).toBeVisible();
});

test("a project can be deleted", async ({ page }) => {
  await begin(page);
  await page.getByRole("button", { name: "Delete project" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete project" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Projects");
});
