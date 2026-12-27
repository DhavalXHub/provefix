import { readFileSync } from "node:fs";

import AxeBuilder from "@axe-core/playwright";
import { type Page, expect, test } from "@playwright/test";

import { fixture, serveRuns } from "./data";

async function noProblems(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations.map((violation) => `${violation.id}: ${violation.nodes[0]?.html}`)).toEqual([]);
  await expect(page.locator("h1")).toHaveCount(1);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow, "the page scrolls sideways").toBeLessThanOrEqual(0);
}

for (const colorScheme of ["light", "dark"] as const) {
  test.describe(`${colorScheme} mode`, () => {
    test.use({ colorScheme });

    for (const [name, hash, heading] of [
      ["runs", "#/", "Provefix fixes a labelled GitHub issue"],
      ["a proven run", "#/runs/shop-1-1", "split_evenly loses a cent"],
      ["a stopped run", "#/runs/shop-2-1", "Labels are broken"],
      ["results", "#/results", "Benchmark results"],
      ["set up", "#/set-up", "Set up Provefix"],
    ] as const) {
      test(`${name} is readable and accessible`, async ({ page }) => {
        await serveRuns(page);
        await page.goto(`/${hash}`);
        await expect(page.getByRole("heading", { level: 1 })).toContainText(heading);
        await expect(page.getByRole("status")).toHaveCount(0);
        await noProblems(page);
      });
    }
  });
}

test("the first screen leads to the evidence", async ({ page }) => {
  await serveRuns(page);
  await page.goto("/");
  await expect(page.getByText("Failed 3 of 3 times", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "See the test, the change and the output" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("split_evenly loses a cent");
  await expect(page.locator("main")).toBeFocused();
  await expect(page).toHaveTitle("split_evenly loses a cent - Provefix");
  await expect(page.getByRole("link", { name: "Review the pull request" })).toHaveAttribute("href", "https://github.com/me/shop/pull/8");
  await page.goBack();
  await expect(page.getByRole("heading", { name: "All runs" })).toBeVisible();
});

test("a proven run shows all four checks", async ({ page }) => {
  await serveRuns(page);
  await page.goto("/#/runs/shop-1-1");
  const checks = page.getByRole("list", { name: "The proof, step by step" }).getByRole("listitem");
  await expect(checks).toHaveCount(4);
  await expect(checks.nth(3)).toContainText("2 of 2 tests, on two machines");
  await expect(page.getByText("tests/test_issue_7.py").first()).toBeVisible();
});

test("bold marks and code marks in a model's words are shown, not printed", async ({ page }) => {
  const stored = JSON.parse(fixture("runs/shop-1-1.json")) as { record: { change: string } };
  stored.record.change = "It must be **greater or equal**, so `2 ** 3` and 2 ** 3 stay as they are.";
  await serveRuns(page, { "runs/shop-1-1.json": { body: JSON.stringify(stored) } });
  await page.goto("/#/runs/shop-1-1");
  await expect(page.locator("strong", { hasText: "greater or equal" })).toBeVisible();
  await expect(page.getByText("It must be greater or equal, so 2 ** 3 and 2 ** 3 stay as they are.")).toBeVisible();
});

test("a stopped run says why and links no pull request", async ({ page }) => {
  await serveRuns(page);
  await page.goto("/#/runs/shop-2-1");
  await expect(page.getByText("The issue did not say what is wrong, so no pull request was opened.")).toBeVisible();
  await expect(page.getByText("What would help: Which label?")).toBeVisible();
  await expect(page.getByText("Not reached")).toHaveCount(3);
  await expect(page.getByRole("link", { name: "Review the pull request" })).toHaveCount(0);
});

test("the steps open with the keyboard and show raw output", async ({ page }) => {
  await serveRuns(page);
  await page.goto("/#/runs/shop-1-1");
  const step = page.getByRole("button", { name: /Install and run the existing tests/ });
  await step.focus();
  await page.keyboard.press("Enter");
  await expect(step).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByRole("region", { name: "Output of command 2" })).toContainText("2 passed");
  await noProblems(page);
});

test("hostile text stays text", async ({ page }) => {
  await serveRuns(page);
  await page.goto("/#/runs/shop-3-1");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("<img src=x onerror=");
  expect(await page.locator("main img, main script").count()).toBe(0);
  await expect(page).not.toHaveTitle("hacked");
  for (const link of await page.getByRole("main").getByRole("link").all()) {
    expect(await link.getAttribute("href")).toMatch(/^(https:\/\/github\.com\/|#\/)/);
  }
});

for (const [name, answer, title] of [
  ["GitHub is down", { abort: true }, "The run records did not load"],
  ["GitHub answers with an error", { status: 500 }, "The run records did not load"],
  ["the limit is reached", { status: 429 }, "GitHub is limiting requests"],
  ["the answer is broken", { body: "<html>" }, "The run records did not load"],
] as const) {
  test(`${name}: the page says so and can try again`, async ({ page }) => {
    await serveRuns(page, { "*": answer });
    await page.goto("/");
    await expect(page.getByRole("alert")).toContainText(title);
    await noProblems(page);
    await page.unrouteAll();
    await serveRuns(page);
    await page.getByRole("button", { name: "Try again" }).click();
    await expect(page.getByRole("heading", { name: "All runs" })).toBeVisible();
  });
}

test("while loading, the page says so", async ({ page }) => {
  await serveRuns(page, { "*": { never: true } });
  await page.goto("/");
  await expect(page.getByRole("status")).toContainText("Loading the runs");
  await page.goto("/#/runs/shop-1-1");
  await expect(page.getByRole("status")).toContainText("Loading the run");
});

test("no runs yet", async ({ page }) => {
  await serveRuns(page, { "index.json": { status: 404 } });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "No runs yet" })).toBeVisible();
  await noProblems(page);
});

