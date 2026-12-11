// Shared by index.html and manage.html. Keep CATEGORIES in sync with OPTS in server.py.
const CATEGORIES = [
  { key: "demo", label: "VLA", metric: "successPct", opts: ["finetune", "rtc", "rl", "bspline", "smooth"] },
  { key: "codePolicy", label: "Code Policy", metric: "codePolicySuccessPct", opts: ["harness", "rl", "smooth"] },
  { key: "codeSkill", label: "Code Skill", metric: "codeSkillSuccessPct", opts: [] },
];
const OPT_LABELS = { finetune: "Finetune", rtc: "改良 RTC", rl: "RL 后训练", bspline: "B-Spline Policy",
  smooth: "RL 控制丝滑提速", harness: "Harness（CaP/RUA）" };
const VIDEO_PATH = /^media\/[0-9a-f]{64}\.(mp4|webm)$/;

async function appendCustomDemos(demos) {
  const response = await fetch("data/custom-demos.json", {cache: "no-store"});
  if (response.status === 404) return; // Older local servers serve only the Feishu catalog.
  if (!response.ok) throw Error("读取新增 Demo 失败");
  for (const record of await response.json()) {
    demos.push({...record, metrics: {jerkPct: {}, raw: {}}, flags: {}, videos: {}});
  }
}

// Overlay locally saved metrics and videos (data/updates.json, written by server.py
// and scripts/sync_videos.py) onto the Feishu export, keyed by record ID.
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

// One entry per playable video. Uploaded videos carry their own opts; videos synced
// from Feishu have none and inherit the record's checked methods for that category.
function videoItems(demo, cat) {
  const flags = demo.flags || {};
  return ((demo.uploads || {})[cat.key] || []).filter((v) => v && VIDEO_PATH.test(v.path)).map((v) => {
    const opts = Array.isArray(v.opts) ? v.opts.filter((o) => cat.opts.includes(o)) : cat.opts.filter((o) => flags[o] === true);
    const own = typeof v.successPct === "number" && Number.isFinite(v.successPct);
    return { demo, cat, path: v.path, name: v.name || v.path, opts,
      successPct: own ? v.successPct : (demo.metrics || {})[cat.metric], rateFromVideo: own };
  });
}
