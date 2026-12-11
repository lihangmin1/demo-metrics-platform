async function applyUpdates(demos) {
  const res = await fetch("data/updates.json", {cache: "no-store"});
  if (!res.ok) throw Error("读取平台录入数据失败");
  const updates = await res.json();
  for (const demo of demos) {
    const entry = updates[demo.id];
    if (!entry) continue;
    const m = entry.metrics || {};
    for (const k of ["successPct", "completionSeconds"]) if (k in m) demo.metrics[k] = m[k];
    for (const k of ["rms", "p95", "peak"]) if (k in m) demo.metrics.jerkPct[k] = m[k];
    demo.uploads = entry.videos || {};
  }
}
function uploadedVideos(demo) {
  const group = document.createElement("div");
  for (const [key,label] of [["demo","Demo"],["codePolicy","Code Policy"]]) {
    for (const item of demo.uploads?.[key] || []) {
      if (!/^media\/[0-9a-f]{64}\.(mp4|webm)$/.test(item.path)) continue;
      const title = document.createElement("p");
      title.textContent = label + " · " + item.name;
      const video = document.createElement("video");
      video.controls = true; video.preload = "none"; video.src = item.path; video.style.width = "100%";
      group.append(title,video);
    }
  }
  return group;
}
