# MarketFlow

MarketFlow 是一款多平台营销工具，用 AI 辅助生成内容，发布前由人工审核。

An AI-powered marketing automation platform with multi-agent collaboration and human-in-the-loop review.

## 当前进度

**v0.1 · Phase 1 已完成。** 可以在本机创建多个产品、导入 Markdown、搜索资料、追加版本并回看历史原文。支持中文界面和明暗主题。当前首页是资料库，任务看板、起草、审核和导出仍在规划中。无需模型密钥或平台账号。

## Windows 快速启动

准备 Python 3.15（通过 `py` 启动）和 Node.js 24（含 npm）。在项目根目录的 PowerShell 中运行以下命令。

```powershell
py -3.15 run.py
```

首次启动会联网安装锁定的依赖并构建前端。在浏览器打开 [本机工作区](http://127.0.0.1:8000)，用 `Ctrl+C` 停止服务。已安装依赖、已完成构建且后端依赖锁未变时，日常启动无需联网。修改前端代码后可运行 `py -3.15 run.py --build` 重新安装并构建。

打开「松页笔记」的使用说明，切换 v1 和 v2，查看导出格式的变化。切换到「晴格清单」，观察同名的 `guide.md` 如何独立保存。所有预置资料均为虚构。希望从空白开始时，在第一次启动前复制 [.env.example](.env.example) 为 `.env`，并设置 `MARKETFLOW_DEMO=false`。

## 文档

- [本地开发与测试](docs/development.md)
- [第一版范围和验收步骤](docs/mvp.md)
- [技术方案、目录和开发顺序](docs/architecture.md)
- [虚构的 Markdown 测试资料](examples/README.md)

## 数据边界

公开仓库只保存代码、文档和可公开的虚构样例。不要提交实际业务资料、客户信息、运营记录、密钥、登录凭据、数据库或未经授权的素材。本地覆盖项放入被 Git 忽略的 `.env`。数据库默认保存在 `var/marketflow.sqlite3`，未加密。当前版本面向可信的本机单用户环境，没有账号体系，请勿转发端口或暴露到公网。

现阶段只使用虚构资料进行本地模拟。任何真实费用、外部发送、平台授权或敏感资料处理都需要事先取得相应授权。开源许可证待项目所有者选定。
