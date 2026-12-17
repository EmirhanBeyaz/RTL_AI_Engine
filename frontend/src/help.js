import { button, h, note, panel, table } from "./components.js";
import { t } from "./i18n.js";

const topics = [
  ["First time here", "RTL is the source description of a circuit. Start with a prepared block and compare the original circuit with a proposed change.", "launcher", "Project Launcher"],
  ["Run your first experiment", "The 4-bit ALU is a small calculation block. Prepare an area experiment, review the settings and start it. Open Area & Timing to compare the two circuits.", "demo", "Academic Demo"],
  ["Use a local AI model", "Load the installed models, check availability, then run a real inference test. Save a workflow with at least a generator. Select that workflow in the Optimization Studio.", "models", "AI Model Manager"],
  ["Import a processor", "Choose a ZIP with Verilog or SystemVerilog. Discover the modules, choose the top and enable Inspect only for a processor. Run Inspect Design to create the hierarchy.", "import", "Project Import Wizard"],
  ["Choose optimization goals", "Measure the reference before setting limits. Choose the value to improve and any limits the new circuit must satisfy. Applying a suggestion fills the form.", "studio", "Optimization Studio"],
  ["Read your results", "Open Formal Verification for behavior and Area & Timing for measurements. A passed proof allows comparison. A smaller area or earlier data arrival can still involve a trade-off.", "formal", "Formal Verification"],
  ["Recover from an error", "Open the job for its exact result. Check Environment for missing tools and free disk. A stopped proof has no equivalence verdict. On an idle desktop, Restart engine reconnects the local service.", "jobs", "Job Monitor"],
];

const statuses = [
  ["NOT_LOADED", "The model is configured and has yet to be loaded."],
  ["ABSTAIN", "The model completed its call without making a proposal."],
  ["INVALID_RESPONSE", "The model output did not fit the required response format."],
  ["PASS", "The indicated check passed within its stated scope."],
  ["NO_IMPROVEMENT", "No accepted candidate improved the selected goal. The reference was kept."],
  ["FAIL", "Read the failed check. For an equivalence failure, open the counterexample to see which inputs produce different outputs."],
  ["UNKNOWN", "The tool did not decide whether the two circuits agree."],
  ["TIMEOUT", "The operation stopped at its time limit."],
  ["NOT_EVALUABLE", "The measurement required to evaluate that objective is unavailable."],
  ["ERROR", "A tool, setup or input error prevented completion."],
];

const terms = [
  ["Reference", "The original circuit used for the comparison."],
  ["Candidate", "A proposed change to the circuit."],
  ["Synthesis", "Turning the circuit description into a network of logic cells."],
  ["Cell area (µm²)", "The sum of the mapped cell areas in the chosen library."],
  ["Data arrival (ns)", "The measured arrival time of the signal under the configured timing conditions."],
  ["Formal equivalence", "A mathematical check that the two circuit descriptions behave the same within the proof scope."],
  ["Counterexample", "Inputs that reveal a difference between the original and changed circuit."],
  ["PPA", "Power, performance and area. Check which quantities were actually measured."],
];

export const fieldHelp = {
  workflow: "A saved assignment of local models to tasks. Leave the profile default for the prepared ALU experiment.",
  mode: "Choose what to improve. Area minimizes mapped cell area. Performance can target earlier data arrival.",
  pathMetric: "Choose which timing quantity to compare. Earlier arrival and larger setup or hold margins are different goals.",
  max_area_um2: "The largest allowed mapped cell area, in square micrometres.",
  max_delay_ns: "The latest allowed signal arrival, in nanoseconds, under the same timing conditions.",
  min_setup_slack_ns: "The minimum time margin before the receiving clock edge. A negative value indicates a setup violation.",
  min_hold_slack_ns: "The minimum time margin after the receiving clock edge. A negative value indicates a hold violation.",
  max_power_mw: "A power limit requires a comparable activity-based power measurement.",
  candidates: "The maximum number of alternatives the engine may try.",
  eda: "The number of alternatives that may consume a real verification and measurement run.",
};

export function helpGuide(ctx) {
  const { actions } = ctx;
  return h("div", { class: "stack help-guide" },
    h("header", { class: "page-title" },
      h("h1", { id: "help-title", tabindex: "-1" }, t("Help and user guide")),
      h("button", { id: "close-help", type: "button", onclick: () => actions.help(false) }, t("Close help"))),
    h("div", { class: "help-topics" }, topics.map(([title, content, route, label]) =>
      panel(t(title), note(t(content)), button(t(label), () => actions.go(route)),
        route === "formal" && button(t("Area & Timing"), () => actions.go("metrics")),
        route === "jobs" && button(t("Environment"), () => actions.go("environment"))))),
    panel(t("Status meanings"), table([t("Status"), t("What it means")], statuses.map(([key, text]) =>
      [h("code", null, key), t(text)]))),
    panel(t("Technical terms"), table([t("Term"), t("What it means")], terms.map(([key, text]) => [t(key), t(text)]))));
}

export function welcomeGuide(ctx) {
  return h("section", { class: "panel welcome-guide", "aria-labelledby": "welcome-title" },
    h("h2", { id: "welcome-title", class: "panel-title" }, t("Welcome to RTL AI Engine")),
    note(t("Try a prepared circuit first. Help is always available in the top bar.")),
    h("div", { class: "actions" }, button(t("Open beginner guide"), () => ctx.actions.help(true), { kind: "primary" }),
      button(t("Dismiss introduction"), ctx.actions.dismissWelcome)));
}
