/** EC-03 browser acceptance. Native results decide the outcome for each arm. */
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createHash, randomBytes } from "node:crypto";
import { once } from "node:events";
import { mkdir, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import net from "node:net";
import { resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { href } from "../src/navigation.js";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.RTL_PLAYWRIGHT_MODULE || "playwright");
assert.ok(process.argv[2], "Pass a new experiment output directory");
const out = resolve(process.argv[2]);
const controlOnly = process.argv[4] === "control";
await mkdir(out);
const token = randomBytes(35).toString("base64url");
const listener = net.createServer().listen(0, "127.0.0.1");
await once(listener, "listening");
const port = listener.address().port;
await new Promise(done => listener.close(done));
const origin = `http://127.0.0.1:${port}`;
const url = origin + "/workbench/";
const engine = spawn("bash", ["-c", 'source scripts/environment.sh && exec "$RTL_ENGINE_PYTHON" -m scripts.run_workbench_models "$@"',
  "decoder-ai", "--output", out + "/engine", "--port", String(port), "--ec03",
  "--ec03-format", process.argv[3] || "line_edits_v1"],
{ env: { ...process.env, RTL_ENGINE_API_TOKEN: token }, stdio: ["ignore", "pipe", "pipe"] });
const exit = once(engine, "exit");
let log = "";
for (const stream of [engine.stdout, engine.stderr]) stream.on("data", chunk => { log += chunk; });
const records = {}, errors = [], external = [];
let browser, page;

async function until(read, timeout) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    const result = await read();
    if (result) return result;
    await delay(250);
  }
  throw Error("Timed out waiting for native experiment evidence");
}

async function api(path, raw = false) {
  const response = await fetch(origin + "/v1/" + path, { headers: { Authorization: "Bearer " + token } });
  assert.equal(response.status, 200);
  return raw ? Buffer.from(await response.arrayBuffer()) : response.json();
}

