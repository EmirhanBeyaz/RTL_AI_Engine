import { badge, button, code, h, link, note, pageTitle, pairs, panel, table, waveform } from "./components.js";
import { href, routes } from "./navigation.js";
import { candidateOrigin, chosen, comparable, errorText, live, number, operationText, provenMeasurement, qualifiedMetrics,
  seconds, strategyText } from "./model.js";
import { activity, modelManager, profileRouting, workflow } from "./model-views.js";
import { algorithmRegistry, projectImport, researchLab } from "./projects.js";
import { parseVcd } from "./vcd.js";
import { environment, instancePanel, isRemote, optimizationFields, outcomes, recordedPanels, storedImpact } from "./integration.js";

function jump(view, ctx, label, kind, trial = ctx.trial?.name) {
  return link(label, href(view, ctx.job?.id, trial), kind);
}

function selection(ctx) {
  if (!ctx.job) return note("Select a job to inspect its result.");
  if (live(ctx.job)) return note("The job is still active. Evidence appears when the engine records the result.");
  if (ctx.resultError) return note(errorText(ctx.resultError), "error");
  if (ctx.resultLoading) return note("Reading the native engine result…");
  return note(ctx.job.error_code ? errorText({ code: ctx.job.error_code }) : "No result was recorded for this job.");
}

function selectedSummary(ctx) {
  const job = ctx.job;
  if (!job) return panel("Run overview", note("Start a job or select one from recent activity."));
  const best = chosen(ctx.result, job);
  const title = best ? (best.name === "reference" ? "Reference retained" : "Selected candidate") : "Selected job";
  const fields = pairs([["Profile", job.profile], ["Operation", job.operation], ["Lifecycle", badge(job.status)],
    ["Native result", badge(job.outcome?.native_status)], ["Elapsed", seconds(job)], ["Stage", job.progress?.stage]]);
  const detail = ctx.result?.status === "ERROR" && (ctx.result.reason ??
    ctx.result.trials?.[0]?.analysis?.reason ?? ctx.result.elaboration?.reason);
  return panel("Run overview", detail && note(detail, "error"), h("div", { class: "run-overview" }, fields, h("div", { class: "selection" },
    h("span", { class: "subtle" }, title), h("strong", { class: "mono" }, best?.name ?? job.id.slice(0, 12)),
    job.error_code && note(errorText({ code: job.error_code }), "error"),
    h("div", { class: "actions" }, jump("jobs", ctx, "Job details"),
      job.outcome?.result && jump("evidence", ctx, "View evidence", "button"),
      ["optimize", "optimize_instance"].includes(job.operation) && job.outcome?.result &&
        jump("workflow", ctx, "View workflow", "button"),
      ["QUEUED", "RUNNING"].includes(job.status) &&
        button("Cancel job", () => ctx.actions.cancel(job.id), { kind: "danger", disabled: ctx.cancelBusy }),
      ["FAILED", "TIMEOUT", "INTERRUPTED"].includes(job.status) &&
        button("Retry original request", () => ctx.actions.retry(job.id), { disabled: ctx.retryBusy })))));
}

