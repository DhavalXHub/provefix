// Takes the picture that appears when somebody shares the link: node tests/preview.mjs
// It is the real first screen of the live site, with a real run.
import { chromium } from "@playwright/test";

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, colorScheme: "light" });
await page.goto(process.argv[2] ?? "https://dhavalxhub.github.io/provefix/");
await page.getByText("Passed 3 of 3 times", { exact: true }).waitFor();
await page.evaluate(() => document.fonts.ready);
await page.screenshot({ path: "public/preview.png" });
await browser.close();