test("a run that does not exist, and a wrong address", async ({ page }) => {
  await serveRuns(page);
  for (const id of ["shop-9-9", "..%2F..%2Findex", "%"]) {
    await page.goto(`/#/runs/${id}`);
    await expect(page.getByRole("heading", { name: "There is no run with this address" })).toBeVisible();
  }
  await page.goto("/#/nothing/here");
  await expect(page.getByRole("heading", { name: "This page does not exist" })).toBeVisible();
  await noProblems(page);
});

test("a run without a proof on the second machine is never called repeated", async ({ page }) => {
  const run = JSON.parse(fixture("runs/shop-1-1.json"));
  await serveRuns(page, { "runs/shop-1-1.json": { body: JSON.stringify({ ...run, second: null }) } });
  await page.goto("/#/runs/shop-1-1");
  await expect(page.getByText("The second machine did not report a result.")).toBeVisible();
  await expect(page.getByText(/second machine repeated/)).toHaveCount(0);
});

test("a proven run without a pull request says why", async ({ page }) => {
  const run = JSON.parse(fixture("runs/shop-1-1.json"));
  await serveRuns(page, { "runs/shop-1-1.json": { body: JSON.stringify({ ...run, pull_request: "" }) } });
  await page.goto("/#/runs/shop-1-1");
  await expect(page.getByText("GitHub did not let Provefix open the pull request.")).toBeVisible();
});

test("a step that happens twice counts as it ended, and each one opens alone", async ({ page }) => {
  const run = JSON.parse(fixture("runs/shop-1-1.json"));
  const fix = run.record.steps.find((step: { name: string }) => step.name === "Fix the cause");
  run.record.steps.push({ ...fix, ok: false });
  Object.assign(run.record, { status: "stopped", stop_reason: "no_valid_fix", proof: null });
  await serveRuns(page, { "runs/shop-1-1.json": { body: JSON.stringify(run) } });
  await page.goto("/#/runs/shop-1-1");
  await expect(page.getByText("Stopped before this")).toHaveCount(1);
  await expect(page.getByText("Done", { exact: true })).toHaveCount(0);
  const steps = page.getByRole("button", { name: /Fix the cause/ });
  await steps.first().click();
  await expect(steps.first()).toHaveAttribute("aria-expanded", "true");
  await expect(steps.last()).toHaveAttribute("aria-expanded", "false");
});

test("the first press of Tab shows the link that skips the navigation", async ({ page, browserName }) => {
  await serveRuns(page);
  await page.goto("/#/");
  const skip = page.getByRole("link", { name: "Skip to the content" });
  await expect(skip).not.toBeInViewport();
  // Safari reaches links with the Tab key only when a person has turned that on.
  await (browserName === "webkit" ? skip.focus() : page.keyboard.press("Tab"));
  await expect(skip).toBeFocused();
  await expect(skip).toBeInViewport();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();
});

test("touch targets are at least 44 px high", async ({ page }) => {
  await serveRuns(page);
  await page.goto("/#/runs/shop-1-1");
  await expect(page.getByRole("list", { name: "The proof, step by step" })).toBeVisible();
  const targets = page.locator("header nav a, main button, footer a, main p.flex a");
  expect(await targets.count()).toBeGreaterThan(5);
  const small = await targets.evaluateAll((elements) =>
    elements.filter((element) => element.getBoundingClientRect().height < 43.9).map((element) => element.outerHTML),
  );
  expect(small).toEqual([]);
});

test.describe("west of London", () => {
  test.use({ timezoneId: "America/Los_Angeles" });

  test("a date is the same as in the file", async ({ page }) => {
    const { date } = JSON.parse(readFileSync("../bench/results/tuning.json", "utf-8")) as { date: string };
    await serveRuns(page);
    await page.goto("/#/results");
    await expect(page.getByText(`Measured on ${Number(date.slice(8))} December 2026`)).toBeVisible();
  });
});
