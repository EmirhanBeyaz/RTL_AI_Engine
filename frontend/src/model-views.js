import { badge, button, h, link, note, pairs, panel, table } from "./components.js";
import { candidateOrigin, matchingCall, modelEvents, number, provenMeasurement, roleText,
  strategyDetails, strategyText } from "./model.js";
import { href } from "./navigation.js";

const displayRole = role => roleText[role] ?? role;

function lines(...items) {
  return h("div", { class: "job-label" }, items.filter(item => item !== null && item !== undefined && item !== false && item !== "")
    .map(item => typeof item === "string" ? h("span", null, item) : item));
}

function digest(value) {
  return value ? h("code", { class: "hash", title: value }, value.slice(0, 16)) : "—";
}

function tokenCount(call) {
  const { input, output } = call.token_usage ?? {};
  return [input, output].some(Number.isInteger) ? `${input ?? "—"} in · ${output ?? "—"} out` : "—";
}

function rolesTable(routing, events, connections) {
  return table(["Role", "Model / Provider", "Environment / Deployment", ...(connections ? ["Connection"] : []),
    "Recorded call in this run"], Object.entries(routing.roles).map(([role, provider]) => {
    const event = matchingCall(events, role, provider);
    const identity = provider.model ?? (provider.provider === "deterministic_regions" ?
      "Deterministic transformations" : "Existing RTL file");
    return [displayRole(role),
      lines(h("strong", null, identity), provider.provider),
      lines(provider.location, digest(provider.deployment_sha256)),
      ...(connections ? [provider.connection] : []),
      event ? badge(event.call.status) : "—"];
  }));
}

export function profileRouting(profile) {
  const routing = profile.optimization?.model_routing;
  if (!routing) return null;
  return pairs([
    ["Execution mode", routing.mode],
    ["Generator", routing.roles.generate?.model ??
      (routing.roles.generate?.provider === "deterministic_regions" ? "Deterministic transformations" : "Existing RTL file")],
    ["Repairer", routing.roles.repair?.model ?? "—"],
    ["Reviewer", routing.roles.review?.model ?? "—"],
    (routing.roles.generate?.proposal_format || routing.roles.repair?.proposal_format) &&
      ["Model response", routing.roles.generate?.proposal_format ?? routing.roles.repair.proposal_format],
    ["Replay control", profile.optimization.replay_control],
  ].filter(Boolean));
}

export function modelManager(ctx) {
  const events = modelEvents(ctx.result);
  const profiles = ctx.profiles.filter(profile => profile.optimization?.model_routing);
  const recorded = ctx.result?.model_routing;
  const inventory = ctx.remoteData.providers;
  return h("div", { class: "stack" },
    panel("Configured model profiles",
      button(inventory?.loading ? "Loading…" : "Refresh provider inventory", () => ctx.actions.read("providers"),
        { disabled: inventory?.loading }),
      inventory?.error && note(inventory.error.code, "error"),
      inventory?.value && pairs([["Profiles advertised", inventory.value.profiles?.length]]),
      profiles.length ? profiles.map(profile => {
        const routing = profile.optimization.model_routing;
        const matches = ctx.job?.profile === profile.name && ctx.job.profile_sha256 === profile.profile_sha256;
        const advertised = Object.values(routing.generator_choices ?? {}).flatMap(choice => choice.providers ?? []);
        const providers = [...new Map(advertised.map(p => [p.id, p])).values()];
        const health = (id = "") => ctx.remoteData[`provider-health:${profile.name}:${id}`];
        const probe = (id, label) => h("div", { class: "actions" },
          button(label, () => ctx.actions.read("provider-health", profile.name, id || null), { disabled: health(id)?.loading }),
          health(id)?.value && badge(health(id).value.status), health(id)?.error && note(health(id).error.code, "error"));
        return h("section", { class: "model-profile" },
          h("h3", null, profile.name, " ", badge(routing.mode)),
          rolesTable(routing, matches ? events : [], true),
          probe("", "Probe profile"), providers.map(p => probe(p.id, `Probe ${p.id} · ${p.mode ?? p.location}`)));
      }) : note("The local engine has no model-enabled profiles configured.")),
    panel("Recorded model provenance", recorded ?
      [pairs([["Run", ctx.result.run_id], ["Execution mode", recorded.mode], ["Remote RTL sharing",
        ctx.result.source_sharing_authorized === true ? "Authorized" : "Local only"]]),
        rolesTable(recorded, events, false), link("Open workflow and calls", href("workflow", ctx.job.id), "button")]
      : note("Select a recorded optimization job with model calls to inspect its execution evidence.")),
    panel("Demo acceptance scope", pairs([
      ["LOCAL", "Call status applies to the selected recorded run"],
      ["External SERVER / CLOUD", "Live acceptance pending"],
      ["GPU", "Host inventory shows device visibility. Workflow shows measured inference and offload."],
    ])));
}

function callResult(call) {
  return lines(badge(call.status),
    call.selected_operation, call.provider_error, call.role === "review" && call.verdict && `${call.verdict} · advisory`,
    call.role === "review" && call.findings?.join(" · "));
}