function launchForm(ctx) {
  if (!ctx.connected) return panel("Engine connection", note("Connect to the local engine to load available profiles."));
  const profile = ctx.profile;
  if (!profile) return panel("Run configuration", note("No profiles available."));
  const meta = profile.optimization;
  const policy = meta?.policy;
  const remote = isRemote(profile, ctx.operation, ctx.draft.provider);
  return panel("Run configuration", h("form", {
    class: "run-form",
    onsubmit: event => { event.preventDefault(); ctx.actions.submit(); },
  },
  h("div", { class: "form-fields" },
    h("label", null, "Project profile", h("select", { id: "profile", "aria-label": "Project profile", onchange: event => ctx.actions.profile(event.target.value) },
      ctx.profiles.map(item => h("option", { value: item.name, selected: item.name === profile.name }, item.display_name ?? item.name)))),
    h("label", null, "Operation", h("select", { id: "operation", "aria-label": "Operation", onchange: event => ctx.actions.operation(event.target.value) },
      profile.operations.map(op => h("option", { value: op, selected: op === ctx.operation }, operationText[op]))))),
  h("div", { class: "run-details" },
    pairs([["Target file", profile.target_file], ["Top", profile.top],
      ["Parameters", Object.entries(profile.parameters || {}).map(([name, value]) => `${name}=${value}`).join(" · ") || "—"]]),
    ctx.operation === "optimize" && pairs([
      ["Candidate source", ({ files: "Existing RTL file", model_routes: "Live model",
        deterministic: "Deterministic region transformations",
        replay_control: "Existing RTL control + live repair model" })[meta?.candidate_source]],
      ["Search strategy", strategyText[meta?.strategy]],
      ["Selection policy", strategyText[policy?.name]],
      ["Objective", policy?.metric === "delay_ns" ? "Minimize data arrival" :
        policy?.metric === "standard_cell_area_um2" ? "Minimize cell area" : "—"],
      ["Area cap", policy?.max_area_um2 == null ? "—" : `${number(policy.max_area_um2)} µm²`],
      ["Budget", meta ? `${meta.max_candidates} candidates · ${meta.runtime_seconds} s total · ${meta.candidate_seconds} s per candidate` : "—"],
    ]), ctx.operation === "optimize" && profileRouting(profile)),
  optimizationFields(ctx),
  remote && h("label", { class: "permission" }, h("input", { id: "remote-consent", type: "checkbox", checked: ctx.consent,
    onchange: event => ctx.actions.consent(event.target.checked) }),
  "Authorize sharing the target RTL with this profile’s configured remote provider."),
  h("div", { class: "submit-row" }, ctx.operation === "optimize_instance"
    ? button("Open instance preview", () => ctx.actions.go("preview"), { kind: "primary" })
    : h("button", { type: "submit", class: "primary", id: "submit-job",
    disabled: ctx.submitBusy || !ctx.operation || (remote && !ctx.consent) },
  ctx.submitBusy ? "Submitting…" : operationText[ctx.operation] ?? "Start job"))));
}

function jobTable(ctx, jobs = ctx.jobs) {
  return table(["Profile / Job ID", "Operation", "Lifecycle", "Native result", "Elapsed"], jobs.map(job => [
    h("div", { class: "job-label" }, link(job.profile, href("jobs", job.id), "strong"),
      h("span", { class: "mono subtle" }, job.id.slice(0, 12))),
    job.operation, badge(job.status), job.outcome?.native_status ? badge(job.outcome.native_status) : "—", seconds(job),
  ]));
}

function candidates(ctx) {
  if (!ctx.result?.trials) return selection(ctx);
  const best = chosen(ctx.result, ctx.job);
  const rank = ctx.result.ranked_candidates ?? [];
  return h("div", { class: "stack" }, panel("Reference and candidates", table(
    ["Snapshot / Source", "Trial outcome", "RTL / mapped proof", "Area (µm²)", "Arrival (ns)", "Selection"],
    ctx.result.trials.map(trial => {
      const measure = provenMeasurement(trial);
      return [h("div", { class: "job-label" },
        jump("candidates", ctx, trial.name, trial.name === ctx.trial?.name ? "strong active-text" : "strong", trial.name),
        candidateOrigin(ctx.result, trial.name)),
        badge(trial.status ?? trial.equivalence?.status ?? "REFERENCE"),
        h("span", { class: "proof-pair" }, badge(trial.equivalence?.status ?? "N/A"),
          badge(trial.technology_measurement?.postmap_verification?.status ?? "NOT_RUN")),
        number(measure?.metrics?.standard_cell_area_um2), number(measure?.metrics?.delay_ns, 6),
        best?.name === trial.name ? badge("SELECTED") : rank.includes(trial.name) ? `Rank ${rank.indexOf(trial.name) + 1}` : "—"];
    }))),
    outcomes(ctx), ctx.result.attempts?.length > 0 && panel("Candidate attempts",
    table(["Attempt", "Outcome", "Origin", "Detail"], ctx.result.attempts.map(attempt => [
      attempt.name, badge(attempt.status), candidateOrigin(ctx.result, attempt.name),
      attempt.region_edit ? h("div", { class: "job-label" },
        jump("editor", ctx, attempt.region_edit.region_id, "button", attempt.name),
        attempt.transformation_family, attempt.structural_kind) :
        attempt.abstain_reason ?? attempt.provider_error ?? attempt.label ?? attempt.duplicate_of,
    ]))));
}

