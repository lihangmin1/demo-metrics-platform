"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const types = {
    weights: ["模型权重", "可上传完整 checkpoint 文件夹，保留参数和配置的相对路径。"],
    raw: ["原始数采数据", "选择示教轨迹、传感器记录或原始数据集目录。"],
    inference: ["真机推理数据", "选择真机运行记录、动作日志、录像或评测目录。"],
    intervention: ["人工接入数据", "选择人工接管、纠偏轨迹和标注文件。"],
    policy_data: ["任务数据", "选择用于生成或验证策略的样本、场景记录和配置文件。"],
    generated_code: ["生成的代码", "选择生成的策略脚本、源代码目录或项目压缩包。"],
    skill: ["使用的 Skill", "选择 SKILL.md 或包含说明、脚本和参考资料的 Skill 目录。"],
    toolkit: ["工具包", "选择该 Skill 使用的工具目录、依赖包或压缩文件。"]
  };
  const groups = {
    vla: ["weights", "raw", "inference", "intervention"],
    codePolicy: ["policy_data", "generated_code"],
    codeSkill: ["skill", "toolkit"]
  };
  const text = (tag, str, cls) => {
    const n = document.createElement(tag);
    n.textContent = str;
    if (cls) n.className = cls;
    return n;
  };
  function bytes(n) {
    let i = 0;
    while (n >= 1024 && i < 4) { n /= 1024; i++; }
    return n.toFixed(i ? 1 : 0) + " " + ["B", "KiB", "MiB", "GiB", "TiB"][i];
  }
  const initialType = new URLSearchParams(location.search).get("type");
  let id, category = "vla", kind = groups.vla.includes(initialType) ? initialType : "weights";
  let files = [], batch, info, epoch = 0, busy = false;
  const buttons = {};
  const target = () => $("target").value;
  function note(message, error = false) {
    $("assetNote").textContent = message;
    $("assetNote").className = error ? "error" : "";
  }
  function controls() {
    const ready = info?.servers.find(s => s.id === target())?.ready;
    $("probe").disabled = busy || !ready;
    $("target").disabled = busy || !info;
    $("chooseFiles").disabled = $("chooseFolder").disabled = busy || !id || !ready;
    $("clearAssets").hidden = !files.length || busy;
    $("sendAssets").disabled = busy || !ready || !files.length;
    $("sendAssets").textContent = busy ? "上传中…" : target() && target() !== "local" ? "上传到服务器" : "保存到本机";
    for (const key of Object.keys(types)) {
      buttons[key].hidden = !groups[category].includes(key);
      buttons[key].disabled = busy || buttons[key].hidden;
      buttons[key].setAttribute("aria-pressed", String(kind === key));
      const s = info?.summary[key];
      buttons[key].lastChild.textContent = s ? s.count + " 个 · " + bytes(s.size) : "暂无文件";
    }
    const label = CATEGORIES.find(c => c.assets === category).label;
    $("historyTitle").textContent = label + " 上传记录";
    $("uploadLabel").textContent = label + " · " + types[kind][0];
    $("typeHint").textContent = types[kind][1];
  }
  function clear() {
    files = [];
    $("assetFiles").value = $("assetFolder").value = "";
    $("queue").replaceChildren();
    note("");
    controls();
  }
  for (const [key, [label]] of Object.entries(types)) {
    const button = text("button", label);
    button.append(text("small", ""));
    button.onclick = () => {
      if (kind !== key) { kind = key; clear(); }
    };
    buttons[key] = button;
    $("types").append(button);
  }
  function records() {
    const groups = new Map();
    const history = $("history");
    history.replaceChildren();
    for (const r of info.recent) {
      if (!groups[category].includes(r.type)) continue;
      const key = [r.batch, r.destination, r.type].join("/");
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(r);
    }
    for (const rows of groups.values()) {
      const row = rows[0], box = document.createElement("details");
      box.append(text("summary", [types[row.type][0], row.label, rows.length + " 个文件",
        new Date(row.saved).toLocaleString("zh-CN")].join(" · ")));
      box.append(text("small", "存储目录　" + [row.id, row.type, row.batch].join("/")));
      for (const r of rows) {
        const line = text("div", r.name + " · " + bytes(r.size), "record");
        line.append(text("small", "SHA-256　" + r.sha256));
        box.append(line);
      }
      history.append(box);
    }
    if (!groups.size) history.append(text("p", "该任务在此分类下还没有上传记录。", "hint"));
  }
  async function api(action, args) {
    const res = await fetch("api/assets/" + action + "?" + new URLSearchParams({id, category, ...args}), {method: "POST"});
    if (res.status === 403) throw Error("请在运行平台的电脑上用 localhost 或 127.0.0.1 打开。");
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw Error(data.error || "无法访问上传接口，请确认已启动新版 server.py。");
    return data;
  }
  function destination() {
    const server = info.servers.find(s => s.id === target());
    $("connection").textContent = !server?.ready ? "未设置此服务器的访问令牌。" :
      target() !== "local" ? "文件将发送至所选服务器。可以先测试连接。" :
      (info.servers.length === 1 ? "尚未配置远程服务器。当前仅保存到本机，配置方法见 README。" : "文件仅保存在运行平台的本机。");
    controls();
  }
  async function refresh() {
    const seq = ++epoch;
    try {
      const data = await api("list");
      if (seq !== epoch) return;
      const old = target();
      info = data;
      $("target").replaceChildren(...info.servers.map(s => new Option(s.label, s.id)));
      if (info.servers.some(s => s.id === old)) $("target").value = old;
      destination();
      records();
    } catch (e) {
      if (seq !== epoch) return;
      info = null;
      $("connection").textContent = e.message;
      controls();
    }
  }
  window.assetPanel = {
    get busy() { return busy; },
    select(next, group) {
      if (busy || (id === next && !group)) return;
      const switched = group && group !== category;
      if (switched) {
        category = group;
        kind = groups[group].includes(initialType) ? initialType : groups[group][0];
      }
      if (id !== next || switched) {
        id = next;
        epoch++;
        info = null;
        $("history").replaceChildren();
        $("connection").textContent = id ? "正在读取服务器列表…" : "请先选择任务。";
        clear();
      }
      if (id && !$("assets").hidden) refresh();
    }
  };
  $("target").onchange = () => { clear(); destination(); };
  $("probe").onclick = async () => {
    const seq = epoch, server = target();
    $("connection").textContent = "正在检查…";
    $("probe").disabled = true;
    try {
      await api("check", {server});
      if (seq === epoch && target() === server) $("connection").textContent =
        server === "local" ? "本机目录可写。" : "连接成功，服务器目录可写。";
    } catch (e) {
      if (seq === epoch && target() === server) $("connection").textContent = e.message;
    } finally { controls(); }
  };
  $("clearAssets").onclick = clear;
  $("chooseFiles").onclick = () => $("assetFiles").click();
  $("chooseFolder").onclick = () => $("assetFolder").click();
  function pick(list) {
    if (busy || !list.length) return;
    const chosen = [...list].filter(f => f.name !== ".DS_Store");
    clear();
    if (!chosen.length) return note("没有可上传的文件。", true);
    if (chosen.some(f => f.size > 256 * 1024 ** 3)) return note("单文件上限为 256 GiB。", true);
    files = chosen;
    batch = crypto.randomUUID();
    for (const f of files.slice(0, 50)) $("queue").append(text("li", (f.webkitRelativePath || f.name) + " · " + bytes(f.size)));
    if (files.length > 50) $("queue").append(text("li", "另有 " + (files.length - 50) + " 个文件"));
    note(files.length + " 个文件 · " + bytes(files.reduce((total, f) => total + f.size, 0)));
    controls();
  }
  for (const input of [$("assetFiles"), $("assetFolder")]) input.onchange = () => pick(input.files);
  function upload(file, params, progress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "api/assets/upload?" + new URLSearchParams({category, ...params}));
      xhr.responseType = "json";
      xhr.upload.onprogress = event => progress(event.loaded);
      xhr.onload = () => xhr.status === 201 && xhr.response?.sha256 ? resolve() :
        reject(Error(xhr.response?.error || "上传失败（HTTP " + xhr.status + "）"));
      xhr.onerror = () => reject(Error("连接中断"));
      xhr.send(file);
    });
  }
  $("sendAssets").onclick = async () => {
    if (busy || !files.length || !id) return;
    busy = true;
    const lock = [$("demo"), $("find"), ...$("create").elements, ...$("kind").querySelectorAll("input")];
    const enabled = lock.filter(n => !n.disabled);
    for (const n of enabled) n.disabled = true;
    controls();
    const total = files.length, size = files.reduce((n, f) => n + f.size, 0);
    let sent = 0, count = 0;
    const bar = $("progress");
    bar.hidden = false;
    bar.value = 0;
    const server = target();
    try {
      await api("check", {server});
      for (const f of files) {
        const name = f.webkitRelativePath || f.name;
        note("正在传输 " + (count + 1) + "/" + total + " · " + f.name);
        await upload(f, {id, type: kind, name, batch, server}, n => { bar.value = (sent + n) / (size || 1); });
        count++;
        sent += f.size;
        bar.value = size ? sent / size : count / total;
      }
      clear();
      note("已保存 " + count + " 个文件至" + $("target").selectedOptions[0].text);
    } catch (e) {
      files = files.slice(count);
      $("queue").replaceChildren(...files.slice(0, 50).map(f => text("li", f.webkitRelativePath || f.name)));
      note(e.message + " 已完成 " + count + "/" + total + "，可重试剩余文件。", true);
    } finally {
      bar.hidden = true;
      await refresh();
      busy = false;
      for (const n of enabled) n.disabled = false;
      controls();
      if ($("demo").value !== id) window.assetPanel.select($("demo").value);
    }
  };
  window.addEventListener("beforeunload", event => {
    if (busy) { event.preventDefault(); event.returnValue = ""; }
  });
  controls();
})();
