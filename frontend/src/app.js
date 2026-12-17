import { ApiError, createApi } from "./api.js";
import { badge, button, h, link } from "./components.js";
import { live, operationText, pickedTrial } from "./model.js";
import { groups, href, parseRoute } from "./navigation.js";
import { inspector, workspace } from "./views.js";
import { importPayload } from "./projects.js";
import { isRemote, jobSettings } from "./integration.js";
import { format, language, setLanguage, t } from "./i18n.js";
import { helpGuide, welcomeGuide } from "./help.js";

const els = Object.fromEntries(["topbar", "layout", "navigation", "workspace", "inspector", "statusbar", "announcement"]
  .map(name => [name, document.getElementById(name)]));
const state = {
  desktop: false,
  route: parseRoute(location.hash), profiles: [], jobs: [], selectedJob: null, profileName: null, operation: null,
  connected: false, consent: false, error: null, connectBusy: false, submitBusy: false, cancelBusy: false,
  result: null, resultError: null, resultLoading: false, resultKey: null, asset: null,
  nativeArtifact: null, importDraft: {}, importState: null,
  draft: {}, remoteData: {}, instanceDraft: {}, instancePreview: null, retryBusy: false,
  reference: {},
  modelDraft: {}, workflowDraft: {},
  helpOpen: false, welcomeOpen: false,
  compact: false, hideInspector: false,
  inspectorWidth: 294,
};
let session = 0;
let pollTimer;
let refreshing = false;
let languageRevision = 0;
let helpSeen = false;
const submissionKeys = new Map();
const api = createApi(() => disconnect(new ApiError(401, "AUTHENTICATION_REQUIRED")));
const actions = {
  connect, refresh: () => refresh(true), profile: selectProfile, operation: selectOperation,
  measureBaseline, askBaseline, applyStarter: fields => {
    Object.assign(state.draft, fields);
    render();
    document.getElementById("mode")?.focus();
  },
  language: changeLanguage,
  consent: value => { state.consent = value; render(); },
  submit, cancel, retry, asset: loadArtifact, download, native: nativeJson,
  setting: (field, value, redraw = false) => {
    state.draft[field] = value;
    if (field === "provider") state.consent = false;
    if (redraw) render();
  },
  read: readIntegration, impact: previewImpact,
  importProject: registerProject,
  discoverProject: () => registerProject(true),
  help: setHelp,
  dismissWelcome,
  startALU,
  desktopModels: change => readDesktopModels(change),
  desktopProbe: (id, inference) => readDesktopModels(null, id, inference),
  desktopDraft: (kind, value, redraw = false) => {
    state[kind + "Draft"] = value;
    if (redraw) render();
  },
  importField: (name, value, redraw = false) => {
    state.importDraft[name] = value;
    if (redraw) render();
  },
  openProject,
  invalidImpact: key => {
    state.instancePreview = { key, error: new ApiError(0, "CHOOSE_INSTANCE_TARGET") };
    render();
  },
  editInstance: (key, field, value) => {
    state.instanceDraft[key] = { ...state.instanceDraft[key], [field]: value };
    state.instancePreview = null;
    render();
  },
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
  document.documentElement.lang = language();
  document.title = `RTL AI Engine — ${t("Workbench")}`;
  document.querySelector(".skip").textContent = t("Skip to workspace");
  els.navigation.setAttribute("aria-label", t("Workspaces"));
  els.inspector.setAttribute("aria-label", t("Run inspector"));
  els.layout.classList.toggle("compact", state.compact);
  els.layout.classList.toggle("hide-inspector", state.hideInspector);
  els.topbar.replaceChildren(
    link(h("span", { class: "brand" }, h("span", { class: "brand-mark", "aria-hidden": "true" }, "▥"),
      h("strong", null, "RTL AI Engine")), href("studio", ctx.route.job, ctx.route.trial)),
    h("span", { class: "context-divider" }),
    h("span", { class: "header-context mono" }, ctx.job?.profile ?? ctx.profile?.display_name ?? ctx.profile?.name ?? t("Local workbench")),
    h("div", { class: "top-actions" },
      h("select", { id: "language", class: "language-switch", "aria-label": t("Language"),
        onchange: event => void actions.language(event.currentTarget.value) },
        h("option", { value: "en", selected: language() === "en" }, "English"),
        h("option", { value: "tr", selected: language() === "tr" }, "Türkçe")),
      h("span", { class: `connection ${ctx.connected && !ctx.error ? "online" : ""}` },
        ctx.connected ? ctx.error ? t("Attention required") : t("Engine connected") : t("Engine disconnected")),
      h("button", { id: "open-help", type: "button", "aria-expanded": String(ctx.helpOpen),
        "aria-controls": "workspace", onclick: () => setHelp(!state.helpOpen) }, t("Help")),
      button(ctx.hideInspector ? t("Show inspector") : t("Hide inspector"), actions.toggleInspector),
      ctx.connected && !ctx.desktop && button(t("Disconnect"), () => disconnect())));
  els.navigation.replaceChildren(
    h("div", { class: "nav-caption" }, h("span", null, t("EXPLORER")),
      button(state.compact ? "»" : "«", () => { state.compact = !state.compact; render(); },
        { title: state.compact ? t("Expand navigation") : t("Collapse navigation") })),
    ...groups.map(([title, entries], index) => {
      const links = entries.map(([id, text, icon, mode]) => h("a", {
        href: href(id, state.route.job, state.route.trial), title: t(text),
        "aria-current": state.route.view === id ? "page" : null, "aria-label": t(text),
        class: `nav-link ${mode === "planned" ? "planned" : ""}`,
      }, h("span", { class: "nav-icon", "aria-hidden": "true" }, icon), h("span", { class: "nav-text" }, t(text))));
      return index === 2
        ? h("details", { open: expanded, class: "nav-group" }, h("summary", { class: "group-label", "data-short": t("More") }, t(title)),
          links)
        : h("section", { class: "nav-group" }, h("h2", { class: "group-label" }, t(title)), links);
    }));
  els.workspace.replaceChildren(...(state.helpOpen ? [helpGuide(ctx)] :
    [state.welcomeOpen && welcomeGuide(ctx), ...workspace(ctx)]).flat(Infinity).filter(Boolean));
  els.inspector.replaceChildren(...inspector(ctx));
  const running = state.jobs.filter(live).length;
  els.statusbar.replaceChildren(h("span", { class: "status-mode" }, t("LOCAL WORKBENCH")),
    h("span", null, ctx.job ? t(operationText[ctx.job.operation]) : t("Module scope")),
    h("span", { class: "spacer" }),
    h("span", null, ctx.connected ? format("{0} active in recent jobs", running) : t("Awaiting engine")),
    ...(ctx.job ? [badge(ctx.job.status)] : []));
  els.workspace.scrollTop = scroll;
  els.navigation.scrollTop = navScroll;
  if (focused && focused !== document.body && !focused.isConnected) {
    (document.getElementById(active) ?? els.workspace).focus({ preventScroll: true });
  }
}

