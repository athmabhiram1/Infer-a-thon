// GitHub PR link flow screenshots. Usage: node scripts/gh-shots.mjs <baseUrl> [scenario,scenario] [--live]
// Mocks POST /api/gate/v1/github/pr and /api/gate/gate unless --live. Output: .shots/gh-<scenario>-<width>.png (git-ignored)
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";

const [, , base = "http://localhost:3105", only = "", ...flags] = process.argv;
const live = flags.includes("--live");
const widths = [1440, 768, 390];
mkdirSync(".shots", { recursive: true });

const PR_URL = "https://github.com/fastapi/fastapi/pull/16802";
const diffLines = [];
diffLines.push("diff --git a/docs/en/docs/tutorial/first-steps.md b/docs/en/docs/tutorial/first-steps.md");
diffLines.push("--- a/docs/en/docs/tutorial/first-steps.md", "+++ b/docs/en/docs/tutorial/first-steps.md");
for (let h = 0; h < 60; h++) {
  diffLines.push(`@@ -${h * 10 + 1},6 +${h * 10 + 1},7 @@ section ${h}`);
  for (let i = 0; i < 4; i++) diffLines.push(` unchanged line ${h}.${i} with some longer text so the line scrolls sideways in the narrow preview column`);
  diffLines.push(`-old wording ${h}`, `+new wording ${h}`, `+extra line ${h}`);
}
const DIFF = diffLines.join("\n") + "\n";
const source = { type: "github_pr", url: PR_URL, owner: "fastapi", repo: "fastapi", number: 16802, head_sha: "3f9a2c1d8e7b6a5f4e3d2c1b0a9f8e7d6c5b4a39", base_ref: "master", head_ref: "docs-fix" };
const prOk = (extra = {}) => ({
  source,
  pr: { title: "Fix typo in <b>first steps</b> docs", author: "octo-contributor", state: "merged", draft: false, additions: 120, deletions: 60, changed_files: 3, commits: 2, created_at: "2026-05-01T10:00:00Z", merged_at: "2026-05-02T09:30:00Z" },
  diff: DIFF,
  diff_bytes: new TextEncoder().encode(DIFF).length,
  cached: false,
  rate_limit: { limit: 60, remaining: 54, reset_epoch: Math.floor(Date.now() / 1000) + 1800 },
  ...extra,
});
const err = (status, code, message, extra = {}) => ({ status, body: { error: { code, message, ...extra } } });
const verdict = (v, why, stages, withSource = true) => ({
  verdict: v,
  why,
  tests_to_run: v === "GREEN" ? [] : ["tests/test_security.py"],
  owner_to_tag: "@docs",
  evidence_id: "ev_9f3a1c27d0b4",
  served_by: "sie",
  cost_usd: 0.0021,
  latency_ms: 4210,
  stages,
  ...(withSource ? { source } : {}),
});
const GREEN_STAGES = ["deterministic_veto", "guard", "leak_scan", "route", "policy"].map((name) => ({ name, ms: 120, status: "passed" }));
const RED_STAGES = [
  { name: "deterministic_veto", ms: 4, status: "passed" },
  { name: "guard", ms: 900, status: "failed" },
  { name: "policy", ms: 3, status: "passed" },
];

const json = (route, status, body) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

async function mockPr(page, handler) {
  if (live) return;
  await page.route("**/api/gate/v1/github/pr", (route) => handler(route));
}
async function mockGate(page, handler) {
  if (live) return;
  await page.route("**/api/gate/gate", (route) => handler(route));
}
const recentWithSource = [
  { id: "ev_9f3a1c27d0b4", verdict: "GREEN", why: ["no_blocking_findings"], served_by: "sie", cost: 0.0021, latency: 4210, source },
  { id: "ev_11aa22bb33cc", verdict: "RED", why: ["secret_in_diff"], served_by: "local", cost: null, latency: 12, source: null },
];

const fetchAndShot = async (page, name, w) => {
  await page.goto(base + "/cockpit", { waitUntil: "networkidle" });
  await page.fill("#pr-input", PR_URL);
  await page.click("text=Fetch PR");
};