function formal(ctx) {
  const trial = ctx.trial;
  if (!trial) return selection(ctx);
  const measure = trial.technology_measurement;
  const replay = trial.counterexample_replay;
  const hasReplay = replay?.status === "PASS" && trial.equivalence?.status === "FAIL";
  const checks = [
    ["RTL reference vs candidate", trial.equivalence?.status ?? (trial.name === "reference" ? "N/A" : "NOT_RUN"),
      ctx.result.tools?.tools?.eqy?.version],
    ["RTL vs mapped netlist", measure?.postmap_verification?.status ?? "NOT_RUN",
      ctx.result.tools?.tools?.sby?.version],
    ["Measurement binding", measure?.artifact_binding?.status ?? "NOT_RUN", null],
    ["Original RTL counterexample replay", replay?.status ?? "NOT_RUN", hasReplay ? "Mismatch reproduced" : null],
  ];
  return h("div", { class: "stack" }, panel("Verification obligations",
    table(["Scope", "Status", "Evidence"], checks.map(([label, status, proof]) => [label, badge(status), proof])),
    ctx.result.formal_scope && note(ctx.result.formal_scope)),
  hasReplay && panel("Replayed mismatch",
    table(["Role", "Values"], [["Inputs", JSON.stringify(replay.inputs)], ["Reference", JSON.stringify(replay.outputs?.reference)],
      ["Candidate", JSON.stringify(replay.outputs?.candidate)]]),
    jump("diff", ctx, "Inspect counterexample", "button")));
}

function metrics(ctx) {
  if (!ctx.trial) return selection(ctx);
  const reference = ctx.result.trials.find(trial => trial.name === "reference");
  const compatible = comparable(reference, ctx.trial);
  const base = qualifiedMetrics(reference);
  const candidate = qualifiedMetrics(ctx.trial);
  const definitions = [
    ["Standard-cell area", "standard_cell_area_um2", "µm²", 3],
    ["Max data arrival", "delay_ns", "ns", 6],
    ["Worst setup slack", "worst_slack_ns", "ns", 6],
    ["Worst hold slack", "hold_worst_slack_ns", "ns", 6],
    ["Mapped cells", "technology_cell_count", "cells", 0],
    ["Activity-qualified power", "power_mw", "mW", 6],
  ];
  const rows = definitions.map(([label, key, unit, precision]) => [
    label, unit, number(base[key], precision), number(candidate[key], precision),
    number(compatible && Number.isFinite(base[key]) && Number.isFinite(candidate[key]) ? candidate[key] - base[key] : null, precision),
  ]);
  const arrival = [base.delay_ns, candidate.delay_ns];
  const bars = compatible && arrival.every(value => Number.isFinite(value) && value >= 0) && Math.max(...arrival) > 0 ?
    h("section", { class: "bars", "aria-label": "Maximum data arrival comparison" },
      arrival.map((value, index) => h("div", { class: "bar-row" }, index ? ctx.trial.name : "Reference",
        h("meter", { max: Math.max(...arrival), value, "aria-label": index ? "Candidate data arrival" : "Reference data arrival" }),
        h("span", { class: "mono" }, `${number(value, 6)} ns`)))) : null;
  return panel("Reference vs selected snapshot",
    bars,
    table(["Metric", "Unit", "Reference", ctx.trial.name, "Δ"], rows),
    note(ctx.result.metrics_scope ?? "Measurement scope unavailable."),
    !compatible && note("Comparison unavailable without matching measurement context and proof bindings."),
    ctx.result.policy?.max_area_um2 != null && pairs([["Run area cap", `${ctx.result.policy.max_area_um2} µm²`],
      ["Candidate constraint result", ctx.trial.within_constraints === true ? "Within constraints" :
        ctx.trial.within_constraints === false ? "Outside constraints" : "—"]]));
}

