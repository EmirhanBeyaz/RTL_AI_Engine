export const live = job => Boolean(job && ["QUEUED", "RUNNING", "CANCELLING"].includes(job.status));
export const scalar = value => typeof value === "string" || typeof value === "number" ? String(value) : "—";
export const number = (value, digits = 3) => typeof value === "number" && Number.isFinite(value)
  ? value.toFixed(digits) : "—";

export function tone(status) {
  if (["PASS", "IMPROVED", "VERIFIED_IMPROVEMENT", "COMPLETED", "OBSERVED"].includes(status)) return "good";
  if (["FAIL", "ERROR", "FAILED", "INVALID_CANDIDATE", "PROVIDER_ERROR"].includes(status)) return "bad";
  if (["TIMEOUT", "UNKNOWN", "PARTIAL", "PASS_WITH_WARNINGS", "INTERRUPTED", "CANCELLED", "BLOCKED", "INCONCLUSIVE",
    "NOT_EVALUABLE", "NO_FEASIBLE_SOLUTION"].includes(status)) return "warn";
  if (["QUEUED", "RUNNING", "CANCELLING", "READY", "VERIFIED_NO_IMPROVEMENT"].includes(status)) return "active";
  return "neutral";
}

export function pickedTrial(result, name) {
  const trials = result?.trials ?? [];
  return trials.find(trial => trial.name === name) ??
    trials.find(trial => trial.name === result.best?.name) ?? trials[0] ?? null;
}

export function provenMeasurement(trial) {
  const measure = trial?.technology_measurement;
  return measure?.status === "PASS" && measure.postmap_verification?.status === "PASS" &&
    measure.artifact_binding?.status === "PASS" ? measure : null;
}

export function qualifiedMetrics(trial) {
  const evidence = provenMeasurement(trial);
  const { power_mw, ...metrics } = evidence?.metrics ?? {};
  return evidence?.power_profile?.method === "activity_based" ? { ...metrics, power_mw } : metrics;
}

export function chosen(result, job) {
  if (job?.status !== "COMPLETED" || !result?.best) return null;
  const trial = result.trials?.find(item => item.name === result.best.name);
  if (!trial || (job.operation === "optimize" &&
      (result.sources_unchanged !== true || result.measurement_inputs_unchanged !== true ||
        result.tool_and_recipe_inputs_unchanged !== true))) return null;
  if (job.operation === "optimize_instance" || result.objective_result) {
    if (result.objective_result?.selected !== trial.name) return null;
    return trial.name === "reference" ? trial : result.optimization_success === true &&
      result.objective_result.observations?.some(row => row.name === trial.name && row.fully_accepted === true) &&
      trial.equivalence?.status === "PASS" && provenMeasurement(trial) ? trial : null;
  }
  if (trial.name === "reference") return trial;
  const measure = provenMeasurement(trial);
  return trial.eligible === true && trial.equivalence?.status === "PASS" &&
    measure?.feasible === true && (job.operation !== "optimize" ||
      (result.status === "IMPROVED" && result.optimization_success === true && trial.within_constraints === true)) ? trial : null;
}

export function comparable(reference, candidate) {
  const base = provenMeasurement(reference);
  const next = provenMeasurement(candidate);
  return Boolean(base?.context_sha256 && next?.context_sha256 === base.context_sha256);
}

export function seconds(job) {
  if (!job) return "—";
  const start = Date.parse(job.started_utc || job.created_utc);
  const end = job.finished_utc ? Date.parse(job.finished_utc) : Date.now();
  return Number.isFinite(start) && Number.isFinite(end) ? `${Math.max(0, Math.round((end - start) / 1000))} s` : "—";
}

export const strategyText = {
  independent_proposals: "Independent Proposals",
  refine_from_evidence: "Refine from Evidence",
  constrained_minimum: "Constrained Minimum",
};

export const strategyDetails = {
  independent_proposals: "Each input is evaluated independently.",
  refine_from_evidence: "Uses measured candidate context or a replay-confirmed counterexample when available.",
  constrained_minimum: "Selects a proven improvement that satisfies the run constraints.",
};

export const roleText = { generate: "Generator", repair: "Repairer", review: "Reviewer" };

export function candidateOrigin(result, trialName) {
  if (trialName === "reference") return "Reference";
  const attempt = result?.attempts?.find(item => item.name === trialName);
  const provider = attempt?.model_call?.provider ?? result?.provider;
  if (attempt?.candidate_origin === "deterministic") {
    return attempt.model_call?.decision === "ABSTAIN" ? "Deterministic transformation attempt" :
      "Deterministic transformation candidate";
  }
  if (attempt?.candidate_origin === "guided_ai") {
    return attempt.model_call?.decision === "ABSTAIN" ? "Transformation-guided AI attempt" :
      "Transformation-guided AI candidate";
  }
  if (attempt?.candidate_origin === "typed_ai") {
    return attempt.model_call?.decision === "ABSTAIN" ? "Model operation selection attempt" :
      "Model-selected operation candidate";
  }
  if (attempt?.candidate_origin === "repaired") return "Repaired candidate";
  if (attempt?.candidate_origin === "free_ai" && provider?.proposal_format?.startsWith("region_")) {
    return attempt.model_call?.decision === "ABSTAIN" ? "Free-form AI attempt" : "Free-form AI candidate";
  }
  if (provider?.provider === "files") {
    return attempt?.model_call && attempt.model_call.status !== "PROPOSED" ? "File provider" : "Existing RTL file";
  }
  if (attempt?.model_call?.provider?.model) {
    return attempt.model_call.status === "PROPOSED" ? "Model-generated RTL" : "Live model route";
  }
  return null;
}

