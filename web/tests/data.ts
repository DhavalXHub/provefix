import { readFileSync } from "node:fs";

import type { Page } from "@playwright/test";

const FOLDER = new URL("./fixtures/", import.meta.url);

type Answer = { status?: number; body?: string; abort?: boolean; never?: boolean };

export function fixture(path: string): string {
  return readFileSync(new URL(path, FOLDER), "utf8");
}

/** Serve the run records from the test files instead of GitHub. `special` replaces the answer for some paths. */
export async function serveRuns(page: Page, special: Record<string, Answer> = {}) {
  await page.route("https://raw.githubusercontent.com/**", async (route) => {
    const path = new URL(route.request().url()).pathname.split("/provefix-runs/")[1] ?? "";
    const answer = special[path] ?? special["*"];
    if (answer?.never) return;
    if (answer?.abort) return route.abort();
    const headers = { "access-control-allow-origin": "*" };
    if (answer) return route.fulfill({ status: answer.status ?? 200, body: answer.body ?? "", headers });
    try {
      return await route.fulfill({ body: fixture(path), contentType: "application/json", headers });
    } catch {
      return route.fulfill({ status: 404, body: "404: Not Found", headers });
    }
  });
}
