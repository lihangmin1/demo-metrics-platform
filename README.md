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