export function modelEvents(result) {
  const trials = new Map((result?.trials ?? []).map(trial => [trial.name, trial]));
  return (result?.attempts ?? []).flatMap(attempt => {
    const trial = trials.get(attempt.name);
    const feedback = attempt.feedback_context;
    const prior = trials.get(feedback?.prior_candidate);
    const replay = feedback?.counterexample_included === true && prior?.equivalence?.status === "FAIL" &&
      prior.counterexample_replay?.status === "PASS" && prior.source_sha256 === feedback.prior_snapshot_sha256;
    return [attempt.model_call, attempt.review].filter(Boolean).map(call => ({
      call, attempt, trial, feedback, replay,
    }));
  });
}

export function matchingCall(events, role, provider) {
  return events.findLast(({ call }) => call.role === role &&
    call.provider?.provider === provider.provider && call.provider?.model === provider.model &&
    call.provider?.location === provider.location && call.provider?.deployment_sha256 === provider.deployment_sha256);
}

export const operationText = { inspect: "Inspect Design", evaluate: "Evaluate", optimize: "Start Optimization",
  optimize_instance: "Optimize Instances" };

export function errorText(error) {
  const code = error?.code || "UNEXPECTED_ERROR";
  return ({
    ENGINE_UNREACHABLE: "Engine unavailable. Check the local service and reconnect.",
    AUTHENTICATION_REQUIRED: "Access token rejected. Enter the engine token again.",
    INVALID_PROJECT_PATH: "Use a relative source path without parent traversal.",
    INVALID_PROJECT_TOP: "Enter a valid HDL identifier for the top module.",
    MISSING_SOURCE_DEPENDENCY: "A declared include file is missing from the upload.",
    PROJECT_INTEGRITY_ERROR: "This saved revision no longer matches its sealed source.",
    IMPORT_SIZE_LIMIT: "The project exceeds the supported file count or size.",
    BODY_LIMIT: "The upload exceeds the HTTP body limit.",
    UNSAFE_PROJECT_ARCHIVE: "The ZIP is corrupted or contains an unsupported member.",
    UNSUPPORTED_RTL_DIRECTIVE: "This RTL uses a directive outside the local import profile.",
    UNSUPPORTED_RTL_SYSTEM_TASK: "This RTL uses a system function outside the local import profile.",
    UNSUPPORTED_RTL_CONTENT: "This RTL uses text or syntax outside the local import profile.",
    RESEARCH_EVIDENCE_UNAVAILABLE: "The published experiment receipt is unavailable.",
    QUEUE_FULL: "The queue is full. Wait for an active job to finish.",
    PROFILE_CHANGED: "The profile changed on disk. Restart the service with the intended profile.",
    ARTIFACT_UNAVAILABLE: "This artifact is unavailable for the selected run.",
    ARTIFACT_INTEGRITY_ERROR: "The engine rejected this artifact because its recorded integrity check failed.",
    UNSUPPORTED_RESULT_SCHEMA: "This result schema is unsupported by the workbench.",
    INVALID_API_RESPONSE: "The engine returned an invalid response.",
    RESULT_JOB_MISMATCH: "The result could not be matched to the selected job.",
    JOB_NOT_FOUND: "The selected job is unavailable in this engine database.",
    WORKER_RESTARTED: "The worker restarted before the job finished.",
    RETRY_UNAVAILABLE: "The original request has already been retried or is ineligible for retry.",
    STALE_INSTANCE_PREVIEW: "The sealed impact preview is stale. Refresh the catalogue and preview the scope again.",
    STALE_INSTANCE_SOURCE: "The source differs from the sealed catalogue. Ask the operator to reload the profile.",
    CHOOSE_INSTANCE_TARGET: "Choose a target for every edit before requesting an impact preview.",
    INSTANCE_IMPACT_OUTSIDE_SCOPE: "The selected edits extend beyond the chosen design scope.",
    INSUFFICIENT_DISK: "The job did not start or stopped at the configured disk reserve.",
    INVALID_OBJECTIVE_OR_BUDGET: "Check the selected objective, hard constraints and profile budget limits.",
    INSTANCE_ANALYSIS_UNAVAILABLE: "The operator has not registered historical instance evidence.",
    REMOTE_SOURCE_PERMISSION_REQUIRED: "This profile requires explicit permission to share RTL with its remote providers.",
  })[code] ?? code;
}
