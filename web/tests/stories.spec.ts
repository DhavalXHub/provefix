import { existsSync, readFileSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";
import type { AddressInfo } from "node:net";

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

/** Opens every story of a built Storybook. Run `npm run build-storybook` first. */
const folder = fileURLToPath(new URL("../../.work/storybook/", import.meta.url));
const TYPES: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json" };

test.skip(!existsSync(join(folder, "index.json")), "Storybook is not built");

test("every story renders without errors and passes the accessibility checks", async ({ page }) => {
  const server = createServer((request, response) => {
    const path = join(folder, normalize(new URL(request.url ?? "/", "http://localhost").pathname));
    if (!path.startsWith(normalize(folder)) || !existsSync(path) || !extname(path)) return response.writeHead(404).end();
    return response.writeHead(200, { "content-type": TYPES[extname(path)] ?? "application/octet-stream" }).end(readFileSync(path));
  });
  await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
  const site = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  try {
    const { entries } = JSON.parse(readFileSync(join(folder, "index.json"), "utf8")) as { entries: Record<string, unknown> };
    expect(Object.keys(entries).length).toBeGreaterThan(5);
    for (const id of Object.keys(entries)) {
      // Storybook's own check would run at the same time, and axe refuses to run twice at once.
      await page.goto(`${site}/iframe.html?id=${id}&viewMode=story&globals=a11y.manual:!true`);
      await expect(page.locator("#storybook-root > *").first()).toBeVisible();
      const { violations } = await new AxeBuilder({ page }).include("#storybook-root").withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
      expect(violations.map((violation) => `${id}: ${violation.help}`)).toEqual([]);
    }
  } finally {
    server.close();
  }
  expect(errors).toEqual([]);
});
