// Screenshot helper: node scripts/shots.mjs <baseUrl> <tag> [paths,comma,separated] [--night] [--reduced]
// Output: .shots/<tag>-<path>-<width>.png (git-ignored)
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";

const [, , base = "http://localhost:3100", tag = "run", pathsArg = "/,/_kit", ...flags] = process.argv;
const night = flags.includes("--night");
const reduced = flags.includes("--reduced");
const widths = [1440, 768, 390];
mkdirSync(".shots", { recursive: true });

const browser = await chromium.launch();
for (const w of widths) {
  const ctx = await browser.newContext({
    viewport: { width: w, height: 900 },
    reducedMotion: reduced ? "reduce" : "no-preference",
  });
  if (night) await ctx.addInitScript(() => localStorage.setItem("batongate-theme", "night"));
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  for (const p of pathsArg.split(",")) {
    await page.goto(base + p, { waitUntil: "networkidle" });
    await page.waitForTimeout(reduced ? 300 : 2200);
    // scroll through so Reveal / IntersectionObserver content is shown
    const h = await page.evaluate(() => document.documentElement.scrollHeight);
    for (let y = 0; y < h; y += 500) {
      await page.evaluate((yy) => window.scrollTo(0, yy), y);
      await page.waitForTimeout(120);
    }
    await page.waitForTimeout(900);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(200);
    const name = `${tag}-${p.replace(/[^a-z0-9]+/gi, "_") || "root"}-${w}.png`;
    await page.screenshot({ path: `.shots/${name}`, fullPage: true });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    console.log(name, "h=" + h, overflow ? "HORIZONTAL-OVERFLOW" : "ok");
  }
  if (errors.length) console.log(`w${w} console/page errors:`, [...new Set(errors)].slice(0, 6));
  await ctx.close();
}
await browser.close();
