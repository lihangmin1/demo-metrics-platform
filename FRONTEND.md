# Claude 前端任务

在仓库根目录实现 index.html，以中文展示机器人 Demo。通过相对地址 data/demos.json 加载 {demos: [...]}。页面应可本地静态运行，支持任务名称或描述搜索、按机器和阶段筛选、查看各项指标及原记录。用 id 而非名称标识记录，两个 insert block 对应不同实验。缺失指标显示「未记录」，保留真实 0；按成功率排序时空值放最后。

每条记录包含 id、name、descriptionZh、descriptionEn、machines（数组）、stage（数组）、model、owners（姓名数组）、flags、metrics、videos 和 sourceUrl。flags 的 rtc、finetune、rl、harness、bspline、smooth 对应表内六个复选框。metrics.successPct 已是百分数，completionSeconds 单位秒，jerkPct 的 rms / p95 / peak 是相对示教对应中位数的百分比（100 表示与示教相同）。metrics.raw 保留原文。

videos.demo 和 videos.codePolicy 是附件文件名数组；sourceUrl 可打开对应飞书记录，在有权限的账号下查看原视频。渲染时将文本作为纯文本处理。实现加载、失败、筛选为空的状态，适配手机。开发完成后用 python3 -m http.server 8000 本地检查，提交 index.html 至 feature/demo-metrics。
