/** Browser-driven acceptance with trusted local profiles and real engine receipts. */
import assert from "node:assert/strict";
import { createHash, randomBytes } from "node:crypto";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import net from "node:net";
import { resolve } from "node:path";
import { routes } from "../src/navigation.js";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.RTL_PLAYWRIGHT_MODULE || "playwright");
const out = resolve(process.argv[2]);
const profiles = resolve(process.argv[3]);
const models = process.argv.includes("--models");
await mkdir(out);
const historical = [
  ["--instance-report", "artifacts/ec17/20261211-backend/final/preparation/dual-preview.json",
    "17d6db52c629c96efefc3e950fd09a9d9535975733cfb72dd4f554ad4516c22f"],
  ["--timing-report", "artifacts/ec10/20261209-cv32e40p/api-report.json",
    "2f9a96a06ba549a89e3bbda3040f71c5a428749cb58ed4427cfd0271bbc38a17"],
  ["--physical-report", "artifacts/ec12/20261209-nangate45-bounded/comparison.json",
    "8124e3f20880b3c316f38ae45f6f81c5f1160194f80785e5fee8c6da0164da5b"],
];
const doctorReport = "artifacts/ec18/20261212-academic-release/doctor-host-verified.json";
const sha = value => createHash("sha256").update(value).digest("hex");
for (const [, path, hash] of historical) assert.equal(sha(await readFile(path)), hash);
const token = randomBytes(40).toString("base64url");
const listener = net.createServer().listen(0, "127.0.0.1");
await once(listener, "listening");
const port = listener.address().port;
await new Promise(done => listener.close(done));
const origin = `http://127.0.0.1:${port}`;
const url = origin + "/workbench/";
const headers = { Authorization: "Bearer " + token };
const started = Date.now();
const server = spawn("bash", ["scripts/run_engine.sh", "--db", out + "/experiments.sqlite3",
  "serve", "--profiles", profiles, "--state-root", out + "/state", "--port", String(port),
  "--workbench", "--doctor-report", doctorReport, ...historical.flatMap(([flag, path]) => [flag, path])],
{ env: { ...process.env, RTL_ENGINE_API_TOKEN: token }, stdio: ["ignore", "pipe", "pipe"] });
let log = "";
server.stdout.on("data", chunk => { log += chunk.toString(); });
server.stderr.on("data", chunk => { log += chunk.toString(); });
const evidence = { status: "RUNNING", controls: {}, cases: {}, routes: [], screenshots: [], console_errors: [],
  unexpected_http: [], external_requests: [], interactions: {}, historical: historical.map(([, path, sha256]) => ({ path, sha256 })) };
const pause = ms => new Promise(done => setTimeout(done, ms));
let browser;
let page;
let last;
const heading = (name) => page.getByRole("heading", { name, exact: true });
const button = (name) => page.getByRole("button", { name, exact: true });
const nav = (view, id = last) => page.goto(url + "#/" + view + (id ? "/" + id : ""));
const select = (id, value) => page.locator("#" + id).selectOption(value);
const screen = async name => {
  await page.screenshot({ path: `${out}/${name}.png` });
  evidence.screenshots.push(name + ".png");
};
const request = path => fetch(origin + "/v1/" + path, { headers });
const record = async (name, id, begin) => {
  for (let n = 0; n < 1400; n++) {
    const job = await (await request("jobs/" + id)).json();
    if (job.finished_utc) {
      const result = await request("jobs/" + id + "/result");
      const bytes = Buffer.from(await result.arrayBuffer());
      const native = JSON.parse(bytes);
      evidence.cases[name] = { id, queue: job.status, status: native.status, seconds: (Date.now() - begin) / 1000,
        result_http: result.status, sha256: sha(bytes), path: native.result_path };
      await writeFile(out + "/browser-evidence.json", JSON.stringify(evidence, null, 2));
      return native;
    }
    await pause(100);
  }
  throw new Error("Job deadline exceeded " + name);
};
const responseFor = (path, method = "POST") => page.waitForResponse(resp =>
  new URL(resp.url()).pathname === path && resp.request().method() === method);