function artifactPreview(ctx) {
  const asset = ctx.asset;
  if (!asset) return note("Choose a recorded artifact to view its contents.");
  if (asset.loading) return note("Reading the verified artifact…");
  if (asset.error) return note(errorText(asset.error), "error");
  if (asset.zip) return note("Verified project archive. Download to reimport its source manifest.");
  if (asset.id.endsWith(".counterexample")) {
    try {
      return waveform(parseVcd(asset.text));
    } catch (error) {
      return h("div", null, note(error.message, "error"), code(asset.text));
    }
  }
  return code(asset.text, asset.id.endsWith(".rtl-diff"));
}

function artifactButton(ctx, id, label = id) {
  return button(label, () => ctx.actions.asset(id), { kind: ctx.asset?.id === id ? "active" : "" });
}

function evidence(ctx) {
  if (!ctx.job) return selection(ctx);
  const assets = Object.entries(ctx.job.outcome?.artifacts ?? {});
  return h("div", { class: "stack" },
    panel("Recorded artifacts", table(["Artifact", "Bytes", "SHA-256"], assets.map(([id, item]) => [
      artifactButton(ctx, id), item.size, h("code", { class: "hash" }, item.sha256),
    ])),
    ctx.job.outcome?.result && h("div", { class: "actions" }, button("View native JSON", ctx.actions.native, { disabled: !ctx.result }),
      h("code", { class: "hash" }, ctx.job.outcome.result.sha256))),
    ctx.asset && panel(ctx.asset.id, artifactPreview(ctx),
      ctx.asset.bytes && button("Download artifact", ctx.actions.download)),
    ctx.result?.export && panel("Project export", pairs([
      ["Reimport", badge(ctx.result.export.reimport ?? ctx.result.export.status)],
      ["Selection", ctx.result.export.selection_accepted === false ? "Verified, outside objective selection" :
        ctx.result.export.selection_accepted === true ? "Engine selection" : "—"],
      ["Detail", ctx.result.export.reason],
    ])),
    panel("Integrity scope", note("The engine verifies the recorded digest before serving these artifacts."),
      note("Historical archive audit is independent of the selected job and has no API feed.")));
}

function diff(ctx) {
  if (!ctx.trial) return selection(ctx);
  const ids = Object.keys(ctx.job.outcome?.artifacts ?? {});
  const choices = [`${ctx.trial.name}.rtl-diff`, `${ctx.trial.name}.counterexample`].filter(id => ids.includes(id));
  const viewed = ctx.asset && choices.includes(ctx.asset.id);
  return panel("Snapshot comparison and trace", h("div", { class: "actions" },
    choices.map(id => artifactButton(ctx, id, id.endsWith(".counterexample") ? "Open counterexample VCD" : "Open RTL diff"))),
  choices.length ? viewed ? artifactPreview(ctx) : note("Select an artifact for this snapshot.") :
    note("No RTL diff or replay-backed waveform was recorded for this snapshot."),
  viewed && typeof ctx.asset.text === "string" && button("Download artifact", ctx.actions.download));
}

function sourceViewer(ctx) {
  const files = Object.entries(ctx.job?.outcome?.sources ?? {});
  if (!files.length) return panel("Snapshot sources", note("Select an inspection or evaluation job with recorded source files."));
  return panel("Snapshot sources",
    table(["Snapshot", "Source path", "SHA-256"], files.map(([id, info]) => [info.snapshot,
      artifactButton(ctx, id, info.file), h("code", { class: "hash" }, ctx.job.outcome.artifacts[id]?.sha256)])),
    ctx.asset && files.some(([id]) => id === ctx.asset.id) &&
      [artifactPreview(ctx), ctx.asset.bytes && button("Download artifact", ctx.actions.download)]);
}

