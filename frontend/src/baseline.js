import { badge, button, h, link, note, pairs, panel, table } from "./components.js";
import { errorText, number } from "./model.js";
import { href } from "./navigation.js";
import { t } from "./i18n.js";

export function starterSettings(profile, record) {
  if (!profile?.optimization?.allow_objective_override || record?.status !== "MEASURED") return null;
  const policy = profile.optimization.policy ?? {};
  const area = record.metrics.standard_cell_area_um2;
  const arrival = record.metrics.delay_ns;
  if (!Number.isFinite(area) || !Number.isFinite(arrival) || area < 0 || arrival < 0) return null;
  const timingLimit = policy.constraints?.max_delay_ns ?? record.timing_limits?.max_delay_ns;
  const areaLimit = policy.constraints?.max_area_um2 ?? policy.max_area_um2 ?? Math.ceil(area * 1e6) / 1e6;
  return {
    area: { mode: "area", ...(Number.isFinite(timingLimit) ? { max_delay_ns: String(timingLimit) } : {}) },
    performance: { mode: "performance", pathMetric: "delay_ns", max_area_um2: String(areaLimit) },
  };
}

const active = new Set(["QUEUED", "RUNNING", "CANCELLING"]);
const units = {
  standard_cell_area_um2: ["Cell area (µm²)", 3], delay_ns: ["Data arrival (ns)", 6],
  critical_path_delay_ns: ["Critical path delay (ns)", 6], worst_slack_ns: ["Setup slack (ns)", 6],
  hold_worst_slack_ns: ["Hold slack (ns)", 6],
};

function adviceSettings(advice, reference, actions) {
  const fields = [
    ["mode", "Optimization mode", null, "User objective and timing/area trade-off"],
    ["max_area_um2", "Maximum area (µm²)", "standard_cell_area_um2", advice.choices.area_bound === "measured" ?
      "Reference upper bound" : "Profile upper bound"],
    ["max_delay_ns", "Maximum arrival (ns)", "delay_ns", advice.choices.arrival_bound === "measured" ?
      "Reference upper bound" : "Profile upper bound"],
    ["min_setup_slack_ns", "Minimum setup slack (ns)", "worst_slack_ns", "Unchanged timing floor"],
    ["min_hold_slack_ns", "Minimum hold slack (ns)", "hold_worst_slack_ns", "Unchanged timing floor"],
    ["candidates", "Candidates", null, "Request budget within profile limits"],
    ["eda", "EDA evaluations", null, "Request budget within profile limits"],
  ];
  return h("div", { class: "stack" },
    pairs([[t("Local AI advice"), badge(advice.status)],
      [t("Origin"), t(advice.origin === "MODEL_CHOICE" ? "Model choice" : "Measured fallback")],
      [t("Measurement stage"), t("Mapped, pre-route")], [t("Power (mW)"), badge(advice.power)]]),
    table([t("Parameter"), t("Reference"), t("Suggested value"), t("Basis"), t("Actions")],
      fields.map(([key, label, metric, basis]) => [
        t(label), metric ? number(reference.metrics[metric], 6) : "—", advice.settings[key], t(basis),
        button(t("Apply"), () => actions.applyStarter({ [key]: String(advice.settings[key]) })),
      ])),
    button(t("Apply all suggestions"), () => actions.applyStarter(Object.fromEntries(
      Object.entries(advice.settings).map(([key, value]) => [key, String(value)])))),
    (reference.metrics.worst_slack_ns < 0 || reference.metrics.hold_worst_slack_ns < 0) &&
      note(t("The reference has a timing violation. Its proof and timing constraints remain in force."), "error"));
}

