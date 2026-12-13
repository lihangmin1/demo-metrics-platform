# Demo 平台前端

首页按任务 ID 关联目录、视频和指标。同名任务各自独立。保留真实的 0 值，缺失指标显示「未记录」。
视频、任务与指标的共享读取逻辑位于 `integration.js`。页面用文本节点展示任务描述和上传文件名。

任务资料使用 `manage.html?id=<任务ID>#vla`、`#codePolicy` 或 `#codeSkill` 直达对应分类。原有 `#vla` 链接和 `?type=intervention#vla` 继续有效。
`/api/assets/list`、`/api/assets/check` 和 `/api/assets/upload` 通过 POST 传入任务 id 与 category。上传还须指定该分类允许的 type。旧版 `/api/vla/` 接口仅操作 VLA 文件。
`vla.js` 通过同源接口读取服务器列表与上传历史，按顺序发送文件。浏览器只传目标 ID，服务器地址和访问令牌由 Python 服务管理。