function instanceBrowser(instances) {
  const results = h("div", { class: "instance-results" });
  const count = h("p", { class: "note", role: "status" });
  let page = 0;
  const pageSize = 30;
  const search = h("input", { id: "instance-search", type: "search", placeholder: "Instance path or module",
    oninput: () => { page = 0; show(); } });

  function show() {
    const query = search.value.trim().toLowerCase();
    const matching = query ? instances.filter(([name, item]) =>
      name.toLowerCase().includes(query) || item.module?.toLowerCase().includes(query)) : instances;
    const start = page * pageSize;
    const batch = matching.slice(start, start + pageSize);
    page = Math.min(page, Math.max(0, Math.ceil(matching.length / pageSize) - 1));
    count.textContent = matching.length ? `${start + 1}–${start + batch.length} of ${matching.length} matching instances` : "No matching instances.";
    results.replaceChildren(...batch.map(([name, instance], index) => {
      const ports = h("div");
      const details = h("details", { open: index === 0, class: "instance",
        ontoggle: event => { if (event.currentTarget.open) showPorts(); } },
        h("summary", null, name, h("span", { class: "subtle" }, instance.module)), ports);
      function showPorts() {
        if (ports.childNodes.length) return;
        ports.append(pairs([["Parent", instance.parent], ["Parameters", instance.parameters ? JSON.stringify(instance.parameters) : "Not available"]]),
          table(["Port", "Direction", "Width"], Object.entries(instance.ports ?? {}).map(([port, meta]) =>
            [port, meta.direction, meta.width])));
      }
      if (index === 0) showPorts();
      return details;
    }));
    previous.disabled = page === 0;
    next.disabled = start + batch.length >= matching.length;
  }
  const previous = button("Previous instances", () => { page--; show(); });
  const next = button("Next instances", () => { page++; show(); });
  show();
  return h("div", { class: "stack" }, h("label", null, "Filter hierarchy", search), count,
    instances.length > pageSize && h("div", { class: "actions" }, previous, next), results);
}

function structure(ctx, analysis = false) {
  const id = analysis ? "analysis_plan" : "hardware_knowledge";
  const available = ctx.job?.outcome?.artifacts?.[id];
  let content;
  if (ctx.asset?.id === id && typeof ctx.asset.text === "string") {
    try {
      const data = JSON.parse(ctx.asset.text);
      if (data?.schema_version !== 1 || data.kind !== (analysis ? "module_analysis_plan" : "hardware_knowledge")) {
        throw new Error();
      }
      if (analysis) {
        content = h("div", null, pairs([["Target", data.target_file], ["Definition", badge(data.definition_status)],
          ["Scope", data.scope], ["Plan status", badge(data.status)]]),
          table(["Declared parameter", "Value"], Object.entries(data.top_parameters ?? {})),
          table(["Candidate check", "Status"], Object.entries(data.candidate_checks ?? {}).map(([key, value]) => [key, badge(value)])));
      } else {
        const instances = Object.entries(data.instances ?? {});
        content = h("div", null, pairs([["Top", data.context?.top], ["Frontend", data.context?.frontend],
          ["Context digest", data.context_sha256], ["Structure", badge(data.coverage?.structure)]]),
          instanceBrowser(instances));
      }
    } catch {
      content = note("Invalid or unsupported structural evidence.", "error");
    }
  } else if (ctx.asset?.id === id) {
    content = artifactPreview(ctx);
  } else {
    content = note(available ? "Open the recorded structural artifact." : "Run Inspect Design to generate structural evidence.");
  }
  return panel(analysis ? "Deterministic analysis plan" : "Observed module hierarchy",
    available && artifactButton(ctx, id, analysis ? "Load analysis plan" : "Load hardware knowledge"),
    ctx.job?.operation === "inspect" && ctx.result && pairs([["Proof", badge(ctx.result.proof)],
      ["Measurement", badge(ctx.result.measurement)]]), content,
    ctx.job?.outcome?.artifacts?.["reference.regions"] && jump("editor", ctx, "Explore expression regions", "button"));
}

