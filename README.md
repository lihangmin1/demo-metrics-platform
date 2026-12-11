# 机器人 Demo 指标平台

数据源为飞书 Demo List。2026-12-11 的快照含 28 条记录，其中 26 条有任务名，2 条空行跳过。[打开指标数据](data/demos.json) · [前端协作说明](FRONTEND.md)

当前数据层涵盖中英文描述、机型、负责人、阶段、模型、策略开关、成功率、平均完成时间、jerk 相对指标及视频索引。原表未填写的数值以 null 表示。视频保留文件名与飞书记录链接，播放沿用飞书原权限。

## 更新数据

在已登录飞书 CLI 的环境，从仓库根目录运行：

```sh
lark-cli base +record-list --base-token ZTbmb3NHxaKET5sqQamcRG09nNc --table-id tblroGjlogbfG4ff --format ndjson --output ./demo-source.ndjson --overwrite --as user
python3 scripts/export.py demo-source.ndjson data/demos.json
```

导出后核对 CLI 的 has_more 为 false，再提交更新后的 data/demos.json。按记录 ID 识别任务，避免合并同名实验。

## 上传视频与录入指标

在仓库根目录运行 `python3 server.py`，打开 [本机录入页](http://127.0.0.1:8765/manage.html)，按任务名和记录 ID 选择 Demo。

- 视频可选择 Demo 或 Code Policy 类别，支持每个文件最大 50 MiB 的 MP4 和 WebM。保存后可在对应卡片播放。
- 指标可单独更新，包括成功率（%）、平均完成时间（秒），以及 jerk RMS、P95 和绝对峰值。三项 jerk 分别填写相对示教对应中位数的百分比，100 表示与示教相同。
- 保存会写入本机仓库的 `data/updates.json`，新视频写入 `media/`。回到目录并刷新即可查看。重新导出飞书数据后，页面仍会优先显示按记录 ID 保存的录入值。
- 如需与仓库协作者同步，提交并推送 `data/updates.json` 以及本次新增的媒体文件。原有飞书视频仍从原记录打开。录入操作不会回写飞书。
