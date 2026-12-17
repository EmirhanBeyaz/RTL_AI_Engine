import assert from "node:assert/strict";
import { test } from "node:test";
import { createApi, decodeJob, decodeResult } from "../src/api.js";
import { candidateOrigin, chosen, comparable, matchingCall, modelEvents, number, qualifiedMetrics, tone } from "../src/model.js";
import { href, parseRoute, routes } from "../src/navigation.js";
import { parseVcd, timeLabel, valueAt } from "../src/vcd.js";
import { instanceRequest, isRemote, jobSettings } from "../src/integration.js";

const ID = "0".repeat(32);
const DIGEST = "a".repeat(64);
const makeJob = (fields = {}) => ({ id: ID, profile: "fixture", operation: "optimize",
  profile_sha256: DIGEST, status: "COMPLETED", created_utc: "2026-12-03T00:00:00Z",
  started_utc: null, finished_utc: null, error_code: null,
  outcome: { native_status: "IMPROVED", run_id: "fixture-run" }, ...fields });

function candidate() {
  return { name: "candidate_0001", eligible: true, within_constraints: true, equivalence: { status: "PASS" },
    technology_measurement: { status: "PASS", feasible: true, postmap_verification: { status: "PASS" },
      artifact_binding: { status: "PASS" }, context_sha256: DIGEST } };
}

function result(trial) {
  return { schema_version: 1, kind: "module_optimization", run_id: "fixture-run", status: "IMPROVED",
    sources_unchanged: true, measurement_inputs_unchanged: true, tool_and_recipe_inputs_unchanged: true,
    optimization_success: true, best: { name: trial.name }, trials: [trial] };
}

test("all 22 design routes share job and trial deep links", () => {
  assert.equal(routes.size, 22);
  for (const view of routes.keys()) assert.deepEqual(parseRoute(href(view, ID, "candidate_0001")),
    { view, job: ID, trial: "candidate_0001" });
  assert.deepEqual(parseRoute("#/absent/bad"), { view: "studio", job: null, trial: null });
});

test("status and units preserve missing values, warnings and legitimate zero", () => {
  assert.equal(tone("FAIL"), "bad");
  assert.equal(tone("TIMEOUT"), "warn");
  assert.equal(tone("PASS"), "good");
  assert.equal(number(null), "—");
  assert.equal(number(0), "0.000");
});

test("selection requires native eligibility, proof, integrity and terminal completion", () => {
  const trial = candidate();
  const data = result(trial);
  assert.equal(chosen(data, makeJob()), trial);
  assert.equal(chosen(data, makeJob({ status: "CANCELLED" })), null);
  assert.equal(chosen({ ...data, sources_unchanged: false }, makeJob()), null);
  assert.equal(chosen({ ...data, optimization_success: false }, makeJob()), null);
  trial.equivalence.status = "FAIL";
  trial.counterexample_replay = { status: "PASS" };
  assert.equal(chosen(data, makeJob()), null);
  trial.equivalence.status = "PASS";
  trial.technology_measurement.artifact_binding.status = "ERROR";
  assert.equal(chosen(data, makeJob()), null);
});

test("comparison requires matching proof-bound measurement contexts", () => {
  const a = candidate(), b = candidate();
  assert.equal(comparable(a, b), true);
  b.technology_measurement.context_sha256 = "other";
  assert.equal(comparable(a, b), false);
});

test("candidate origins distinguish reference, prewritten control and model output", () => {
  const files = { provider: "files", location: "LOCAL" };
  const report = { provider: files, attempts: [
    { name: "control", model_call: { provider: files, status: "PROPOSED" } },
    { name: "repair", model_call: { provider: { provider: "llama_cpp", model: "coder" }, status: "PROPOSED" } },
    { name: "timed_out", model_call: { provider: { provider: "llama_cpp", model: "coder" }, status: "TIMEOUT" } },
  ] };
  assert.equal(candidateOrigin(report, "reference"), "Reference");
  assert.equal(candidateOrigin(report, "control"), "Existing RTL file");
  assert.equal(candidateOrigin(report, "repair"), "Model-generated RTL");
  assert.equal(candidateOrigin(report, "timed_out"), "Live model route");
  assert.equal(candidateOrigin({}, "candidate"), null);
});

