/** Browser acceptance against the actual loopback API. Requires Playwright 1.57.0. */
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import net from "node:net";
import { resolve } from "node:path";
import { createHash, randomBytes } from "node:crypto";
import { routes } from "../src/navigation.js";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.RTL_PLAYWRIGHT_MODULE || "playwright");
const out = resolve(process.argv[2] || "artifacts/ui_validation/browser");
await mkdir(out);
const token = randomBytes(35).toString("base64url");
const listener = net.createServer().listen(0, "127.0.0.1");
await once(listener, "listening");
const port = listener.address().port;
await new Promise(done => listener.close(done));
const origin = `http://127.0.0.1:${port}`;
const url = origin + "/workbench/";
const server = spawn("bash", ["scripts/run_engine.sh", "--db", out + "/experiments.sqlite3", "serve",
  "--profiles", "configs/demo_job_profiles.json", "--state-root", out + "/state", "--port", String(port), "--workbench"],
{ env: { ...process.env, RTL_ENGINE_API_TOKEN: token }, stdio: ["ignore", "pipe", "pipe"] });
let serverLog = "";
server.stdout.on("data", chunk => { serverLog += chunk; });
server.stderr.on("data", chunk => { serverLog += chunk; });
let browser;
let page;
const external = [], errors = [], jobIds = [];

async function ready() {
  for (let i = 0; i < 100; i++) {
    if (server.exitCode !== null) throw Error("Engine exited during startup");
    try {
      if ((await fetch(url)).ok) return;
    } catch { /* start up */ }
    await new Promise(done => setTimeout(done, 70));
  }
  throw Error("Engine unavailable");
}

