import { t } from "./i18n.js";
import { badge, button, h, link, note, pairs, panel, table } from "./components.js";
import { href } from "./navigation.js";
import { errorText, number } from "./model.js";

function encoded(bytes) {
  const chunks = [];
  for (let offset = 0; offset < bytes.length; offset += 8192) {
    chunks.push(String.fromCharCode(...bytes.subarray(offset, offset + 8192)));
  }
  return btoa(chunks.join(""));
}

export async function importPayload(draft, limits) {
  const files = draft.files ?? [];
  const archive = files.length === 1 && /\.zip$/i.test(files[0].name);
  if (!files.length || files.length > limits.files ||
      files.some(file => !file.size || file.size > (archive ? limits.source_bytes : limits.file_bytes)) ||
      files.reduce((size, file) => size + file.size, 0) > limits.source_bytes) {
    throw new Error(`${t("Import size limit")}: ${limits.files} · ${limits.file_bytes} B · ${limits.source_bytes} B`);
  }
  if (!archive && files.some(file => !/\.(?:v|sv|vh|svh)$/i.test(file.name))) {
    throw new Error(t("Choose Verilog/SystemVerilog files or a single ZIP."));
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
    defines: readMap("defines", t("Defines")), parameters: readMap("parameters", t("Parameters")) };
  if (draft.inspectOnly) body.inspect_only = true;
  if (draft.target?.trim()) body.target = draft.target.trim();
  if (list(draft.order).length) body.order = list(draft.order);
  const encodeFile = async file => encoded(new Uint8Array(await file.arrayBuffer()));
  if (archive) body.archive = await encodeFile(files[0]);
  else body.files = await Promise.all(files.map(async file => ({ path: file.name, data: await encodeFile(file) })));
  return body;
}

