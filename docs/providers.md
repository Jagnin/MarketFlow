# 模型供应商管理

打开[系统设置 → 模型与预算](http://127.0.0.1:8000/#settings)。左侧选择写稿模型，右侧可以让图文策划、[智能选题](intelligence.md)和[每日简报](briefings.md)跟随写稿，或为这三项单独选择同一个模型。保存后对当前工作区所有项目生效。切换模型不会改动已有稿件、历史用量或已批准版本。

**只体验操作时，可以保持本机模板。** 如果想练习模型接入、预览和确认，请用下方的隔离演示。无需账号或 API 密钥。

## 在 Windows 试用隔离演示

准备好[开发环境](../README.md)后，从项目根目录的 PowerShell 运行以下命令。

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn provider_demo:create_workspace --factory --app-dir tests --host 127.0.0.1 --port 18765 --no-access-log --no-proxy-headers
```

1. 打开[演示设置](http://127.0.0.1:18765/#settings)。点击本地模型旁的「查询模型」，确认屏幕上的回环地址。结果应包含 `offline-demo-no-ai`。
2. 选择本地模型并保存。也可以将图文策划单独指定为本地模型，把写稿保留为本机模板。
3. 在「AI 写稿」选择虚构资料、主题和平台，选择本地模型。预览中核对接收地址和全部内容，确认后查看任务结果。小红书稿件可再试「AI 图文策划」。
4. 此演示使用真实的本机 HTTP 请求与独立临时数据库。测试服务只返回标有「模拟」的固定样例，没有运行 AI 推理。按 Ctrl+C 正常退出后，演示数据库会被清理。不要放入私人资料。

## 配置真实模型

只有工作区所有者可以在项目根目录的 `.env` 中授权供应商。已有配置请直接编辑，勿用 [示例文件](../.env.example) 覆盖。进程中的同名环境变量优先。不要把密钥填进模型名、地址、聊天或截图。

- `MARKETFLOW_GENERATOR` 指定本机默认方式，也授权该选项。未配置时为 `mock`。原先只设置 `deepseek` 和密钥的配置可以继续使用。
- `MARKETFLOW_PROVIDERS` 用英文逗号列出其他允许选用的模型。例如，保留 `MARKETFLOW_GENERATOR=mock`，设置 `MARKETFLOW_PROVIDERS=deepseek,kimi,local`，即可在配齐参数后自行选择。只填密钥不会授予调用权限。
- 想关闭所有文本模型，把两项都设为 `mock`，检查进程变量后刷新设置。关闭本机绘图另用 `MARKETFLOW_LOCAL_ART=off`。已发出的请求无法撤回。
- 保存文件后点「刷新设置」。已有工作区偏好优先于默认值，可在页面重新选择。缺少授权、密钥、有效地址或必要费率时，对应服务会停用。不会自动改投其他供应商。图文策划如果单独指定了不可用的模型，会暂停 AI 策划。

| 选项 | 本机配置 | 使用范围 |
| --- | --- | --- |
| `mock` 本机模板 | 无 | 离线生成模板文稿，手动编辑图文方案 |
| `deepseek` DeepSeek | `DEEPSEEK_API_KEY` | 固定地址 `https://api.deepseek.com` 和模型 `deepseek-flash` |
| `kimi` Kimi | `KIMI_API_KEY`、`KIMI_MODEL`、`KIMI_INPUT_RATE`、`KIMI_OUTPUT_RATE` | 使用 [Kimi Chat Completions](https://platform.kimi.com/docs/api/chat)，地址固定为 `https://api.moonshot.cn/v1` |
| `compatible` 兼容接口 | `COMPATIBLE_BASE_URL`、`COMPATIBLE_API_KEY`、`COMPATIBLE_MODEL`、`COMPATIBLE_INPUT_RATE`、`COMPATIBLE_OUTPUT_RATE` | 仅限已核实、已获授权的 HTTPS 服务，格式为 `https://域名/v1`。使用该服务的独立密钥 |
| `local` 本地模型 | `LOCAL_BASE_URL`、`LOCAL_MODEL` | 地址格式为 `http://127.0.0.1:端口/v1`，不附带密钥。须自行启动并确认服务不会转发资料 |

每种类型目前只配置一组模型和地址。不会读取其他桌面应用的账号或认证信息。服务需支持非流式 `POST /chat/completions`、`messages`、`max_tokens` 和标准文本回复。只使用完整的正文。策划还需返回指定张数的结构化 JSON。接入不包含工具调用、自动重试、自动切换和模型下载。Z-Image Turbo 仍走独立的绘图流程。

## 查询、授权和计费

**查询模型**需要单独确认。后端向显示的地址请求一次 `GET /models`，只核对所选模型标识，不发送稿件，也不保存完整列表。能列出模型并不能证明生成权限、余额或响应格式正确。部分网关可能未实现此接口。参见 [Kimi 模型列表](https://platform.kimi.com/docs/api/list-models)。

**实际生成**需再次确认。预览列出具体的模型、目的地址、发送内容、请求次数和预估费用。写稿与 AI 简报每份请求一次，图文策划一次请求整组，智能选题一次请求三个候选。确认票有效期 5 分钟，仅可用一次。模型、目标、密钥、费率、有效预算或相关[提示词版本](prompts.md)变化后需要重新预览。排队和批量执行时还会重新核对设置。切换服务不会让未完成任务继续发往新地址。

- 所有项目的云端写稿与策划共用每日和每月预算。Kimi 与兼容接口的费率用**每百万 token 的人民币金额**填写，输入和输出各填一个正数，最多两位小数。确认所用模型的计费档位，无法用单一费率覆盖时请先停用该选项。
- DeepSeek 沿用每百万输入 2 元、输出 8 元的预估参数，按高峰、输入缓存未命中的价格保守估算。请在启用前核对[官方定价](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)。
- 预留按输入 UTF-8 字节数加 256 与最大输出量估算。收到有效用量回执后按配置费率计算，向上取整至微元。无回执时保留当次预留。回执超出单次预留会停止剩余请求。估算与服务商结算可能不同，预算无法限制已发出请求的实际扣费。
- 本机推理在 MarketFlow 中按零元记录，不使用云端预算。回环地址只证明首个接收方在本机，是否使用远端服务取决于该软件的配置。请先查明其行为。
- 供应商和模型标识会随生成结果保存。密钥留在本机配置与后端内存中，云端请求通过对应服务的授权头传递。日志和报告不包含密钥、服务地址、提示词或模型原始响应。遇到问题先查看[运行日志](logs.md)并核对用量，避免重复计费。