try {
  await ready();
  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  page = await browser.newPage({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => { if (message.type() === "error" && !message.text().includes("401")) errors.push(message.text()); });
  await page.route("**/*", route => {
    if (route.request().url().startsWith(origin + "/")) return route.continue();
    external.push(route.request().url());
    return route.abort();
  });
  const login = async () => {
    await page.getByLabel("Engine access token").fill(token);
    await page.getByRole("button", { name: "Connect", exact: true }).click();
    await page.getByText("Engine connected", { exact: true }).waitFor();
  };
  await page.goto(url);
  await login();
  await page.keyboard.press("Tab");
  assert.notEqual(await page.evaluate(() => document.activeElement?.tagName), "BODY");
  await page.getByLabel("Project profile").selectOption("cv32e40p_decoder_rv32imfc");
  await page.getByLabel("Operation").selectOption("inspect");
  const submit = async label => {
    const reply = page.waitForResponse(response => response.url() === origin + "/v1/jobs" &&
      response.request().method() === "POST");
    await page.getByRole("button", { name: label, exact: true }).click();
    const response = await reply;
    assert.equal(response.status(), 202);
    const job = await response.json();
    jobIds.push(job.id);
    await page.waitForURL("**/" + job.id);
    return job.id;
  };
  const inspection = await submit("Inspect Design");
  await page.getByRole("link", { name: "Hardware Explorer", exact: true }).click();
  await page.getByRole("button", { name: "Load hardware knowledge" }).click({ timeout: 30000 });
  await page.getByText("Observed module hierarchy", { exact: true }).waitFor();
  await page.getByRole("cell", { name: "instr_i", exact: true }).waitFor();
  await page.getByRole("link", { name: "Design Analysis", exact: true }).click();
  await page.getByRole("button", { name: "Load analysis plan" }).click();
  await page.getByText("INSPECTION_ONLY", { exact: true }).waitFor();
  await page.goBack();
  await page.getByRole("heading", { name: "Hardware Explorer", exact: true }).waitFor();
  await page.getByRole("link", { name: "Optimization Studio", exact: true }).click();
  await page.getByLabel("Operation").selectOption("optimize");
  const optimized = await submit("Start Optimization");
  await page.getByText("Selected candidate", { exact: true }).waitFor({ timeout: 60000 });
  for (const [width, height] of [[1366, 768], [1440, 900], [1920, 1080]]) {
    await page.setViewportSize({ width, height });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth === innerWidth), true);
    await page.screenshot({ path: `${out}/studio-${width}x${height}.png` });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByRole("button", { name: "Hide inspector" }).click();
  assert.equal(await page.locator("#inspector").isVisible(), false);
  await page.getByRole("button", { name: "Show inspector" }).click();
  const inspectorWidth = await page.locator("#inspector").evaluate(node => node.offsetWidth);
  await page.getByRole("slider", { name: "Inspector width" }).focus();
  await page.keyboard.press("End");
  assert.ok(await page.locator("#inspector").evaluate(node => node.offsetWidth) > inspectorWidth);
  await page.keyboard.press("Home");
  await page.getByRole("button", { name: "«" }).click();
  assert.equal(await page.locator("#layout.compact").count(), 1);
  await page.getByRole("button", { name: "»" }).click();
  await page.getByRole("link", { name: "Formal Verification", exact: true }).click();
  await page.getByText("RTL vs mapped netlist", { exact: true }).waitFor();
  await page.getByRole("link", { name: "Area & Timing", exact: true }).click();
  await page.getByRole("cell", { name: "0.669309", exact: true }).waitFor();
  await page.getByRole("link", { name: "RTL Diff & Waveforms", exact: true }).click();
  await page.getByRole("button", { name: "Open RTL diff" }).click();
  await page.getByLabel("Unified RTL diff").waitFor();
  const downloading = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download artifact" }).click();
  assert.equal((await downloading).suggestedFilename(), "candidate_0001.rtl-diff.diff");
  await page.getByLabel("Selected snapshot").selectOption("candidate_0002");
  await page.getByRole("button", { name: "Open counterexample VCD" }).click();
  await page.getByRole("img", { name: "Digital waveform plot" }).waitFor();
  await page.getByRole("button", { name: "Zoom in" }).click();
  await page.getByRole("slider", { name: "Trace cursor" }).focus();
  await page.keyboard.press("ArrowRight");
  await page.screenshot({ path: out + "/decoder-waveform.png" });
  await page.getByRole("link", { name: "Formal Verification", exact: true }).click();
  await page.getByText("Mismatch reproduced", { exact: true }).waitFor();
  await page.reload();
  await login();
  await page.getByText("Mismatch reproduced", { exact: true }).waitFor();
  const resultUrl = origin + "/v1/jobs/" + optimized + "/result";
  const response = await fetch(resultUrl, { headers: { Authorization: "Bearer " + token } });
  const resultBytes = Buffer.from(await response.arrayBuffer());
  const result = JSON.parse(resultBytes);
  assert.equal(result.status, "IMPROVED");
  assert.equal(result.trials[1].technology_measurement.postmap_verification.status, "PASS");
  assert.equal(result.trials[2].counterexample_replay.status, "PASS");
  await page.getByRole("link", { name: "Evidence Center", exact: true }).click();
  await page.getByRole("button", { name: "View native JSON" }).click();
  const nativeDownload = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download artifact" }).click();
  const downloaded = await readFile(await (await nativeDownload).path());
  assert.deepEqual(downloaded, resultBytes);
  const resultHash = createHash("sha256").update(downloaded).digest("hex");
  await page.getByRole("link", { name: "Optimization Studio", exact: true }).click();
  await page.getByLabel("Project profile").selectOption("alu4");
  await page.getByLabel("Operation").selectOption("evaluate");
  const evaluated = await submit("Evaluate");
  await page.getByText("Selected candidate", { exact: true }).waitFor({ timeout: 60000 });
  await page.getByLabel("Project profile").selectOption("cv32e40p_decoder_rv32imfc");
  const cancelled = await submit("Start Optimization");
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", { name: "Cancel job", exact: true }).click();
  await page.locator("#statusbar").getByText("CANCELLED", { exact: true }).waitFor({ timeout: 20000 });
  const headers = { Authorization: "Bearer " + token };
  assert.equal((await (await fetch(origin + "/v1/jobs/" + evaluated + "/result", { headers })).json()).status, "PASS");
  assert.equal((await (await fetch(origin + "/v1/jobs/" + cancelled, { headers })).json()).status, "CANCELLED");
  for (const [route, entry] of routes) {
    await page.goto(url + "#/" + route + "/" + optimized);
    const name = route === "demo" ? "Academic Demonstration" : entry.title;
    await page.getByRole("heading", { level: 1, name, exact: true }).waitFor();
  }
  assert.deepEqual(external, []);
  assert.deepEqual(errors, []);
  const storage = await page.evaluate(() => ({ local: localStorage.length, session: sessionStorage.length, url: location.href }));
  assert.equal(storage.local, 0);
  assert.equal(storage.session, 0);
  assert.equal(storage.url.includes(token), false);
  assert.equal((await fetch(origin + "/v1/profiles")).status, 401);
  assert.equal(serverLog.includes(token), false);
  await writeFile(out + "/browser-summary.json", JSON.stringify({ status: "PASS", inspection, optimized, evaluated, cancelled, job_ids: jobIds,
    checked_viewports: [[1366, 768], [1440, 900], [1920, 1080]], screenshots: 4,
    external_requests: external, browser_errors: errors, result: result.status, result_sha256: resultHash,
    best: result.best.metrics }, null, 2));
  console.log("Browser acceptance PASS");
} catch (error) {
  if (page) {
    await page.screenshot({ path: out + "/failure.png" }).catch(() => {});
    await writeFile(out + "/failure.txt", JSON.stringify({ errors, text: await page.locator("body").innerText() }, null, 2));
  }
  throw error;
} finally {
  await browser?.close();
  if (server.exitCode === null) {
    server.kill("SIGTERM");
    await once(server, "exit");
  }
  await writeFile(out + "/engine.log", serverLog.replaceAll(token, "[redacted]"));
}