function resource(ctx, key, label, body) {
  const data = ctx.remoteData[key];
  return [button(data?.loading ? t("Loading…") : label, () => ctx.actions.read(key), { disabled: data?.loading }),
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
  const projectRows = rows => table([t("Project / Revision"), t("Top / Target"), t("State"), t("Actions")], rows.map(row => [
    h("div", { class: "job-label" }, row.configuration?.name ?? row.id,
      h("code", { class: "hash" }, row.revision_sha256 ?? row.id)),
    row.configuration && [row.configuration.top, row.configuration.target].join(" · "), badge(row.status),
    row.status === "REGISTERED" ? h("div", { class: "actions" },
      button(t("Inspect design"), () => open(row, "inspect")),
      !row.configuration?.inspect_only && button(t("Optimize project"), () => open(row, "optimize"))) : row.error]));
  const discovery = status?.discovery;
  return [panel(t("Import a local RTL project"),
    note(t("Use loose Verilog/SystemVerilog files or a ZIP to preserve subdirectories. The engine seals each source and the compile configuration as a revision.")),
    h("form", { class: "run-form", onsubmit: event => { event.preventDefault(); ctx.actions.importProject(); } },
      h("div", { class: "form-fields" },
        text("name", t("Project name"), { type: "text", required: true, maxlength: 72 }),
        text("top", t("Top module"), { type: "text", maxlength: 80, list: "import-top-candidates" }),
        h("datalist", { id: "import-top-candidates" }, (discovery?.top_candidates ?? [])
          .map(row => h("option", { value: row.name }, row.file)))),
      h("label", null, t("RTL files or ZIP"), h("input", { id: "import-files", type: "file", multiple: true,
        accept: ".v,.sv,.vh,.svh,.zip", onchange: event => ctx.actions.importField("files", [...event.target.files], true) })),
      draft.files?.length && note(draft.files.map(file => file.name).join(" · ")),
      h("label", { class: "checkbox" }, h("input", { id: "import-inspection", type: "checkbox", checked: draft.inspectOnly,
        onchange: event => ctx.actions.importField("inspectOnly", event.target.checked) }), t("Inspect only")),
      h("details", { open: draft.advanced || null, ontoggle: event => ctx.actions.importField("advanced", event.target.open) },
        h("summary", null, t("Compile configuration")),
        h("div", { class: "form-fields import-config" },
          text("target", t("Optimization target"), { type: "text", placeholder: "rtl/top.sv" }),
          text("includes", t("Include directories"), { type: "text", placeholder: "include, rtl" }),
          text("order", t("Source order (one path per line)"), { rows: 3, placeholder: t("Automatically order package dependencies") }, "textarea"),
          h("div", { class: "import-config" },
            text("defines", t("Defines (JSON)"), { type: "text", placeholder: '{"FEATURE":1}' }),
            text("parameters", t("Top parameters (JSON)"), { type: "text", placeholder: '{"WIDTH":8}' })))),
      note(t("Native optimization is limited to supported combinational regions. Run Inspect Design to check elaboration and hierarchy.")),
      h("div", { class: "submit-row" },
        button(t("Discover source files and tops"), ctx.actions.discoverProject, { disabled: status?.busy }),
        h("button", { type: "submit", class: "primary", disabled: status?.busy },
        status?.busy ? t("Registering…") : t("Register project")))),
    status?.error && note(status.error.local ? status.error.message :
      [errorText(status.error), status.error.detail].filter(Boolean).join(" · "), "error"),
    discovery && pairs([[t("Detected top candidates"), discovery.top_candidates.map(row =>
      button(row.name, () => ctx.actions.importField("top", row.name, true)))],
      [t("Source files"), discovery.source_files], [t("License files"), discovery.license_files?.join(" · ")],
      [t("Elaboration"), badge("NOT_RUN")]]),
    status?.project && h("div", { role: "status" }, pairs([[t("Registration"), badge(status.project.status)],
      [t("Elaboration"), badge(status.project.validation)]]), projectRows([status.project]))),
  panel(t("Saved project revisions"), resource(ctx, "projects", t("Load saved projects"), data =>
    data.projects.length ? projectRows(data.projects) : note(t("No user RTL projects have been registered."))))];
}

export function algorithmRegistry(ctx) {
  return panel(t("Typed transformation catalog"), resource(ctx, "algorithms", t("Load transformation catalog"), data => [
    pairs([[t("RTL semantics"), data.scope], [t("Research method"), badge(data.research_method)],
      [t("Acceptance gates"), data.qualification.join(" → ")]]),
    table([t("Transformation"), t("Applicability"), t("Availability")], data.families.map(item =>
      [item.id, item.applicability, badge(item.status)])),
    table([t("Profile"), t("Generator"), t("Location"), t("Other configured roles")], data.providers.map(item => [
      item.profile, item.roles.generate?.provider, item.roles.generate?.location ?? item.mode,
      Object.keys(item.roles).filter(role => role !== "generate").join(" · ") || "—",
    ])),
  ]));
}

export function researchLab(ctx) {
  return panel(t("Published experiment evidence"), resource(ctx, "research-evidence", t("Load historical evidence"), data => [
    pairs([[t("Origin"), t("Historical published receipt")], [t("Recorded"), data.record.recorded_date],
      [t("Receipt SHA-256"), h("code", { class: "hash" }, data.sha256)],
      [t("Metadata discrepancies"), data.record.regression?.historical_metadata_mismatches]]),
    table([t("Experiment / Native SHA-256"), t("Outcome"), t("Mapped reference area (µm²)"), t("Mapped reference arrival (ns)")],
      (data.record.runs ?? []).map(row => [h("div", { class: "job-label" }, row.label, row.run_id,
        h("code", { class: "hash" }, row.native_result_sha256)), badge(row.status),
        number(row.reference_metrics?.standard_cell_area_um2), number(row.reference_metrics?.delay_ns, 6)])),
    h("details", null, h("summary", null, t("View receipt metrics and acceptance records")),
      h("pre", { class: "code", tabindex: "0", "aria-label": t("Historical experiment receipt") }, JSON.stringify(data.record, null, 2))),
    link(t("Browse current engine jobs"), href("history"), "button"),
    note(t("This workspace displays recorded experiments. Research execution is unavailable until a method is selected.")),
  ]));
}
