/** UI-02 acceptance against real pinned llama.cpp and native EDA on loopback. */
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createHash, randomBytes } from "node:crypto";
import { once } from "node:events";
import { mkdir, readdir, readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import net from "node:net";
import { resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { href } from "../src/navigation.js";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.RTL_PLAYWRIGHT_MODULE || "playwright");
const out = resolve(process.argv[2] || "artifacts/ui_validation/browser-models");
await mkdir(out);
const root = out + "/engine";
const token = randomBytes(35).toString("base64url");
const listener = net.createServer().listen(0, "127.0.0.1");
await once(listener, "listening");
const port = listener.address().port;
await new Promise(done => listener.close(done));
const origin = `http://127.0.0.1:${port}`;
const url = origin + "/workbench/";
const engine = spawn("bash", ["-c", 'source scripts/environment.sh && exec "$RTL_ENGINE_PYTHON" -m scripts.run_workbench_models "$@"',
  "workbench-models", "--output", root, "--port", String(port), "--acceptance-controls"],
{ env: { ...process.env, RTL_ENGINE_API_TOKEN: token }, stdio: ["ignore", "pipe", "pipe"] });
let log = "";
engine.stdout.on("data", chunk => { log += chunk; });
engine.stderr.on("data", chunk => { log += chunk; });
const exited = once(engine, "exit");
const errors = [], external = [], records = {};
let browser, page;

async function until(read, timeout = 30000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    const value = await read();
    if (value) return value;
    await delay(125);
  }
  throw Error("Timed out waiting for acceptance evidence");
}

function api(path, options = {}) {
  return fetch(origin + "/v1/" + path, { ...options, headers: {
    Authorization: "Bearer " + token, "Content-Type": "application/json",
  }});
}

async function profile(name) {
  await page.getByLabel("Project profile").selectOption(name);
}

async function submit(name, record = name) {
  await profile(name);
  const reply = page.waitForResponse(response => response.url() === origin + "/v1/jobs" &&
    response.request().method() === "POST");
  await page.getByRole("button", { name: "Start Optimization", exact: true }).click();
  const response = await reply;
  assert.equal(response.status(), 202);
  const submitted = await response.json();
  records[record] = { job_id: submitted.id };
  console.log(name, submitted.id);
  return submitted.id;
}

async function readJob(id) {
  const response = await api("jobs/" + id);
  assert.equal(response.status, 200);
  return response.json();
}

async function finish(name, id, lifecycle = "COMPLETED") {
  const job = await until(async () => {
    const next = await readJob(id);
    return next.finished_utc ? next : null;
  }, 330000);
  assert.equal(job.status, lifecycle);
  const response = await api(`jobs/${id}/result`);
  assert.equal(response.status, 200);
  const data = Buffer.from(await response.arrayBuffer());
  const result = JSON.parse(data);
  const hash = createHash("sha256").update(data).digest("hex");
  assert.equal(hash, job.outcome.result.sha256);
  assert.ok(!data.includes(token));
  Object.assign(records[name], { lifecycle, result: result.status, run_id: result.run_id, result_sha256: hash,
    attempts: result.attempts.map(({ name, label, status, model_call, review, feedback_context }) =>
      ({ name, label, status, model_call, review, feedback_context })),
    trials: result.trials.map(trial => ({ name: trial.name, proof: trial.equivalence?.status,
      replay: trial.counterexample_replay?.status, measurement: trial.technology_measurement?.status,
      mapped: trial.technology_measurement?.postmap_verification?.status,
      binding: trial.technology_measurement?.artifact_binding?.status, metrics: trial.technology_measurement?.metrics })),
    best: result.best, optimization_success: result.optimization_success });
  console.log("finished", name, result.status, result.attempts.map(attempt => attempt.status).join(", "));
  return result;
}

function measured(result, name) {
  const trial = result.trials.find(trial => trial.name === name);
  return trial?.equivalence?.status === "PASS" && trial.technology_measurement?.status === "PASS" &&
    trial.technology_measurement?.postmap_verification?.status === "PASS" &&
    trial.technology_measurement?.artifact_binding?.status === "PASS";
}