const scenarios = {
  async idle(page) {
    await page.goto(base + "/cockpit", { waitUntil: "networkidle" });
  },
  async invalid(page) {
    await page.goto(base + "/cockpit", { waitUntil: "networkidle" });
    await page.fill("#pr-input", "https://gitlab.com/a/b/merge_requests/1");
    await page.click("text=Fetch PR");
  },
  async fetched(page) {
    await mockPr(page, (r) => json(r, 200, prOk()));
    await fetchAndShot(page);
    await page.waitForSelector("[aria-label='Fetched pull request']");
  },
  async loading(page) {
    await mockPr(page, () => {});
    await fetchAndShot(page);
    await page.waitForTimeout(500);
  },
  async result(page) {
    await mockPr(page, (r) => json(r, 200, prOk({ cached: true })));
    await mockGate(page, (r) => json(r, 200, verdict("GREEN", ["no_blocking_findings"], GREEN_STAGES)));
    if (!live) await page.route("**/api/gate/v1/_debug/recent", (r) => json(r, 200, { requests: [...recentWithSource].reverse() }));
    await fetchAndShot(page);
    await page.waitForSelector("[aria-label='Fetched pull request']");
    await page.click("button:has-text('Run gate')");
    await page.waitForSelector("text=Open receipt", { timeout: 120000 });
    await page.waitForTimeout(1200);
  },
  async skipped(page) {
    await mockPr(page, (r) => json(r, 200, prOk()));
    await mockGate(page, (r) => json(r, 200, verdict("RED", ["guard:unsafe", "pii_redacted"], RED_STAGES)));
    await fetchAndShot(page);
    await page.waitForSelector("[aria-label='Fetched pull request']");
    await page.click("button:has-text('Run gate')");
    await page.waitForSelector("text=Open receipt");
    await page.waitForTimeout(800);
  },
  async prefill(page) {
    await mockPr(page, (r) => json(r, 200, prOk()));
    await page.goto(base + "/cockpit?pr=" + encodeURIComponent(PR_URL), { waitUntil: "networkidle" });
    await page.waitForSelector("[aria-label='Fetched pull request']");
    console.log("url after fetch:", page.url());
  },
  async diffmode(page) {
    await page.goto(base + "/cockpit", { waitUntil: "networkidle" });
    await page.click("[role=radio]:has-text('Paste diff')");
    await page.click("button:has-text('Load sample')");
    await page.waitForTimeout(400);
    console.log("textarea scrollTop:", await page.evaluate(() => document.getElementById("diff-input").scrollTop));
  },
  async err_not_found(page) {
    await mockPr(page, (r) => json(r, 404, err(404, "not_found", "pull request not found").body));
    await fetchAndShot(page);
    await page.waitForSelector("[data-error-code]");
  },
  async err_too_large(page) {
    await mockPr(page, (r) => json(r, 413, err(413, "too_large", "diff too large", { diff_bytes: 912384, limit_bytes: 131072, changed_files: 214, additions: 18234, deletions: 4021 }).body));
    await fetchAndShot(page);
    await page.waitForSelector("[data-error-code]");
  },
  async err_rate_limited(page) {
    await mockPr(page, (r) => json(r, 429, err(429, "rate_limited", "rate limit exceeded", { reset_epoch: Math.floor(Date.now() / 1000) + 2400, limit: 60 }).body));
    await fetchAndShot(page);
    await page.waitForSelector("[data-error-code]");
  },
  async err_local_rate(page) {
    await mockPr(page, (r) => json(r, 429, err(429, "local_rate_limited", "slow down", { reset_epoch: Math.floor(Date.now() / 1000) + 40 }).body));
    await fetchAndShot(page);
    await page.waitForSelector("[data-error-code]");
  },
  async err_github(page) {
    await mockPr(page, (r) => json(r, 502, err(502, "github_error", "upstream 500").body));
    await fetchAndShot(page);
    await page.waitForSelector("[data-error-code]");
  },
  async err_timeout(page) {
    await mockPr(page, (r) => json(r, 504, err(504, "timeout", "timed out").body));
    await fetchAndShot(page);
    await page.waitForSelector("[data-error-code]");
  },
  async err_offline(page) {
    await mockPr(page, (r) => r.abort("connectionrefused"));
    await fetchAndShot(page);
    await page.waitForSelector("[data-error-code]");
  },
  async err_gate_pr(page) {
    await mockPr(page, (r) => json(r, 200, prOk()));
    await mockGate(page, (r) => json(r, 404, err(404, "not_found", "pull request not found").body));
    await fetchAndShot(page);
    await page.waitForSelector("[aria-label='Fetched pull request']");
    await page.click("button:has-text('Run gate')");
    await page.waitForSelector("[data-error-code]");
  },
};

const names = only ? only.split(",") : Object.keys(scenarios);
const browser = await chromium.launch();
for (const w of widths) {
  for (const n of names) {
    const ctx = await browser.newContext({ viewport: { width: w, height: 900 } });
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    try {
      await scenarios[n](page);
      await page.waitForTimeout(500);
      await page.screenshot({ path: `.shots/gh-${n}-${w}.png`, fullPage: true });
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
      console.log(`gh-${n}-${w}`, overflow ? "HORIZONTAL-OVERFLOW" : "ok", errors.length ? JSON.stringify([...new Set(errors)].slice(0, 3)) : "");
    } catch (e) {
      console.log(`gh-${n}-${w} FAILED`, String(e).split("\n")[0]);
      await page.screenshot({ path: `.shots/gh-${n}-${w}-FAIL.png`, fullPage: true }).catch(() => {});
    }
    await ctx.close();
  }
}
await browser.close();
