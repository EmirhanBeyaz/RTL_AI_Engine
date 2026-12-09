/** Matched CV32E40P candidate-generation benchmark and browser provenance acceptance. */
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

const { chromium } = createRequire(import.meta.url)(process.env.RTL_PLAYWRIGHT_MODULE || "playwright");
assert.ok(process.argv[2], "Pass a new evidence directory");
const study = process.argv[3] ?? "ec04";
const studyArms = {
  ec04: ["full", "exact", "line", "region"],
  ec05: ["free", "unique", "guided", "deterministic"],
  ec06: ["deterministic", "free", "unique", "guided"],
  ec07: ["deterministic", "free", "guided", "typed"],
};
assert.ok(Object.hasOwn(studyArms, study), "Unknown controlled region study");
const procedures = studyArms[study];
const attempts = study === "ec04" ? 2 : 6;
const directory = resolve(process.argv[2]);
await mkdir(directory);
const server = net.createServer().listen(0, "127.0.0.1");
await once(server, "listening");
const port = server.address().port;
await new Promise(done => server.close(done));
const origin = "http://127.0.0.1:" + port;
const token = randomBytes(36).toString("hex");
const engine = spawn("bash", ["-c",
  'source scripts/environment.sh && exec "$RTL_ENGINE_PYTHON" -m scripts.run_workbench_models "$@"',
  "region-study", "--output", directory + "/engine", "--port", String(port), "--" + study],
{ env: { ...process.env, RTL_ENGINE_API_TOKEN: token }, stdio: ["ignore", "pipe", "pipe"] });
const exited = once(engine, "exit");
let log = "";
for (const stream of [engine.stdout, engine.stderr]) stream.on("data", chunk => { log += chunk; });

async function until(read, milliseconds) {
  const end = Date.now() + milliseconds;
  while (Date.now() < end) {
    const value = await read();
    if (value) return value;
    await delay(300);
  }
  throw Error("Native experiment did not produce evidence before the deadline");
}

async function api(path) {
  const response = await fetch(origin + "/v1/" + path, { headers: { Authorization: "Bearer " + token } });
  assert.equal(response.status, 200);
  return response;
}

