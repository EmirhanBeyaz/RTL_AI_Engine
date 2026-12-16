import { t } from "./i18n.js";
import { scalar, tone } from "./model.js";
import { timeLabel, valueAt } from "./vcd.js";

export function h(tag, attributes, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attributes ?? {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (["value", "checked", "selected", "disabled"].includes(key)) node[key] = value;
    else node.setAttribute(key, value === true ? "" : String(value));
  }
  for (const child of children.flat(Infinity)) {
    if (child !== null && child !== undefined && child !== false) {
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
  }
  return node;
}

export function button(label, action, { kind = "", disabled = false, title } = {}) {
  return h("button", { type: "button", class: kind, disabled, title, onclick: action }, label);
}

export function link(label, address, className) {
  return h("a", { href: address, class: className }, label);
}

export function badge(value) {
  return h("span", { class: `badge ${tone(value)}` }, value ?? "NOT AVAILABLE");
}

export function panel(title, ...content) {
  return h("section", { class: "panel" }, h("h2", { class: "panel-title" }, title), content);
}

export function pageTitle(title, description, action) {
  return h("header", { class: "page-title" }, h("div", null, h("h1", null, title),
    description && h("p", null, description)), action);
}

export function note(text, level = "") {
  return h("p", { class: `note ${level}`, role: level === "error" ? "alert" : null }, text);
}

export function pairs(entries) {
  return h("dl", { class: "pairs" }, entries.map(([key, value]) =>
    [h("dt", null, key), h("dd", null, value instanceof Node ? value : scalar(value))]));
}

export function table(columns, rows) {
  if (!rows.length) return note(t("No records in the selected run."));
  return h("div", { class: "table-scroll", tabindex: "0", role: "region", "aria-label": columns.join(", ") }, h("table", null,
    h("thead", null, h("tr", null, columns.map(label => h("th", { scope: "col" }, label)))),
    h("tbody", null, rows.map(row => h("tr", null, row.map(value => h("td", null, value ?? "—")))))));
}

export function code(text, diff = false) {
  const limit = 180000;
  const excerpt = text.slice(0, limit);
  return h("div", null, diff ? h("pre", { class: "code", tabindex: "0", "aria-label": t("Unified RTL diff") },
    excerpt.split("\n").map(line => h("span", { class: line.startsWith("+") ? "line-added" :
      line.startsWith("-") ? "line-removed" : line.startsWith("@") ? "line-context" : "" }, line || " ")))
    : h("pre", { class: "code", tabindex: "0" }, excerpt),
  text.length > limit && note(t("Preview limited. Download the complete engine artifact.")));
}

export function waveform(trace) {
  const signalList = trace.signals;
  const range = Math.max(1, trace.end - trace.start);
  const binary = /^([01]+)$/;
  // Show output lanes first when EQY exposes recognizable output names.
  const priority = signal => /__po_.*__(gold|gate)$/.test(signal.name) ? 2 :
    /(?:gate|gold)\.y$|__po_/.test(signal.name) ? 1 : 0;
  const displayOrder = [...signalList].sort((a, b) => priority(b) - priority(a));
  const groupSize = 8;
  let offset = 0, cursor = trace.start, zoom = 1;
  const canvas = h("canvas", { "aria-label": t("Digital waveform plot"), role: "img" });
  const signalTable = h("div", { class: "wave-values" });
  const tick = h("output", { class: "readout" });
  const rangeInput = h("input", { type: "range", "aria-label": t("Trace cursor"),
    min: trace.start, max: trace.end, step: 1, value: cursor,
    oninput: event => { cursor = Number(event.target.value); render(); } });
  const windowInput = h("select", { "aria-label": t("Signal group"), onchange: event => {
    offset = Number(event.target.value); render();
  } }, Array.from({ length: Math.ceil(displayOrder.length / groupSize) }, (_, i) =>
    h("option", { value: i * groupSize }, `Signals ${i * groupSize + 1}–${Math.min((i + 1) * groupSize, displayOrder.length)}`)));

  function windowBounds() {
    const span = Math.max(1, range / zoom);
    const left = Math.min(Math.max(trace.start, cursor - span / 2), Math.max(trace.start, trace.end - span));
    return [left, left + span];
  }

  function render() {
    const visible = displayOrder.slice(offset, offset + groupSize);
    const width = Math.max(340, canvas.parentElement?.clientWidth || 640);
    const height = 34 + visible.length * 30;
    const scale = window.devicePixelRatio || 1;
    canvas.width = width * scale;
    canvas.height = height * scale;
    const ctx = canvas.getContext("2d");
    ctx.scale(scale, scale);
    const [left, right] = windowBounds();
    const labels = Math.min(190, width * 0.38);
    const x = time => (time - left) / (right - left) * (width - labels - 11) + labels;
    ctx.font = "11px monospace";
    ctx.fillStyle = "#0b111a";
    ctx.fillRect(0, 0, width, height);
    const interval = Math.max(1, Math.ceil((right - left) / 4));
    for (let t = Math.ceil(left); t <= Math.min(trace.end, right); t += interval) {
      const px = x(t);
      ctx.fillStyle = "#8fa5ba";
      ctx.textAlign = px > width - 90 ? "right" : "left";
      ctx.fillText(timeLabel(trace, t), px, 15);
      ctx.strokeStyle = "#25364a";
      ctx.beginPath(); ctx.moveTo(px, 22); ctx.lineTo(px, height); ctx.stroke();
    }
    visible.forEach((signal, row) => {
      const y = 28 + row * 30;
      const label = signal.name.split(".").slice(1).join(".").replace(/^\\/, "") || signal.name;
      ctx.textAlign = "left";
      ctx.fillStyle = "#bdcde0";
      ctx.fillText(label.length > 27 ? "…" + label.slice(-26) : label, 8, y + 16, labels - 14);
      const changes = [{ time: left, value: valueAt(signal, left) },
        ...signal.changes.filter(change => change.time > left && change.time <= right)];
      ctx.strokeStyle = "#25364a";
      ctx.beginPath(); ctx.moveTo(0, y + 27); ctx.lineTo(width, y + 27); ctx.stroke();
      changes.forEach(({ time, value }, i) => {
        const a = x(time), b = x(changes[i + 1]?.time ?? right);
        if (b <= a) return;
        ctx.strokeStyle = binary.test(value) ? "#56c7f9" : "#d4a15c";
        ctx.fillStyle = ctx.strokeStyle;
        if (signal.width === 1) {
          const level = value === "1" ? y + 4 : value === "0" ? y + 20 : y + 12;
          ctx.beginPath(); ctx.moveTo(a, level); ctx.lineTo(b, level);
          const following = changes[i + 1]?.value;
          if (following && following !== value) ctx.lineTo(b, following === "1" ? y + 4 : following === "0" ? y + 20 : y + 12);
          ctx.stroke();
          if (value === "x" || value === "z") ctx.fillText(value.toUpperCase(), a + 4, y + 11);
        } else {
          ctx.strokeRect(a + 0.5, y + 4, Math.max(0, b - a - 1), 16);
          if (b - a > 16) ctx.fillText(value, a + 4, y + 16, b - a - 8);
        }
      });
    });
    ctx.strokeStyle = "#c6a9ff";
    ctx.beginPath(); ctx.moveTo(x(cursor), 21); ctx.lineTo(x(cursor), height); ctx.stroke();
    tick.textContent = timeLabel(trace, cursor);
    signalTable.replaceChildren(table([t("Signal"), t("Width"), t("Binary value at cursor")], visible.map(signal =>
      [signal.name, signal.width, valueAt(signal, cursor)])));
  }

  canvas.addEventListener("pointerdown", event => {
    const [left, right] = windowBounds();
    const area = canvas.getBoundingClientRect();
    const labels = Math.min(190, area.width * 0.38);
    const fraction = Math.max(0, Math.min(1, (event.clientX - area.left - labels) / (area.width - labels - 11)));
    cursor = Math.min(trace.end, Math.round(left + (right - left) * fraction));
    rangeInput.value = cursor;
    render();
  });
  const element = h("div", { class: "waveform" },
    h("div", { class: "artifact-toolbar" }, windowInput,
      button(t("Zoom out"), () => { zoom = Math.max(1, zoom / 2); render(); }),
      button(t("Zoom in"), () => { zoom = Math.min(128, zoom * 2); render(); }), tick),
    !trace.timescale && note(t("The trace declares no timescale. The axis uses raw VCD ticks.")),
    h("div", { class: "wave-plot" }, canvas), rangeInput, signalTable);
  queueMicrotask(render);
  return element;
}
