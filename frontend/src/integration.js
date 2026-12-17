import { t } from "./i18n.js";
import { badge, button, code, h, note, pairs, panel, table } from "./components.js";
import { errorText, number } from "./model.js";
import { fieldHelp } from "./help.js";

const metrics = {
  delay_ns: "Data arrival (ns)", critical_path_delay_ns: "Critical path delay (ns)",
  standard_cell_area_um2: "Cell area (µm²)", worst_slack_ns: "Setup slack (ns)",
  hold_worst_slack_ns: "Hold slack (ns)", power_mw: "Power (mW)",
};
const constraints = {
  max_area_um2: "Maximum area (µm²)", max_delay_ns: "Maximum arrival (ns)", max_power_mw: "Maximum power (mW)",
  min_setup_slack_ns: "Minimum setup slack (ns)", min_hold_slack_ns: "Minimum hold slack (ns)",
};

function fieldCaption(id, label) {
  if (!fieldHelp[id]) return label;
  return h("span", { class: "field-caption" }, label,
    h("span", { class: "field-help", tabindex: "0", "aria-label": label, "aria-describedby": `help-${id}` }, "?",
      h("span", { class: "field-tooltip", id: `help-${id}`, role: "tooltip" }, t(fieldHelp[id]))));
}

function select(id, label, options, value, update) {
  return h("label", null, fieldCaption(id, label), h("select", { id, "aria-label": label,
    "aria-describedby": fieldHelp[id] ? `help-${id}` : null, onchange: event => update(event.target.value) },
    options.map(([key, title]) => h("option", { value: key, selected: key === value }, t(title)))));
}

function input(id, label, value, update, min, max, step = "any", placeholder) {
  return h("label", null, fieldCaption(id, label), h("input", { id, type: "number", step, min, max, value, placeholder,
    "aria-label": label, "aria-describedby": fieldHelp[id] ? `help-${id}` : null,
    oninput: event => update(event.target.value) }));
}

export function isRemote(profile, operation, provider) {
  if (operation !== "optimize") return false;
  const choice = profile.optimization?.model_routing?.generator_choices?.[provider];
  return choice ? choice.requires_remote_source === true : profile.optimize_requires_remote_source;
}

export function jobSettings(profile, operation, draft) {
  const output = {};
  if (!["optimize", "optimize_instance"].includes(operation)) return output;
  const meta = profile.optimization ?? {};
  const mode = draft.mode;
  const bounds = Object.fromEntries(Object.keys(constraints).filter(key => draft[key] !== undefined && draft[key] !== "")
    .map(key => [key, Number(draft[key])]));
  if (meta.allow_objective_override && (mode || Object.keys(bounds).length)) {
    const configured = meta.policy;
    const savedMode = configured?.mode || (configured?.metric === "delay_ns" ? "performance" : "area");
    const nextMode = mode || savedMode;
    const objective = { schema_version: 1, mode: nextMode, constraints: bounds,
      scope: { kind: operation === "optimize_instance" ? "design" : "module", target: profile.top } };
    if (nextMode === "performance" && draft.pathMetric) objective.objectives = [draft.pathMetric];
    if (nextMode === "custom" || nextMode === "pareto") objective.objectives =
      [...new Set([draft.firstMetric || "delay_ns", draft.secondMetric || "standard_cell_area_um2"].filter(x => x !== "none"))];
    if (nextMode === "balanced") objective.weights = {
      delay_ns: Number(draft.delayWeight ?? 1), standard_cell_area_um2: Number(draft.areaWeight ?? 1),
      power_mw: Number(draft.powerWeight ?? 0),
    };
    output.objective_policy = objective;
  }
  const budget = Object.fromEntries([["candidates", draft.candidates], ["eda_evaluations", draft.eda]]
    .filter(([, value]) => value !== undefined && value !== "").map(([key, value]) => [key, Number(value)]));
  if (meta.allow_objective_override && Object.keys(budget).length) output.budget = budget;
  if (operation === "optimize" && draft.provider && meta.model_routing?.generator_choices?.[draft.provider]) {
    output.model_provider = draft.provider;
  }
  if (operation === "optimize" && draft.workflow) {
    output.desktop_workflow = draft.workflow;
  }
  if (operation === "optimize" && meta.model_routing?.schema_version === 2 && draft.calls) {
    output.provider_budget = { calls: Number(draft.calls) };
  }
  if (operation === "optimize" && draft.export) output.export_selected = true;
  return output;
}

