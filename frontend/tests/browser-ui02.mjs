/** Novel RTL import and acceptance on the source tree or extracted release. */
import assert from "node:assert/strict";
import { createHash, randomBytes } from "node:crypto";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import net from "node:net";
import { resolve } from "node:path";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.RTL_PLAYWRIGHT_MODULE || "playwright");
const output = resolve(process.argv[2]);
await mkdir(output);
const token = randomBytes(40).toString("base64url");
const listener = net.createServer().listen(0, "127.0.0.1");
await once(listener, "listening");
const port = listener.address().port;
await new Promise(done => listener.close(done));
const origin = `http://127.0.0.1:${port}`;
const url = origin + "/workbench/";
const headers = { Authorization: "Bearer " + token };
const result = { status: "RUNNING", cases: {}, network: [], console_errors: [], external_requests: [], screenshots: [] };
const pause = milliseconds => new Promise(done => setTimeout(done, milliseconds));
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const request = path => fetch(origin + "/v1/" + path, { headers });
let browser, page, server, serverLog = "";
let offlineControl = false;

async function start() {
  server = spawn("bash", ["scripts/run_engine.sh", "--db", output + "/experiments.sqlite3", "serve",
    "--profiles", "configs/demo_job_profiles.json", "--state-root", output + "/state",
    "--port", String(port), "--workbench"], { env: { ...process.env, RTL_ENGINE_API_TOKEN: token },
    stdio: ["ignore", "pipe", "pipe"] });
  for (const stream of [server.stdout, server.stderr]) stream.on("data", chunk => { serverLog += chunk; });
  for (let tries = 0; tries < 150; tries++) {
    if ((await request("health").catch(() => null))?.status === 200) return;
    assert.equal(server.exitCode, null, serverLog);
    await pause(100);
  }
  throw new Error("Engine service did not become ready");
}
async function stop() {
  if (!server || server.exitCode !== null) return;
  const closed = once(server, "exit");
  server.kill("SIGTERM");
  const [code] = await closed;
  assert.equal(code, 0);
}
const button = name => page.getByRole("button", { name, exact: true });
const heading = name => page.getByRole("heading", { name, exact: true });
const navigation = (route, chosen = "") => page.goto(url + "#/" + route + (chosen ? "/" + chosen : ""));
const post = path => page.waitForResponse(response =>
  new URL(response.url()).pathname === path && response.request().method() === "POST");
async function screen(name) {
  await page.screenshot({ path: output + "/" + name + ".png" });
  result.screenshots.push(name + ".png");
}
async function login() {
  await page.getByLabel("Engine access token").fill(token);
  await button("Connect").click();
  await page.getByText("Engine connected", { exact: true }).waitFor();
}
async function register(name, top, files) {
  await page.getByLabel("Project name", { exact: true }).fill(name);
  await page.getByLabel("Top module", { exact: true }).fill(top);
  await page.getByLabel("RTL files or ZIP").setInputFiles(files);
  const pending = post("/v1/projects");
  await button("Register project").click();
  const response = await pending;
  return { status: response.status(), body: await response.json() };
}
async function submit(label) {
  const pending = post("/v1/jobs");
  await button(label).click();
  const response = await pending;
  assert.equal(response.status(), 202);
  const { id } = await response.json();
  for (let times = 0; times < 900; times++) {
    const job = await (await request("jobs/" + id)).json();
    if (job.finished_utc) {
      const bytes = Buffer.from(await (await request("jobs/" + id + "/result")).arrayBuffer());
      assert.equal(sha(bytes), job.outcome.result.sha256);
      const native = JSON.parse(bytes);
      await page.waitForURL("**" + id);
      return { id, job, native, sha256: sha(bytes), native_path: native.result_path };
    }
    await pause(100);
  }
  throw new Error("Job did not finish");
}
function memoryFile(name, contents) {
  return { name, mimeType: "text/plain", buffer: Buffer.from(contents) };
}