test("model activity binds replay to the recorded prior trial and its snapshot", () => {
  const bad = { name: "control", source_sha256: DIGEST, equivalence: { status: "FAIL" },
    counterexample_replay: { status: "PASS" } };
  const feedback = { counterexample_included: true, prior_candidate: "control", prior_snapshot_sha256: DIGEST };
  const report = { trials: [bad], attempts: [{ name: "repair", feedback_context: feedback,
    model_call: { role: "repair", status: "PROVIDER_ERROR" } }] };
  assert.equal(modelEvents(report)[0].replay, true);
  assert.equal(modelEvents(report)[0].trial, undefined);
  feedback.prior_snapshot_sha256 = "wrong";
  assert.equal(modelEvents(report)[0].replay, false);
  feedback.prior_snapshot_sha256 = DIGEST;
  bad.counterexample_replay.status = "UNKNOWN";
  assert.equal(modelEvents(report)[0].replay, false);
});

test("transformation origins and abstention remain explicit", () => {
  const make = (candidate_origin, model_call = {}) => ({
    attempts: [{ name: "candidate_0001", candidate_origin, model_call }],
  });
  assert.equal(candidateOrigin(make("deterministic"), "candidate_0001"), "Deterministic transformation candidate");
  assert.equal(candidateOrigin(make("deterministic", { decision: "ABSTAIN" }), "candidate_0001"),
    "Deterministic transformation attempt");
  assert.equal(candidateOrigin(make("guided_ai", { decision: "PROPOSE" }), "candidate_0001"),
    "Transformation-guided AI candidate");
  assert.equal(candidateOrigin(make("guided_ai", { decision: "ABSTAIN" }), "candidate_0001"),
    "Transformation-guided AI attempt");
  assert.equal(candidateOrigin(make("typed_ai", { decision: "PROPOSE" }), "candidate_0001"),
    "Model-selected operation candidate");
  assert.equal(candidateOrigin(make("typed_ai", { decision: "ABSTAIN" }), "candidate_0001"),
    "Model operation selection attempt");
  assert.equal(candidateOrigin(make("repaired"), "candidate_0001"), "Repaired candidate");
});

test("configured role matches only the recorded model and deployment in the selected run", () => {
  const provider = { model: "qwen", provider: "llama_cpp", location: "LOCAL", deployment_sha256: DIGEST };
  const call = { role: "review", provider, status: "COMPLETED", verdict: "NO_CONCERNS" };
  const events = modelEvents({ attempts: [{ name: "negative", review: call }] });
  assert.equal(matchingCall(events, "review", { ...provider, connection: "http://127.0.0.1:4321" }).call, call);
  assert.equal(matchingCall(events, "repair", provider), undefined);
  assert.equal(matchingCall(events, "review", { ...provider, deployment_sha256: "other" }), undefined);
});

test("validate canonical envelope, native status, version and run id", () => {
  const job = makeJob();
  const record = result(candidate());
  assert.equal(decodeJob(job), job);
  assert.equal(decodeResult(record, job), record);
  assert.throws(() => decodeJob({ ...job, id: "../secrets" }), /INVALID_API_RESPONSE/);
  assert.throws(() => decodeResult({ ...record, schema_version: 9 }, job), /UNSUPPORTED_RESULT_SCHEMA/);
  assert.throws(() => decodeResult({ ...record, status: "PASS" }, job), /RESULT_JOB_MISMATCH/);
  assert.throws(() => decodeResult({ ...record, run_id: "different" }, job), /UNSUPPORTED_RESULT_SCHEMA/);
});

test("credential stays in Authorization header, routes remain same-origin", async () => {
  let seen;
  const api = createApi(() => {}, (url, init) => {
    seen = { url, init };
    return Promise.resolve(new Response(JSON.stringify({ profiles: [] })));
  });
  api.authorize("fixture-credential");
  assert.deepEqual(await api.profiles(), []);
  assert.equal(seen.url, "/v1/profiles");
  assert.equal(seen.init.headers.Authorization, "Bearer fixture-credential");
  assert.equal(seen.init.redirect, "error");
  assert.equal(seen.init.body, undefined);
  await assert.rejects(api.artifact(ID, "../../private"), /INVALID_ARTIFACT_ID/);
});

test("unauthorized response triggers disconnect and integrity errors remain distinct", async () => {
  let disconnected = 0;
  let status = 401;
  const api = createApi(() => disconnected++, () => Promise.resolve(new Response(
    JSON.stringify({ error: status === 401 ? "AUTHENTICATION_REQUIRED" : "ARTIFACT_INTEGRITY_ERROR" }), { status })));
  await assert.rejects(api.profiles(), /AUTHENTICATION_REQUIRED/);
  assert.equal(disconnected, 1);
  status = 409;
  await assert.rejects(api.artifact(ID, "candidate_1.counterexample"), /ARTIFACT_INTEGRITY_ERROR/);
  assert.equal(disconnected, 1);
});

