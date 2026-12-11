# 机器人 Demo 指标平台

数据源为飞书 Demo List。2026-12-11 的快照含 28 条记录，其中 26 条有任务名，2 条空行跳过。[打开指标数据](data/demos.json) · [前端协作说明](FRONTEND.md)

当前数据层涵盖中英文描述、机型、负责人、阶段、模型、策略开关、成功率、平均完成时间、jerk 相对指标及视频索引。原表未填写的数值以 null 表示。视频保留文件名与飞书记录链接，播放沿用飞书原权限。

## 别人怎么使用

需要 Python 3（macOS、Linux 自带；Windows 从 python.org 安装），不需要其他依赖。

```sh
git clone https://github.com/lihangmin1/demo-metrics-platform.git
cd demo-metrics-platform
git checkout feature/demo-metrics
python3 server.py
```

浏览器打开 <http://127.0.0.1:8765/>。视频和数据都在仓库里，克隆下来即可浏览、播放、上传。

- 仓库是私有的，先让仓库管理员把你加为协作者。
- 上传视频或新建任务后，数据只在自己电脑上。要让大家看到，运行 `git add -A && git commit -m "新增 Demo" && git push`；别人 `git pull` 后就能看到。
- 同一时间多人上传再推送可能冲突，`data/updates.json` 和 `data/custom-demos.json` 是 JSON，冲突时手动合并。
- 想让局域网同事直接访问你的电脑：`python3 server.py --host 0.0.0.0`，对方打开 `http://你的IP:8765/`（只能浏览，上传仍需在运行服务的电脑上操作）。

## 更新数据

在已登录飞书 CLI 的环境，从仓库根目录运行：

```sh
lark-cli base +record-list --base-token ZTbmb3NHxaKET5sqQamcRG09nNc --table-id tblroGjlogbfG4ff --format ndjson --output ./demo-source.ndjson --overwrite --as user
python3 scripts/export.py demo-source.ndjson data/demos.json
```

导出后核对 CLI 的 has_more 为 false，再提交更新后的 data/demos.json。按记录 ID 识别任务，避免合并同名实验。

## 上传视频与录入指标

在仓库根目录运行 `python3 server.py`，打开 [本机录入页](http://127.0.0.1:8765/manage.html)，按任务名和记录 ID 选择 Demo。

- 视频分 VLA 和 Code Policy 两类，可勾选优化方式（VLA：Finetune、改良 RTC、RL 后训练、B-Spline Policy、RL 控制丝滑提速；Code Policy：Harness、RL 后训练、RL 控制丝滑提速）并填写该批视频的成功率。支持每个文件最大 50 MiB 的 MP4 和 WebM。首页左侧按类别和优化条件筛选，点击即在页面内播放。
- 指标可单独更新，包括成功率（%）、平均完成时间（秒），以及 jerk RMS、P95 和绝对峰值。三项 jerk 分别填写相对示教对应中位数的百分比，100 表示与示教相同。
- 保存会写入本机仓库的 `data/updates.json`，新视频写入 `media/`。回到目录并刷新即可查看。重新导出飞书数据后，页面仍会优先显示按记录 ID 保存的录入值。
- 如需与仓库协作者同步，提交并推送 `data/updates.json` 以及本次新增的媒体文件。录入操作不会回写飞书。

## 飞书原视频同步到本机

飞书表格里的 demo 视频和 code policy demo 视频附件可一键下载到 `media/` 并登记到 `data/updates.json`（已下载的会跳过），按飞书勾选的方法自动归入对应优化条件：

```sh
python3 scripts/sync_videos.py demo-source.ndjson
```

## 后续新增 Demo 与视频

在本机录入页选择「新建 Demo」，填写名称后点「创建并选中」。同一类别可多选视频并分批追加，每个文件最大 50 MiB。新任务目录保存在 `data/custom-demos.json`；同步到其他机器时，一并提交该文件、`data/updates.json` 和新增的 `media/` 文件。

脚本可复用下列本机接口。先运行 `python3 server.py`，请求中的 `Origin` 须与本机服务地址一致。端口变更时同步修改地址。

```sh
base=http://127.0.0.1:8765
curl --fail -H "Origin: $base" -H 'Content-Type: application/json' \
  -d '{"name":"抓取方块","descriptionZh":"改变方块初始位置"}' "$base/api/demos"
# 把响应中的 id 填在下行
id='返回的 Demo ID'
curl --fail -H "Origin: $base" --data-binary @clip.mp4 \
  "$base/api/video?id=$id&kind=demo&name=clip.mp4"
curl --fail -H "Origin: $base" -H 'Content-Type: application/json' \
  -d '{"successPct":75,"completionSeconds":14.3}' "$base/api/metrics?id=$id"
```

自动化创建时可传入稳定的 UUID 字段 `requestId`。同一请求重试返回同一记录；在同一 Demo、同一类别下重传相同文件会自动去重。指标请求只更新所传字段。
