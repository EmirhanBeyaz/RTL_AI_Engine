import { ApiError, createApi } from "./api.js";
import { badge, button, h, link } from "./components.js";
import { live, pickedTrial } from "./model.js";
import { groups, href, parseRoute } from "./navigation.js";
import { inspector, workspace } from "./views.js";

const els = Object.fromEntries(["topbar", "layout", "navigation", "workspace", "inspector", "statusbar", "announcement"]
  .map(name => [name, document.getElementById(name)]));
const state = {
  route: parseRoute(location.hash), profiles: [], jobs: [], selectedJob: null, profileName: null, operation: null,
  connected: false, consent: false, error: null, connectBusy: false, submitBusy: false, cancelBusy: false,
  result: null, resultError: null, resultLoading: false, resultKey: null, asset: null,
  nativeArtifact: null,
  compact: false, hideInspector: false,
  inspectorWidth: 294,
};
let session = 0;
let pollTimer;
let refreshing = false;
const api = createApi(() => disconnect(new ApiError(401, "AUTHENTICATION_REQUIRED")));
const actions = {
  connect, refresh: () => refresh(true), profile: selectProfile, operation: selectOperation,
  consent: value => { state.consent = value; render(); },
  submit, cancel, asset: loadArtifact, download, native: nativeJson,
  go: view => navigate(view, state.route.job, state.route.trial),
  trial: name => navigate(state.route.view, state.route.job, name),
  resizeInspector: width => {
    state.inspectorWidth = width;
    els.layout.style.setProperty("--inspector-width", `${width}px`);
  },
  toggleInspector: () => { state.hideInspector = !state.hideInspector; render(); },
};

function context() {
  const job = state.selectedJob?.id === state.route.job ? state.selectedJob :
    state.jobs.find(item => item.id === state.route.job) ?? null;
  return { ...state, actions, job, trial: pickedTrial(state.result, state.route.trial),
    profile: state.profiles.find(item => item.name === state.profileName) ?? null };
}

function render() {
  const focused = document.activeElement;
  const active = focused?.id;
  const scroll = els.workspace.scrollTop;
  const navScroll = els.navigation.scrollTop;
  const expanded = els.navigation.querySelector("details")?.open ?? false;
  const ctx = context();
  els.layout.classList.toggle("compact", state.compact);
  els.layout.classList.toggle("hide-inspector", state.hideInspector);
  els.topbar.replaceChildren(
    link(h("span", { class: "brand" }, h("span", { class: "brand-mark", "aria-hidden": "true" }, "▥"),
      h("strong", null, "RTL AI Engine")), href("studio", ctx.route.job, ctx.route.trial)),
    h("span", { class: "context-divider" }),
    h("span", { class: "header-context mono" }, ctx.job?.profile ?? ctx.profile?.name ?? "Local workbench"),
    h("div", { class: "top-actions" },
      h("span", { class: `connection ${ctx.connected && !ctx.error ? "online" : ""}` },
        ctx.connected ? ctx.error ? "Attention required" : "Engine connected" : "Engine disconnected"),
      button(ctx.hideInspector ? "Show inspector" : "Hide inspector", actions.toggleInspector),
      ctx.connected && button("Disconnect", () => disconnect())));
  els.navigation.replaceChildren(
    h("div", { class: "nav-caption" }, h("span", null, "EXPLORER"),
      button(state.compact ? "»" : "«", () => { state.compact = !state.compact; render(); },
        { title: state.compact ? "Expand navigation" : "Collapse navigation" })),
    ...groups.map(([title, entries], index) => {
      const links = entries.map(([id, text, icon, mode]) => h("a", {
        href: href(id, state.route.job, state.route.trial), title: text,
        "aria-current": state.route.view === id ? "page" : null, "aria-label": text,
        class: `nav-link ${mode === "planned" ? "planned" : ""}`,
      }, h("span", { class: "nav-icon", "aria-hidden": "true" }, icon), h("span", { class: "nav-text" }, text)));
      return index === 2
        ? h("details", { open: expanded, class: "nav-group" }, h("summary", { class: "group-label" }, title),
          links)
        : h("section", { class: "nav-group" }, h("h2", { class: "group-label" }, title), links);
    }));
  els.workspace.replaceChildren(...workspace(ctx).flat(Infinity).filter(Boolean));
  els.inspector.replaceChildren(...inspector(ctx));
  const running = state.jobs.filter(live).length;
  els.statusbar.replaceChildren(h("span", { class: "status-mode" }, "LOCAL WORKBENCH"),
    h("span", null, ctx.job?.operation ?? "Module scope"),
    h("span", { class: "spacer" }),
    h("span", null, ctx.connected ? `${running} active in recent jobs` : "Awaiting engine"),
    ...(ctx.job ? [badge(ctx.job.status)] : []));
  els.workspace.scrollTop = scroll;
  els.navigation.scrollTop = navScroll;
  if (focused && focused !== document.body && !focused.isConnected) {
    (document.getElementById(active) ?? els.workspace).focus({ preventScroll: true });
  }
}

function navigate(view, job = null, trial = null) {
  const target = href(view, job, trial);
  if (location.hash !== target) location.hash = target;
}

function resetResult() {
  state.result = state.resultKey = state.resultError = state.asset = null;
  state.nativeArtifact = null;
  state.resultLoading = false;
}

window.addEventListener("hashchange", () => {
  const route = parseRoute(location.hash);
  const changed = route.job !== state.route.job;
  state.route = route;
  if (changed) {
    resetResult();
    state.selectedJob = state.jobs.find(job => job.id === route.job) ?? null;
    if (state.connected) void refresh(false);
  }
  els.workspace.scrollTop = 0;
  render();
  els.workspace.focus({ preventScroll: true });
});
document.querySelector(".skip").addEventListener("click", event => {
  event.preventDefault();
  els.workspace.focus();
});

