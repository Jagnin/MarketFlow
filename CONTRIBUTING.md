# 参与 MarketFlow

先阅读 [README](README.md) 和[本地开发指南](docs/development.md)。普通问题可在 [Issues](https://github.com/Jagnin/MarketFlow/issues) 提交。涉及越权、密钥泄露或安装包异常，请用[私密漏洞报告](SECURITY.md)。

## 开始一次改动

在 Windows 上准备 Git、Python 3.15 x64、Node.js 24 和 Chrome。使用个人分支，每次集中解决一个问题。在仓库根目录执行以下命令。

```powershell
py -3.15 run.py --setup-only
py -3.15 check.py
```

首次准备会联网下载依赖。日常测试使用虚构资料，不需要真实账号、付费模型或安装桌面版。浏览器测试会启动独立的本机服务。修改安装或发行逻辑时，参阅[发行指南](docs/releasing.md)。

## 提交前

- 描述用户会看到的变化、复现或验收步骤、测试结果和尚未验证的内容。涉及界面时，只附虚构样例截图。
- 保持本机默认可用，保护人工审核、数据迁移与付费确认边界。修复问题时添加相应回归测试。
- 检查 `git diff --cached` 和 `git status --short`。不要包含真实配置、账号、日志、数据库、客户资料、模型权重、签名材料或安装包。需要新增配置项时只更新脱敏的 `.env.example`。
- 请确认有权提交代码和素材。项目使用 [Apache-2.0](LICENSE)，有意提交给本项目的贡献适用该许可第 5 条。保留已有版权和归属声明，修改后再分发时按许可标注变更。引入第三方组件请说明来源、版本和许可，检查随包声明。

更详细的开发与故障排查记录见 [docs/development.md](docs/development.md)。