function regionEditor(ctx) {
  const attempt = ctx.result?.attempts?.find(row => row.name === (ctx.route.trial ?? ctx.trial?.name));
  const trial = ctx.result?.trials?.find(row => row.name === attempt?.name);
  const edit = attempt?.region_edit;
  const label = attempt?.feedback_context?.prior_candidate ?? "reference";
  const catalogId = label + ".regions";
  const available = ctx.job?.outcome?.artifacts?.[catalogId];
  let content = note("Select a completed region-based job to inspect its recorded source regions.");
  if (available) content = artifactButton(ctx, catalogId, "Load expression regions");
  if (available && ctx.asset?.id === catalogId && typeof ctx.asset.text === "string") {
    try {
      const catalog = JSON.parse(ctx.asset.text);
      if (catalog.kind !== "rtl_expression_regions" || catalog.schema_version !== 1 ||
          !Array.isArray(catalog.regions)) throw new Error("Invalid region catalog");
      const detail = h("div", { class: "stack" });
      function inspect(id) {
        const region = catalog.regions.find(item => item.region_id === id);
        if (!region) return;
        detail.replaceChildren(pairs([["Region ID", id], ["Module", region.module], ["Instance", region.instance],
          ["Source file", region.file], ["Source start", region.source.start.join(":")],
          ["Scope", region.edit_scope], ["Operators", region.operators.join(", ") || "—"]]),
        code(region.original), table(["Site", "Result width", "Signed", "Inputs", "Outputs"],
          region.sites.map((site, index) => [index + 1, site.type.width, String(site.type.signed),
            site.reads.map(signal => signal.name).join(", "), site.writes.map(signal => signal.name).join(", ")])));
      }
      const selected = catalog.regions.find(region => region.region_id === edit?.region_id) ?? catalog.regions[0];
      if (selected) inspect(selected.region_id);
      content = h("div", { class: "stack" }, pairs([["Snapshot SHA-256", catalog.snapshot_sha256],
        ["Catalog regions", catalog.regions.length]]),
      selected && h("label", null, "Region", h("select", { "aria-label": "Region",
        onchange: event => inspect(event.target.value) }, catalog.regions.map(region => h("option", {
          value: region.region_id, selected: region === selected,
        }, `${region.region_id} · ${region.source.start[0]}:${region.source.start[1]} · ${region.kind}`)))), detail);
    } catch {
      content = note("The region catalog could not be read.", "error");
    }
  }
  return h("div", { class: "stack" }, panel("Recorded expression regions", content),
    edit && panel("Recorded candidate edit",
      pairs([["Region ID", edit.region_id], ["Origin", candidateOrigin(ctx.result, attempt.name) ?? "Expression proposal"],
        ["Transformation family", attempt.transformation_family ?? "—"],
        ["Expression diversity", attempt.structural_kind ?? attempt.surface_kind ?? "—"],
        ["Candidate outcome", badge(attempt.status)], ...(attempt.duplicate_of ? [["Duplicate of", attempt.duplicate_of]] : []),
        ["Application", badge(edit.application)], ["Scope validation", badge(attempt.scope_validation ?? "NOT_RUN")],
        ["Expression type check", badge(trial?.region_validation?.status ?? "NOT_RUN")],
        ["RTL EQY", badge(trial?.equivalence?.status ?? "NOT_RUN")]]),
    table(["Reference expression", "Proposed replacement"], [[code(edit.original), code(edit.replacement)]])));
}