test("native JSON download retains exact server bytes", async () => {
  const original = JSON.stringify(result(candidate()), null, 4) + "\n";
  const api = createApi(() => {}, () => Promise.resolve(new Response(original)));
  const read = await api.result(makeJob());
  assert.equal(read.value.status, "IMPROVED");
  assert.equal(new TextDecoder().decode(read.bytes), original);
});

const header = "$scope module top $end $var wire 4 ! data [3:0] $end $var wire 1 & flag $end $upscope $end $enddefinitions $end";

test("timed VCD preserves bus width, digital X/Z, declaration scope and ticks", () => {
  const trace = parseVcd(`$timescale 10 ps $end ${header} $dumpvars b01 ! x& $end #4 bZ ! 1& #5 bX01 !`);
  assert.equal(trace.signals[0].name, "top.data");
  assert.equal(trace.signals[0].range, "[3:0]");
  assert.equal(valueAt(trace.signals[0], 0), "0001");
  assert.equal(valueAt(trace.signals[0], 4), "zzzz");
  assert.equal(valueAt(trace.signals[0], 5), "xx01");
  assert.equal(valueAt(trace.signals[1], 3), "x");
  assert.equal(timeLabel(trace, 4), "40 ps");
});

test("Yosys trace without timescale or dumpvars terminator displays raw ticks", () => {
  const trace = parseVcd(`${header} $dumpvars #1 b10 ! 0& #2`);
  assert.equal(trace.timescale, null);
  assert.equal(trace.end, 2);
  assert.equal(timeLabel(trace, 1), "1 tick");
});

test("malformed and unsupported VCD fail explicitly", () => {
  for (const source of ["<not vcd>", `${header} #2 0& #1`, `${header} #1 b00110 !`, `${header} r22 !`]) {
    assert.throws(() => parseVcd(source));
  }
});

test("job options preserve a zero hard constraint and require consent for the chosen remote route", () => {
  const profile = { top: "alu4", optimize_requires_remote_source: false, optimization: {
    allow_objective_override: true, model_routing: { schema_version: 2, generator_choices: {
      gpu: { requires_remote_source: false }, cloud: { requires_remote_source: true },
    } },
  } };
  const draft = { mode: "balanced", max_area_um2: "0", provider: "cloud", calls: "2", candidates: "1", export: true };
  assert.equal(isRemote(profile, "optimize", "cloud"), true);
  assert.equal(isRemote(profile, "optimize_instance", "cloud"), false);
  assert.deepEqual(jobSettings(profile, "optimize", draft), {
    objective_policy: { schema_version: 1, mode: "balanced", scope: { kind: "module", target: "alu4" },
      constraints: { max_area_um2: 0 }, weights: { delay_ns: 1, standard_cell_area_um2: 1, power_mw: 0 } },
    budget: { candidates: 1 }, model_provider: "cloud", provider_budget: { calls: 2 }, export_selected: true,
  });
});

test("hybrid preview retains both edit policies and the explicit design scope", () => {
  const editScope = (kind, id) => JSON.stringify({ kind, id });
  const configured = { policy: "hybrid", designScope: editScope("instance-group", "edits"),
    sharedScope: editScope("module-definition", "mux"), "instance-specificOp": "alternate_mux",
    "instance-specificScope": editScope("single-instance", "top/c") };
  const plan = instanceRequest({ hierarchy: { top: "top" }, operations: { typed_mux: {}, alternate_mux: {} } }, configured);
  assert.deepEqual(plan.scope, { kind: "instance-group", id: "edits" });
  assert.deepEqual(plan.edits.map(edit => [edit.policy, edit.operation, edit.scope.id]),
    [["shared", "typed_mux", "mux"], ["instance-specific", "alternate_mux", "top/c"]]);
});

test("instance selection requires the native objective gate and proof, not the display rank", () => {
  const trial = candidate();
  const job = makeJob({ operation: "optimize_instance" });
  const data = { ...result(trial), objective_result: { selected: trial.name,
    observations: [{ name: trial.name, fully_accepted: false }] } };
  assert.equal(chosen(data, job), null);
  data.objective_result.observations[0].fully_accepted = true;
  assert.equal(chosen(data, job), trial);
  data.objective_result.selected = null;
  assert.equal(chosen(data, job), null);
});