function navigate(view, job = null, trial = null) {
  const target = href(view, job, trial);
  const wasHelpOpen = state.helpOpen;
  state.helpOpen = false;
  if (location.hash !== target) location.hash = target;
  else if (wasHelpOpen) {
    render();
    els.workspace.focus();
  }
}

function dismissWelcome() {
  helpSeen = true;
  state.welcomeOpen = false;
  render();
  if (state.connected) void api.acknowledgeHelp().catch(() => {});
}

function setHelp(open) {
  state.helpOpen = open;
  els.workspace.scrollTop = 0;
  if (open && state.welcomeOpen) dismissWelcome();
  else render();
  document.getElementById(open ? "help-title" : "open-help")?.focus({ preventScroll: true });
}

function startALU(operation) {
  const profile = state.profiles.find(item => item.name === "alu4" && item.operations.includes(operation));
  if (!profile) return;
  selectProfile(profile.name);
  selectOperation(operation);
  if (operation === "optimize") state.draft.mode = "area";
  navigate("studio", state.route.job);
  render();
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
  state.helpOpen = false;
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
window.addEventListener("keydown", event => {
  if (event.key === "Escape" && state.helpOpen) setHelp(false);
});

function disconnect(error = null) {
  session++;
  api.clear();
  clearTimeout(pollTimer);
  refreshing = false;
  submissionKeys.clear();
  Object.assign(state, { connected: false, profiles: [], jobs: [], selectedJob: null, error,
    connectBusy: false, submitBusy: false, cancelBusy: false, consent: false, retryBusy: false,
    draft: {}, remoteData: {}, reference: {}, instanceDraft: {}, instancePreview: null, importDraft: {}, importState: null });
  resetResult();
  render();
}

function selectProfile(name) {
  const profile = state.profiles.find(item => item.name === name);
  if (!profile) return;
  state.profileName = name;
  state.operation = ["optimize", "optimize_instance"].find(op => profile.operations.includes(op)) ?? profile.operations[0];
  state.consent = false;
  state.draft = {};
  state.instancePreview = null;
  render();
  void loadBaseline(profile);
}

function selectOperation(operation) {
  state.operation = operation;
  state.consent = false;
  state.draft = {};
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
    const selectedLanguage = languageRevision;
    const profiles = await api.profiles();
    if (attempt !== session) return;
    state.profiles = profiles;
    state.connected = true;
    selectProfile(profiles.find(item => item.name === state.profileName)?.name ?? profiles[0]?.name);
    if (state.desktop) void api.preferences().then(value => {
      if (attempt !== session) return;
      if (selectedLanguage === languageRevision) {
        if (selectedLanguage) void api.preferences(language()).catch(() => {});
        else if (value.language) setLanguage(value.language);
      }
      state.welcomeOpen = !helpSeen && value.help_seen !== true;
      render();
    }).catch(() => {});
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
    const selected = key ? await api.job(key) : null;
    if (current !== session) return;
    const profile = context().profile;
    const changedReference = profile && jobs.some(job => job.profile_sha256 === profile.profile_sha256 && !live(job) &&
      ["baseline", "evaluate", "optimize", "optimize_instance"].includes(job.operation) &&
      !state.jobs.some(previous => previous.id === job.id && previous.status === job.status));
    const redraw = manual || state.error || JSON.stringify(jobs) !== JSON.stringify(state.jobs) ||
      JSON.stringify(selected) !== JSON.stringify(state.selectedJob);
    state.jobs = jobs;
    if (state.route.job === key) state.selectedJob = selected;
    state.error = null;
    if (redraw) render();
    if (profile && (changedReference || manual)) void loadBaseline(profile, true);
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

async function changeLanguage(value) {
  setLanguage(value);
  languageRevision++;
  render();
  if (state.desktop && state.connected) {
    try { await api.preferences(language()); } catch { /* The current window still uses the selected language. */ }
  } else if (!state.desktop) {
    try { localStorage.setItem("rtl-ai-engine-language", language()); } catch { /* Browser storage is optional. */ }
  }
}

async function loadBaseline(profile, reload = false) {
  if (!profile?.optimization || !state.connected) return;
  const key = profile.profile_sha256;
  const existing = state.reference[key];
  if (existing?.loading) {
    if (reload) existing.reload = true;
    return;
  }
  if (!reload && existing?.value) return;
  const current = session;
  const pending = state.reference[key] = { ...existing, loading: true, error: null };
  render();
  try {
    const value = await api.baseline(profile.name);
    if (value.profile_sha256 !== key) throw new ApiError(0, "INVALID_API_RESPONSE");
    if (pending.value?.result_sha256 !== value.result_sha256) pending.advice = undefined;
    pending.value = value;
  } catch (error) {
    pending.error = error;
    pending.value = null;
  } finally {
    pending.loading = false;
    if (current === session) {
      render();
      if (pending.reload) { pending.reload = false; void loadBaseline(profile, true); }
    }
  }
}

async function measureBaseline() {
  const profile = context().profile;
  if (!profile?.optimization || state.submitBusy) return;
  const current = session;
  const body = { profile: profile.name, operation: "baseline" };
  const key = JSON.stringify(body);
  state.submitBusy = true;
  render();
  try {
    const job = await api.submit(body, requestKey(key));
    if (current !== session) return;
    submissionKeys.delete(key);
    state.jobs = [job, ...state.jobs.filter(item => item.id !== job.id)];
    void loadBaseline(profile, true);
    schedule();
  } catch (error) {
    if (current === session) state.error = error;
  } finally {
    if (current === session) { state.submitBusy = false; render(); }
  }
}

async function askBaseline() {
  const profile = context().profile;
  const reference = state.reference[profile?.profile_sha256];
  if ((!state.desktop && !reference?.value?.local_advice) || reference?.value?.status !== "MEASURED" || reference.advice?.loading) return;
  const current = session;
  const pending = reference.advice = { loading: true };
  render();
  try {
    const workflow = state.draft.workflow;
    const goal = state.draft.mode;
    pending.value = state.desktop ? await api.studioAdvice({ profile: profile.name,
      ...(workflow ? { workflow } : {}), ...(["area", "performance", "balanced", "custom", "pareto"].includes(goal) ? { goal } : {}) }) :
      await api.baselineAdvice(profile.name);
    if (pending.value.source_sha256 && pending.value.source_sha256 !== reference.value.source_sha256) {
      throw new ApiError(0, "INVALID_API_RESPONSE");
    }
  } catch (error) {
    pending.error = error;
  } finally {
    pending.loading = false;
    if (current === session) render();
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
  state.result = state.nativeArtifact = null;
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

function requestKey(identity) {
  if (!submissionKeys.has(identity)) submissionKeys.set(identity, crypto.randomUUID());
  return submissionKeys.get(identity);
}

async function submit(override, preview) {
  const { profile, operation: chosenOperation, consent, draft } = context();
  const operation = override ?? chosenOperation;
  if (!state.connected || state.submitBusy || !profile?.operations.includes(operation)) return;
  if (operation === "optimize_instance" && (!preview?.value?.preview_sha256 || preview !== state.instancePreview ||
      preview.value.profile_sha256 !== profile.profile_sha256)) return;
  const settings = jobSettings(profile, operation, draft);
  const remote = isRemote(profile, operation, settings.model_provider);
  if (remote && !consent) return;
  const body = { profile: profile.name, operation, ...settings, ...(remote ? { allow_remote_source: true } : {}),
    ...(preview ? { instance_request: preview.request, preview_sha256: preview.value.preview_sha256 } : {}) };
  const key = JSON.stringify(body);
  const current = session;
  state.submitBusy = true;
  state.error = null;
  render();
  try {
    const job = await api.submit(body, requestKey(key));
    if (current !== session) return;
    submissionKeys.delete(key);
    retainJob(job);
    state.consent = false;
    navigate("studio", job.id);
    els.announcement.textContent = format("{0} job accepted.", t(operationText[operation]) ?? operation);
  } catch (error) {
    if (current === session) {
      state.error = error;
      if (preview && ["STALE_INSTANCE_PREVIEW", "STALE_INSTANCE_SOURCE"].includes(error.code)) state.instancePreview = null;
      if (error.status && error.status < 500) submissionKeys.delete(key);
    }
  } finally {
    if (current === session) {
      state.submitBusy = false;
      render();
      schedule();
    }
  }
}

async function retry(id) {
  if (!state.connected || state.retryBusy) return;
  const remote = context().job?.remote_source_authorized === true;
  if (remote && !window.confirm(t("Authorize sharing the target RTL with the original remote route for this retry?"))) return;
  const current = session;
  const key = "retry:" + id;
  state.retryBusy = true;
  state.error = null;
  render();
  try {
    const job = await api.retry(id, requestKey(key), remote);
    if (current !== session) return;
    retainJob(job);
    navigate("jobs", job.id);
    schedule();
  } catch (error) {
    if (current === session) state.error = error;
  } finally {
    if (current === session) {
      state.retryBusy = false;
      render();
    }
  }
}

async function openProject(profile, operation) {
  const current = session;
  try {
    if (!state.profiles.some(row => row.name === profile)) {
      const profiles = await api.profiles();
      if (current !== session) return;
      state.profiles = profiles;
    }
    if (!state.profiles.some(row => row.name === profile)) throw new ApiError(0, "PROJECT_INTEGRITY_ERROR");
    selectProfile(profile);
    selectOperation(operation);
    navigate("studio");
  } catch (error) {
    if (current === session) {
      state.error = error;
      render();
    }
  }
}

async function registerProject(preview = false) {
  if (!state.connected || state.importState?.busy) return;
  const current = session;
  const pending = state.importState = { busy: true };
  const draft = { ...state.importDraft };
  render();
  try {
    const limits = await api.projectPreflight();
    let payload;
    try {
      payload = await importPayload(draft, limits);
    } catch (error) {
      pending.error = { message: error.message, local: true };
      return;
    }
    if (current !== session) return;
    if (preview) {
      pending.discovery = await api.projectPreflight(payload);
      if (!state.importDraft.top && pending.discovery.top_candidates.length === 1) {
        state.importDraft.top = pending.discovery.top_candidates[0].name;
      }
      return;
    }
    pending.project = await api.importProject(payload);
    const profiles = await api.profiles();
    if (current === session) {
      state.profiles = profiles;
      state.importDraft = {};
      delete state.remoteData.projects;
    }
  } catch (error) {
    pending.error = error;
  } finally {
    pending.busy = false;
    if (current === session) render();
  }
}

async function readDesktopModels(change, id, inference) {
  if (!state.connected) return;
  const current = session;
  const key = id ? `desktop-probe:${id}` : "desktop-models";
  if (state.remoteData[key]?.loading) return;
  const pending = { value: state.remoteData[key]?.value, loading: true };
  state.remoteData[key] = pending;
  render();
  try {
    pending.value = id ? await api.desktopModelProbe(id, inference) : await api.desktopModels(change ?? undefined);
    if (change && current === session) state.profiles = await api.profiles();
  } catch (error) {
    pending.error = error;
  } finally {
    pending.loading = false;
    if (current === session) render();
  }
}

async function readIntegration(kind, profile = null, provider = null) {
  const key = kind === "catalog" ? (profile ? "catalog:" + profile : "history-catalog") :
    kind === "provider-health" ? `provider-health:${profile}:${provider ?? ""}` : kind;
  if (!state.connected || state.remoteData[key]?.loading) return;
  const current = session;
  const pending = { loading: true };
  state.remoteData[key] = pending;
  if (kind === "catalog" && state.instancePreview?.key === key) state.instancePreview = null;
  render();
  try {
    pending.value = kind === "catalog" ? await api.catalog(profile) :
      kind === "provider-health" ? await api.providerHealth(profile, provider) :
      kind === "environment" ? await api.environment() :
      kind === "providers" ? await api.providers() :
      ["projects", "algorithms", "research-evidence"].includes(kind) ? await api.projectResource(kind) : await api.report(kind);
  } catch (error) {
    pending.error = error;
  } finally {
    pending.loading = false;
    if (current === session) render();
  }
}

async function previewImpact(key, profile, request) {
  const current = session;
  const pending = { key, request, loading: true };
  state.instancePreview = pending;
  render();
  try {
    pending.value = await api.impact(profile, request);
  } catch (error) {
    pending.error = error;
  } finally {
    pending.loading = false;
    if (current === session && state.instancePreview === pending) render();
  }
}

async function cancel(id) {
  if (state.cancelBusy || !window.confirm(t("Cancel this engine job?"))) return;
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
  const zip = ["design-export", "verified-candidate-export"].includes(id);
  const asset = { job: job.id, id, loading: true, zip };
  state.asset = asset;
  render();
  try {
    asset.bytes = await api.artifact(job.id, id);
    if (!zip) asset.text = new TextDecoder().decode(asset.bytes);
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
  if (!asset?.bytes || context().job?.id !== asset.job) return;
  const suffix = asset.zip ? ".zip" : asset.id.endsWith(".counterexample") ? ".vcd" : asset.id.endsWith(".rtl-diff") ? ".diff" : ".txt";
  const url = URL.createObjectURL(new Blob([asset.bytes], { type: asset.zip ? "application/zip" : "application/octet-stream" }));
  const anchor = h("a", { href: url, download: asset.id === "native-result.json" ? asset.id : asset.id + suffix });
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

window.addEventListener("rtl-engine-desktop-attach", event => {
  if (state.desktop || !/^127\.0\.0\.1:\d+$/.test(location.host) ||
      typeof event.detail !== "string" || !/^[a-f0-9]{64}$/.test(event.detail)) return;
  state.desktop = true;
  void connect(event.detail);
});

try { setLanguage(localStorage.getItem("rtl-ai-engine-language")); } catch { /* Use English. */ }
render();
document.documentElement.dataset.desktopReady = "true";
