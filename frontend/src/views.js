import { badge, button, code, h, link, note, pageTitle, pairs, panel, table, waveform } from "./components.js";
import { href, routes } from "./navigation.js";
import { candidateOrigin, chosen, comparable, errorText, live, number, operationText, provenMeasurement, qualifiedMetrics,
  seconds, strategyText } from "./model.js";
import { activity, modelManager, profileRouting, workflow } from "./model-views.js";
import { algorithmRegistry, projectImport, researchLab } from "./projects.js";
import { parseVcd } from "./vcd.js";
import { environment, instancePanel, isRemote, optimizationFields, outcomes, recordedPanels, storedImpact } from "./integration.js";
import { baselinePanel } from "./baseline.js";
import { format, t } from "./i18n.js";

function jump(view, ctx, label, kind, trial = ctx.trial?.name) {
  return link(label, href(view, ctx.job?.id, trial), kind);
}

function selection(ctx) {
  if (!ctx.job) return note(t("Select a job to inspect its result."));
  if (live(ctx.job)) return note(t("The job is still active. Evidence appears when the engine records the result."));
  if (ctx.resultError) return note(errorText(ctx.resultError), "error");
  if (ctx.resultLoading) return note(t("Reading the native engine result…"));
  return note(ctx.job.error_code ? errorText({ code: ctx.job.error_code }) : t("No result was recorded for this job."));
}

function selectedSummary(ctx) {
  const job = ctx.job;
  if (!job) return panel(t("Run overview"), note(t("Start a job or select one from recent activity.")));
  const best = chosen(ctx.result, job);
  const title = best ? (best.name === "reference" ? t("Reference retained") : t("Selected candidate")) : t("Selected job");
  const fields = pairs([[t("Profile"), job.profile], [t("Operation"), t(operationText[job.operation])], [t("Lifecycle"), badge(job.status)],
    [t("Native result"), badge(job.outcome?.native_status)], [t("Elapsed"), seconds(job)], [t("Stage"), job.progress?.stage]]);
  const detail = ctx.result?.status === "ERROR" && (ctx.result.reason ??
    ctx.result.trials?.[0]?.analysis?.reason ?? ctx.result.elaboration?.reason);
  return panel(t("Run overview"), detail && note(detail, "error"), h("div", { class: "run-overview" }, fields, h("div", { class: "selection" },
    h("span", { class: "subtle" }, title), h("strong", { class: "mono" }, best?.name ?? job.id.slice(0, 12)),
    job.error_code && note(errorText({ code: job.error_code }), "error"),
    h("div", { class: "actions" }, jump("jobs", ctx, t("Job details")),
      job.outcome?.result && jump("evidence", ctx, t("View evidence"), "button"),
      ["optimize", "optimize_instance"].includes(job.operation) && job.outcome?.result &&
        jump("workflow", ctx, t("View workflow"), "button"),
      ["QUEUED", "RUNNING"].includes(job.status) &&
        button(t("Cancel job"), () => ctx.actions.cancel(job.id), { kind: "danger", disabled: ctx.cancelBusy }),
      ["FAILED", "TIMEOUT", "INTERRUPTED"].includes(job.status) &&
        button(t("Retry original request"), () => ctx.actions.retry(job.id), { disabled: ctx.retryBusy })))));
}

