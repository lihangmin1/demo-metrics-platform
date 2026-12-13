# 机器人 Demo 指标平台

使用 Python 3.9+，无需安装第三方依赖。在项目根目录运行 `python3 server.py`，访问 [本机平台](http://127.0.0.1:8765/)。端口已占用时可用 `python3 server.py --port 8767`。更换服务端代码后需要重新启动服务。

## 发布任务与上传资料

| 分类 | 可选资料 | 存储类型 |
|---|---|---|
| VLA | 模型权重、原始数采数据、真机推理数据、人工接入数据 | `weights`、`raw`、`inference`、`intervention` |
| Code Policy | 任务数据、生成的代码 | `policy_data`、`generated_code` |
| Code Skill | 使用的 Skill、工具包 | `skill`、`toolkit` |

1. 在「发布任务」填写名称，选择 VLA Demo、Code Policy 或 Code Skill，描述选填。点击「发布任务」即完成创建，无需上传文件或填写指标。无视频的新任务也会出现在所属分类和「任务目录」。稍后可打开详情补充对应分类的视频、指标或资料。历史任务保留原分类。
2. 在「上传任务资料」选择分类和文件类型。切换任务或分类会清空待上传的文件选择。已上传的文件不受影响。策略代码、Skill 和工具包只作为文件存储，平台不会执行它们。
3. 确认目标服务器，点击「测试连接」。默认只有本机存储。
4. 选择一个或多个文件，或选择整个文件夹。核对任务和资料类型后保存。各类资料可独立上传，无需先上传视频。文件夹保留相对路径，不记录空目录，忽略 .DS_Store。请核对目录内容，避免误传凭据或个人文件。
5. 展开上传记录查看批次、存储目录、文件路径和 SHA-256。每次选择新文件都会生成新批次。失败后可在当前页面重试剩余文件，中断的单个文件会从头传输。

单个资料文件最多 256 GiB。服务器按 1 MiB 分块读写，目录结构为 `<任务ID>/<类别>/<批次UUID>/<相对文件名>`。默认本机文件目录为 `.vla/files/`，可以在启动前设置 `VLA_DATA_DIR` 将 .vla 整体换到独立数据盘。文件系统需支持硬链接。上传记录单独存在该目录下的 `uploads.sqlite3`，每个任务的各个分类独立显示最近 100 个文件，类型计数覆盖该任务的全部记录。请同时备份目录和索引。远程文件保存在目标机器，本机只登记上传记录。平台不会自动上传本机历史资料。

## 接入远程存储

三类资料共用同一套服务器配置。已部署旧接收端的机器需要更新并重新启动 vla.py 才能接收新增类型。旧版 VLA 文件路径和索引保持不变。接收端只提供连接测试和文件写入。支持以下两种部署方式。

- 将 `vla.py` 放到存储服务器，设置环境变量 `VLA_RECEIVER_TOKEN` 为独立的高强度随机令牌，运行 `python3 vla.py --directory /data/vla --port 8788`。服务仅监听服务器本机。使用 HTTPS 反向代理将 /vla/ 映射到 http://127.0.0.1:8788/ 并去掉 /vla 前缀，按文件大小配置请求上限、流式转发和超时。
- 也可以通过 SSH 隧道访问同一接收端。在平台机器运行 `ssh -N -L 127.0.0.1:8789:127.0.0.1:8788 user@storage-host`，目标地址填 `http://127.0.0.1:8789`。

在平台机器复制 `vla-servers.example.json` 为 `vla-servers.json`。为每台服务器填写唯一且稳定的 id、显示名称 label、实际 url 和令牌环境变量名 tokenEnv。示例中的 `VLA_LAB_TOKEN` 需要在启动 server.py 的环境里设置，值和对应接收端一致。令牌不要写进配置文件或提交到仓库。重新打开资料页后可以从下拉菜单选择目标并测试连接。普通 HTTP 仅支持回环地址。

自有服务可按同样的接口实现。请求使用 Bearer 令牌。GET /health 返回 200 和 `{"service":"vla-storage-v1"}`。PUT /files 的查询参数为 id、type、batch、name，请求体为原始文件，必须包含 Content-Length。成功后返回 201 和 JSON 字段 service、sha256、size。平台验证接收端回执后登记记录。重复传输同一批次同一路径且内容一致的文件可安全重试，内容不同返回 409。

## 视频、指标和协作

「视频与指标」支持 VLA、Code Policy、Code Skill 三类 MP4 或 WebM，单个最大 50 MiB。可分批上传并填写优化方法与成功率。汇总指标包括各类成功率、平均完成时间、相对示教的 Jerk RMS、P95 和绝对峰值。

任务目录在 `data/demos.json`，新建任务在 `data/custom-demos.json`，指标与视频索引在 `data/updates.json`，视频在 `media/`。可通过 Git 同步这些文件，三类任务资料、上传记录和服务器配置均已单独忽略。批量导入本地视频可使用 `python3 scripts/sync_videos.py 目录`，目录内按 `<任务ID>/<demo 或 codePolicy 或 codeSkill>/<文件名>` 放置视频，导入时请暂停其他编辑操作。

默认只有本机可访问。使用 `python3 server.py --host 0.0.0.0` 可在可信局域网内浏览，上传和资料管理须在服务所在电脑通过 127.0.0.1 或 localhost 操作。请勿将编辑服务直接暴露到公网。

## 本机接口

先运行 `python3 server.py`，请求中的 `Origin` 须与本机服务地址一致。端口变更时同步修改地址。

```sh
base=http://127.0.0.1:8765
curl --fail -H "Origin: $base" -H 'Content-Type: application/json' \
  -d '{"name":"抓取方块","category":"vla","descriptionZh":"改变方块初始位置"}' "$base/api/demos"
# 把响应中的 id 填在下行
id='返回的 Demo ID'
curl --fail -H "Origin: $base" --data-binary @clip.mp4 \
  "$base/api/video?id=$id&kind=demo&name=clip.mp4"
curl --fail -H "Origin: $base" -H 'Content-Type: application/json' \
  -d '{"successPct":75,"completionSeconds":14.3}' "$base/api/metrics?id=$id"
```

创建任务时 `category` 取 `vla`、`codePolicy` 或 `codeSkill`。兼容旧接口，省略分类时可关联多类视频。自动化创建时可传入稳定的 UUID 字段 `requestId`。同一请求重试返回同一记录；在同一 Demo、同一类别下重传相同文件会自动去重。指标请求只更新所传字段。

运行 `python3 -m unittest test_vla` 可在临时目录测试本机保存、独立接收端、重试与任务隔离。