async function view(route, id, name) {
  await page.goto(url + href(route, id, name));
}

try {
  await until(async () => {
    if (engine.exitCode !== null) throw Error("Engine exited during model startup");
    return fetch(url).then(response => response.ok).catch(() => false);
  }, 70000);
  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
  await page.route("**/*", route => {
    if (route.request().url().startsWith(origin + "/")) return route.continue();
    external.push(route.request().url());
    return route.abort();
  });
  await page.goto(url);
  await page.getByLabel("Engine access token").fill(token);
  await page.getByRole("button", { name: "Connect", exact: true }).click();
  await page.getByText("Engine connected", { exact: true }).waitFor();

  const liveName = "alu4_local_models";
  const liveId = await submit(liveName);
  const live = await finish(liveName, liveId);
  const generated = live.attempts.find(attempt => measured(live, attempt.name));
  assert.ok(generated);
  assert.equal(generated.model_call.provider.model, "qwen-coder-demo");
  assert.equal(generated.model_call.status, "PROPOSED");
  assert.equal(generated.review.provider.model, "qwen-review-demo");
  assert.equal(generated.review.status, "COMPLETED");
  assert.notEqual(generated.model_call.provider.deployment_sha256, generated.review.provider.deployment_sha256);
  if (!live.optimization_success) {
    assert.equal(live.status, "NO_IMPROVEMENT");
    assert.equal(live.best.name, "reference");
    await page.getByText("Reference retained", { exact: true }).waitFor();
  } else {
    assert.equal(live.status, "IMPROVED");
    assert.ok(measured(live, live.best.name));
  }
  await page.getByRole("heading", { name: "AI activity" }).waitFor();
  await page.screenshot({ path: out + "/studio-local.png" });
  await view("models", liveId);
  await page.getByRole("heading", { name: "Recorded model provenance" }).waitFor();
  await page.locator("#workspace").getByText(live.run_id, { exact: true }).waitFor();
  assert.ok(await page.getByText("qwen-review-demo", { exact: true }).count() >= 2);
  assert.ok(await page.getByText("HTTPS · operator configured", { exact: true }).count() === 1);
  await page.screenshot({ path: out + "/model-manager.png" });
  await page.getByRole("heading", { name: "Recorded model provenance" }).locator("..")
    .screenshot({ path: out + "/recorded-models.png" });

  await view("studio");
  const repairName = "alu4_replay_repair";
  const repairId = await submit(repairName);
  const repair = await finish(repairName, repairId);
  const seed = repair.attempts[0];
  assert.equal(seed.model_call.provider.provider, "files");
  const failed = repair.trials.find(trial => trial.name === seed.name);
  assert.equal(failed.equivalence.status, "FAIL");
  assert.equal(failed.counterexample_replay.status, "PASS");
  const repaired = repair.attempts.find(attempt => attempt.model_call.role === "repair" &&
    attempt.feedback_context?.counterexample_included && measured(repair, attempt.name));
  assert.ok(repaired, "Expected a replay-guided repair that passed EQY, mapped proof and measurement");
  assert.equal(repaired.feedback_context.prior_candidate, seed.name);
  assert.equal(repaired.feedback_context.prior_snapshot_sha256, failed.source_sha256);
  assert.equal(repaired.model_call.provider.model, "qwen-coder-demo");
  assert.equal(repaired.review.provider.model, "qwen-review-demo");
  await view("workflow", repairId);
  await page.getByText("Reviewer feedback is advisory.", { exact: false }).waitFor();
  await page.getByRole("link", { name: "Replayed counterexample", exact: true }).first().waitFor();
  await page.screenshot({ path: out + "/workflow-repair.png" });
  await page.getByRole("heading", { name: "AI activity" }).locator("..")
    .screenshot({ path: out + "/activity-repair.png" });
  await page.getByRole("link", { name: "Replayed counterexample", exact: true }).first().click();
  await page.getByText("Mismatch reproduced", { exact: true }).waitFor();
  await page.screenshot({ path: out + "/formal-replay.png" });
  await view("metrics", repairId, repaired.name);
  await page.getByText("Standard-cell area", { exact: true }).first().waitFor();
  await page.screenshot({ path: out + "/repaired-metrics.png" });

  await view("studio");
  for (const [name, status] of [["acceptance_model_error", "PROVIDER_ERROR"], ["acceptance_model_timeout", "TIMEOUT"]]) {
    const id = await submit(name);
    const modelFailure = await finish(name, id);
    assert.equal(modelFailure.status, "NO_IMPROVEMENT");
    assert.equal(modelFailure.attempts[0].model_call.status, status);
    assert.equal(modelFailure.best.name, "reference");
    await view("workflow", id);
    await page.getByRole("heading", { name: "AI activity" }).waitFor();
    await page.getByText(status, { exact: true }).first().waitFor();
    await page.getByRole("heading", { name: "AI activity" }).locator("..")
      .screenshot({ path: out + "/" + name + ".png" });
    await view("studio");
  }

  const cancelId = await submit(liveName, "cancel");
  // The UI reports only the job lifecycle. The harness waits on the owned evidence file to time cancellation.
  const runs = `${root}/state/jobs/${cancelId}/runs`;
  await until(async () => {
    const [run] = await readdir(runs).catch(() => []);
    if (!run) return false;
    const result = JSON.parse(await readFile(`${runs}/${run}/results.json`, "utf8").catch(() => "{}"));
    return result.attempts?.[0]?.model_call?.status === "RUNNING";
  });
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", { name: "Cancel job", exact: true }).click();
  const cancelled = await finish("cancel", cancelId, "CANCELLED");
  assert.equal(cancelled.attempts[0].model_call.status, "CANCELLED");
  assert.equal(cancelled.optimization_success, false);
  await view("workflow", cancelId);
  await page.getByRole("heading", { name: "AI activity" }).waitFor();
  await page.getByRole("heading", { name: "AI activity" }).locator("..").screenshot({ path: out + "/cancelled-model.png" });

  await view("studio");
  const remoteName = "acceptance_remote_permission";
  await profile(remoteName);
  const submitButton = page.getByRole("button", { name: "Start Optimization", exact: true });
  assert.ok(await submitButton.isDisabled());
  const consent = page.getByRole("checkbox", { name: /Authorize sharing/ });
  await consent.check();
  assert.ok(await submitButton.isEnabled());
  await consent.uncheck();
  const jobsBefore = (await (await api("jobs")).json()).jobs.length;
  const denied = await api("jobs", { method: "POST", body: JSON.stringify({
    profile: remoteName, operation: "optimize",
  }) });
  assert.equal(denied.status, 400);
  assert.deepEqual(await denied.json(), { error: "REMOTE_SOURCE_PERMISSION_REQUIRED" });
  assert.equal((await (await api("jobs")).json()).jobs.length, jobsBefore);
  await page.screenshot({ path: out + "/remote-consent.png" });
  assert.deepEqual(external, []);
  assert.deepEqual(errors, []);
  assert.deepEqual(await page.evaluate(() => [localStorage.length, sessionStorage.length]), [0, 0]);
  assert.ok(!log.includes(token));
  await writeFile(out + "/browser-summary.json", JSON.stringify({ status: "PASS", records,
    unauthorized_remote: "HTTP 400 · job count unchanged", browser_errors: errors, external_requests: external }, null, 2));
  console.log("UI-02 browser acceptance PASS");
} catch (error) {
  if (page) await page.screenshot({ path: out + "/failure.png" }).catch(() => {});
  await writeFile(out + "/partial-results.json", JSON.stringify({ records, browser_errors: errors, external_requests: external }, null, 2));
  throw error;
} finally {
  await browser?.close();
  if (engine.exitCode === null) engine.kill("SIGTERM");
  await exited;
  await writeFile(out + "/engine.log", log.replaceAll(token, "[redacted]"));
}
