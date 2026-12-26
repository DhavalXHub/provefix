// Takes a picture of every main screen: node tests/screenshots.mjs <folder> [site address] [id of a run]
import { mkdirSync, readFileSync } from "node:fs";
import { chromium } from "@playwright/test";

const [folder = "../.work/shots", site = "http://localhost:4173", run = ""] = process.argv.slice(2);
const live = !site.includes("localhost");
mkdirSync(folder, { recursive: true });
const SCREENS = live
  ? { runs: "#/", ...(run && { run: `#/runs/${run}` }), results: "#/results", "set-up": "#/set-up" }
  : { runs: "#/", proven: "#/runs/shop-1-1", stopped: "#/runs/shop-2-1", results: "#/results", "set-up": "#/set-up", missing: "#/nothing" };
const browser = await chromium.launch();
await Promise.all(
  [375, 768, 1440].flatMap((width) =>
    ["light", "dark"].map(async (colorScheme) => {
      const context = await browser.newContext({ viewport: { width, height: 900 }, colorScheme });
      const page = await context.newPage();
      if (!live) {
        await page.route("https://raw.githubusercontent.com/**", (route) => {
          const path = new URL(route.request().url()).pathname.split("/provefix-runs/")[1];
          return route.fulfill({ body: readFileSync(new URL(`./fixtures/${path}`, import.meta.url)), headers: { "access-control-allow-origin": "*" } });
        });
      }
      for (const [name, hash] of Object.entries(SCREENS)) {
        await page.goto(`${site}/${hash}`);
        await page.waitForLoadState("networkidle");
        await page.waitForFunction(() => document.querySelector("main :is(h1, h2)") && !document.querySelector("[data-slot=skeleton]"));
        await page.screenshot({ path: `${folder}/${name}-${width}-${colorScheme}.png`, fullPage: true });
      }
      await context.close();
    }),
  ),
);
await browser.close();
