/** @typedef {{name: string, operations: string[], target_file: string|null, profile_sha256: string, optimize_requires_remote_source: boolean, top?: string, parameters?: Record<string, number>, optimization?: object|null}} Profile */
/** @typedef {{size: number, sha256: string}} Binding */
/** @typedef {{id: string, profile: string, operation: string, status: string, profile_sha256: string, created_utc: string, started_utc: string|null, finished_utc: string|null, error_code: string|null, outcome: {native_status: string, run_id?: string|null, result?: Binding, artifacts?: Record<string, Binding>}|null}} Job */

export const isObject = value => value !== null && typeof value === "object" && !Array.isArray(value);
export const jobId = value => typeof value === "string" && /^[a-f0-9]{32}$/.test(value);
const name = value => typeof value === "string" && /^[A-Za-z0-9_-]{1,80}$/.test(value);
const sha = value => typeof value === "string" && /^[a-f0-9]{64}$/.test(value);
const lifecycle = new Set(["QUEUED", "RUNNING", "CANCELLING", "CANCELLED", "COMPLETED", "FAILED", "TIMEOUT", "INTERRUPTED"]);
const operations = new Set(["inspect", "evaluate", "optimize", "optimize_instance"]);
export const artifactId = value => typeof value === "string" && /^[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*$/.test(value);

export class ApiError extends Error {
  constructor(status, code, detail) {
    super(code);
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

function requireShape(ok, code = "INVALID_API_RESPONSE") {
  if (!ok) throw new ApiError(0, code);
}

const binding = value => isObject(value) && Number.isSafeInteger(value.size) && value.size >= 0 && sha(value.sha256);
const profile = value => isObject(value) && name(value.name) &&
  Array.isArray(value.operations) && value.operations.every(op => operations.has(op)) &&
  (value.target_file === null || typeof value.target_file === "string") &&
  sha(value.profile_sha256) && typeof value.optimize_requires_remote_source === "boolean";

export function decodeJob(value) {
  const outcome = value?.outcome;
  requireShape(isObject(value) && jobId(value.id) && name(value.profile) &&
    (operations.has(value.operation) || value.operation === "baseline") && lifecycle.has(value.status) && sha(value.profile_sha256) &&
    typeof value.created_utc === "string" && [value.started_utc, value.finished_utc, value.error_code]
      .every(item => item === null || typeof item === "string") &&
    (outcome === null || (isObject(outcome) && typeof outcome.native_status === "string" &&
      (outcome.result === undefined || binding(outcome.result)) &&
      (outcome.artifacts === undefined || (isObject(outcome.artifacts) &&
        Object.entries(outcome.artifacts).every(([id, item]) => artifactId(id) && binding(item)))))));
  return value;
}

export function decodeResult(value, job) {
  requireShape(isObject(value) && value.status === job.outcome?.native_status, "RESULT_JOB_MISMATCH");
  if (job.operation === "inspect") {
    requireShape(value.kind === "design_inspection" && value.schema_version === 1 &&
      typeof value.proof === "string" && typeof value.measurement === "string", "UNSUPPORTED_RESULT_SCHEMA");
  } else {
    const kind = { optimize: "module_optimization", optimize_instance: "instance_optimization" }[job.operation];
    requireShape((kind ? value.kind === kind && value.schema_version === 1
      : [2, 6].includes(value.schema_version) && value.kind === undefined) &&
      value.run_id === job.outcome.run_id && Array.isArray(value.trials) &&
      value.trials.every(trial => isObject(trial) && name(trial.name)) &&
      (value.attempts === undefined || (Array.isArray(value.attempts) &&
        value.attempts.every(attempt => isObject(attempt) && typeof attempt.status === "string"))),
    "UNSUPPORTED_RESULT_SCHEMA");
  }
  return value;
}

export function createApi(onUnauthorized, fetcher = fetch) {
  let credential = "";
  let authorization = 0;

  async function request(path, method = "GET", body, raw = false, extra = {}, timeout = 12000) {
    const generation = authorization;
    const headers = { Authorization: `Bearer ${credential}`, ...extra };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    let response;
    try {
      response = await fetcher(`/v1/${path}`, { method, headers, cache: "no-store", redirect: "error",
        signal: AbortSignal.timeout(timeout), body: body === undefined ? undefined : JSON.stringify(body) });
    } catch {
      throw new ApiError(0, "ENGINE_UNREACHABLE");
    }
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      if (response.status === 401 && generation === authorization) onUnauthorized();
      throw new ApiError(response.status, typeof data.error === "string" ? data.error : "HTTP_ERROR",
        typeof data.detail === "string" ? data.detail : undefined);
    }
    if (raw) return new Uint8Array(await response.arrayBuffer());
    return response.json().catch(() => { throw new ApiError(0, "INVALID_API_RESPONSE"); });
  }

  function jobPath(id) {
    requireShape(jobId(id), "INVALID_JOB_ID");
    return `jobs/${id}`;
  }

  return {
    authorize(value) { credential = value; authorization++; },
    clear() { credential = ""; authorization++; },
    async profiles() {
      const data = await request("profiles");
      requireShape(Array.isArray(data?.profiles) && data.profiles.every(profile));
      return data.profiles;
    },
    async baseline(profile) {
      requireShape(name(profile));
      const data = await request(`reference-baseline?profile=${encodeURIComponent(profile)}`);
      requireShape(data?.profile_sha256 && ["MEASURED", "NOT_MEASURED"].includes(data.status) && isObject(data.metrics));
      return data;
    },
    async baselineAdvice(profile) {
      requireShape(name(profile));
      return request("baseline-advice", "POST", { profile }, false, {}, 32000);
    },
    async studioAdvice(data) {
      return request("studio-advice", "POST", data, false, {}, 38000);
    },
    async preferences(language) {
      return language === undefined ? request("workbench-preferences") : request("workbench-preferences", "POST", { language });
    },
    async acknowledgeHelp() {
      return request("workbench-preferences", "POST", { help_seen: true });
    },
    async jobs() {
      const data = await request("jobs?limit=40");
      requireShape(Array.isArray(data?.jobs));
      return data.jobs.map(decodeJob);
    },
    async job(id) {
      const job = decodeJob(await request(jobPath(id)));
      requireShape(job.id === id, "RESULT_JOB_MISMATCH");
      return job;
    },
    async submit(body, key) {
      return decodeJob(await request("jobs", "POST", body, false, key ? { "Idempotency-Key": key } : {}));
    },
    async cancel(id) { return decodeJob(await request(`${jobPath(id)}/cancel`, "POST")); },
    async retry(id, key, remote = false) {
      return decodeJob(await request(`${jobPath(id)}/retry`, "POST", undefined, false, {
        "Idempotency-Key": key, ...(remote ? { "Allow-Remote-Source": "true" } : {}),
      }));
    },
    async projectResource(kind) {
      requireShape(["projects", "algorithms", "research-evidence"].includes(kind));
      return request(kind);
    },
    async importProject(body) {
      const data = await request("projects", "POST", body);
      requireShape(typeof data?.project?.id === "string" && /^imported-[0-9a-f]{32}$/.test(data.project.id) &&
        sha(data.project.revision_sha256) && data.project.status === "REGISTERED");
      return data.project;
    },
    async projectPreflight(body) {
      return body === undefined ? request("project-preflight") : request("project-preflight", "POST", body);
    },
    async desktopModels(change) {
      return change === undefined ? request("desktop-models") : request("desktop-models", "POST", change);
    },
    async desktopModelProbe(id, inference) {
      return request("desktop-model-probe", "POST", { id, inference }, false, {}, 35000);
    },
    async environment() { return request("environment"); },
    async providers() { return request("providers"); },
    async providerHealth(profile, provider) {
      return request("provider-health", "POST", { profile, ...(provider ? { provider } : {}) });
    },
    async catalog(profile) {
      requireShape(!profile || name(profile), "INVALID_INSTANCE_PROFILE");
      const data = await request(profile ? `instance-catalog?profile=${encodeURIComponent(profile)}` : "instance-catalog");
      requireShape(data?.hierarchy?.schema === "rtl_instance_optimization_v1" &&
        isObject(data.hierarchy.instances) && isObject(data.operations));
      return data;
    },
    async impact(profile, body) {
      const data = await request("instance-impact", "POST", profile ? { profile, request: body } : body);
      requireShape(data?.status === "PASS" && isObject(data.direct) && Array.isArray(data.protected) &&
        (profile ? sha(data.preview_sha256) : true));
      return data;
    },
    async report(report) {
      requireShape(["timing-analysis", "physical-evaluation"].includes(report));
      return request(report);
    },
    async result(job) {
      const bytes = await request(`${jobPath(job.id)}/result`, "GET", undefined, true);
      const text = new TextDecoder().decode(bytes);
      let value;
      try { value = JSON.parse(text); } catch { throw new ApiError(0, "INVALID_API_RESPONSE"); }
      return { value: decodeResult(value, job), text, bytes };
    },
    async artifact(id, asset) {
      requireShape(artifactId(asset), "INVALID_ARTIFACT_ID");
      return request(`${jobPath(id)}/artifacts/${encodeURIComponent(asset)}`, "GET", undefined, true);
    },
  };
}
