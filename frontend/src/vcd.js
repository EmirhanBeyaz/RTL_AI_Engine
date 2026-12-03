/** Read digital VCD (including Yosys traces without a timescale). */
export function parseVcd(source) {
  if (source.length > 16 * 1024 * 1024) throw new Error("VCD exceeds the viewer size limit.");
  const tokens = source.matchAll(/\S+/g);
  const next = () => tokens.next().value?.[0];
  const scopes = [];
  const signals = [];
  const byCode = new Map();
  let timescale = null;
  let defined = false;
  let time = 0;
  let count = 0;
  let firstTimestamp = null;

  function directive() {
    const parts = [];
    for (let token; (token = next()) !== undefined;) {
      if (token === "$end") return parts;
      if (parts.length >= 10000) throw new Error("VCD directive is too large.");
      parts.push(token);
    }
    throw new Error("Unterminated VCD directive.");
  }

  for (let token; (token = next()) !== undefined;) {
    if (!defined) {
      if (!token.startsWith("$")) throw new Error("Invalid VCD header.");
      const values = directive();
      if (token === "$scope") {
        if (values.length !== 2) throw new Error("Invalid VCD scope.");
        scopes.push(values[1]);
      } else if (token === "$upscope") {
        if (!scopes.length) throw new Error("Unbalanced VCD scope.");
        scopes.pop();
      } else if (token === "$timescale") {
        const match = /^(1|10|100)(s|ms|us|ns|ps|fs)$/.exec(values.join(""));
        if (!match || timescale) throw new Error("Invalid VCD timescale.");
        timescale = { magnitude: Number(match[1]), unit: match[2] };
      } else if (token === "$var") {
        const [kind, widthText, code, reference, range] = values;
        const width = Number(widthText);
        if (!reference || !code || !Number.isInteger(width) || width < 1 || width > 16384 || signals.length >= 10000 ||
            ["real", "realtime", "event", "string"].includes(kind)) throw new Error("Unsupported VCD signal declaration.");
        const existing = byCode.get(code);
        if (existing && existing.width !== width) throw new Error("Inconsistent VCD alias width.");
        const changes = existing?.changes ?? [];
        const signal = { name: [...scopes, reference].join("."), range: range || null, width, changes };
        if (!existing) byCode.set(code, signal);
        signals.push(signal);
      } else if (token === "$enddefinitions") {
        if (scopes.length) throw new Error("Unbalanced VCD header.");
        defined = true;
      }
      continue;
    }
    if (/^#\d+$/.test(token)) {
      const stamp = Number(token.slice(1));
      if (!Number.isSafeInteger(stamp) || stamp < time) throw new Error("Invalid VCD timestamp.");
      time = stamp;
      firstTimestamp ??= time;
      continue;
    }
    if (["$dumpvars", "$dumpall", "$dumpon", "$dumpoff", "$end"].includes(token)) continue;
    if (token === "$comment") {
      directive();
      continue;
    }

    const vector = /^[bB]([01xz]+)$/i.exec(token);
    const digital = /^([01xz])(.+)$/i.exec(token);
    const value = (vector?.[1] ?? digital?.[1])?.toLowerCase();
    const signal = byCode.get(vector ? next() : digital?.[2]);
    if (!value || !signal || value.length > signal.width || (!vector && signal.width !== 1)) {
      throw new Error("Unsupported or invalid VCD value.");
    }
    if (++count > 200000) throw new Error("Trace exceeds the digital event limit.");
    const padded = value.padStart(signal.width, /[xz]/.test(value[0]) ? value[0] : "0");
    const previous = signal.changes.at(-1);
    if (previous?.time === time) previous.value = padded;
    else if (previous?.value !== padded) signal.changes.push({ time, value: padded });
  }
  if (!defined || !signals.length || !count) throw new Error("VCD contains no readable digital changes.");
  const start = signals.some(signal => signal.changes[0]?.time === 0) ? 0 : firstTimestamp ?? 0;
  return { signals, timescale, start, end: time };
}

export function valueAt(signal, time) {
  let low = 0, high = signal.changes.length;
  while (low < high) {
    const middle = (low + high) >>> 1;
    if (signal.changes[middle].time <= time) low = middle + 1;
    else high = middle;
  }
  return signal.changes[low - 1]?.value ?? "x".repeat(signal.width);
}

export function timeLabel(trace, tick) {
  if (!trace.timescale) return `${tick} ${tick === 1 ? "tick" : "ticks"}`;
  const { magnitude, unit } = trace.timescale;
  const value = BigInt(tick) * BigInt(magnitude);
  return `${value} ${unit}`;
}
