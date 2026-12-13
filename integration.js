// Shared by index.html and manage.html. Keep CATEGORIES in sync with OPTS in server.py.
const CATEGORIES = [
  { key: "demo", assets: "vla", label: "VLA", metric: "successPct", opts: ["finetune", "rtc", "dagger", "rl", "bspline", "smooth"] },
  { key: "codePolicy", assets: "codePolicy", label: "Code Policy", metric: "codePolicySuccessPct", opts: ["harness"] },
  { key: "codeSkill", assets: "codeSkill", label: "Code Skill", metric: "codeSkillSuccessPct", opts: [] },
];
const taskCategory = task => CATEGORIES.find(c => c.assets === task?.category);
const categoryLabel = cat => cat.key === "demo" ? "VLA Demo" : cat.label;
const OPT_LABELS = { finetune: "Finetune", rtc: "改良 RTC", dagger: "DAgger", rl: "RL 后训练", bspline: "B-Spline Policy",
  smooth: "RL 控制丝滑提速", harness: "Harness（CaP/RUA）" };
const VIDEO_PATH = /^media\/[0-9a-f]{64}\.(mp4|webm)$/;

async function appendCustomDemos(demos) {
  const response = await fetch("data/custom-demos.json", {cache: "no-store"});
  if (response.status === 404) return;
  if (!response.ok) throw Error("读取新增 Demo 失败");
  for (const record of await response.json()) {
    demos.push({...record, metrics: {jerkPct: {}, raw: {}}, flags: {}, videos: {}});
  }
}

// Match locally recorded metrics and videos to tasks by stable ID.
async function applyUpdates(demos) {
  await appendCustomDemos(demos);
  const res = await fetch("data/updates.json", {cache: "no-store"});
  if (!res.ok) throw Error("读取平台录入数据失败");
  const updates = await res.json();
  for (const demo of demos) {
    const entry = updates[demo.id];
    if (!entry) continue;
    demo.metrics = demo.metrics || {};
    demo.metrics.jerkPct = demo.metrics.jerkPct || {};
    for (const [k, v] of Object.entries(entry.metrics || {})) {
      if (["rms", "p95", "peak"].includes(k)) demo.metrics.jerkPct[k] = v;
      else demo.metrics[k] = v;
    }
    demo.uploads = entry.videos || {};
  }
}

// Legacy videos without explicit options inherit the task's checked methods.
function videoItems(demo, cat) {
  if (demo.category && demo.category !== cat.assets) return [];
  const flags = demo.flags || {};
  return ((demo.uploads || {})[cat.key] || []).filter((v) => v && VIDEO_PATH.test(v.path)).map((v) => {
    const opts = Array.isArray(v.opts) ? v.opts.filter((o) => cat.opts.includes(o)) : cat.opts.filter((o) => flags[o] === true);
    const own = typeof v.successPct === "number" && Number.isFinite(v.successPct);
    return { demo, cat, path: v.path, name: v.name || v.path, opts,
      successPct: own ? v.successPct : (demo.metrics || {})[cat.metric], rateFromVideo: own };
  });
}