test("a late unauthorized response cannot disconnect a newer credential", async () => {
  let resolveRequest;
  let unauthorized = 0;
  const api = createApi(() => unauthorized++, () => new Promise(resolve => { resolveRequest = resolve; }));
  api.authorize("first-credential");
  const call = api.profiles();
  api.authorize("new-credential");
  resolveRequest(new Response(JSON.stringify({ error: "AUTHENTICATION_REQUIRED" }), { status: 401 }));
  await assert.rejects(call, /AUTHENTICATION_REQUIRED/);
  assert.equal(unauthorized, 0);
});

test("activity-qualified power preserves real zero and excludes vectorless estimates", () => {
  const trial = candidate();
  const measurement = trial.technology_measurement;
  measurement.metrics = { standard_cell_area_um2: 80, power_mw: 0 };
  measurement.power_profile = { method: "vectorless" };
  assert.deepEqual(qualifiedMetrics(trial), { standard_cell_area_um2: 80 });
  measurement.power_profile.method = "activity_based";
  assert.deepEqual(qualifiedMetrics(trial), { standard_cell_area_um2: 80, power_mw: 0 });
});

test("RTL import preserves selected order, file bytes, include declarations and compile settings", async () => {
  const { importPayload } = await import("../src/projects.js");
  const rtl = Buffer.from("module top; endmodule\n");
  const file = { name: "top.sv", size: rtl.length, arrayBuffer: async () => Uint8Array.from(rtl).buffer };
  const draft = { name: "User IP", top: "top", files: [file], order: "top.sv", includes: ".",
    defines: '{"FEATURE":1}', parameters: '{"WIDTH":8}' };
  const limits = { files: 256, file_bytes: 2 * 2 ** 20, source_bytes: 24 * 2 ** 20 };
  const body = await importPayload(draft, limits);
  assert.deepEqual(body, { name: "User IP", top: "top", files: [{ path: "top.sv", data: rtl.toString("base64") }],
    order: ["top.sv"], include_dirs: ["."], defines: { FEATURE: 1 }, parameters: { WIDTH: 8 } });
  await assert.rejects(importPayload({ ...draft, defines: "[]" }, limits), /Defines must be a JSON object/);
  await assert.rejects(importPayload({ ...draft, files: [{ ...file, size: limits.file_bytes + 1 }] }, limits), /Import size limit/);
  const packed = await importPayload({ ...draft, files: [{ ...file, name: "project.zip" }] }, limits);
  assert.equal(packed.archive, rtl.toString("base64"));
  assert.equal(packed.files, undefined);
});

test("the three finalized routes advertise real integration and import errors retain API context", async () => {
  assert.equal(routes.get("import").capability, "live");
  assert.equal(routes.get("algorithms").capability, "readonly");
  assert.equal(routes.get("research").capability, "readonly");
  const api = createApi(() => fail("unexpected credential rejection"), async (url, options) => {
    assert.equal(url, "/v1/projects");
    assert.equal(options.method, "POST");
    return new Response('{"error":"MISSING_SOURCE_DEPENDENCY","detail":"types.svh"}', { status: 400 });
  });
  await assert.rejects(api.importProject({}), error =>
    error.code === "MISSING_SOURCE_DEPENDENCY" && error.detail === "types.svh");
});

import { starterSettings } from "../src/baseline.js";
import { language, setLanguage, t } from "../src/i18n.js";

test("starter settings require measured evidence and keep the profile cap", () => {
  const profile = { optimization: { allow_objective_override: true, policy: { max_area_um2: 255 } } };
  assert.equal(starterSettings(profile, { status: "NOT_MEASURED", metrics: {} }), null);
  const reference = { status: "MEASURED", metrics: { standard_cell_area_um2: 249.774, delay_ns: 0.719303 },
    timing_limits: { max_delay_ns: 5 } };
  assert.deepEqual(starterSettings(profile, reference), {
    area: { mode: "area", max_delay_ns: "5" },
    performance: { mode: "performance", pathMetric: "delay_ns", max_area_um2: "255" },
  });
  assert.equal(starterSettings({ optimization: {} }, reference), null);
});

test("Turkish and English labels switch without changing native evidence", () => {
  try {
    setLanguage("tr");
    assert.equal(language(), "tr");
    assert.equal(t("Reference measurement"), "Referans ölçümü");
    assert.equal(t("cv32e40p_compressed_decoder"), "cv32e40p_compressed_decoder");
    assert.equal(t("PASS"), "PASS");
  } finally { setLanguage("en"); }
  assert.equal(t("Reference measurement"), "Reference measurement");
});