function callFeedback(event, job) {
  const { feedback, replay, call } = event;
  if (call.role === "review" || !feedback) return "—";
  return lines(replay ?
    link("Replayed counterexample", href("formal", job.id, feedback.prior_candidate)) :
    link("Prior evaluated candidate", href("candidates", job.id, feedback.prior_candidate)),
  feedback.prior_candidate, digest(feedback.prior_snapshot_sha256));
}

export function activity(ctx) {
  const events = modelEvents(ctx.result);
  if (!events.length) return null;
  return panel("AI activity", table(
    ["Role / Model", "Candidate / Source", "Duration / Tokens", "Call result", "Formal / Replay", "Measurement", "Feedback"],
    events.map(event => {
      const { call, attempt, trial } = event;
      const provider = call.provider;
      const measure = provenMeasurement(trial);
      const ms = Number.isFinite(call.duration_seconds) ? `${number(call.duration_seconds)} s` : "—";
      return [
        lines(h("strong", null, displayRole(call.role)),
          provider?.model, provider?.provider, provider?.location, digest(provider?.deployment_sha256)),
        lines(trial ?
          link(attempt.name, href("candidates", ctx.job.id, attempt.name)) : attempt.name,
        candidateOrigin(ctx.result, attempt.name), attempt.label, digest(trial?.source_sha256 ?? call.snapshot_sha256)),
        lines(ms, tokenCount(call)),
        callResult(call),
        lines(badge(trial?.equivalence?.status ?? "NOT_RUN"),
          trial?.counterexample_replay?.status && `Replay: ${trial.counterexample_replay.status}`),
        lines(badge(trial?.technology_measurement?.status ?? "NOT_RUN"),
          measure && `${number(measure.metrics?.standard_cell_area_um2)} µm²`,
          measure && `${number(measure.metrics?.delay_ns, 6)} ns`),
        callFeedback(event, ctx.job),
      ];
    })));
}

export function workflow(ctx, empty) {
  const { result, job } = ctx;
  if (!result) return panel("Workflow execution", empty, h("div", { class: "actions" },
    link("Select a job", href("jobs", job?.id), "button"), link("Configure optimization", href("studio"), "button")));
  if (result.kind === "instance_optimization") {
    return panel("Instance workflow", pairs([["Run", result.run_id], ["Provider", result.provider?.provider],
      ["Location", result.provider?.location], ["Native outcome", badge(result.status)],
      ["Direct edits", Object.keys(result.instance_preview?.direct ?? {}).length],
      ["Verification scope", result.formal_scope]]),
    link("Open native evidence", href("evidence", job.id), "button"));
  }
  if (result.kind !== "module_optimization") {
    return panel("Workflow execution", note("Select a module optimization job to inspect its workflow."));
  }
  const executions = result.orchestration?.events?.flatMap(event =>
    (event.provider_calls ?? []).map(call => [event, call])) ?? [];
  return h("div", { class: "stack" }, panel("Workflow execution",
    pairs([["Profile", job.profile], ["Run", result.run_id], ["Lifecycle", badge(job.status)],
      ["Native outcome", badge(result.status)], ["Candidate policy", strategyText[result.strategy] ?? result.strategy],
      ["Selection policy", strategyText[result.policy?.name] ?? result.policy?.name],
      ["Stop reason", result.stop_reason], ["Orchestration mode", result.orchestration?.mode],
      ["Task order", result.orchestration?.task_order?.join(" → ")]]),
    strategyDetails[result.strategy] && note(strategyDetails[result.strategy]),
    strategyDetails[result.policy?.name] && note(strategyDetails[result.policy.name]),
    result.model_routing && rolesTable(result.model_routing, modelEvents(result), false),
    result.model_routing?.roles.review && note("Reviewer feedback is advisory. Native formal and measurement results determine eligibility."),
    h("div", { class: "actions" }, link("Model manager", href("models", job.id), "button"),
      link("Open native evidence", href("evidence", job.id), "button"))),
  executions.length > 0 && panel("Actual provider calls", table(
    ["Role / candidate", "Deployment", "Result and fallback", "Resources", "Duration and tokens"],
    executions.map(([event, call]) => [
      lines(displayRole(event.role), event.candidate_id, digest(event.submission_context_sha256)),
      lines(call.provider_id, call.provider, call.location, call.model, digest(call.model_version)),
      lines(badge(call.status), call.fallback_from && `Fallback from ${call.fallback_from}`),
      lines(call.resources?.device, call.resources?.native_offload &&
        `${call.resources.native_offload.offloaded_layers}/${call.resources.native_offload.total_layers} layers offloaded`,
      call.resources?.vram_release_observed === true && "Process VRAM released"),
      lines(Number.isFinite(call.duration_seconds) ? `${number(call.duration_seconds)} s` : null,
        [call.input_tokens, call.output_tokens].some(Number.isInteger) ?
          `${call.input_tokens ?? "—"} in · ${call.output_tokens ?? "—"} out` : null),
    ]))),
  activity(ctx) ?? (executions.length === 0 && panel("Candidate provenance", note(result.provider?.provider === "files" ?
    "This job evaluated existing RTL files." : "The engine recorded no model calls for this job."))));
}
