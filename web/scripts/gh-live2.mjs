import { chromium } from "playwright";
const b = await chromium.launch(); const page = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
await page.goto("http://localhost:3105/decision/ev_119d3385b4a5", { waitUntil: "networkidle" }); await page.waitForTimeout(1500);
console.log("decision source:", await page.locator("dt:has-text('source') + dd").innerText().catch(()=> "none"));
await page.screenshot({ path: ".shots/gh-live-decision-1440.png" });
await page.goto("http://localhost:3105/ledger", { waitUntil: "networkidle" }); await page.waitForTimeout(2000);
console.log("ledger sources:", await page.locator("text=Source:").count());
await page.screenshot({ path: ".shots/gh-live-ledger-1440.png" });
await b.close();
