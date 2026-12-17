import { t } from "./i18n.js";
import { badge, button, h, link, note, pairs, panel, table } from "./components.js";
import { candidateOrigin, matchingCall, modelEvents, number, provenMeasurement, roleText,
  strategyDetails, strategyText } from "./model.js";
import { href } from "./navigation.js";
import { desktopModelManager } from "./desktop-models.js";

const displayRole = role => t(roleText[role]) ?? role;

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
  return table([t("Role"), t("Model / Provider"), t("Environment / Deployment"), ...(connections ? [t("Connection")] : []),
    t("Recorded call in this run")], Object.entries(routing.roles).map(([role, provider]) => {
    const event = matchingCall(events, role, provider);
    const identity = provider.model ?? (provider.provider === "deterministic_regions" ?
      t("Deterministic transformations") : t("Existing RTL file"));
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
    [t("Execution mode"), routing.mode],
    [t("Generator"), routing.roles.generate?.model ??
      (routing.roles.generate?.provider === "deterministic_regions" ? t("Deterministic transformations") : t("Existing RTL file"))],
    [t("Repairer"), routing.roles.repair?.model ?? "—"],
    [t("Reviewer"), routing.roles.review?.model ?? "—"],
    (routing.roles.generate?.proposal_format || routing.roles.repair?.proposal_format) &&
      [t("Model response"), routing.roles.generate?.proposal_format ?? routing.roles.repair.proposal_format],
    [t("Replay control"), profile.optimization.replay_control],
  ].filter(Boolean));
}

export function modelManager(ctx) {
  const events = modelEvents(ctx.result);
  const profiles = ctx.profiles.filter(profile => profile.optimization?.model_routing);
  const recorded = ctx.result?.model_routing;
  const inventory = ctx.remoteData.providers;
  return h("div", { class: "stack" },
    desktopModelManager(ctx),
    panel(t("Configured model profiles"),
      button(inventory?.loading ? t("Loading…") : t("Refresh provider inventory"), () => ctx.actions.read("providers"),
        { disabled: inventory?.loading }),
      inventory?.error && note(inventory.error.code, "error"),
      inventory?.value && pairs([[t("Profiles advertised"), inventory.value.profiles?.length]]),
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
          probe("", t("Probe profile")), providers.map(p => probe(p.id, `Probe ${p.id} · ${p.mode ?? p.location}`)));
      }) : note(t("The local engine has no model-enabled profiles configured."))),
    panel(t("Recorded model provenance"), recorded ?
      [pairs([[t("Run"), ctx.result.run_id], [t("Execution mode"), recorded.mode], [t("Remote RTL sharing"),
        ctx.result.source_sharing_authorized === true ? t("Authorized") : t("Local only")]]),
        rolesTable(recorded, events, false), link(t("Open workflow and calls"), href("workflow", ctx.job.id), "button")]
      : note(t("Select a recorded optimization job with model calls to inspect its execution evidence."))),
    panel(t("Demo acceptance scope"), pairs([
      ["LOCAL", t("Call status applies to the selected recorded run")],
      [t("External SERVER / CLOUD"), t("Live acceptance pending")],
      ["GPU", t("Host inventory shows device visibility. Workflow shows measured inference and offload.")],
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
    link(t("Replayed counterexample"), href("formal", job.id, feedback.prior_candidate)) :
    link(t("Prior evaluated candidate"), href("candidates", job.id, feedback.prior_candidate)),
  feedback.prior_candidate, digest(feedback.prior_snapshot_sha256));
}

export function activity(ctx) {
  const events = modelEvents(ctx.result);
  if (!events.length) return null;
  return panel(t("AI activity"), table(
    [t("Role / Model"), t("Candidate / Source"), t("Duration / Tokens"), t("Call result"), t("Formal / Replay"), t("Measurement"), t("Feedback")],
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
  if (!result) return panel(t("Workflow execution"), empty, h("div", { class: "actions" },
    link(t("Select a job"), href("jobs", job?.id), "button"), link(t("Configure optimization"), href("studio"), "button")));
  if (result.kind === "instance_optimization") {
    return panel(t("Instance workflow"), pairs([[t("Run"), result.run_id], [t("Provider"), result.provider?.provider],
      [t("Location"), result.provider?.location], [t("Native outcome"), badge(result.status)],
      [t("Direct edits"), Object.keys(result.instance_preview?.direct ?? {}).length],
      [t("Verification scope"), result.formal_scope]]),
    link(t("Open native evidence"), href("evidence", job.id), "button"));
  }
  if (result.kind !== "module_optimization") {
    return panel(t("Workflow execution"), note(t("Select a module optimization job to inspect its workflow.")));
  }
  const executions = result.orchestration?.events?.flatMap(event =>
    (event.provider_calls ?? []).map(call => [event, call])) ?? [];
  return h("div", { class: "stack" }, panel(t("Workflow execution"),
    pairs([[t("Profile"), job.profile], [t("Run"), result.run_id], [t("Lifecycle"), badge(job.status)],
      [t("Native outcome"), badge(result.status)], [t("Candidate policy"), strategyText[result.strategy] ?? result.strategy],
      [t("Selection policy"), strategyText[result.policy?.name] ?? result.policy?.name],
      [t("Stop reason"), result.stop_reason], [t("Orchestration mode"), result.orchestration?.mode],
      [t("Task order"), result.orchestration?.task_order?.join(" → ")]]),
    strategyDetails[result.strategy] && note(t(strategyDetails[result.strategy])),
    strategyDetails[result.policy?.name] && note(t(strategyDetails[result.policy.name])),
    result.model_routing && rolesTable(result.model_routing, modelEvents(result), false),
    result.model_routing?.roles.review && note(t("Reviewer feedback is advisory. Native formal and measurement results determine eligibility.")),
    h("div", { class: "actions" }, link(t("Model manager"), href("models", job.id), "button"),
      link(t("Open native evidence"), href("evidence", job.id), "button"))),
  executions.length > 0 && panel(t("Actual provider calls"), table(
    [t("Role / candidate"), t("Deployment"), t("Result and fallback"), t("Resources"), t("Duration and tokens")],
    executions.map(([event, call]) => [
      lines(displayRole(event.role), event.candidate_id, digest(event.submission_context_sha256)),
      lines(call.provider_id, call.provider, call.location, call.model, digest(call.model_version)),
      lines(badge(call.status), call.fallback_from && `Fallback from ${call.fallback_from}`),
      lines(call.resources?.device, call.resources?.native_offload &&
        `${call.resources.native_offload.offloaded_layers}/${call.resources.native_offload.total_layers} layers offloaded`,
      call.resources?.vram_release_observed === true && t("Process VRAM released")),
      lines(Number.isFinite(call.duration_seconds) ? `${number(call.duration_seconds)} s` : null,
        [call.input_tokens, call.output_tokens].some(Number.isInteger) ?
          `${call.input_tokens ?? "—"} in · ${call.output_tokens ?? "—"} out` : null),
    ]))),
  activity(ctx) ?? (executions.length === 0 && panel(t("Candidate provenance"), note(result.provider?.provider === "files" ?
    t("This job evaluated existing RTL files.") : t("The engine recorded no model calls for this job.")))));
}