function launchForm(ctx) {
  if (!ctx.connected) return panel(t("Engine connection"), note(t("Connect to the local engine to load available profiles.")));
  const profile = ctx.profile;
  if (!profile) return panel(t("Run configuration"), note(t("No profiles available.")));
  const meta = profile.optimization;
  const policy = meta?.policy;
  const workflow = profile.desktop_workflows?.find(item => item.id === ctx.draft.workflow);
  const remote = isRemote(profile, ctx.operation, ctx.draft.provider);
  return panel(t("Run configuration"), h("form", {
    class: "run-form",
    onsubmit: event => { event.preventDefault(); ctx.actions.submit(); },
  },
  h("div", { class: "form-fields" },
    h("label", null, t("Project profile"), h("select", { id: "profile", "aria-label": t("Project profile"), onchange: event => ctx.actions.profile(event.target.value) },
      ctx.profiles.map(item => h("option", { value: item.name, selected: item.name === profile.name }, item.display_name ?? item.name)))),
    h("label", null, t("Operation"), h("select", { id: "operation", "aria-label": t("Operation"), onchange: event => ctx.actions.operation(event.target.value) },
      profile.operations.map(op => h("option", { value: op, selected: op === ctx.operation }, t(operationText[op])))))),
  h("div", { class: "run-details" },
    pairs([[t("Target file"), profile.target_file], [t("Top"), profile.top],
      [t("Parameters"), Object.entries(profile.parameters || {}).map(([name, value]) => `${name}=${value}`).join(" · ") || "—"]]),
    ctx.operation === "optimize" && pairs([
      [t("Candidate source"), workflow ? `${t("Live model")} · ${workflow.id}` : ({ files: t("Existing RTL file"), model_routes: t("Live model"),
        deterministic: t("Deterministic region transformations"),
        replay_control: t("Existing RTL control + live repair model") })[meta?.candidate_source]],
      [t("Search strategy"), t(strategyText[meta?.strategy])],
      [t("Selection policy"), t(strategyText[policy?.name])],
      [t("Objective"), policy?.metric === "delay_ns" ? t("Minimize data arrival") :
        policy?.metric === "standard_cell_area_um2" ? t("Minimize cell area") : policy?.mode ?
          t(policy.mode[0].toUpperCase() + policy.mode.slice(1)) : "—"],
      [t("Area cap"), policy?.max_area_um2 == null ? "—" : `${number(policy.max_area_um2)} µm²`],
      [t("Budget"), meta ? format("{0} candidates · {1} s total · {2} s per candidate", meta.max_candidates,
        meta.runtime_seconds, meta.candidate_seconds) : "—"],
    ]), ctx.operation === "optimize" && profileRouting(workflow ?
      { ...profile, optimization: { ...meta, model_routing: workflow } } : profile)),
  baselinePanel(ctx), optimizationFields(ctx),
  remote && h("label", { class: "permission" }, h("input", { id: "remote-consent", type: "checkbox", checked: ctx.consent,
    onchange: event => ctx.actions.consent(event.target.checked) }),
  t("Authorize sharing the target RTL with this profile’s configured remote provider.")),
  h("div", { class: "submit-row" }, ctx.operation === "optimize_instance"
    ? button(t("Open instance preview"), () => ctx.actions.go("preview"), { kind: "primary" })
    : h("button", { type: "submit", class: "primary", id: "submit-job",
    disabled: ctx.submitBusy || !ctx.operation || (remote && !ctx.consent) },
  ctx.submitBusy ? t("Submitting…") : t(operationText[ctx.operation]) ?? t("Start job")))));
}

function jobTable(ctx, jobs = ctx.jobs) {
  return table([t("Profile / Job ID"), t("Operation"), t("Lifecycle"), t("Native result"), t("Elapsed")], jobs.map(job => [
    h("div", { class: "job-label" }, link(job.profile, href("jobs", job.id), "strong"),
      h("span", { class: "mono subtle" }, job.id.slice(0, 12))),
    job.operation, badge(job.status), job.outcome?.native_status ? badge(job.outcome.native_status) : "—", seconds(job),
  ]));
}