async function run(arm, strategy) {
  const control = arm === "replay_control";
  await page.goto(url + href(controlOnly ? "demo" : "studio"));
  const profile = "cv32e40p_ec03_" + arm;
  if (controlOnly) await page.getByRole("button", { name: "Replay negative control", exact: true }).click();
  await page.getByLabel("Project profile").selectOption(profile);
  await page.getByLabel("Operation").selectOption("optimize");
  const reply = page.waitForResponse(response => response.url() === origin + "/v1/jobs" &&
    response.request().method() === "POST");
  await page.getByRole("button", { name: "Start Optimization" }).click();
  const response = await reply;
  assert.equal(response.status(), 202);
  const { id } = await response.json();
  records[arm] = { id, profile };
  console.log("started", arm, id);
  const job = await until(async () => {
    const value = await api("jobs/" + id);
    return value.finished_utc ? value : null;
  }, 570000);
  assert.equal(job.status, "COMPLETED");
  const bytes = await api("jobs/" + id + "/result", true);
  const result = JSON.parse(bytes);
  const digest = createHash("sha256").update(bytes).digest("hex");
  assert.equal(digest, job.outcome.result.sha256);
  assert.ok(!bytes.includes(token));
  assert.ok(["IMPROVED", "NO_IMPROVEMENT"].includes(result.status));
  assert.equal(result.strategy, strategy);
  assert.deepEqual(result.config.parameters, { FPU: 1, ZFINX: 0 });
  assert.equal(result.config.candidates.length, 0);
  assert.equal(result.policy.max_area_um2, 255);
  assert.equal(result.trials[0].technology_measurement.metrics.standard_cell_area_um2, 249.774);
  assert.equal(result.trials[0].technology_measurement.metrics.delay_ns, 0.719303);
  assert.equal(result.attempts.length, control ? 2 : 3);
  if (control) {
    assert.equal(result.attempts[0].model_call.provider.provider, "files");
    assert.equal(result.trials[1].equivalence.status, "FAIL");
    assert.equal(result.trials[1].counterexample_replay.status, "PASS");
    assert.equal(result.attempts[1].model_call.role, "repair");
    assert.equal(result.attempts[1].feedback_context.counterexample_included, true);
  }
  const liveCalls = result.attempts.slice(control ? 1 : 0).map(attempt => attempt.model_call);
  assert.ok(liveCalls.every(call => call.provider.model === "qwen-coder-demo"));
  assert.ok(liveCalls.every(call => call.request_evidence.reference_snapshot_sha256 === result.reference.digest));
  if (strategy === "independent_proposals") assert.ok(result.attempts.every(attempt => !attempt.feedback_context));
  if (result.optimization_success) {
    const winner = result.trials.find(trial => trial.name === result.best.name);
    assert.equal(winner.equivalence.status, "PASS");
    assert.equal(winner.technology_measurement.postmap_verification.status, "PASS");
    assert.equal(winner.technology_measurement.artifact_binding.status, "PASS");
    assert.equal(winner.within_constraints, true);
  } else assert.equal(result.best.name, "reference");
  Object.assign(records[arm], { run_id: result.run_id, status: result.status, result_sha256: digest,
    attempts: result.attempts.map(attempt => attempt.status), best: result.best.name });
  console.log("finished", arm, result.status, records[arm].attempts.join(", "));
  await page.getByRole("heading", { name: "AI activity" }).waitFor();
  await page.getByRole("heading", { name: "AI activity" }).locator("..").screenshot({ path: out + `/activity-${arm}.png` });
  const trial = result.trials.findLast(item => item.equivalence)?.name ?? "reference";
  for (const [route, label] of [
    ["workflow", "Workflow execution"], ["candidates", "Reference and candidates"],
    ["formal", "Verification obligations"], ["metrics", "Reference vs selected snapshot"], ["evidence", "Recorded artifacts"],
  ]) {
    await page.goto(url + href(route, id, trial));
    await page.getByRole("heading", { name: label, exact: true }).waitFor();
    if (arm === "evidence" || control) await page.screenshot({ path: out + `/${route}.png` });
  }
  await page.goto(url + href("hardware", id, trial));
  await page.getByRole("button", { name: "Load hardware knowledge" }).click();
  await page.locator("#workspace").getByText("instr_i", { exact: true }).waitFor();
  if (arm === "evidence" || control) await page.screenshot({ path: out + "/hardware.png" });
  return result;
}

try {
  await until(async () => {
    if (engine.exitCode !== null) throw Error("Offline engine exited during startup");
    return fetch(url).then(response => response.ok).catch(() => false);
  }, 70000);
  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => {
    if (route.request().url().startsWith(origin + "/")) return route.continue();
    external.push(route.request().url());
    return route.abort();
  });
  await page.goto(url);
  await page.getByLabel("Engine access token").fill(token);
  await page.getByRole("button", { name: "Connect", exact: true }).click();
  await page.getByText("Engine connected", { exact: true }).waitFor();
  if (controlOnly) await run("replay_control", "refine_from_evidence");
  else {
    const a = await run("independent", "independent_proposals");
    const b = await run("evidence", "refine_from_evidence");
    for (const field of ["reference", "policy", "budget", "measurement_context", "model_routing"]) {
      assert.deepEqual(a[field], b[field]);
    }
    assert.equal(a.attempts[0].model_call.request_evidence.prompt_sha256, b.attempts[0].model_call.request_evidence.prompt_sha256);
  }
  assert.ok(!log.includes(token));
  assert.deepEqual(external, []);
  assert.deepEqual(errors, []);
  await writeFile(out + "/browser-summary.json", JSON.stringify({ status: "PASS", records, errors, external }, null, 2));
  console.log("EC-03 browser acceptance PASS");
} catch (error) {
  await page?.screenshot({ path: out + "/failure.png" }).catch(() => {});
  await writeFile(out + "/partial.json", JSON.stringify({ records, errors, external }, null, 2));
  throw error;
} finally {
  await browser?.close();
  if (engine.exitCode === null) engine.kill("SIGTERM");
  await exit;
  await writeFile(out + "/engine.log", log.replaceAll(token, "[redacted]"));
}