export function optimizationFields(ctx) {
  const { profile, operation, draft, actions } = ctx;
  if (!["optimize", "optimize_instance"].includes(operation)) return null;
  const meta = profile.optimization ?? {};
  const baseline = ctx.reference?.[profile.profile_sha256]?.value;
  const defaults = { max_area_um2: meta.policy?.max_area_um2, max_delay_ns: baseline?.timing_limits?.max_delay_ns,
    min_setup_slack_ns: baseline?.timing_limits?.min_worst_slack_ns,
    min_hold_slack_ns: baseline?.timing_limits?.min_hold_slack_ns, ...meta.policy?.constraints };
  const field = (key, label, items, value = "") => select(key, label, items, draft[key] ?? value,
    current => actions.setting(key, current, true));
  const numeric = (key, label, value, min, max, step, placeholder) =>
    input(key, label, draft[key] ?? value, current => actions.setting(key, current), min, max, step, placeholder);
  const choices = Object.entries(meta.model_routing?.generator_choices ?? {});
  const powerAvailable = !ctx.desktop || Number.isFinite(baseline?.metrics?.power_mw);
  const modes = ["performance", "area", ...(powerAvailable ? ["power"] : []), "balanced", "custom", "pareto"];
  const objectiveMetrics = Object.entries(metrics).filter(([key]) => powerAvailable || key !== "power_mw");
  return h("div", { class: "stack" },
    operation === "optimize" && profile.desktop_workflows?.length > 0 &&
      field("workflow", t("Desktop workflow"), [["", t("Profile default")],
        ...profile.desktop_workflows.map(item => [item.id, `${item.id} · ${item.mode}`])]),
    operation === "optimize" && choices.length > 0 && h("div", { class: "form-fields" },
      field("provider", t("Generator route"), [["", t("Profile default")], ...choices.map(([id, choice]) =>
        [id, `${id} · ${choice.providers?.map(p => p.mode ?? p.location).join(" → ")}`])])),
    meta.allow_objective_override && h("div", { class: "stack" },
      h("div", { class: "form-fields" },
        field("mode", t("Objective"), [["", t("Profile default")], ...modes.map(mode => [mode, mode[0].toUpperCase() + mode.slice(1)])]),
        ["custom", "pareto"].includes(draft.mode) && [
          field("firstMetric", t("First objective"), objectiveMetrics, "delay_ns"),
          field("secondMetric", t("Second objective"), [...objectiveMetrics, ["none", t("Omit")]], "standard_cell_area_um2")],
        draft.mode === "performance" && field("pathMetric", t("Timing metric"), Object.entries(metrics).filter(([key]) =>
          !["standard_cell_area_um2", "power_mw"].includes(key)), "delay_ns")),
      draft.mode === "balanced" && h("div", { class: "form-fields" },
        numeric("delayWeight", t("Arrival weight"), 1, 0), numeric("areaWeight", t("Area weight"), 1, 0),
        powerAvailable && numeric("powerWeight", t("Power weight"), 0, 0)),
      h("div", { class: "form-fields" },
        ...Object.entries(constraints).filter(([key]) => powerAvailable || key !== "max_power_mw")
          .map(([key, label]) => numeric(key, t(label), "", key.startsWith("max") ? 0 : undefined,
          undefined, undefined, defaults[key])),
        numeric("candidates", t("Candidate limit"), "", 1, meta.max_candidates, 1, meta.max_candidates),
        numeric("eda", t("EDA evaluation limit"), "", 1, meta.max_eda_evaluations ?? meta.max_candidates, 1,
          meta.max_eda_evaluations ?? meta.max_candidates)), !powerAvailable && note(t("Power requires an activity-based measurement."))),
    operation === "optimize" && meta.model_routing?.schema_version === 2 &&
      numeric("calls", t("Provider call limit"), "", 1, undefined, 1),
    operation === "optimize" && h("label", { class: "permission" },
      h("input", { type: "checkbox", checked: draft.export, onchange: event => actions.setting("export", event.target.checked) }),
      t("Export and reimport the accepted selection")));
}