function candidates(ctx) {
  if (!ctx.result?.trials) return selection(ctx);
  const best = chosen(ctx.result, ctx.job);
  const rank = ctx.result.ranked_candidates ?? [];
  return h("div", { class: "stack" }, panel(t("Reference and candidates"), table(
    [t("Snapshot / Source"), t("Trial outcome"), t("RTL / mapped proof"), t("Area (µm²)"), t("Arrival (ns)"), t("Selection")],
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
    outcomes(ctx), ctx.result.attempts?.length > 0 && panel(t("Candidate attempts"),
    table([t("Attempt"), t("Outcome"), t("Origin"), t("Detail")], ctx.result.attempts.map(attempt => [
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
    [t("RTL reference vs candidate"), trial.equivalence?.status ?? (trial.name === "reference" ? "N/A" : "NOT_RUN"),
      ctx.result.tools?.tools?.eqy?.version],
    [t("RTL vs mapped netlist"), measure?.postmap_verification?.status ?? "NOT_RUN",
      ctx.result.tools?.tools?.sby?.version],
    [t("Measurement binding"), measure?.artifact_binding?.status ?? "NOT_RUN", null],
    [t("Original RTL counterexample replay"), replay?.status ?? "NOT_RUN", hasReplay ? t("Mismatch reproduced") : null],
  ];
  return h("div", { class: "stack" }, panel(t("Verification obligations"),
    table([t("Scope"), t("Status"), t("Evidence")], checks.map(([label, status, proof]) => [label, badge(status), proof])),
    ctx.result.formal_scope && note(ctx.result.formal_scope)),
  hasReplay && panel(t("Replayed mismatch"),
    table([t("Role"), t("Values")], [[t("Inputs"), JSON.stringify(replay.inputs)], [t("Reference"), JSON.stringify(replay.outputs?.reference)],
      [t("Candidate"), JSON.stringify(replay.outputs?.candidate)]]),
    jump("diff", ctx, t("Inspect counterexample"), "button")));
}

function metrics(ctx) {
  if (!ctx.trial) return selection(ctx);
  const reference = ctx.result.trials.find(trial => trial.name === "reference");
  const compatible = comparable(reference, ctx.trial);
  const base = qualifiedMetrics(reference);
  const candidate = qualifiedMetrics(ctx.trial);
  const definitions = [
    [t("Standard-cell area"), "standard_cell_area_um2", "µm²", 3],
    [t("Max data arrival"), "delay_ns", "ns", 6],
    [t("Worst setup slack"), "worst_slack_ns", "ns", 6],
    [t("Worst hold slack"), "hold_worst_slack_ns", "ns", 6],
    [t("Mapped cells"), "technology_cell_count", "cells", 0],
    [t("Activity-qualified power"), "power_mw", "mW", 6],
  ];
  const rows = definitions.map(([label, key, unit, precision]) => [
    label, unit, number(base[key], precision), number(candidate[key], precision),
    number(compatible && Number.isFinite(base[key]) && Number.isFinite(candidate[key]) ? candidate[key] - base[key] : null, precision),
  ]);
  const arrival = [base.delay_ns, candidate.delay_ns];
  const bars = compatible && arrival.every(value => Number.isFinite(value) && value >= 0) && Math.max(...arrival) > 0 ?
    h("section", { class: "bars", "aria-label": t("Maximum data arrival comparison") },
      arrival.map((value, index) => h("div", { class: "bar-row" }, index ? ctx.trial.name : t("Reference"),
        h("meter", { max: Math.max(...arrival), value, "aria-label": index ? t("Candidate data arrival") : t("Reference data arrival") }),
        h("span", { class: "mono" }, `${number(value, 6)} ns`)))) : null;
  return panel(t("Reference vs selected snapshot"),
    bars,
    table([t("Metric"), t("Unit"), t("Reference"), ctx.trial.name, "Δ"], rows),
    note(ctx.result.metrics_scope ?? t("Measurement scope unavailable.")),
    !compatible && note(t("Comparison unavailable without matching measurement context and proof bindings.")),
    ctx.result.policy?.max_area_um2 != null && pairs([[t("Run area cap"), `${ctx.result.policy.max_area_um2} µm²`],
      [t("Candidate constraint result"), ctx.trial.within_constraints === true ? t("Within constraints") :
        ctx.trial.within_constraints === false ? t("Outside constraints") : "—"]]));
}

function artifactPreview(ctx) {
  const asset = ctx.asset;
  if (!asset) return note(t("Choose a recorded artifact to view its contents."));
  if (asset.loading) return note(t("Reading the verified artifact…"));
  if (asset.error) return note(errorText(asset.error), "error");
  if (asset.zip) return note(t("Verified project archive. Download to reimport its source manifest."));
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
    panel(t("Recorded artifacts"), table([t("Artifact"), t("Bytes"), "SHA-256"], assets.map(([id, item]) => [
      artifactButton(ctx, id), item.size, h("code", { class: "hash" }, item.sha256),
    ])),
    ctx.job.outcome?.result && h("div", { class: "actions" }, button(t("View native JSON"), ctx.actions.native, { disabled: !ctx.result }),
      h("code", { class: "hash" }, ctx.job.outcome.result.sha256))),
    ctx.asset && panel(ctx.asset.id, artifactPreview(ctx),
      ctx.asset.bytes && button(t("Download artifact"), ctx.actions.download)),
    ctx.result?.export && panel(t("Project export"), pairs([
      [t("Reimport"), badge(ctx.result.export.reimport ?? ctx.result.export.status)],
      [t("Selection"), ctx.result.export.selection_accepted === false ? t("Verified, outside objective selection") :
        ctx.result.export.selection_accepted === true ? t("Engine selection") : "—"],
      [t("Detail"), ctx.result.export.reason],
    ])),
    panel(t("Integrity scope"), note(t("The engine verifies the recorded digest before serving these artifacts.")),
      note(t("Historical archive audit is independent of the selected job and has no API feed."))));
}

function diff(ctx) {
  if (!ctx.trial) return selection(ctx);
  const ids = Object.keys(ctx.job.outcome?.artifacts ?? {});
  const choices = [`${ctx.trial.name}.rtl-diff`, `${ctx.trial.name}.counterexample`].filter(id => ids.includes(id));
  const viewed = ctx.asset && choices.includes(ctx.asset.id);
  return panel(t("Snapshot comparison and trace"), h("div", { class: "actions" },
    choices.map(id => artifactButton(ctx, id, id.endsWith(".counterexample") ? t("Open counterexample VCD") : t("Open RTL diff")))),
  choices.length ? viewed ? artifactPreview(ctx) : note(t("Select an artifact for this snapshot.")) :
    note(t("No RTL diff or replay-backed waveform was recorded for this snapshot.")),
  viewed && typeof ctx.asset.text === "string" && button(t("Download artifact"), ctx.actions.download));
}

function sourceViewer(ctx) {
  const files = Object.entries(ctx.job?.outcome?.sources ?? {});
  if (!files.length) return panel(t("Snapshot sources"), note(t("Select an inspection or evaluation job with recorded source files.")));
  return panel(t("Snapshot sources"),
    table([t("Snapshot"), t("Source path"), "SHA-256"], files.map(([id, info]) => [info.snapshot,
      artifactButton(ctx, id, info.file), h("code", { class: "hash" }, ctx.job.outcome.artifacts[id]?.sha256)])),
    ctx.asset && files.some(([id]) => id === ctx.asset.id) &&
      [artifactPreview(ctx), ctx.asset.bytes && button(t("Download artifact"), ctx.actions.download)]);
}

function instanceBrowser(instances) {
  const results = h("div", { class: "instance-results" });
  const count = h("p", { class: "note", role: "status" });
  let page = 0;
  const pageSize = 30;
  const search = h("input", { id: "instance-search", type: "search", placeholder: t("Instance path or module"),
    oninput: () => { page = 0; show(); } });

  function show() {
    const query = search.value.trim().toLowerCase();
    const matching = query ? instances.filter(([name, item]) =>
      name.toLowerCase().includes(query) || item.module?.toLowerCase().includes(query)) : instances;
    const start = page * pageSize;
    const batch = matching.slice(start, start + pageSize);
    page = Math.min(page, Math.max(0, Math.ceil(matching.length / pageSize) - 1));
    count.textContent = matching.length ? `${start + 1}–${start + batch.length} of ${matching.length} matching instances` : t("No matching instances.");
    results.replaceChildren(...batch.map(([name, instance], index) => {
      const ports = h("div");
      const details = h("details", { open: index === 0, class: "instance",
        ontoggle: event => { if (event.currentTarget.open) showPorts(); } },
        h("summary", null, name, h("span", { class: "subtle" }, instance.module)), ports);
      function showPorts() {
        if (ports.childNodes.length) return;
        ports.append(pairs([[t("Parent"), instance.parent], [t("Parameters"), instance.parameters ? JSON.stringify(instance.parameters) : t("Not available")]]),
          table([t("Port"), t("Direction"), t("Width")], Object.entries(instance.ports ?? {}).map(([port, meta]) =>
            [port, meta.direction, meta.width])));
      }
      if (index === 0) showPorts();
      return details;
    }));
    previous.disabled = page === 0;
    next.disabled = start + batch.length >= matching.length;
  }
  const previous = button(t("Previous instances"), () => { page--; show(); });
  const next = button(t("Next instances"), () => { page++; show(); });
  show();
  return h("div", { class: "stack" }, h("label", null, t("Filter hierarchy"), search), count,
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
        content = h("div", null, pairs([[t("Target"), data.target_file], [t("Definition"), badge(data.definition_status)],
          [t("Scope"), data.scope], [t("Plan status"), badge(data.status)]]),
          table([t("Declared parameter"), t("Value")], Object.entries(data.top_parameters ?? {})),
          table([t("Candidate check"), t("Status")], Object.entries(data.candidate_checks ?? {}).map(([key, value]) => [key, badge(value)])));
      } else {
        const instances = Object.entries(data.instances ?? {});
        const native = data.native_structure;
        content = h("div", null, pairs([[t("Top"), data.context?.top], [t("Frontend"), data.context?.frontend],
          [t("Context digest"), data.context_sha256], [t("Structure"), badge(data.coverage?.structure)]]),
          instanceBrowser(instances),
          native && h("details", null, h("summary", null, t("Native cell and pin summary")),
            pairs([[t("Scope"), native.scope], [t("FSM"), badge(native.fsm)],
              [t("Clock domains across modules"), badge(native.cross_module_clock_domains)],
              [t("Critical timing paths"), badge(native.critical_timing_paths)]]),
            table([t("Module"), t("Register bits"), t("Latch bits"), t("Memories"), t("Operators"),
              t("Clock and reset pins"), t("Maximum loads / drivers")], Object.entries(native.modules).map(([name, row]) => [
              name, row.register_bits, row.latch_bits, row.memories, Object.entries(row.operators).map(([kind, n]) => `${kind}: ${n}`).join(" · "),
              row.clock_reset_ports.map(pin => `${pin.pin}: ${pin.bits.join(", ")}`).join(" · "),
              `${row.max_input_pin_loads} / ${row.max_output_pin_drivers}`,
            ]))));
      }
    } catch {
      content = note(t("Invalid or unsupported structural evidence."), "error");
    }
  } else if (ctx.asset?.id === id) {
    content = artifactPreview(ctx);
  } else {
    content = note(available ? t("Open the recorded structural artifact.") : t("Run Inspect Design to generate structural evidence."));
  }
  return panel(analysis ? t("Deterministic analysis plan") : t("Observed module hierarchy"),
    available && artifactButton(ctx, id, analysis ? t("Load analysis plan") : t("Load hardware knowledge")),
    ctx.job?.operation === "inspect" && ctx.result && pairs([[t("Proof"), badge(ctx.result.proof)],
      [t("Measurement"), badge(ctx.result.measurement)]]), content,
    ctx.job?.outcome?.artifacts?.["reference.regions"] && jump("editor", ctx, t("Explore expression regions"), "button"));
}

function regionEditor(ctx) {
  const attempt = ctx.result?.attempts?.find(row => row.name === (ctx.route.trial ?? ctx.trial?.name));
  const trial = ctx.result?.trials?.find(row => row.name === attempt?.name);
  const edit = attempt?.region_edit;
  const label = attempt?.feedback_context?.prior_candidate ?? "reference";
  const catalogId = label + ".regions";
  const available = ctx.job?.outcome?.artifacts?.[catalogId];
  let content = note(t("Select a completed region-based job to inspect its recorded source regions."));
  if (available) content = artifactButton(ctx, catalogId, t("Load expression regions"));
  if (available && ctx.asset?.id === catalogId && typeof ctx.asset.text === "string") {
    try {
      const catalog = JSON.parse(ctx.asset.text);
      if (catalog.kind !== "rtl_expression_regions" || catalog.schema_version !== 1 ||
          !Array.isArray(catalog.regions)) throw new Error(t("Invalid region catalog"));
      const detail = h("div", { class: "stack" });
      function inspect(id) {
        const region = catalog.regions.find(item => item.region_id === id);
        if (!region) return;
        detail.replaceChildren(pairs([[t("Region ID"), id], [t("Module"), region.module], [t("Instance"), region.instance],
          [t("Source file"), region.file], [t("Source start"), region.source.start.join(":")],
          [t("Scope"), region.edit_scope], [t("Operators"), region.operators.join(", ") || "—"]]),
        code(region.original), table([t("Site"), t("Result width"), t("Signed"), t("Inputs"), t("Outputs")],
          region.sites.map((site, index) => [index + 1, site.type.width, String(site.type.signed),
            site.reads.map(signal => signal.name).join(", "), site.writes.map(signal => signal.name).join(", ")])));
      }
      const selected = catalog.regions.find(region => region.region_id === edit?.region_id) ?? catalog.regions[0];
      if (selected) inspect(selected.region_id);
      content = h("div", { class: "stack" }, pairs([[t("Snapshot SHA-256"), catalog.snapshot_sha256],
        [t("Catalog regions"), catalog.regions.length]]),
      selected && h("label", null, t("Region"), h("select", { "aria-label": t("Region"),
        onchange: event => inspect(event.target.value) }, catalog.regions.map(region => h("option", {
          value: region.region_id, selected: region === selected,
        }, `${region.region_id} · ${region.source.start[0]}:${region.source.start[1]} · ${region.kind}`)))), detail);
    } catch {
      content = note(t("The region catalog could not be read."), "error");
    }
  }
  return h("div", { class: "stack" }, panel(t("Recorded expression regions"), content),
    edit && panel(t("Recorded candidate edit"),
      pairs([[t("Region ID"), edit.region_id], [t("Origin"), candidateOrigin(ctx.result, attempt.name) ?? t("Expression proposal")],
        [t("Transformation family"), attempt.transformation_family ?? "—"],
        [t("Expression diversity"), attempt.structural_kind ?? attempt.surface_kind ?? "—"],
        [t("Candidate outcome"), badge(attempt.status)], ...(attempt.duplicate_of ? [[t("Duplicate of"), attempt.duplicate_of]] : []),
        [t("Application"), badge(edit.application)], [t("Scope validation"), badge(attempt.scope_validation ?? "NOT_RUN")],
        [t("Expression type check"), badge(trial?.region_validation?.status ?? "NOT_RUN")],
        ["RTL EQY", badge(trial?.equivalence?.status ?? "NOT_RUN")]]),
    table([t("Reference expression"), t("Proposed replacement")], [[code(edit.original), code(edit.replacement)]])));
}

function demo(ctx) {
  const alu = ctx.profiles.find(profile => profile.name === "alu4");
  const decoder = ctx.profiles.find(profile => profile.name === "cv32e40p_decoder_rv32imfc" &&
    profile.operations.includes("optimize"));
  const experiments = [
    ["cv32e40p_ec03_independent", t("Independent Proposals")],
    ["cv32e40p_ec03_evidence", t("Refine from Evidence")],
    ["cv32e40p_ec03_replay_control", t("Replay negative control")],
    ["cv32e40p_ec04_region", t("Structure-aware expression regions")],
    ["cv32e40p_ec05_free", t("Free-form region candidate")],
    ["cv32e40p_ec05_unique", t("Unique proposal or abstain")],
    ["cv32e40p_ec05_guided", t("Transformation-guided AI")],
    ["cv32e40p_ec05_deterministic", t("Deterministic transformations")],
  ].filter(([name]) => ctx.profiles.some(profile => profile.name === name && profile.operations.includes("optimize")));
  function configure(name) {
    ctx.actions.profile(name);
    ctx.actions.go("studio");
  }
  return h("div", { class: "stack" }, alu && panel(t("Start with the 4-bit ALU"),
    note(t("The ALU performs small calculations. The area experiment compares prepared circuits. The faulty-candidate check shows an input where the outputs differ.")),
    h("div", { class: "actions" },
      alu.operations.includes("optimize") && button(t("Prepare the ALU area experiment"), () => ctx.actions.startALU("optimize"), { kind: "primary" }),
      alu.operations.includes("evaluate") && button(t("Prepare the faulty ALU check"), () => ctx.actions.startALU("evaluate")))),
    panel(t("CV32E40P module walkthrough"),
    note(t("Use the RV32IMFC decoder profile to inspect the module, optimize the input candidates and examine the corresponding proof and measurement.")),
    h("div", { class: "actions" }, decoder ? button(t("Configure decoder run"), () => configure(decoder.name),
      { kind: "primary" }) : jump("launcher", ctx, t("Choose profile"), "button"),
      jump("formal", ctx, t("Review proof"), "button"),
      jump("metrics", ctx, t("Review measurement"), "button"))),
    panel(t("Other available demo profiles"), h("div", { class: "actions" },
      ctx.profiles.filter(profile => profile.operations.includes("optimize_instance") ||
        profile.optimization?.model_routing).map(profile => button(profile.name, () => configure(profile.name))))),
    experiments.length > 0 && panel(t("Live CV32E40P decoder experiments"),
      note(t("The two strategies start from the pinned reference. The replay control begins with the declared failing RTL file.")),
      h("div", { class: "actions" }, experiments.map(([name, label]) => button(label, () => configure(name))))),
    selectedSummary(ctx));
}

export function workspace(ctx) {
  const current = routes.get(ctx.route.view);
  const title = t(current.title === "Academic Demo" ? "Academic Demonstration" : current.title);
  const descriptions = {
    studio: t("Profile-backed RTL experiments with formal and technology evidence."),
    jobs: t("Track jobs and retrieve the recorded engine result."),
    launcher: t("Select a trusted project profile from the connected engine."),
  };
  const intro = pageTitle(title, descriptions[current.id], ctx.connected &&
    button(t("Refresh"), ctx.actions.refresh, { title: t("Refresh engine data") }));
  const err = ctx.error && note(errorText(ctx.error), "error");
  if (current.capability === "planned") return [intro, panel(t("Capability status"), badge("PLANNED"), note(t(current.description)))];
  if (ctx.desktop && !ctx.connected) {
    return [intro, err, panel(t("Desktop connection"), note(ctx.error ?
      t("Restart the local engine from the application menu.") : t("Connecting to the local engine…")))];
  }
  if (!ctx.connected) {
    return [intro, err, panel(t("Connect to engine"), h("form", { class: "connect-form", onsubmit: event => {
      event.preventDefault();
      const field = event.currentTarget.elements.token;
      const token = field.value.trim();
      field.value = "";
      ctx.actions.connect(token);
    } }, h("label", null, t("Engine access token"), h("input", { name: "token", id: "engine-token",
      type: "password", autocomplete: "off", required: true, placeholder: "RTL_ENGINE_API_TOKEN" })),
    h("button", { class: "primary", type: "submit", disabled: ctx.connectBusy }, ctx.connectBusy ? t("Connecting…") : t("Connect")),
    note(t("The token is held in this tab’s memory."))))];
  }
  const views = {
    studio: () => [launchForm(ctx), selectedSummary(ctx),
      ctx.result?.trials ? candidates(ctx) : panel(t("Recent jobs"), jobTable(ctx, ctx.jobs.slice(0, 5))), activity(ctx)],
    launcher: () => [panel(t("Trusted project profiles"), table([t("Profile"), t("Top module"), t("Operations")],
      ctx.profiles.map(profile => [button(profile.display_name ?? profile.name, () => {ctx.actions.profile(profile.name); ctx.actions.go("studio");}),
        profile.top, profile.operations.join(" · ")]))), panel(t("Recent jobs"), jobTable(ctx, ctx.jobs.slice(0, 8)))],
    jobs: () => [selectedSummary(ctx), panel(t("Recent jobs"), jobTable(ctx))],
    demo: () => demo(ctx),
    hardware: () => [structure(ctx), sourceViewer(ctx), ctx.profile?.operations.includes("optimize_instance") && instancePanel(ctx)],
    analysis: () => structure(ctx, true),
    candidates: () => candidates(ctx),
    editor: () => [panel(t("Source access"), note(t("Snapshots and RTL diffs are read-only. Import edited files to create a separate revision.")),
      jump("import", ctx, t("Import a revision"), "button")), sourceViewer(ctx), regionEditor(ctx)],
    formal: () => formal(ctx),
    metrics: () => [metrics(ctx), outcomes(ctx), recordedPanels(ctx)],
    diff: () => diff(ctx),
    evidence: () => evidence(ctx),
    history: () => panel(t("Recent jobs in this engine database"), jobTable(ctx)),
    models: () => modelManager(ctx),
    workflow: () => workflow(ctx, selection(ctx)),
    environment: () => environment(ctx),
    preview: () => [storedImpact(ctx), instancePanel(ctx)],
    import: () => projectImport(ctx),
    algorithms: () => algorithmRegistry(ctx),
    research: () => researchLab(ctx),
    "single-core": () => [panel(t("Core acceptance scope"), note(t("Full-core RTL → mapped and CG-C remain open."))), instancePanel(ctx, true)],
    multicore: () => instancePanel(ctx, true),
  };
  return [intro, err, ctx.resultError && note(errorText(ctx.resultError), "error"), views[current.id]()];
}

export function inspector(ctx) {
  const title = h("header", { class: "inspector-heading" }, h("strong", null, t("Inspector")),
    button("×", ctx.actions.toggleInspector, { title: t("Collapse inspector") }));
  const trial = ctx.trial;
  const options = ctx.result?.trials ?? [];
  return [title, h("div", { class: "inspector-body" },
    h("section", { class: "inspector-block" }, h("h2", null, t("Run context")),
      ctx.job ? pairs([[t("Profile"), ctx.job.profile], [t("Run"), ctx.job.outcome?.run_id ?? ctx.job.id.slice(0, 12)],
        [t("Lifecycle"), badge(ctx.job.status)], [t("Native result"), badge(ctx.job.outcome?.native_status)]]) : note(t("No job selected."))),
    options.length > 0 && h("section", { class: "inspector-block" }, h("h2", null, t("Selected snapshot")),
      h("label", { class: "sr-only", for: "trial" }, t("Selected snapshot")),
      h("select", { id: "trial", onchange: event => ctx.actions.trial(event.target.value) },
        options.map(option => h("option", { value: option.name, selected: option.name === trial?.name }, option.name))),
      pairs([[t("Source digest"), h("code", { class: "hash" }, trial?.source_sha256 ?? "—")],
        [t("RTL proof"), badge(trial?.equivalence?.status ?? (trial?.name === "reference" ? "N/A" : "NOT_RUN"))],
        [t("Mapped proof"), badge(trial?.technology_measurement?.postmap_verification?.status ?? "NOT_RUN")]])),
    ctx.job?.outcome?.result && h("section", { class: "inspector-block" }, h("h2", null, t("Evidence")),
      pairs([[t("Artifacts"), Object.keys(ctx.job.outcome.artifacts ?? {}).length],
        [t("Profile digest"), h("code", { class: "hash" }, ctx.job.profile_sha256)]]),
      jump("evidence", ctx, t("Open evidence"), "button")),
    h("label", { class: "inspector-block inspector-width" }, t("Panel width"), h("input", { type: "range",
      "aria-label": t("Inspector width"), min: 225, max: 410, value: ctx.inspectorWidth,
      oninput: event => ctx.actions.resizeInspector(Number(event.target.value)) })))];
}