function demo(ctx) {
  const decoder = ctx.profiles.find(profile => profile.name === "cv32e40p_decoder_rv32imfc" &&
    profile.operations.includes("optimize"));
  const experiments = [
    ["cv32e40p_ec03_independent", "Independent Proposals"],
    ["cv32e40p_ec03_evidence", "Refine from Evidence"],
    ["cv32e40p_ec03_replay_control", "Replay negative control"],
    ["cv32e40p_ec04_region", "Structure-aware expression regions"],
    ["cv32e40p_ec05_free", "Free-form region candidate"],
    ["cv32e40p_ec05_unique", "Unique proposal or abstain"],
    ["cv32e40p_ec05_guided", "Transformation-guided AI"],
    ["cv32e40p_ec05_deterministic", "Deterministic transformations"],
  ].filter(([name]) => ctx.profiles.some(profile => profile.name === name && profile.operations.includes("optimize")));
  function configure(name) {
    ctx.actions.profile(name);
    ctx.actions.go("studio");
  }
  return h("div", { class: "stack" }, panel("CV32E40P module walkthrough",
    note("Use the RV32IMFC decoder profile to inspect the module, optimize the input candidates and examine the corresponding proof and measurement."),
    h("div", { class: "actions" }, decoder ? button("Configure decoder run", () => configure(decoder.name),
      { kind: "primary" }) : jump("launcher", ctx, "Choose profile", "button"),
      jump("formal", ctx, "Review proof", "button"),
      jump("metrics", ctx, "Review measurement", "button"))),
    panel("Other available demo profiles", h("div", { class: "actions" },
      ctx.profiles.filter(profile => profile.name === "alu4" || profile.operations.includes("optimize_instance") ||
        profile.optimization?.model_routing).map(profile => button(profile.name, () => configure(profile.name))))),
    experiments.length > 0 && panel("Live CV32E40P decoder experiments",
      note("The two strategies start from the pinned reference. The replay control begins with the declared failing RTL file."),
      h("div", { class: "actions" }, experiments.map(([name, label]) => button(label, () => configure(name))))),
    selectedSummary(ctx));
}

export function workspace(ctx) {
  const current = routes.get(ctx.route.view);
  const title = current.title === "Academic Demo" ? "Academic Demonstration" : current.title;
  const descriptions = {
    studio: "Profile-backed RTL experiments with formal and technology evidence.",
    jobs: "Track jobs and retrieve the recorded engine result.",
    launcher: "Select a trusted project profile from the connected engine.",
  };
  const intro = pageTitle(title, descriptions[current.id], ctx.connected &&
    button("Refresh", ctx.actions.refresh, { title: "Refresh engine data" }));
  const err = ctx.error && note(errorText(ctx.error), "error");
  if (current.capability === "planned") return [intro, panel("Capability status", badge("PLANNED"), note(current.description))];
  if (ctx.desktop && !ctx.connected) {
    return [intro, err, panel("Desktop connection", note(ctx.error ?
      "Restart the local engine from the application menu." : "Connecting to the local engine…"))];
  }
  if (!ctx.connected) {
    return [intro, err, panel("Connect to engine", h("form", { class: "connect-form", onsubmit: event => {
      event.preventDefault();
      const field = event.currentTarget.elements.token;
      const token = field.value.trim();
      field.value = "";
      ctx.actions.connect(token);
    } }, h("label", null, "Engine access token", h("input", { name: "token", id: "engine-token",
      type: "password", autocomplete: "off", required: true, placeholder: "RTL_ENGINE_API_TOKEN" })),
    h("button", { class: "primary", type: "submit", disabled: ctx.connectBusy }, ctx.connectBusy ? "Connecting…" : "Connect"),
    note("The token is held in this tab’s memory.")))];
  }
  const views = {
    studio: () => [launchForm(ctx), selectedSummary(ctx),
      ctx.result?.trials ? candidates(ctx) : panel("Recent jobs", jobTable(ctx, ctx.jobs.slice(0, 5))), activity(ctx)],
    launcher: () => [panel("Trusted project profiles", table(["Profile", "Top module", "Operations"],
      ctx.profiles.map(profile => [button(profile.display_name ?? profile.name, () => {ctx.actions.profile(profile.name); ctx.actions.go("studio");}),
        profile.top, profile.operations.join(" · ")]))), panel("Recent jobs", jobTable(ctx, ctx.jobs.slice(0, 8)))],
    jobs: () => [selectedSummary(ctx), panel("Recent jobs", jobTable(ctx))],
    demo: () => demo(ctx),
    hardware: () => [structure(ctx), sourceViewer(ctx), ctx.profile?.operations.includes("optimize_instance") && instancePanel(ctx)],
    analysis: () => structure(ctx, true),
    candidates: () => candidates(ctx),
    editor: () => [panel("Source access", note("Snapshots and RTL diffs are read-only. Import edited files to create a separate revision."),
      jump("import", ctx, "Import a revision", "button")), sourceViewer(ctx), regionEditor(ctx)],
    formal: () => formal(ctx),
    metrics: () => [metrics(ctx), outcomes(ctx), recordedPanels(ctx)],
    diff: () => diff(ctx),
    evidence: () => evidence(ctx),
    history: () => panel("Recent jobs in this engine database", jobTable(ctx)),
    models: () => modelManager(ctx),
    workflow: () => workflow(ctx, selection(ctx)),
    environment: () => environment(ctx),
    preview: () => [storedImpact(ctx), instancePanel(ctx)],
    import: () => projectImport(ctx),
    algorithms: () => algorithmRegistry(ctx),
    research: () => researchLab(ctx),
    "single-core": () => [panel("Core acceptance scope", note("Full-core RTL → mapped and CG-C remain open.")), instancePanel(ctx, true)],
    multicore: () => instancePanel(ctx, true),
  };
  return [intro, err, ctx.resultError && note(errorText(ctx.resultError), "error"), views[current.id]()];
}