const packed = (kind, id) => JSON.stringify({ kind, id });
function impactScopes(hierarchy) {
  return [["entire-design", [hierarchy.top]], ["module-definition", Object.keys(hierarchy.definitions)],
    ["single-instance", Object.keys(hierarchy.instances)], ["instance-group", Object.keys(hierarchy.groups)],
    ["selected-core", hierarchy.core_boundaries]].flatMap(([kind, ids]) =>
    ids.map(id => [packed(kind, id), `${kind} · ${id}`]));
}

export function instanceRequest(catalog, fields) {
  const { policy = "instance-specific" } = fields;
  const hierarchy = catalog.hierarchy;
  const scope = JSON.parse(fields.designScope || packed("entire-design", hierarchy.top));
  const selected = Object.keys(catalog.operations)[0];
  const edits = (policy === "hybrid" ? ["shared", "instance-specific"] : [policy]).map(type => ({
    policy: type, operation: fields[type + "Op"] || selected, scope: JSON.parse(fields[type + "Scope"]),
  }));
  return { policy, scope, edits };
}

export function instancePanel(ctx, historical = false) {
  const { actions, instanceDraft, instancePreview } = ctx;
  const profile = historical ? null : ctx.profile?.name;
  const id = historical ? "history-catalog" : "catalog:" + profile;
  const record = ctx.remoteData[id];
  if (!historical && !ctx.profile?.operations.includes("optimize_instance")) {
    return panel(t("Instance planning"), note(t("Choose an approved instance-optimization profile from Project Launcher.")));
  }
  const catalog = record?.value;
  const heading = historical ? t("Registered core hierarchy") : t("Instance impact preview");
  if (!catalog) return panel(heading, note(historical ? t("This view uses an operator-registered historical catalogue.") :
    t("Load the sealed instance catalogue for this profile.")),
  record?.error && note(errorText(record.error), "error"),
  button(record?.loading ? t("Loading…") : t("Load instance catalogue"),
    () => actions.read("catalog", profile), { disabled: record?.loading }));
  const hierarchy = catalog.hierarchy;
  const draft = instanceDraft[id] ?? {};
  const preview = instancePreview?.key === id ? instancePreview : null;
  const allScopes = impactScopes(hierarchy);
  const operations = Object.entries(catalog.operations).map(([key, item]) => [key, `${key} · ${item.definition}`]);
  const field = (name, label, options, fallback) => select(`instance-${name}`, label, options, draft[name] ?? fallback,
    value => actions.editInstance(id, name, value));
  const policies = [["instance-specific", t("Instance-specific")], ["shared", t("Shared")], ["hybrid", t("Hybrid")]];
  const hasCores = hierarchy.core_boundaries.length > 0;
  const defaultScope = packed("entire-design", hierarchy.top);
  const renderEdit = type => {
    const op = draft[type + "Op"] || operations[0]?.[0];
    const item = catalog.operations[op];
    if (!item) return note(t("No verified operation is registered."));
    const sites = hierarchy.definitions[item.definition] ?? [];
    const targets = type === "shared" ? [[packed("module-definition", item.definition), item.definition]]
      : sites.map(path => [packed("single-instance", path), path]);
    const current = draft[type + "Scope"];
    return h("div", { class: "form-fields" }, field(type + "Op", `${type} operation`, operations, op),
      field(type + "Scope", `${type} target`, [["", t("Choose target…")], ...targets],
        targets.some(([key]) => key === current) ? current : ""));
  };
  return panel(heading, pairs([[t("Profile"), profile], [t("Top"), hierarchy.top], [t("Instances"), Object.keys(hierarchy.instances).length],
    [t("Core boundaries"), hierarchy.core_boundaries.join(" · ")], [t("Design digest"), hierarchy.design_sha256]]),
  button(t("Reload instance catalogue"), () => actions.read("catalog", profile)),
  historical && pairs([[t("Origin"), t("Historical catalogue")], [t("Source RTL"), badge(catalog.source_evidence?.source_rtl ?? "NOT_RUN")],
    ["RTL → mapped", badge(catalog.source_evidence?.mapped_rtl ?? "NOT_RUN")], [t("Proof scope"), catalog.source_evidence?.scope]]),
  h("details", null, h("summary", null, t("Elaborated instance hierarchy")),
    table([t("Instance"), t("Definition"), t("Parent")], Object.values(hierarchy.instances)
      .map(node => [node.instance_path, node.module, node.parent]))),
  h("form", { class: "stack", onsubmit: event => { event.preventDefault();
    try { actions.impact(id, profile, instanceRequest(catalog, draft)); }
    catch { actions.invalidImpact(id); }
  } },
  h("div", { class: "form-fields" }, field("policy", t("Instance policy"), policies, "instance-specific"),
    field("designScope", hasCores ? t("Design or core scope") : t("Design scope"), allScopes, defaultScope)),
  (draft.policy === "hybrid" ? ["shared", "instance-specific"] : [draft.policy || "instance-specific"]).map(renderEdit),
  h("div", { class: "actions" }, h("button", { type: "submit", class: "primary", disabled: preview?.loading },
    preview?.loading ? t("Checking scope…") : t("Preview impact")),
  !historical && preview?.value && button(t("Start instance optimization"), () => actions.submit("optimize_instance", preview),
    { disabled: ctx.submitBusy }))),
  preview?.error && note(errorText(preview.error), "error"),
  preview?.value && h("div", { class: "stack" }, pairs([[t("Direct edits"), Object.keys(preview.value.direct).length],
    [t("Protected instances"), preview.value.protected.length], [t("Affected ancestors"), preview.value.indirect?.length],
    [t("Preview digest"), preview.value.preview_sha256]]),
  table([t("Affected path"), t("Operation")], Object.entries(preview.value.direct)), preview.value.warnings?.map(message => note(message))));
}

