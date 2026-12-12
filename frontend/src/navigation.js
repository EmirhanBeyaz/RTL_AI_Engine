export const groups = [
  ["WORKSPACE", [
    ["launcher", "Project Launcher", "⌂", "live", "Choose an available engine profile."],
    ["studio", "Optimization Studio", "◈", "live"],
    ["jobs", "Job Monitor", "≡", "live"],
    ["demo", "Academic Demo", "▷", "live"],
  ]],
  ["DESIGN & EVIDENCE", [
    ["hardware", "Hardware Explorer", "⊞", "live"],
    ["analysis", "Design Analysis", "≋", "live"],
    ["candidates", "Candidate Explorer", "▤", "live"],
    ["formal", "Formal Verification", "◇", "live"],
    ["metrics", "Area & Timing", "▥", "live"],
    ["diff", "RTL Diff & Waveforms", "⌁", "live"],
    ["evidence", "Evidence Center", "▣", "live"],
  ]],
  ["SYSTEM & RESEARCH", [
    ["history", "Experiment History", "◷", "readonly"],
    ["models", "AI Model Manager", "◎", "readonly"],
    ["environment", "Environment", "⚙", "readonly"],
    ["workflow", "Multi-Model Workflow", "⋈", "readonly"],
    ["editor", "RTL Editor", "</>", "readonly"],
    ["import", "Project Import Wizard", "⇧", "readonly"],
    ["preview", "Optimization Preview", "⌖", "live"],
    ["algorithms", "Algorithm Registry", "⊕", "planned", "The original research algorithm is not selected."],
    ["research", "Research Lab", "△", "planned", "Experiment design and statistical analysis remain future work."],
    ["single-core", "Single-Core Architecture", "▧", "readonly"],
    ["multicore", "Multicore Architecture", "⊞", "readonly"],
  ]],
];

export const routes = new Map(groups.flatMap(([, entries]) => entries.map(([id, title, icon, capability, description]) =>
  [id, { id, title, icon, capability, description }])));

export function parseRoute(hash) {
  const [view, job, trial] = hash.replace(/^#\/?/, "").split("/");
  const name = routes.has(view) ? view : "studio";
  return { view: name, job: /^[a-f0-9]{32}$/.test(job ?? "") ? job : null,
    trial: /^[A-Za-z0-9_-]{1,80}$/.test(trial ?? "") ? trial : null };
}

export function href(view, job = null, trial = null) {
  return `#/${view}${job ? `/${job}${trial ? `/${trial}` : ""}` : ""}`;
}
