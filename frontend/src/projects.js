import { badge, button, h, link, note, pairs, panel, table } from "./components.js";
import { href } from "./navigation.js";
import { errorText, number } from "./model.js";

const FILE_LIMIT = 256 * 1024;
const SOURCE_LIMIT = 2 * 1024 * 1024;

function encoded(bytes) {
  const chunks = [];
  for (let offset = 0; offset < bytes.length; offset += 8192) {
    chunks.push(String.fromCharCode(...bytes.subarray(offset, offset + 8192)));
  }
  return btoa(chunks.join(""));
}

export async function importPayload(draft) {
  const files = draft.files ?? [];
  const archive = files.length === 1 && /\.zip$/i.test(files[0].name);
  if (!files.length || files.length > 48 || files.some(file => !file.size || file.size > (archive ? SOURCE_LIMIT : FILE_LIMIT)) ||
      files.reduce((size, file) => size + file.size, 0) > SOURCE_LIMIT) {
    throw new Error("Choose up to 48 sources, 256 KiB each and 2 MiB total, or one ZIP up to 2 MiB.");
  }
  if (!archive && files.some(file => !/\.(?:v|sv|vh|svh)$/i.test(file.name))) {
    throw new Error("Choose Verilog/SystemVerilog files or a single ZIP.");
  }
  const list = value => (value ?? "").split(/[,\n]/).map(item => item.trim()).filter(Boolean);
  const readMap = (key, label) => {
    if (!draft[key]?.trim()) return {};
    try {
      const value = JSON.parse(draft[key]);
      if (value && typeof value === "object" && !Array.isArray(value)) return value;
    } catch { /* The same field error covers malformed JSON and non-maps. */ }
    throw new Error(`${label} must be a JSON object.`);
  };
  const body = { name: draft.name?.trim(), top: draft.top?.trim(), include_dirs: list(draft.includes),
    defines: readMap("defines", "Defines"), parameters: readMap("parameters", "Parameters") };
  if (draft.target?.trim()) body.target = draft.target.trim();
  if (list(draft.order).length) body.order = list(draft.order);
  const encodeFile = async file => encoded(new Uint8Array(await file.arrayBuffer()));
  if (archive) body.archive = await encodeFile(files[0]);
  else body.files = await Promise.all(files.map(async file => ({ path: file.name, data: await encodeFile(file) })));
  return body;
}

function resource(ctx, key, label, body) {
  const data = ctx.remoteData[key];
  return [button(data?.loading ? "Loading…" : label, () => ctx.actions.read(key), { disabled: data?.loading }),
    data?.error && note(errorText(data.error), "error"),
    data?.value && body(data.value)];
}