export function storedImpact(ctx) {
  const receipt = ctx.result?.instance_preview;
  if (!receipt) return null;
  return panel(t("Submitted impact"), pairs([[t("Policy"), receipt.policy], [t("Scope"), receipt.scope?.id],
    [t("Bound preview"), receipt.preview_sha256], [t("Protected instances"), receipt.protected?.length]]),
    table([t("Affected path"), t("Operation")], Object.entries(receipt.direct ?? {})));
}

export function outcomes(ctx) {
  const result = ctx.result?.objective_result;
  if (!result) return null;
  return panel(t("Native objective decision"), pairs([[t("Outcome"), badge(result.status)], [t("Selected"), result.selected],
    ...(result.pareto_front?.length ? [[t("Pareto front"), result.pareto_front.map(value =>
      typeof value === "string" ? value : value.name).join(" · ")]] : []),
    [t("Measurement stage"), ctx.result.policy?.measurement_stage]]),
  result.observations?.length > 0 && table([t("Design"), t("Acceptance"), t("Gates / constraints")], result.observations.map(row =>
    [row.name, badge(row.name === "reference" ? "REFERENCE" : row.fully_accepted === true ? "PASS" : row.status ?? "NOT_ACCEPTED"),
      code(JSON.stringify({ gates: row.gates, constraints: row.constraints }, null, 2))])));
}