export function inspector(ctx) {
  const title = h("header", { class: "inspector-heading" }, h("strong", null, "Inspector"),
    button("×", ctx.actions.toggleInspector, { title: "Collapse inspector" }));
  const trial = ctx.trial;
  const options = ctx.result?.trials ?? [];
  return [title, h("div", { class: "inspector-body" },
    h("section", { class: "inspector-block" }, h("h2", null, "Run context"),
      ctx.job ? pairs([["Profile", ctx.job.profile], ["Run", ctx.job.outcome?.run_id ?? ctx.job.id.slice(0, 12)],
        ["Lifecycle", badge(ctx.job.status)], ["Native result", badge(ctx.job.outcome?.native_status)]]) : note("No job selected.")),
    options.length > 0 && h("section", { class: "inspector-block" }, h("h2", null, "Selected snapshot"),
      h("label", { class: "sr-only", for: "trial" }, "Selected snapshot"),
      h("select", { id: "trial", onchange: event => ctx.actions.trial(event.target.value) },
        options.map(option => h("option", { value: option.name, selected: option.name === trial?.name }, option.name))),
      pairs([["Source digest", h("code", { class: "hash" }, trial?.source_sha256 ?? "—")],
        ["RTL proof", badge(trial?.equivalence?.status ?? (trial?.name === "reference" ? "N/A" : "NOT_RUN"))],
        ["Mapped proof", badge(trial?.technology_measurement?.postmap_verification?.status ?? "NOT_RUN")]])),
    ctx.job?.outcome?.result && h("section", { class: "inspector-block" }, h("h2", null, "Evidence"),
      pairs([["Artifacts", Object.keys(ctx.job.outcome.artifacts ?? {}).length],
        ["Profile digest", h("code", { class: "hash" }, ctx.job.profile_sha256)]]),
      jump("evidence", ctx, "Open evidence", "button")),
    h("label", { class: "inspector-block inspector-width" }, "Panel width", h("input", { type: "range",
      "aria-label": "Inspector width", min: 225, max: 410, value: ctx.inspectorWidth,
      oninput: event => ctx.actions.resizeInspector(Number(event.target.value)) })))];
}
