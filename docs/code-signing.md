# Code signing policy

## 用户如何验证下载

**MarketFlow 的 Windows 候选版尚未进行代码签名。** 只从 [Jagnin/MarketFlow 的 Releases](https://github.com/Jagnin/MarketFlow/releases) 获取安装包。未签名时，Windows 可能显示「未知发布者」。请勿关闭系统安全防护或导入来历不明的根证书。

在下载目录打开 PowerShell，替换成实际下载的文件名。以下命令只读文件，不执行安装程序。

```powershell
$file = '.\MarketFlow-0.1.0-rc.2-windows-x64-setup.exe'
(Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash
Get-AuthenticodeSignature -LiteralPath $file | Select-Object Status, SignerCertificate
```

逐字核对发行说明和对应 `.sha256` 文件中的校验值，忽略大小写。当前未签名程序的预期状态为 `NotSigned`。SHA-256 帮助核对字节是否一致，无法独立证明发布者身份。来源、校验值或签名状态有疑问时请停止安装，通过[私密渠道](../SECURITY.md)反馈。

## 维护者与审批

- [Jagnin](https://github.com/Jagnin) 维护上游、复核外部变更，并决定是否发布。贡献者通过 PR 提交变更，不能据此获得发行权限。当前没有签名证书或已获授权的签名服务。
- 测试和构建任务默认只读。只有从上游主分支明确请求候选草稿，独立任务才可写入发行草稿。打包、批准稿件和发布软件是三项不同的操作。维护者核对提交、附件、测试和中文说明后再决定是否公开。
- 禁止将私钥、证书密码、访问令牌、签名服务凭证放入源码、测试、发行附件或构建日志。项目不接受用户上传的任意文件进行签名。

## 引入签名前

若申请 [SignPath Foundation](https://signpath.org/terms)，应先核对项目及所有随附组件的许可、成员多因素认证、评审与签名审批安排、构建来源和[隐私政策](privacy.md)。获批后再披露服务商、证书发布者和实际签名角色。

签名接入需要单独审核。先签自有程序和卸载工具，再构建并签署安装程序，使用可信时间戳，核对预期发布者与证书链。对最终字节重新验收、生成校验值和版本清单。不得替换已公开版本的文件。现有自动化只准备未签名的候选版，稳定版及签名文件会被拦下。