export function baselinePanel(ctx) {
  const { profile, actions } = ctx;
  if (!profile.optimization) return null;
  const entry = ctx.reference[profile.profile_sha256];
  const { value, error, loading, advice } = entry ?? {};
  const job = value?.latest_measurement;
  const measuring = active.has(job?.status) || ctx.jobs.some(row => row.profile_sha256 === profile.profile_sha256 &&
    row.operation === "baseline" && active.has(row.status));
  const measured = value?.status === "MEASURED";
  const starter = starterSettings(profile, value);
  const params = Object.entries(profile.parameters ?? {});
  const limits = value?.timing_limits;
  return h("div", { class: "stack", id: "reference-section" },
    panel(t("Reference defaults"), pairs([
      [t("Profile RTL overrides"), params.length ? h("code", { class: "hash" }, params.map(([k, v]) => `${k}=${v}`).join(" · ")) :
        t("No explicit RTL parameter overrides")],
      ...(value ? [[t("Technology library"), value.technology], [t("Clock period (ns)"), number(value.clock?.period_ns, 3)],
        [t("Clock frequency (MHz)"), number(value.clock?.period_ns > 0 ? 1000 / value.clock.period_ns : null, 3)],
        [t("Clock model"), value.clock?.port ?? t("Virtual clock")],
        [t("Technology corner"), value.pvt && `${value.pvt.voltage_v} V · ${value.pvt.temperature_c} °C`],
        [t("Source files"), value.source_file_count], [t("Default timing ceiling (ns)"), number(limits?.max_delay_ns, 6)],
        [t("Default setup floor (ns)"), number(limits?.min_worst_slack_ns, 6)],
        [t("Default hold floor (ns)"), number(limits?.min_hold_slack_ns, 6)]] : []),
    ])),
    panel(t("Reference measurement"),
      error && note(error.code === "BASELINE_UNAVAILABLE" ? t("Reference is unavailable. Reload the project profile.") : errorText(error), "error"),
      measuring ? note(t("Reference measurement is active.")) : loading && !value ? note(t("Reading reference evidence…")) :
        !measured && note(t("No verified reference measurement is available for this source and configuration.")),
      measured && pairs([
        ...Object.entries(units).map(([key, [label, precision]]) => [t(label), number(value.metrics[key], precision)]),
        ["WNS (ns)", number(value.timing_diagnostics?.wns_ns, 6)], ["TNS (ns)", number(value.timing_diagnostics?.tns_ns, 6)],
        [t("Mapped cells"), value.mapped_cells], [t("I/O ports"), value.ports], [t("Power (mW)"), t("Power not measured")],
        [t("Measurement stage"), t("Mapped, pre-route")], [t("Run"), h("code", { class: "hash" }, value.job_id)],
      ]),
      job && !active.has(job.status) && job.status !== "COMPLETED" && h("div", { class: "actions" },
        badge(job.status), link(t("Job details"), href("jobs", job.id), "button")),
      h("div", { class: "actions" },
        button(t(measured ? "Measure reference again" : "Measure reference"), actions.measureBaseline,
          { disabled: measuring || ctx.submitBusy || (loading && !value) }),
        measured && link(t("Open reference evidence"), href("evidence", value.job_id), "button"))),
    starter && panel(t("Starting-point suggestions"),
      note(t("Rules based on the measured reference and fixed profile limits. Check the draft before starting optimization.")),
      pairs([[t("Area"), `${t("Default timing ceiling (ns)")} ${starter.area.max_delay_ns ?? "—"}`],
        [t("Performance"), `${t("Maximum area (µm²)")} ${starter.performance.max_area_um2}`]]),
      h("div", { class: "actions" },
        button(t("Use Area starting point"), () => actions.applyStarter(starter.area)),
        button(t("Use Performance starting point"), () => actions.applyStarter(starter.performance))),
      (value.local_advice || ctx.desktop) ? h("div", { class: "stack" },
        pairs([[t("Model / Provider"), value.advice_model ?? "—"]]),
        button(t("Ask local AI"), actions.askBaseline, { disabled: advice?.loading }),
        advice?.loading && note(t("Loading…")), advice?.error && note(errorText(advice.error), "error"),
        advice?.value && (advice.value.settings ? adviceSettings(advice.value, value, actions) :
          advice.value.status === "PASS" && starter[advice.value.objective] ?
          h("div", { class: "stack" }, pairs([[t("Local AI advice"), t(advice.value.objective === "area" ? "Area" : "Performance")],
            [t("Model / Provider"), advice.value.model]]),
          button(t("Apply AI suggestion"), () => actions.applyStarter(starter[advice.value.objective]))) :
          h("div", { class: "actions" }, badge(advice.value.status), t("Use one of the measured starting points above."))),
        note(t("Model advice is advisory. Only the engine can verify improvement."))) :
        note(t("This profile has no local analysis route. The measured suggestions above are available without a model."))),
  );
}
