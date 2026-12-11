// Overlay locally saved metrics and videos (data/updates.json, written by server.py
// and scripts/sync_videos.py) onto the Feishu export, keyed by record ID.
async function appendCustomDemos(demos) {
  const response = await fetch("data/custom-demos.json", {cache: "no-store"});
  if (response.status === 404) return; // Older local servers serve only the Feishu catalog.
  if (!response.ok) throw Error("读取新增 Demo 失败");
  for (const record of await response.json()) {
    demos.push({...record, metrics: {jerkPct: {}, raw: {}}, flags: {}, videos: {}});
  }
}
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