function disconnect(error = null) {
  session++;
  api.clear();
  clearTimeout(pollTimer);
  refreshing = false;
  Object.assign(state, { connected: false, profiles: [], jobs: [], selectedJob: null, error,
    connectBusy: false, submitBusy: false, cancelBusy: false, consent: false });
  resetResult();
  render();
}

function selectProfile(name) {
  const profile = state.profiles.find(item => item.name === name);
  if (!profile) return;
  state.profileName = name;
  state.operation = profile.operations.includes("optimize") ? "optimize" : profile.operations[0];
  state.consent = false;
  render();
}

function selectOperation(operation) {
  state.operation = operation;
  state.consent = false;
  render();
}

async function connect(token) {
  if (state.connectBusy || !token) return;
  const attempt = ++session;
  state.connectBusy = true;
  state.error = null;
  api.authorize(token);
  render();
  try {
    const profiles = await api.profiles();
    if (attempt !== session) return;
    state.profiles = profiles;
    state.connected = true;
    selectProfile(profiles.find(item => item.name === state.profileName)?.name ?? profiles[0]?.name);
    await refresh(true);
  } catch (error) {
    if (attempt === session) disconnect(error);
  } finally {
    if (attempt === session) {
      state.connectBusy = false;
      render();
    }
  }
}

function schedule() {
  clearTimeout(pollTimer);
  if (state.connected && (state.jobs.some(live) || live(state.selectedJob))) {
    pollTimer = setTimeout(() => refresh(false), state.error ? 4500 : 1200);
  }
}

async function refresh(manual) {
  if (!state.connected || refreshing) return;
  refreshing = true;
  const current = session;
  const key = state.route.job;
  try {
    const jobs = await api.jobs();
    let selected = jobs.find(item => item.id === key) ?? null;
    if (key && !selected) selected = await api.job(key);
    if (current !== session) return;
    const redraw = manual || state.error || JSON.stringify(jobs) !== JSON.stringify(state.jobs) ||
      selected?.status !== state.selectedJob?.status;
    state.jobs = jobs;
    if (state.route.job === key) state.selectedJob = selected;
    state.error = null;
    if (redraw) render();
    if (state.route.job === key && selected) await readResult(selected, manual);
  } catch (error) {
    if (current === session) {
      state.error = error;
      render();
    }
  } finally {
    if (current === session) {
      refreshing = false;
      if (state.route.job !== key) void refresh(false);
      else schedule();
    }
  }
}

async function readResult(job, retry) {
  if (!job.outcome?.result || live(job)) return;
  const key = `${job.id}:${job.outcome.result.sha256}`;
  if (state.resultKey === key && (!state.resultError || !retry)) return;
  const current = session;
  state.resultKey = key;
  state.resultLoading = true;
  state.resultError = null;
  render();
  try {
    const { value, text, bytes } = await api.result(job);
    if (current === session && state.route.job === job.id) {
      state.result = value;
      state.nativeArtifact = { job: job.id, id: "native-result.json", text, bytes };
    }
  } catch (error) {
    if (current === session && state.route.job === job.id) state.resultError = error;
  } finally {
    if (current === session && state.route.job === job.id) {
      state.resultLoading = false;
      render();
    }
  }
}

function retainJob(job) {
  state.jobs = [job, ...state.jobs.filter(item => item.id !== job.id)];
  state.selectedJob = job;
}

async function submit() {
  const { profile, operation, consent } = context();
  if (!state.connected || state.submitBusy || !profile?.operations.includes(operation)) return;
  const remote = operation === "optimize" && profile.optimize_requires_remote_source;
  if (remote && !consent) return;
  const current = session;
  state.submitBusy = true;
  state.error = null;
  render();
  try {
    const job = await api.submit({ profile: profile.name, operation, ...(remote ? { allow_remote_source: true } : {}) });
    if (current !== session) return;
    retainJob(job);
    state.consent = false;
    navigate("studio", job.id);
    els.announcement.textContent = `${operation} job accepted.`;
  } catch (error) {
    if (current === session) state.error = error;
  } finally {
    if (current === session) {
      state.submitBusy = false;
      render();
      schedule();
    }
  }
}

async function cancel(id) {
  if (state.cancelBusy || !window.confirm("Cancel this engine job?")) return;
  const current = session;
  state.cancelBusy = true;
  render();
  try {
    const job = await api.cancel(id);
    if (current === session) retainJob(job);
  } catch (error) {
    if (current === session) state.error = error;
  } finally {
    if (current === session) {
      state.cancelBusy = false;
      render();
      void refresh(true);
    }
  }
}

async function loadArtifact(id) {
  const job = context().job;
  if (!job?.outcome?.artifacts?.[id]) return;
  const asset = { job: job.id, id, loading: true };
  state.asset = asset;
  render();
  try {
    asset.bytes = await api.artifact(job.id, id);
    asset.text = new TextDecoder().decode(asset.bytes);
  } catch (error) {
    asset.error = error;
  } finally {
    asset.loading = false;
    if (state.asset === asset) render();
  }
}

function nativeJson() {
  if (context().job?.id !== state.nativeArtifact?.job || !state.nativeArtifact) return;
  state.asset = state.nativeArtifact;
  render();
}

function download() {
  const { asset } = state;
  if (typeof asset?.text !== "string") return;
  const suffix = asset.id.endsWith(".counterexample") ? ".vcd" : asset.id.endsWith(".rtl-diff") ? ".diff" : ".txt";
  const url = URL.createObjectURL(new Blob([asset.bytes], { type: "application/octet-stream" }));
  const anchor = h("a", { href: url, download: asset.id === "native-result.json" ? asset.id : asset.id + suffix });
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

render();
