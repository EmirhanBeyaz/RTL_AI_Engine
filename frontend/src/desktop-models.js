import { badge, button, h, note, panel, table } from "./components.js";
import { t } from "./i18n.js";
import { errorText } from "./model.js";

const roles = [
  ["generate", "Generator"], ["review", "Reviewer"], ["repair", "Repairer"], ["analysis", "Analyzer"],
  ["ranking", "Ranker"], ["explanation", "Reporter"], ["cex_analysis", "Counterexample analysis"],
];

function field(label, id, value, oninput, type = "text") {
  return h("label", null, t(label), h("input", { id, type, value: value ?? "", oninput: event => oninput(event.target.value) }));
}

function select(label, id, value, choices, onchange) {
  return h("label", null, t(label), h("select", { id, onchange: event => onchange(event.target.value) },
    choices.map(([key, name]) => h("option", { value: key, selected: (value ?? "") === key }, t(name)))));
}

function modelForm(ctx, loading) {
  const value = ctx.modelDraft;
  const set = (key, input, redraw = false) => {
    value[key] = input;
    ctx.actions.desktopDraft("model", value, redraw);
  };
  const item = (label, key, type) => field(label, `local-model-${key}`, value[key], data => set(key, data), type);
  const adapter = value.adapter ?? "managed";
  const device = value.device ?? "cpu";
  const save = () => {
    const settings = { model: value.model, adapter, context_tokens: Number(value.context_tokens || 4096) };
    if (adapter === "managed") {
      Object.assign(settings, { device, gguf: value.gguf, threads: Number(value.threads || 4) });
      for (const key of ["gpu_layers", "max_ram_bytes", "max_vram_bytes"]) {
        if (value[key]) settings[key] = Number(value[key]);
      }
    } else settings.port = Number(value.port || 8080);
    ctx.actions.desktopModels({ kind: "model", id: value.id, settings });
  };
  return h("form", { class: "run-form", onsubmit: event => { event.preventDefault(); save(); } },
    h("div", { class: "form-fields" }, item("Setting ID", "id"), item("Model identity", "model"),
      select("Provider", "local-model-adapter", adapter, [["managed", "Managed llama.cpp"], ["loopback", "Loopback chat completions"]],
        data => set("adapter", data, true)),
      item("Context tokens", "context_tokens", "number"),
      adapter === "managed" ? [
        item("GGUF path under .tools", "gguf"),
        select("Device", "local-model-device", device, [["cpu", "CPU"], ["gpu", "CUDA"]], data => set("device", data, true)),
        item("CPU threads", "threads", "number"), item("RAM limit (bytes)", "max_ram_bytes", "number"),
        device === "gpu" && [item("VRAM limit (bytes)", "max_vram_bytes", "number"), item("GPU layers", "gpu_layers", "number")],
      ] : item("Loopback port", "port", "number")),
    h("button", { type: "submit", class: "primary", disabled: loading }, t("Save model")));
}

function workflowForm(ctx, data) {
  const value = ctx.workflowDraft;
  const set = (key, input) => {
    value[key] = input;
    ctx.actions.desktopDraft("workflow", value);
  };
  const choices = [["", "Unassigned"], ...data.models.map(row => [row.id, row.id])];
  const budgets = value.budget ?? {};
  const save = () => {
    const assignments = Object.fromEntries(Object.entries(value.roles ?? {}).filter(([, model]) => model));
    const budget = Object.fromEntries(Object.entries(budgets).filter(([, n]) => n !== "").map(([key, n]) => [key, Number(n)]));
    ctx.actions.desktopModels({ kind: "workflow", id: value.id, settings: {
      roles: assignments, fallback: value.fallback || null, native_fallback: Boolean(value.native_fallback), budget,
    } });
  };
  return h("form", { class: "run-form", onsubmit: event => { event.preventDefault(); save(); } },
    h("div", { class: "form-fields" },
      field("Workflow ID", "local-workflow-id", value.id, data => set("id", data)),
      roles.map(([role, name]) => select(name, `local-role-${role}`, value.roles?.[role], choices,
        model => set("roles", { ...value.roles, [role]: model }))),
      select("GPU failure CPU fallback", "local-workflow-fallback", value.fallback,
        choices.filter(([id]) => !id || data.models.some(model => model.id === id && model.device === "cpu")), model => set("fallback", model)),
      [["calls", "Model calls"], ["input_tokens", "Input token budget"], ["output_tokens", "Output token budget"],
        ["completion_tokens", "Completion token limit"], ["call_seconds", "Call timeout (s)"],
        ["total_seconds", "Total model time (s)"], ["max_ram_bytes", "RAM limit (bytes)"], ["max_vram_bytes", "VRAM limit (bytes)"]]
        .map(([key, label]) => field(label, `local-budget-${key}`, budgets[key],
          data => set("budget", { ...value.budget, [key]: data }), "number"))),
    h("label", { class: "checkbox" }, h("input", { id: "local-native-fallback", type: "checkbox", checked: value.native_fallback,
      onchange: event => set("native_fallback", event.target.checked) }), t("Allow native fallback")),
    h("button", { type: "submit", class: "primary" }, t("Save workflow")));
}