export function projectImport(ctx) {
  const draft = ctx.importDraft;
  const status = ctx.importState;
  const text = (key, label, attrs = {}, kind = "input") => h("label", null, label,
    h(kind, { id: `import-${key}`, value: draft[key] ?? "", ...attrs,
      oninput: event => ctx.actions.importField(key, event.target.value) }));
  const open = (row, operation) => ctx.actions.openProject(row.id, operation);
  const projectRows = rows => table(["Project / Revision", "Top / Target", "State", "Actions"], rows.map(row => [
    h("div", { class: "job-label" }, row.configuration?.name ?? row.id,
      h("code", { class: "hash" }, row.revision_sha256 ?? row.id)),
    row.configuration && [row.configuration.top, row.configuration.target].join(" · "), badge(row.status),
    row.status === "REGISTERED" ? h("div", { class: "actions" },
      button("Inspect design", () => open(row, "inspect")),
      button("Optimize project", () => open(row, "optimize"))) : row.error]));
  return [panel("Import a local RTL project",
    note("Use loose Verilog/SystemVerilog files or a ZIP to preserve subdirectories. The engine seals each source and the compile configuration as a revision."),
    h("form", { class: "run-form", onsubmit: event => { event.preventDefault(); ctx.actions.importProject(); } },
      h("div", { class: "form-fields" },
        text("name", "Project name", { type: "text", required: true, maxlength: 72 }),
        text("top", "Top module", { type: "text", required: true, maxlength: 80 })),
      h("label", null, "RTL files or ZIP", h("input", { id: "import-files", type: "file", multiple: true,
        accept: ".v,.sv,.vh,.svh,.zip", onchange: event => ctx.actions.importField("files", [...event.target.files], true) })),
      note(draft.files?.length ? draft.files.map(file => file.name).join(" · ") :
        "48 files maximum, 256 KiB per source, 2 MiB expanded total."),
      h("details", { open: draft.advanced || null, ontoggle: event => ctx.actions.importField("advanced", event.target.open) },
        h("summary", null, "Compile configuration"),
        h("div", { class: "form-fields import-config" },
          text("target", "Optimization target", { type: "text", placeholder: "rtl/top.sv" }),
          text("includes", "Include directories", { type: "text", placeholder: "include, rtl" }),
          text("order", "Source order (one path per line)", { rows: 3, placeholder: "Defaults to path order" }, "textarea"),
          h("div", { class: "import-config" },
            text("defines", "Defines (JSON)", { type: "text", placeholder: '{"FEATURE":1}' }),
            text("parameters", "Top parameters (JSON)", { type: "text", placeholder: '{"WIDTH":8}' })))),
      note("Native optimization is limited to supported combinational regions. Run Inspect Design to check elaboration and hierarchy."),
      h("div", { class: "submit-row" }, h("button", { type: "submit", class: "primary", disabled: status?.busy },
        status?.busy ? "Registering…" : "Register project"))),
    status?.error && note(status.error.local ? status.error.message :
      [errorText(status.error), status.error.detail].filter(Boolean).join(" · "), "error"),
    status?.project && h("div", { role: "status" }, pairs([["Registration", badge(status.project.status)],
      ["Elaboration", badge(status.project.validation)]]), projectRows([status.project]))),
  panel("Saved project revisions", resource(ctx, "projects", "Load saved projects", data =>
    data.projects.length ? projectRows(data.projects) : note("No user RTL projects have been registered.")))];
}

export function algorithmRegistry(ctx) {
  return panel("Typed transformation catalog", resource(ctx, "algorithms", "Load transformation catalog", data => [
    pairs([["RTL semantics", data.scope], ["Research method", badge(data.research_method)],
      ["Acceptance gates", data.qualification.join(" → ")]]),
    table(["Transformation", "Applicability", "Availability"], data.families.map(item =>
      [item.id, item.applicability, badge(item.status)])),
    table(["Profile", "Generator", "Location", "Other configured roles"], data.providers.map(item => [
      item.profile, item.roles.generate?.provider, item.roles.generate?.location ?? item.mode,
      Object.keys(item.roles).filter(role => role !== "generate").join(" · ") || "—",
    ])),
  ]));
}

export function researchLab(ctx) {
  return panel("Published experiment evidence", resource(ctx, "research-evidence", "Load historical evidence", data => [
    pairs([["Origin", "Historical published receipt"], ["Recorded", data.record.recorded_date],
      ["Receipt SHA-256", h("code", { class: "hash" }, data.sha256)],
      ["Metadata discrepancies", data.record.regression?.historical_metadata_mismatches]]),
    table(["Experiment / Native SHA-256", "Outcome", "Mapped reference area (µm²)", "Mapped reference arrival (ns)"],
      (data.record.runs ?? []).map(row => [h("div", { class: "job-label" }, row.label, row.run_id,
        h("code", { class: "hash" }, row.native_result_sha256)), badge(row.status),
        number(row.reference_metrics?.standard_cell_area_um2), number(row.reference_metrics?.delay_ns, 6)])),
    h("details", null, h("summary", null, "View receipt metrics and acceptance records"),
      h("pre", { class: "code", tabindex: "0", "aria-label": "Historical experiment receipt" }, JSON.stringify(data.record, null, 2))),
    link("Browse current engine jobs", href("history"), "button"),
    note("This workspace displays recorded experiments. Research execution is unavailable until a method is selected."),
  ]));
}