export function recordedPanels(ctx) {
  return ["timing-analysis", "physical-evaluation"].map(name => {
    const record = ctx.remoteData[name];
    const value = record?.value;
    return panel(name === "timing-analysis" ? t("Recorded timing analysis") : t("Recorded physical evaluation"),
      note(t("Operator-registered evidence. Scope, stage and native status apply to the original run.")),
      button(record?.loading ? t("Loading…") : t("Load recorded report"), () => ctx.actions.read(name), { disabled: record?.loading }),
      record?.error && note(errorText(record.error), "error"),
      value && [pairs([[t("Status"), badge(value.status)], [t("Stage"), value.stage ?? value.measurement_stage],
        [t("Scope"), typeof value.scope === "string" ? value.scope : JSON.stringify(value.scope)],
        [t("Sign-off"), badge(value.signoff?.status ?? value.sign_off?.status ?? "NOT_RUN")]]), recordedRows(value)]);
  });
}

function recordedRows(value) {
  if (value.measurement_stages) return [pairs(Object.entries(value.acceptance ?? {})),
    ...Object.entries(value.measurement_stages).map(([stage, detail]) => {
      const paths = Object.values(detail.paths ?? {}).flatMap(group => group.selected ?? []);
      return h("details", null, h("summary", null, stage),
        paths.length ? table([t("Class"), t("Start"), t("End"), t("Arrival (ns)"), t("Slack (ns)")], paths.map(path =>
          [path.path_class, path.startpoint, path.endpoint, number(path.data_arrival_ns, 6), number(path.slack_ns, 6)]))
          : badge(detail.status ?? "NOT_RUN"));
    }),
    value.archived_path && h("details", null, h("summary", null, t("Recorded critical path and source associations")),
      pairs([[t("Start"), value.archived_path.startpoint], [t("End"), value.archived_path.endpoint]]),
      code(JSON.stringify(value.archived_path.cells, null, 2)))];
  return table([t("Design"), t("Stage"), t("Status"), t("Cell area (µm²)"), t("Power estimate (W)"), t("Power scope")],
    Object.entries(value.designs ?? {}).flatMap(([design, stages]) => ["mapped", "placement_cts", "post_route"].map(key => {
      const stage = stages[key] ?? {};
      return [design, key, badge(stage.status ?? stage.timing?.status ?? stage.sta?.status ?? "NOT_RUN"),
        number(stage.standard_cell_area_um2 ?? stage.area?.standard_cell_area_um2),
        number(stage.power?.native?.Total?.total, 9), stage.power?.scope ?? "NOT_RUN"];
    })));
}

export function environment(ctx) {
  const record = ctx.remoteData.environment;
  const data = record?.value;
  const hardware = data?.hardware;
  const versions = data?.doctor?.tools ?? ctx.result?.tools?.tools;
  return [panel(t("Host inventory"), button(record?.loading ? t("Loading…") : t("Read host inventory"),
    () => ctx.actions.read("environment"), { disabled: record?.loading }),
    record?.error && note(errorText(record.error), "error"),
    data && pairs([[t("CPU threads"), hardware.logical_cpus], [t("RAM available (MiB)"), Number.isFinite(hardware.available_ram_bytes)
      ? number(hardware.available_ram_bytes / 2 ** 20, 0) : "—"],
    [t("Disk free (GiB)"), Number.isFinite(hardware.free_disk_bytes) ? number(hardware.free_disk_bytes / 2 ** 30, 2) : "—"], [t("Queue capacity"), data.queue_capacity],
      [t("GPU device observation"), badge(hardware.cuda_status)], [t("Inference"), t("See actual model calls in Workflow")]]),
    data?.doctor && pairs([[t("Doctor receipt"), badge(data.doctor.status)], [t("Doctor origin"), t("Operator-registered receipt")]]),
    hardware?.gpus?.length > 0 && table(["GPU", t("Driver"), t("Free VRAM (MiB)"), t("Total VRAM (MiB)")],
      hardware.gpus.map(gpu => [gpu.name, gpu.driver, gpu.free_vram_bytes / 2 ** 20, gpu.total_vram_bytes / 2 ** 20]))),
  panel(t("Tool receipts"), versions ? table([t("Tool"), t("Version")], Object.entries(versions).map(([name, tool]) =>
    [name, tool.version])) : note(t("Select a job with recorded tool evidence. Full environment Doctor is available through the local release CLI.")))];
}