const jobs = {}, results = {}, errors = [], external = [];
let browser, page;
const url = origin + "/workbench/";
try {
  await until(async () => {
    if (engine.exitCode !== null) throw Error("Offline engine stopped");
    return fetch(url).then(response => response.ok).catch(() => false);
  }, 80000);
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

  for (const name of procedures) {
    await page.goto(url + href("studio"));
    await page.getByLabel("Project profile").selectOption("cv32e40p_" + study + "_" + name);
    await page.getByLabel("Operation").selectOption("optimize");
    const submitted = page.waitForResponse(response => response.url() === origin + "/v1/jobs" &&
      response.request().method() === "POST");
    await page.getByRole("button", { name: "Start Optimization" }).click();
    const queued = await submitted;
    assert.equal(queued.status(), 202);
    const { id } = await queued.json();
    jobs[name] = { id };
    console.log("started", name, id);
    const job = await until(async () => {
      const observed = await (await api("jobs/" + id)).json();
      return observed.finished_utc ? observed : null;
    }, study === "ec04" ? 350000 : 710000);
    assert.equal(job.status, "COMPLETED");
    const data = Buffer.from(await (await api("jobs/" + id + "/result")).arrayBuffer());
    const hash = createHash("sha256").update(data).digest("hex");
    assert.equal(hash, job.outcome.result.sha256);
    assert.ok(!data.includes(token));
    const result = JSON.parse(data);
    results[name] = result;
    assert.equal(result.attempts.length, attempts);
    assert.deepEqual(result.config.candidates, []);
    assert.equal(result.source_sharing_authorized, false);
    assert.equal(result.strategy, "independent_proposals");
    assert.ok(result.attempts.every(row => name === "deterministic" ?
      row.model_call.provider.model === null : row.model_call.provider.completion_token_limit === 768));
    assert.equal(result.trials[0].technology_measurement.metrics.delay_ns, 0.719303);
    assert.equal(result.trials[0].technology_measurement.metrics.standard_cell_area_um2, 249.774);
    if (["ec06", "ec07"].includes(study) && name === "deterministic") {
      assert.equal(result.trials.length, attempts + 1);
      for (const trial of result.trials.slice(1)) {
        assert.equal(trial.equivalence?.status, "PASS");
        assert.equal(trial.technology_measurement?.postmap_verification?.status, "PASS");
        assert.equal(trial.technology_measurement?.artifact_binding?.status, "PASS");
      }
    }
    Object.assign(jobs[name], { run_id: result.run_id, native_status: result.status, sha256: hash,
      attempts: result.attempts.map(row => ({ status: row.status, detail: row.provider_error ?? row.reason })) });
    console.log("finished", name, result.status, JSON.stringify(jobs[name].attempts));
    const activity = page.getByRole("heading", { name: "AI activity" });
    await activity.waitFor();
    if (name === "typed") {
      const calls = activity.locator("..");
      for (const row of result.attempts.filter(row => row.model_call.selected_operation)) {
        await calls.getByRole("row").filter({ hasText: row.name }).getByText(
          row.model_call.selected_operation, { exact: true }).waitFor();
      }
    }
    await activity.locator("..").screenshot({ path: directory + "/activity-" + name + ".png" });
  }

  const reviewArm = study === "ec04" ? "region" :
    study === "ec07" && results.typed.attempts.some(row => row.region_edit) ? "typed" : "deterministic";
  const { id } = jobs[reviewArm];
  const result = results[reviewArm];
  for (const arm of procedures.filter(name => name !== reviewArm)) {
    for (const field of ["reference", "policy", "budget", "measurement_context", "config_sha256"]) {
      assert.deepEqual(result[field], results[arm][field]);
    }
    if (study !== "ec04") {
      assert.deepEqual(result.attempts.map(row => row.model_call.request_evidence.offered_region_ids),
        results[arm].attempts.map(row => row.model_call.request_evidence.offered_region_ids));
    }
  }
  assert.ok(result.region_catalogs.reference);
  const attempt = result.attempts.find(row => row.region_edit);
  const target = attempt?.name ?? "reference";
  for (const [route, heading] of [
    ["hardware", "Observed module hierarchy"], ["analysis", "Deterministic analysis plan"],
    ["candidates", "Reference and candidates"], ["editor", "Recorded expression regions"],
  ]) {
    await page.goto(url + href(route, id, target));
    await page.getByRole("heading", { name: heading }).waitFor();
    if (route === "hardware" || route === "analysis") {
      await page.getByRole("link", { name: "Explore expression regions" }).waitFor();
    }
    if (route === "editor") {
      await page.getByRole("button", { name: "Load expression regions" }).click();
      await page.getByRole("combobox", { name: "Region", exact: true }).waitFor();
      if (attempt) {
        assert.equal(await page.getByRole("combobox", { name: "Region", exact: true }).inputValue(), attempt.region_edit.region_id);
        await page.getByRole("heading", { name: "Recorded candidate edit" }).waitFor();
      }
    }
    await page.screenshot({ path: directory + "/" + route + ".png" });
  }
  assert.deepEqual(errors, []);
  assert.deepEqual(external, []);
  assert.ok(!log.includes(token));
  await writeFile(directory + "/browser-summary.json", JSON.stringify({ status: "PASS", study, jobs, errors, external }, null, 2));
  console.log(study.toUpperCase() + " browser candidate generation study PASS");
} catch (error) {
  await writeFile(directory + "/partial-results.json", JSON.stringify({ jobs, errors, external }, null, 2));
  await page?.screenshot({ path: directory + "/failure.png" }).catch(() => {});
  throw error;
} finally {
  await browser?.close();
  if (engine.exitCode === null) engine.kill("SIGTERM");
  await exited;
  await writeFile(directory + "/engine.log", log.replaceAll(token, "[redacted]"));
}