export function desktopModelManager(ctx) {
  if (!ctx.desktop) return null;
  const entry = ctx.remoteData["desktop-models"];
  const { value, loading, error } = entry ?? {};
  const load = () => ctx.actions.desktopModels();
  const erase = (kind, id) => ctx.actions.desktopModels({ kind, id, settings: null });
  return panel(t("Local desktop models"),
    button(loading ? t("Loading…") : t("Load desktop models"), load, { disabled: loading }),
    error && note(errorText(error), "error"),
    value && [
      table([t("Setting ID"), t("Model / Provider"), t("Device"), t("Actions")], value.models.map(model => {
        const probe = ctx.remoteData[`desktop-probe:${model.id}`];
        return [model.id, `${model.model} · ${model.adapter}`, model.device ?? "LOCAL",
          h("div", { class: "actions" },
            button(t("Check availability"), () => ctx.actions.desktopProbe(model.id, false), { disabled: probe?.loading }),
            button(t("Test inference"), () => ctx.actions.desktopProbe(model.id, true), { disabled: probe?.loading }),
            probe?.loading && t("Loading…"), probe?.value && badge(probe.value.status),
            probe?.value?.result?.summary && note(probe.value.result.summary),
            probe?.value?.calls?.map(call => h("span", null,
              [call.provider_id, call.status, Number.isFinite(call.duration_seconds) && `${call.duration_seconds} s`,
                Number.isInteger(call.output_tokens) && `${call.output_tokens} tokens`,
                call.resources?.native_offload && `${call.resources.native_offload.offloaded_layers}/${call.resources.native_offload.total_layers} ${t("GPU layers")}`,
                Number.isFinite(call.resources?.observed_peak_vram_bytes) &&
                  `${Math.round(call.resources.observed_peak_vram_bytes / 2 ** 20)} MiB VRAM`,
                call.resources?.vram_release_observed && t("Process VRAM released")].filter(Boolean).join(" · "))),
            probe?.error && note(errorText(probe.error), "error"),
            !model.built_in && button(t("Edit"), () => ctx.actions.desktopDraft("model", model, true)),
            !model.built_in && button(t("Remove"), () => erase("model", model.id)))];
      })),
      note(t("Registers installed runtimes and GGUF files. No download is started.")), modelForm(ctx, loading),
      h("h3", null, t("Saved workflows")),
      table([t("Workflow ID"), t("Execution mode"), t("Role"), t("Actions")], value.workflows.map(workflow => [
        workflow.id, workflow.orchestration?.mode, workflow.orchestration?.task_order?.join(" · "),
        workflow.id !== "local_cpu" && h("div", { class: "actions" },
          button(t("Edit"), () => ctx.actions.desktopDraft("workflow", { id: workflow.id, ...value.assignments[workflow.id] }, true)),
          button(t("Remove"), () => erase("workflow", workflow.id))),
      ])), workflowForm(ctx, value),
      note(t("Outside providers remain operator-configured. These settings use only local models.")),
    ]);
}