try {
  await start();
  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  page = await browser.newPage({ viewport: { width: 1440, height: 940 }, acceptDownloads: true });
  page.on("pageerror", error => result.console_errors.push(error.message));
  page.on("console", message => {
    if (offlineControl && message.text().includes("ERR_CONNECTION_REFUSED")) {
      result.offline_observation = message.text();
      return;
    }
    if (message.type() === "error" && !/status of (400|401|403)/.test(message.text())) {
      result.console_errors.push(message.text());
    }
  });
  page.on("response", response => {
    const path = new URL(response.url()).pathname;
    if (path.startsWith("/v1/")) result.network.push([response.request().method(), path, response.status()]);
  });
  await page.route("**/*", route => {
    if (route.request().url().startsWith(origin + "/")) return route.continue();
    result.external_requests.push(route.request().url());
    return route.abort();
  });
  await navigation("import");
  await login();
  await button("Load saved projects").click();
  await page.getByText("No user RTL projects have been registered.").waitFor();
  assert.equal((await fetch(origin + "/v1/projects")).status, 401);
  assert.equal((await fetch(origin + "/v1/projects", { headers: { ...headers, Origin: "https://example.invalid" } })).status, 403);
  const invalid = await register("Missing dependency", "ui02_missing", [
    memoryFile("missing.sv", '`include "outside.svh"\nmodule ui02_missing; endmodule\n')]);
  assert.equal(invalid.status, 400);
  assert.equal(invalid.body.error, "MISSING_SOURCE_DEPENDENCY");
  await page.getByRole("alert").filter({ hasText: "outside.svh" }).waitFor();

  const broken = await register("Syntax error control", "ui02_invalid", [
    memoryFile("invalid.v", "module ui02_invalid(input a, output y); assign y = ; endmodule\n")]);
  assert.equal(broken.status, 201);
  await button("Inspect design").click();
  const failed = await submit("Inspect Design");
  assert.equal(failed.native.status, "ERROR");
  result.cases.syntax = { id: failed.id, native: failed.native.status, sha256: failed.sha256 };

  await navigation("import");
  await page.getByText("Compile configuration", { exact: true }).click();
  const params = page.getByLabel("Top parameters (JSON)");
  await params.fill('{"WIDTH":8}');
  await page.getByLabel("Optimization target").fill("switch_panel.sv");
  await page.getByLabel("Include directories").fill(".");
  await page.getByLabel("Source order (one path per line)").fill("switch_wire.v\nswitch_panel.sv");
  await page.getByLabel("Defines (JSON)").fill('{"UI02_ENABLED":1}');
  const imported = await register("Independent Switch Panel", "ui02_switch_panel", [
    memoryFile("switch_panel.sv", '`include "switch_defs.vh"\n' + `
module ui02_switch_panel #(parameter integer WIDTH = 4)
 (input logic select_i, input logic [WIDTH-1:0] a, b, output logic [WIDTH-1:0] y);
 logic [WIDTH-1:0] routed;
 ui02_switch_wire #(.WIDTH(WIDTH)) branch (.a(a), .y(routed));
 assign y = select_i ? routed : b;
endmodule
`),
    memoryFile("switch_wire.v", `
module ui02_switch_wire #(parameter integer WIDTH = 4)
 (input wire [WIDTH-1:0] a, output reg [WIDTH-1:0] y);
 always @(*) y = a;
endmodule
`),
    memoryFile("switch_defs.vh", "`ifdef UI02_ENABLED\n`define UI02_ACTIVE 1\n`endif\n"),
  ]);
  assert.equal(imported.status, 201);
  const project = imported.body.project;
  assert.equal(project.configuration.parameters.WIDTH, 8);
  assert.deepEqual(project.configuration.order, ["switch_wire.v", "switch_panel.sv"]);
  assert.equal(Object.keys(project.files).length, 3);
  await heading("Saved project revisions").waitFor();
  await page.getByRole("row").filter({ hasText: "Independent Switch Panel" }).waitFor();
  await screen("import");
  await button("Inspect design").click();
  const inspected = await submit("Inspect Design");
  assert.equal(inspected.native.status, "PASS");
  await navigation("hardware", inspected.id);
  await button("Load hardware knowledge").click();
  await page.getByLabel("Filter hierarchy").fill("switch_wire");
  await page.getByText("1–1 of 1 matching instances").waitFor();
  await page.getByText(/^ui02_switch_wire\$/).waitFor();
  await screen("hierarchy");
  await navigation("editor", inspected.id);
  await button("switch_panel.sv").click();
  await page.locator("pre").filter({ hasText: "assign y = select_i ? routed : b;" }).waitFor();
  await page.getByText("Snapshots and RTL diffs are read-only.", { exact: false }).waitFor();

  offlineControl = true;
  await stop();
  await button("Refresh").click();
  await page.getByRole("alert").filter({ hasText: "Engine unavailable" }).waitFor();
  await start();
  offlineControl = false;
  await page.reload();
  await login();
  assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
  await navigation("import");
  await button("Load saved projects").click();
  const saved = page.getByRole("row").filter({ hasText: "Independent Switch Panel" });
  await saved.getByText(project.revision_sha256, { exact: true }).waitFor();
  await saved.getByRole("button", { name: "Optimize project" }).click();
  await page.getByLabel("Export and reimport the accepted selection").check();
  const finished = await submit("Start Optimization");
  assert.equal(finished.native.status, "NO_IMPROVEMENT");
  assert.equal(finished.native.best.name, "reference");
  const candidate = finished.native.trials[1];
  assert.equal(candidate.equivalence.status, "PASS");
  assert.equal(candidate.technology_measurement.postmap_verification.status, "PASS");
  assert.equal(candidate.technology_measurement.artifact_binding.status, "PASS");
  assert.equal(finished.native.export.reimport, "PASS");
  await page.getByText("Reference retained", { exact: true }).waitFor();
  await screen("selection");
  await navigation("formal", finished.id + "/" + candidate.name);
  await page.getByText("RTL vs mapped netlist", { exact: true }).waitFor();
  await screen("proof");
  await navigation("evidence", finished.id);
  await button("design-export").click();
  const pending = page.waitForEvent("download");
  await button("Download artifact").click();
  const downloaded = await pending;
  await downloaded.saveAs(output + "/design-export.zip");
  const digest = sha(await readFile(output + "/design-export.zip"));
  assert.equal(digest, finished.job.outcome.artifacts["design-export"].sha256);
  result.cases.import = { status: "PASS", project, inspect_id: inspected.id, optimize_id: finished.id,
    native_path: finished.native_path, native_sha256: finished.sha256, candidate: candidate.name,
    eqy: candidate.equivalence.status, mapped: candidate.technology_measurement.postmap_verification.status,
    binding: candidate.technology_measurement.artifact_binding.status,
    area: candidate.technology_measurement.metrics.standard_cell_area_um2,
    delay_ns: candidate.technology_measurement.metrics.delay_ns, optimization: finished.native.status,
    selected: finished.native.best.name, archive_sha256: digest, exported_snapshot: finished.native.export.snapshot_sha256,
    restart: "PASS" };

  await navigation("algorithms");
  await button("Load transformation catalog").click();
  await page.getByText("mux_polarity_swap", { exact: true }).waitFor();
  await page.getByText("UNSELECTED", { exact: true }).waitFor();
  await screen("algorithm-registry");
  await navigation("research");
  await button("Load historical evidence").click();
  await page.getByText("Historical published receipt", { exact: true }).waitFor();
  await page.getByText("View receipt metrics and acceptance records").press("Enter");
  await page.getByLabel("Historical experiment receipt").waitFor();
  await screen("research-lab");
  await page.setViewportSize({ width: 360, height: 800 });
  await navigation("import");
  await heading("Project Import Wizard").waitFor();
  await page.keyboard.press("Tab");
  assert.notEqual(await page.evaluate(() => document.activeElement.tagName), "BODY");
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth &&
    document.getElementById("workspace").scrollWidth <= document.getElementById("workspace").clientWidth + 1));
  await screen("mobile-import");
  assert.deepEqual(result.external_requests, []);
  assert.deepEqual(result.console_errors, []);
  assert.ok(result.network.every(([, path, status]) => status < 400 ||
    status === 400 && path === "/v1/projects"));
  result.status = "PASS";
} catch (error) {
  result.status = "ERROR";
  result.error = String(error);
  if (page) await screen("failure").catch(() => {});
  throw error;
} finally {
  await browser?.close();
  await stop();
  assert.equal(serverLog.includes(token), false);
  await writeFile(output + "/server.log", serverLog);
  await writeFile(output + "/browser-evidence.json", JSON.stringify(result, null, 2));
}