async function submit(name, label = "Start Optimization") {
  const begin = Date.now();
  const pending = responseFor("/v1/jobs");
  await button(label).click();
  const response = await pending;
  assert.equal(response.status(), 202);
  const { id } = await response.json();
  last = id;
  return { id, native: await record(name, id, begin) };
}
async function launch(profile) {
  await nav("studio");
  await select("profile", profile);
}
async function login() {
  await page.getByLabel("Engine access token").fill(token);
  await button("Connect").click();
  await page.getByText("Engine connected", { exact: true }).waitFor();
}
async function download(id, filename) {
  await nav("evidence");
  await button(id).click();
  const pending = page.waitForEvent("download");
  await button("Download artifact").click();
  const ready = await pending;
  assert.equal(ready.suggestedFilename(), filename);
  await ready.saveAs(`${out}/${filename}`);
  const bytes = await readFile(`${out}/${filename}`);
  const job = await (await request("jobs/" + last)).json();
  assert.equal(sha(bytes), job.outcome.artifacts[id].sha256);
  return sha(bytes);
}

try {
  for (let n = 0; n < 100; n++) {
    if ((await request("health").catch(() => null))?.status === 200) break;
    assert.equal(server.exitCode, null, log);
    await pause(100);
  }
  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  page = await browser.newPage({ viewport: { width: 1440, height: 960 }, acceptDownloads: true });
  page.on("pageerror", error => evidence.console_errors.push(error.message));
  page.on("console", message => {
    if (message.type() === "error" && !/status of (400|401|403|404|409)/.test(message.text()))
      evidence.console_errors.push(message.text());
  });
  page.on("response", response => {
    const path = new URL(response.url()).pathname;
    if (response.status() < 400 || ["/v1/profiles", "/v1/jobs"].includes(path) &&
        [400, 401].includes(response.status())) return;
    evidence.unexpected_http.push({ path, status: response.status() });
  });
  await page.route("**/*", route => {
    if (route.request().url().startsWith(origin + "/")) return route.continue();
    evidence.external_requests.push(route.request().url());
    return route.abort();
  });
  await page.goto(url);
  await page.getByLabel("Engine access token").fill("wrong-local-credential");
  await button("Connect").click();
  await page.getByText("Access token rejected.", { exact: false }).waitFor();
  await login();

  // Registered project -> native inspection -> SHA-bound source viewer.
  await nav("import", null);
  await heading("Import a local RTL project").waitFor();
  await button("Load saved projects").click();
  await page.getByText("No user RTL projects have been registered.").waitFor();
  evidence.interactions.import = "saved revision API";
  await nav("launcher", null);
  await heading("Trusted project profiles").waitFor();
  await button("alu4").click();
  await heading("Optimization Studio").waitFor();
  evidence.interactions.launcher = "select configured ALU profile";
  await select("operation", "inspect");
  const inspection = await submit("inspection", "Inspect Design");
  await nav("hardware");
  await button("Load hardware knowledge").click();
  await page.getByText("Observed module hierarchy", { exact: true }).waitFor();
  await button("reference.sv").click();
  await page.getByText("module alu4", { exact: false }).first().waitFor();
  await nav("analysis");
  await button("Load analysis plan").click();
  await page.getByText("INSPECTION_ONLY", { exact: true }).waitFor();
  assert.equal(inspection.native.status, "PASS");

  await launch("alu4");
  await select("mode", "area");
  await page.getByText("Export and reimport the accepted selection", { exact: true }).click();
  const alu = await submit("A");
  assert.equal(alu.native.status, "IMPROVED");
  assert.equal(alu.native.export.reimport, "PASS");
  await page.getByText("Selected candidate", { exact: true }).waitFor();
  await screen("alu-studio");
  await nav("formal");
  await page.getByText("RTL vs mapped netlist", { exact: true }).waitFor();
  await nav("diff");
  await button("Open RTL diff").click();
  await page.getByLabel("Unified RTL diff").waitFor();
  evidence.cases.A.download_sha256 = await download("design-export", "design-export.zip");

  await launch("cv32e40p_decoder_rv32imfc");
  await select("mode", "performance");
  const decoder = await submit("B");
  assert.equal(decoder.native.status, "IMPROVED");
  assert.ok(decoder.native.best.metrics.standard_cell_area_um2 <= 255);
  await nav("metrics");
  await page.getByRole("cell", { name: "0.669309", exact: true }).waitFor();
  for (const [width, height] of [[390, 844], [1024, 768], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth === innerWidth), true);
    await screen(`decoder-metrics-${width}`);
  }
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.getByRole("slider", { name: "Inspector width" }).focus();
  await page.keyboard.press("End");
  assert.notEqual(await page.evaluate(() => document.activeElement.tagName), "BODY");
  await button("Load recorded report").first().click();
  await page.getByText("Mapped", { exact: false }).first().waitFor();
  await page.getByText("Recorded critical path and source associations", { exact: true }).waitFor();
  await button("Load recorded report").last().click();
  await page.getByText("VECTORLESS_ESTIMATE", { exact: true }).first().waitFor();
  await screen("historical-physical");

  for (const [policy, profile] of [["shared", "parametric"], ["instance-specific", "parametric"], ["hybrid", "hybrid"]]) {
    await launch(profile);
    await button("Open instance preview").click();
    await heading("Optimization Preview").waitFor();
    if (await button("Load instance catalogue").isVisible()) await button("Load instance catalogue").click();
    await select("instance-policy", policy);
    if (policy !== "instance-specific") await page.locator("#instance-sharedScope").selectOption({ index: 1 });
    if (policy === "hybrid") {
      await select("instance-instance-specificOp", "alternate_mux");
    }
    if (policy !== "shared") await page.locator("#instance-instance-specificScope").selectOption({ index: 1 });
    let preview = responseFor("/v1/instance-impact");
    await button("Preview impact").click();
    const previewResponse = await preview;
    assert.equal(previewResponse.status(), 200, await previewResponse.text());
    if (policy === "instance-specific") {
      await page.route(origin + "/v1/jobs", async route => {
        const body = route.request().postDataJSON();
        if (route.request().method() !== "POST" || body?.operation !== "optimize_instance") return route.continue();
        await route.continue({ postData: JSON.stringify({ ...body, preview_sha256: "0".repeat(64) }) });
      }, { times: 1 });
      const rejected = responseFor("/v1/jobs");
      await button("Start instance optimization").click();
      assert.equal((await rejected).status(), 400);
      await page.getByText("The sealed impact preview is stale.", { exact: false }).waitFor();
      evidence.controls.stale_preview = 400;
      preview = responseFor("/v1/instance-impact");
      await button("Preview impact").click();
      assert.equal((await preview).status(), 200);
    }
    await screen("scope-" + policy);
    const instance = await submit("C_" + policy, "Start instance optimization");
    assert.equal(instance.native.status, "NO_IMPROVEMENT");
    assert.equal(instance.native.trials[1].equivalence.status, "PASS");
    assert.equal(instance.native.trials[1].technology_measurement.artifact_binding.status, "PASS");
    evidence.cases["C_" + policy].protected = instance.native.instance_preview.protected.length;
    if (policy === "instance-specific") evidence.cases["C_" + policy].download_sha256 =
      await download("verified-candidate-export", "verified-candidate-export.zip");
  }

  await nav("multicore");
  await button("Load instance catalogue").click();
  await page.locator("#instance-designScope").selectOption({ label: "selected-core · cv32e40p_dual/cpu0" });
  const targets = page.locator("#instance-instance-specificScope option");
  await targets.filter({ hasText: "cv32e40p_dual/cpu0/" }).first().waitFor({ state: "attached" });
  const target = await targets.filter({ hasText: "cv32e40p_dual/cpu0/" }).first().getAttribute("value");
  await select("instance-instance-specificScope", target);
  const dual = responseFor("/v1/instance-impact");
  await button("Preview impact").click();
  const dualResult = await dual;
  assert.equal(dualResult.status(), 200);
  assert.equal((await dualResult.json()).scope.id, "cv32e40p_dual/cpu0");
  await page.getByText("Historical catalogue", { exact: true }).waitFor();
  evidence.cases.D = { status: "PASS", scope: "historical catalogue; live impact; no new proof" };
  await screen("dual-core-preview");

  if (models) {
    for (const profile of ["single_cpu", "single_gpu", "sequential_cpu", "sequential_gpu", "fallback"]) {
      await launch(profile);
      const model = await submit("E_" + profile);
      assert.equal(model.native.status, "NO_IMPROVEMENT");
      await nav("workflow");
      await heading("Actual provider calls").waitFor();
      const calls = model.native.orchestration.events.flatMap(event => event.provider_calls ?? []);
      const transport = calls.filter(call => call.transport_calls > 0);
      assert.equal(transport.length, profile.startsWith("single") ? 1 : 2);
      assert.ok(calls.some(call => call.status === "ABSTAIN"));
      if (profile.includes("gpu") || profile === "fallback") {
        assert.ok(transport.some(call => call.resources?.native_offload?.offloaded_layers > 0));
        await page.getByText("Process VRAM released", { exact: true }).first().waitFor();
      }
      evidence.cases["E_" + profile].calls = calls.map(c =>
        ({ id: c.provider_id, device: c.resources?.device, status: c.status, fallback_from: c.fallback_from }));
    }
    await screen("actual-model-workflow");
  }

  await launch("negative");
  const bad = await submit("F");
  assert.equal(bad.native.best.name, "reference");
  await nav("formal", bad.id + "/candidate_0001");
  await page.getByText("Mismatch reproduced").waitFor();
  await nav("diff", bad.id + "/candidate_0001");
  await button("Open counterexample VCD").click();
  await page.getByRole("img", { name: "Digital waveform plot" }).waitFor();
  await screen("native-counterexample");

  await launch("deadline");
  const timed = await submit("H_timeout");
  assert.equal(evidence.cases.H_timeout.queue, "TIMEOUT");
  const retry = responseFor("/v1/jobs/" + timed.id + "/retry");
  await button("Retry original request").click();
  const retryResponse = await retry;
  assert.equal(retryResponse.status(), 202);
  const retried = await retryResponse.json();
  await record("H_retry", retried.id, Date.now());
  assert.equal(evidence.cases.H_retry.queue, "TIMEOUT");

  await launch("cv32e40p_decoder_rv32imfc");
  const cancelPending = responseFor("/v1/jobs");
  await button("Start Optimization").click();
  const cancelled = await (await cancelPending).json();
  page.once("dialog", dialog => dialog.accept());
  await button("Cancel job").click();
  await page.locator("#statusbar").getByText("CANCELLED", { exact: true }).waitFor();
  assert.equal((await request(`jobs/${cancelled.id}/result`)).status, 404);
  evidence.cases.H_cancel = { id: cancelled.id, status: "CANCELLED", result_http: 404 };

  await launch("alu4");
  await select("mode", "power");
  await submit("I_missing_power");
  assert.equal(evidence.cases.I_missing_power.status, "NOT_EVALUABLE");
  await launch("alu4");
  await select("mode", "area");
  await page.getByLabel("Maximum area (µm²)").fill("0");
  await submit("I_infeasible");
  assert.equal(evidence.cases.I_infeasible.status, "NO_FEASIBLE_SOLUTION");
  for (const [mode, expected] of [["balanced", "IMPROVED"], ["custom", "NO_IMPROVEMENT"], ["pareto", "NO_IMPROVEMENT"]]) {
    await launch("alu4");
    await select("mode", mode);
    await page.getByLabel("Maximum area (µm²)").fill("");
    await submit("I_" + mode);
    assert.equal(evidence.cases["I_" + mode].status, expected);
  }

  await nav("models");
  await button("Refresh provider inventory").click();
  await page.getByText("Profiles advertised", { exact: true }).waitFor();
  await nav("environment");
  await button("Read host inventory").click();
  await page.getByText("GPU device observation", { exact: true }).waitFor();
  await page.getByText("Doctor receipt", { exact: true }).waitFor();
  await nav("algorithms");
  await button("Load transformation catalog").click();
  await page.getByText("comparison_reduction", { exact: true }).waitFor();
  await nav("research");
  await button("Load historical evidence").click();
  await page.getByText("Historical published receipt", { exact: true }).waitFor();
  await nav("demo");
  await button("Configure decoder run").click();
  await page.waitForURL("**/#/studio/**");
  assert.equal(await page.getByLabel("Project profile").inputValue(), "cv32e40p_decoder_rv32imfc");
  await nav("history");
  const completed = page.getByRole("row").filter({ hasText: alu.id.slice(0, 12) });
  await completed.getByRole("link").click();
  await page.waitForURL("**/#/jobs/" + alu.id);
  await nav("candidates", alu.id);
  await page.getByRole("link", { name: "candidate_0001", exact: true }).click();
  await page.waitForURL("**/candidate_0001");
  await nav("editor", inspection.id);
  await button("reference.sv").click();
  await page.locator("pre").filter({ hasText: "module alu4" }).waitFor();
  await nav("single-core");
  await heading("Registered core hierarchy").waitFor();
  if (await button("Load instance catalogue").isVisible()) await button("Load instance catalogue").click();
  await page.getByText("Historical catalogue", { exact: true }).waitFor();
  const unit = page.locator("#instance-designScope option").filter({ hasText: "selected-core · cv32e40p_dual/cpu0" });
  await select("instance-designScope", await unit.getAttribute("value"));
  await page.getByText("Full-core RTL → mapped and CG-C remain open.", { exact: true }).waitFor();
  Object.assign(evidence.interactions, {
    studio: "native jobs and objective", jobs: "cancel and retry", demo: "configure decoder",
    hardware: "hierarchy and source", analysis: "bound analysis plan", candidates: "choose candidate",
    formal: "verification obligations and replay", metrics: "mapped and historical reports",
    diff: "native RTL diff and waveform", evidence: "digest-verified ZIP download", history: "open completed job",
    models: "provider inventory", environment: "resource inventory and Doctor", workflow: "native role events",
    editor: "verified read-only source", preview: "bound native impact", algorithms: "native family catalog",
    research: "published evidence", "single-core": "historical core catalogue", multicore: "live impact preview",
  });
  for (const [route, entry] of routes) {
    await nav(route, decoder.id);
    await heading(route === "demo" ? "Academic Demonstration" : entry.title).waitFor();
    evidence.routes.push(route);
  }
  await page.reload();
  await login();
  assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
  assert.equal(page.url().includes(token), false);
  assert.equal((await fetch(origin + "/v1/profiles")).status, 401);
  assert.equal((await request("jobs/" + decoder.id + "/artifacts/%2e%2e")).status, 404);
  assert.deepEqual(evidence.external_requests, []);
  assert.deepEqual(evidence.console_errors, []);
  assert.deepEqual(evidence.unexpected_http, []);
  evidence.status = "PASS";
} catch (error) {
  evidence.status = "ERROR";
  evidence.error = String(error);
  if (page) await screen("failure").catch(() => {});
  throw error;
} finally {
  evidence.seconds = (Date.now() - started) / 1000;
  await browser?.close();
  if (server.exitCode === null) {
    server.kill("SIGTERM");
    await once(server, "exit");
  }
  assert.equal(log.includes(token), false);
  await writeFile(out + "/server.log", log);
  await writeFile(out + "/browser-evidence.json", JSON.stringify(evidence, null, 2));
}
