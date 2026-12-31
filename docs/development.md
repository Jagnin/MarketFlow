# 本地开发与测试

## 日常使用

在仓库根目录打开 PowerShell。首次安装需要访问 Python 和 npm 软件源。脚本只在项目内建立 `.venv` 和 `frontend/node_modules`，不会修改系统 PATH。

```powershell
py -0p
node --version
npm.cmd --version
py -3.15 run.py
```

浏览器访问 [http://127.0.0.1:8000](http://127.0.0.1:8000)。关闭页面不等于停止后端，在启动它的终端按 `Ctrl+C`。下次重新运行同一条命令即可。8000 被占用时，先确认是否已经启动 MarketFlow，避免重复启动。不要随意结束别的程序。

- `py -3.15 run.py --setup-only` 仅准备环境，不启动服务。
- 启动时按文件内容比对源码、配置、依赖清单和构建产物，检查页面引用的本地脚本、样式及图标是否存在。第一次使用新版会重建一次。只有前端源码变化时，优先使用已安装的依赖。缺少依赖时可能需要联网。构建失败不会把新页面标记为可复用。
- `py -3.15 run.py --build --setup-only` 强制重新准备依赖并构建前端。可用于修复损坏的本机依赖。
- 首次启动默认导入虚构资料。复制 `.env.example` 为 `.env` 可修改配置。进程环境变量优先，其次是 `.env`，最后使用代码默认值。已有项目时不会再次填充演示资料。
- 想试空白资料库时，在独立的 PowerShell 窗口设置 `$env:MARKETFLOW_DATA_DIR = 'var/blank'` 和 `$env:MARKETFLOW_DEMO = 'false'`，然后启动。原数据库会保留。关闭该窗口后，其他会话不受影响。
- 数据库默认保存在 `var/marketflow.sqlite3`。运行 `.\.venv\Scripts\python.exe backend/maintenance.py backup` 创建包含已提交数据的单文件快照。详见[备份、验证与恢复](reliability.md)。数据库和备份均未加密，不要提交到 Git。

## 从一次导入读懂项目

假设为“松页笔记”添加第二版说明。浏览器选中的文件只会在按下「保存新版本」后发送给本机后端。

1. [Forms.tsx](../frontend/src/features/library/Forms.tsx) 处理选文件、拖放和输入提示。[api.ts](../frontend/src/shared/api.ts) 把文件与来源说明放在同一个请求中。
2. [main.py](../backend/app/main.py) 限制本机来源和请求大小。[api.py](../backend/app/library/api.py) 接收文件，把工作交给 [markdown.py](../backend/app/library/markdown.py) 校验编码、字节数和内容。导入后按标题与段落读取，并记录起始行。
3. [service.py](../backend/app/library/service.py) 先验证项目归属，再比较内容摘要。摘要用于判断重复，Windows 与 Unix 的不同换行方式不会产生两个版本。UTF-8 BOM 会在读取时去除。原文保留原来的换行。
4. [models.py](../backend/app/library/models.py) 定义项目、资料、资料版本三张表。一次写入使用一个事务。即使中途失败，也不会留下只创建了资料名称、却没有正文的记录。
5. [Reader.tsx](../frontend/src/features/library/Reader.tsx) 用项目 ID、资料 ID 和版本号重新取回快照。阅读模式展示标题、段落和代码块，不会解析远程图片和内嵌 HTML。列表标记等排版以「原文」视图为准。

可以尝试改动入门教程的一个句子，用「添加版本」导入副本，然后再切回原版。观察为什么版本号会变、项目与资料的 ID 保持不变。

## 从一份稿件读懂审核

1. [工作台](../frontend/src/features/review/Workbench.tsx) 根据当前项目查询看板。点击卡片打开 [审核页](../frontend/src/features/review/ReviewPage.tsx)。直达链接形如 `#review/1/3`，代表项目 1 下的稿件 3。
2. [读取逻辑](../backend/app/review/read.py) 用最新稿件版本及其最后一条审核记录计算状态。版本没有决定时处于草稿状态，退回后同样回到草稿。
3. [操作规则](../backend/app/review/service.py) 同时核对稿件版本号和最后一条审核记录的编号。在两个窗口打开同一份待审核稿，一边退回再提审，另一边仍会被拒绝批准。虽然正文版本没有变化，审批记录已经变化。
4. [审核测试](../backend/tests/test_review.py) 直接访问接口，检查未批准导出、跨项目修改和旧版操作都会被拒绝。[浏览器测试](../frontend/e2e/review.spec.ts) 从表单开始，检查下载文件与批准的内容一致。

## 从三张配图读懂版本与顺序

1. [批量制图窗口](../frontend/src/features/review/BatchStudio.tsx) 用[本地规则](../frontend/src/features/review/batchDrawing.ts)为每张图预填描述，依次调用单张绘图接口。已生成预览只在描述和比例匹配时复用。点「采用整组配图」后才提交 `POST /cover/batch`。批量导入也走这条接口。这里的路径都相对于 `/api/products/{product_id}/review/{run_id}`。
2. [图片接口](../backend/app/review/covers.py) 校验文件并锁定当前版本，[保存逻辑](../backend/app/review/gallery.py) 检查数量和重复文件。假设已有封面 A，这次采用 B 和 C，就一次生成包含 A、B、C 的新版草稿。
3. [排序窗口](../frontend/src/features/review/ImageOrder.tsx) 将 C 设为封面时，向 `POST /cover/order` 提交 `order: [3, 1, 2]`，每个数字都是保存前的位置。保存后的新版顺序是 C、A、B。这时查询新版的 `position=2` 就得到 A，而查询上版的同一位置仍得到 B。
4. [逐张审核窗口](../frontend/src/features/review/ImageApproval.tsx) 将本次已确认的位置暂存在浏览器中。点「确认批准」后，[审核逻辑](../backend/app/review/service.py) 核对 `revision`、`event_id` 及 `checked_images`。三图稿件必须恰好覆盖 1、2、3，每个位置一次。提交、退回和单图批准都不传这个列表。
5. 在项目根目录运行 `.\.venv\Scripts\python.exe -m pytest backend/tests/test_gallery.py -q`，可单独验证[多图接口与迁移](../backend/tests/test_gallery.py)。测试使用临时库和虚构图片。

## 从图文策划到整组采用

以下路径相对于 `/api/products/{product_id}/review/{run_id}`。用[策划窗口](../frontend/src/features/review/PlanStudio.tsx)对照[策划接口](../backend/app/planning/api.py)阅读。仅当前小红书稿件可用。

| 操作 | 本机接口 | 数据变化 |
| --- | --- | --- |
| 打开、保存 | `GET /plan?revision=…`、`POST /plan/save` | 首次无方案，浏览器从正文提取模板。保存时核对稿件 `revision`、审核记录 `event_id` 和方案 `version`（初始为 0）。仅方案版本递增，旧窗口不能覆盖新方案 |
| 预览 | `POST /plan/preview` | 后端从当前稿件[组装消息](../backend/app/planning/prompt.py)，检查预算，签发单次有效的确认凭据。凭据保留在当前进程，最长 5 分钟，与写稿凭据分开。显示估算金额，不占预算、不外发 |
| 确认调用 | `POST /plan/confirm` | 携带预览凭据和 `confirm_charge: true`。[策划服务](../backend/app/planning/service.py)再次检查稿件、审核状态和共享预算，预留后调用一次所选文本模型。校验 JSON 字段、张数和当前稿件状态，返回建议供编辑，不自动保存方案 |
| 本机成图 | `POST /cover/generate` | [绘图逻辑](../frontend/src/features/review/usePlanArt.ts)按位置、画幅和完整提示词匹配底图。改字时复用匹配的底图，通过[浏览器排版](../frontend/src/features/review/planDrawing.ts)生成 PNG |
| 整组采用 | `POST /cover/series` | 窗口先保存方案，再按顺序提交底图、成图、两处文字布局、`plan_version` 和替换确认。[采用逻辑](../backend/app/review/series.py)核对版本、图片、张数、顺序与文字。一处失败就回滚本次图片和稿件写入，先前保存的方案仍在 |

[PNG 编码](../frontend/src/features/review/lettering.ts)优先使用浏览器的异步接口。对不超过 200 万像素的图片，若 1.5 秒仍未收到结果，就从同一画布直接编码。较大图片最多等待 20 秒，避免额外复制大图。两种路径都只返回一份结果，编码过程不会重新绘图或提交稿件。

在根目录运行以下命令，分别验证[策划与预算](../backend/tests/test_planning.py)、[整组采用](../backend/tests/test_series.py)和[浏览器操作](../frontend/e2e/planning.spec.ts)。测试使用临时库和模拟响应，无需真实密钥、模型权重或平台账号。手动验收见 [A25 至 A28](mvp.md#第一版验收清单)。

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_planning.py backend/tests/test_series.py -q
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test -- planning.spec.ts
```

## 从一次模拟发布读懂版本检查

1. [前端接口](../frontend/src/features/publishing/api.ts) 读取当前项目的队列、记录和可选账号。[发布预览](../frontend/src/features/publishing/Preview.tsx) 按稿件编号和版本号读取原文及配图，沿用审核模块的导出检查。
2. [后端接口](../backend/app/publishing/api.py) 的前缀是 `/api/products/{product_id}/publishing`。确认模拟时，浏览器将稿件版本、审核记录编号、账号编号和名称、上次已撤销记录的编号传给 `/{run_id}/simulate`。首次模拟的 `previous_id` 为 `null`。
3. [业务规则](../backend/app/publishing/service.py) 复用审核模块的 `lock_current`，在写锁内检查批准状态及账号。假设两个窗口同时打开队列，窗口甲模拟发布后又撤销，窗口乙仍持有旧的 `previous_id`。即使稿件版本和审核决定都没变，窗口乙也须刷新后重新确认。
4. [单篇数据](../frontend/src/features/publishing/PostMetrics.tsx) 用 `null` 表示未知，允许 0。回填和撤销都带上模拟记录的 `version`，它与稿件的 `revision` 独立。可以运行 `.\.venv\Scripts\python.exe -m pytest backend/tests/test_publishing.py -q` 查看[接口测试](../backend/tests/test_publishing.py)。

## 小红书助手怎样区分打包与登记

1. **准备素材。** 发布中心的 `POST /{run_id}/bundle` 只需要稿件版本 `revision` 和审核记录编号 `event_id`。[打包逻辑](../backend/app/publishing/xhs.py) 复用审核模块的批准检查，再核对平台和图文。读取批准版的标题、正文和有序图片编号后即释放写锁，随后按顺序逐张读取原文件并写入 ZIP。
2. **手动登记。** `POST /{run_id}/manual` 在模拟发布的字段之外还需要 `note_url` 和 `checked: true`。[输入检查](../backend/app/publishing/schemas.py) 只从支持的长链接提取笔记编号，统一保存为 `/explore/` 形式的完整地址。用户自行确认账号与发布结果，服务端不打开链接。
3. **验证边界。** 在临时数据库中使用虚构账号和笔记编号测试登记。检查外部入口时只核对链接目标，避免浏览器实际访问平台。打包、打开平台与登记是三个独立动作，前两个动作都不能把稿件移出队列。

## 开发模式

完成环境准备后，在两个终端分别启动服务。开发页面使用 [127.0.0.1:5173](http://127.0.0.1:5173)，前端请求由 Vite 转发到 8000。不要同时运行另一个占用 8000 的实例。

```powershell
# 终端一，在仓库根目录
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --app-dir backend --host 127.0.0.1 --port 8000 --reload --reload-dir backend --no-access-log
```

```powershell
# 终端二，在仓库根目录
npm.cmd --prefix frontend run dev
```

后端依赖清单见 [pyproject.toml](../backend/pyproject.toml)，可复现安装使用 [requirements.lock](../backend/requirements.lock)。数据库升级由 [db.py](../backend/app/db.py) 在启动时执行。后续修改表结构时，应在 `backend/migrations/versions/` 增加新的 Alembic 迁移，并保留旧脚本。

## 自动化测试

在项目根目录准备环境并运行完整检查。首次准备需要联网，浏览器测试需要本机安装 Chrome。

```powershell
py -3.15 run.py --setup-only
py -3.15 check.py
```

[检查脚本](../check.py)依次检查依赖、Python 代码与格式，执行后端与发行工具测试、TypeScript 类型检查、前端生产构建和浏览器测试。任何一步失败都会停止并返回非零状态。脚本不安装依赖，运行时会去掉应用的环境变量和自定义图片测试路径。要专门测试指定图片，请按下文的方式单独运行对应浏览器用例。

[Windows CI](../.github/workflows/ci.yml) 为推送到 `main`、拉取请求和手动触发准备同一组检查。它使用只读仓库权限，不需要 DeepSeek 密钥、模型权重或平台凭据。修改工作流后仍需在 GitHub Actions 中验证云端结果。

排查单个步骤时可分别执行以下命令。

```powershell
.\.venv\Scripts\python.exe -m pytest backend -q
.\.venv\Scripts\python.exe -m ruff check backend
.\.venv\Scripts\python.exe -m ruff format --check backend
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test
```

后端使用临时数据库和模拟 HTTP 传输，验证适配器的请求和回执。[浏览器测试应用](../backend/tests/browser_app.py)使用独立的临时目录和固定测试配置，不加载工作区的 `.env`。真实文本和绘图模型均关闭，付费确认用例在浏览器内模拟服务器响应。浏览器测试使用独立的本机端口 18761 和本机 Chrome。要改用已安装的 Edge，在当前 PowerShell 中设置 `$env:MF_TEST_BROWSER = 'msedge'`。测试只操作虚构数据。浏览器测试读取最近一次构建结果，因此在测试前应先构建。

## 交接记录

Phase 1 已完成本地资料库、首次迁移和 Windows 启动入口。已验证同名资料隔离、无效文件处理、内容去重、并发顺序编号、重启后读取旧版本、明暗主题、窄屏导航和预览不发外部请求。

Phase 2 实现单份和多平台起草，见 [写稿、预算与排错](writing.md)。测试覆盖选段、旧版引用、跨项目隔离、刷新恢复、整组预算预留、单次确认、无回执与中途失败。真实模型的质量和账单需在授权后另行评估。

Phase 3 实现看板、独立改稿、退回、批准和导出。迁移 [0003_review](../backend/migrations/versions/0003_review.py) 将旧库中成功的原稿建立为第 1 版草稿，保留原文、引用与生成记录。失败或未完成的调用不会出现在看板。升级前应先备份数据库。回退迁移会删除审核和改稿历史。

Phase 4 增加 [0004_accounts](../backend/migrations/versions/0004_accounts.py) 和 [0005_covers](../backend/migrations/versions/0005_covers.py)。账号中心只保存名称与手工输入的数据。测试用临时库验证归档恢复、重复录入和跨项目隔离。配图测试覆盖审批失效、图片校验、超时、历史图片和逐字节导出。浏览器测试模拟生成耗时，检查切到工作台后能返回原稿采用配图。

[0006_cover_text](../backend/migrations/versions/0006_cover_text.py) 给配图增加可空的底图引用和排版参数。旧配图可以作为底图继续排版。前端的 [lettering.ts](../frontend/src/features/review/lettering.ts) 负责排版，[CaptionEditor.tsx](../frontend/src/features/review/CaptionEditor.tsx) 负责用户操作。后端 [lettering.py](../backend/app/review/lettering.py) 处理识别、采用和恢复。Windows 识别组件不可用时仍能手动校正。

浏览器用例 `lettering.spec.ts` 默认使用本机测试页截图模拟识别，验证预览和下载的 PNG 字节、改字重审、底图恢复、手动框选和窄屏布局。若要单独实测 Windows OCR，可在当前 PowerShell 中将 `MF_ART_FIXTURE` 指向一张只有顶部约 25% 区域含单行中文的虚构 PNG，再运行 `npm.cmd --prefix frontend test -- lettering.spec.ts`。测试输出在已忽略的 `frontend/test-results/`。结束后执行 `Remove-Item Env:MF_ART_FIXTURE`。

绘图安装与实测方法见 [账号与本机绘图](local-art.md)。自动化测试不下载权重，不消耗 GPU。若默认软件镜像缺少锁定的 Pillow 或 WinRT 安装包，可以在独立 PowerShell 中设置 `$env:PIP_INDEX_URL = 'https://pypi.org/simple'`，再执行 `py -3.15 run.py --setup-only`。

Phase 5 新增[本机模拟发布中心](publishing.md)。迁移 [0007_publishing](../backend/migrations/versions/0007_publishing.py) 建立 `publication_simulations` 表和索引。升级时不填充模拟记录，已有批准稿按当前状态进入队列。回退此迁移会删除模拟记录和单篇数据。发布中心没有平台客户端，功能验收见 A12 至 A15。

Phase 5.1 新增[小红书发布助手](publishing.md#小红书发布助手)。迁移 [0008_xhs_assistant](../backend/migrations/versions/0008_xhs_assistant.py) 为 `publication_simulations` 增加可空的 `note_url` 字段和唯一索引。旧模拟记录的链接为空。仍有笔记链接时迁移会拒绝回退，避免旧程序把手动登记误标为模拟。功能验收见 A16 至 A18。

Phase 5.2 新增[小红书多图](local-art.md#小红书多图)。迁移 [0009_gallery](../backend/migrations/versions/0009_gallery.py) 保留已有的 `revisions.cover_id` 作为第 1 张，新增 `revision_images` 关联第 2 至 9 张。审核表增加可空的 `review_events.checked_images`。旧单图稿件及审批不需要重写。只要当前或历史版本存在多图，迁移就会拒绝回退，即使最新一版已减至一张。功能验收见 A19 至 A24。

Phase 5.3 新增 [AI 图文策划](local-art.md#ai-图文策划)。迁移 [0010_planning](../backend/migrations/versions/0010_planning.py) 按稿件版本保存 `saved_plans`，用 `plan_charges` 记录付费尝试和用量，不保存完整请求或原始回包。任一表有记录时拒绝回退迁移，避免丢失方案或费用记录。

后续按 [验收清单](mvp.md) 完成整机断网演练和人工耗时记录。当前没有删除、覆盖或跨项目移动资料的入口。项目名称可在「项目设置」中修改。多个浏览器窗口之间需要手动刷新。请继续使用虚构样例。

## Phase 5.4 智能排版

[迁移 0011](../backend/migrations/versions/0011_brand.py) 新增 `product_brands` 和 `saved_plans.brand`。项目下的 `GET /brand` 与 `POST /brand` 读取和保存带版本号的默认值。方案另存一份样式。采用时，服务端按方案逐张核对文字、品牌、版式、要点和页码，只复用当前稿件同位置且字节一致的原件。已保存成图不依赖后续默认值。SQLite 在同一事务内执行整条迁移链，遇到会丢失数据的降级会拒绝并回滚。

[版式选择](../frontend/src/features/review/brand.ts)、[文字适配](../frontend/src/features/review/brandText.ts)和[画布绘制](../frontend/src/features/review/brandPaint.ts)均在浏览器运行。测试使用临时数据库。操作见[品牌设置](brand.md)。

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_brand.py backend/tests/test_brand_series.py -q
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test -- brand.spec.ts
```

## Phase 6.1 工程化与稳定性

- [数据库启动流程](../backend/app/db.py)在同一事务内取得 SQLite 写锁、核对版本、备份旧库并升级，避免备份完成后又写入新的记录。[版本检查](../backend/app/schema.py)用仓库中的迁移脚本在内存里生成对应版本的空库，按它核对必需的表和字段。校验通过不等于能找回之前被人为删除的记录。
- [备份测试](../backend/tests/test_backup.py)覆盖在写入日志尚未合并时创建快照、已批准文稿恢复、升级失败回滚、坏库拦截和拒绝覆盖已有目录。[数据库状态测试](../backend/tests/test_database_status.py)覆盖连接被占用、版本记录丢失和查询失败时的提示。
- [离线恢复测试](../backend/tests/test_offline_workflow.py)在测试进程里拦截外部网络连接。导入、两稿分别审批和资料更新之后，重新创建应用，逐字节比对获批导出结果。该用例覆盖 A7、A8 的后端路径，整机断网与人工耗时仍待验收。
- [启动器测试](../backend/tests/test_launcher.py)使用虚拟项目检查内容变化、构建失败、缺失资源和离线复用。下一步在 GitHub Windows 运行器上验证从空环境安装和浏览器测试，记录首次失败时的具体步骤，不要用自动重试隐藏失败。

## Phase 6.2 后台任务管理

体验步骤见[任务与中断恢复](jobs.md)。前端在六个原有生成入口增加 `X-MarketFlow-Job` 请求头。写稿支持单份和批量本机模板、单份和批量付费确认，此外还有图文策划付费确认与单张本机绘图。旧调用方省略该请求头时仍走原有同步流程。

1. [前端提交](../frontend/src/features/jobs/api.ts)为每次操作生成一个 UUID。后端接收后返回 HTTP 202 和任务编号，浏览器按编号查询状态，成功后另取原格式的 JSON 或 PNG。前端网络重试仅用于读取。请求已到达服务但响应丢失时，先在任务中心核对记录。
2. [入队检查](../backend/app/jobs/submission.py)以项目和 UUID 去重。同编号、同路径及相同参数返回原记录，改用其他参数返回 409。相同请求换编号且前一个仍在执行时也拒绝。检查顺序保证队列满或重复请求不消耗一次性付费确认。用户分别确认两份新预览属于两次独立授权。
3. [运行器](../backend/app/jobs/runtime.py)用两个单线程执行器分别处理文本与绘图，合计最多 32 个任务。每个后台操作使用独立的数据库会话。等待模型响应或绘图时释放 SQLite 写锁。工作区文件锁防止其他服务进程把正在执行的任务误判成中断。
4. [状态记录](../backend/app/jobs/state.py)把每份稿件和进度写入同一个数据库事务。每次外发前在写锁内检查取消状态并标记即将发送的调用。进程可能在写入标记之后、实际发出请求之前退出，此时系统保守地保留预估费用，需核对回执。数据库繁忙时可再次尝试写入最终状态，绝不重新执行模型调用。
5. [迁移 0012](../backend/migrations/versions/0012_jobs.py)新增 `background_jobs`，旧稿件不会补造历史任务。存在任务记录时禁止直接回退此迁移。工作区重新打开时核对未结束的任务，保留实际保存的草稿，清理确定未发送的预算。恢复过程不会启动新生成任务。

所有管理接口都在 `/api/products/{product_id}/jobs` 下。列表与单条详情通过 GET 读取，详情带事件日志。对 `/{id}/cancel` 或 `/{id}/retry` 提交 POST，模板重试需使用新的 UUID。通过 GET `/{id}/result` 获取结果，尚无可用结果时返回 409，已释放的临时结果返回 410。任务中心仅展示和跳转，保存、采用和审核仍走原稿的版本检查。

本阶段本机全量检查通过 186 个后端测试和 33 个浏览器测试。重点用例见[后台请求](../backend/tests/test_jobs.py)、[排队和并发](../backend/tests/test_job_limits.py)、[重启恢复](../backend/tests/test_job_recovery.py)、[任务中心](../frontend/e2e/jobs.spec.ts)、[预览与底图](../frontend/e2e/job-previews.spec.ts)和[重新载入策划](../frontend/e2e/plan-resume.spec.ts)。外部模型和绘图均用替身，真实费用、显卡长时间压力及云端 CI 尚未验证。

## Phase 6.3 统一系统设置中心

操作说明见[系统设置](settings.md)。设置属于工作区，未创建项目时也能打开。可以沿着以下路径理解一次保存如何影响后台调用。

1. [设置页](../frontend/src/features/settings/Settings.tsx)先请求 `GET /api/settings`。返回本机允许的选项、实际生效值、用量和版本。表单按十进制字符串解析人民币金额，再转换为整数微元。界面没有密钥输入框。
2. [设置服务](../backend/app/system/preferences.py)在 SQLite 写锁内核对版本、预算与权限。两个窗口同时修改时，先保存的修改生效，后提交的旧版本返回 409。保存使用 `POST /api/settings`，请求只包含 `version` 和 `preferences`。将后者显式设为 `null` 可恢复默认。
3. [迁移 0013](../backend/migrations/versions/0013_settings.py)新增单行表 `workspace_settings`。没有自定义设置时沿用本机配置。表中只保存非敏感选项、设置修订号和付费确认所用的修订号。若仍有自定义设置，迁移工具会拒绝直接回退该版本。
4. [确认凭证](../backend/app/writing/confirmations.py)、[后台执行](../backend/app/jobs/submission.py)、[请求派发](../backend/app/jobs/state.py)分别拦截过期授权。更改生成方式或预算会增加付费修订号。即使关掉再打开，旧凭证也不能复用。单独调整绘图开关不增加付费修订号。模型返回后才保存真实回执和结果。
5. [备份接口](../backend/app/system/backups.py)通过 `GET /api/settings/backups` 列出备份，`POST /api/settings/backups` 确认创建，`POST /api/settings/backups/verify` 校验指定文件。接口只接受当前目录内合法的备份名，不接收路径。恢复继续由维护命令写入新目录。
6. [本机诊断](../backend/app/system/api.py)通过 `GET /api/settings/diagnostics` 按需执行，检查数据库版本、结构、外键和 SQLite 快速检查结果。常规健康检查继续用轻量的 `/api/health`。应用版本与前端包版本由测试核对。

本轮本机全量检查通过 203 个后端测试和 38 个浏览器测试。新增[工作区设置](../backend/tests/test_system_settings.py)、[付费及绘图边界](../backend/tests/test_settings_generation.py)、[本机备份](../backend/tests/test_system_backups.py)和[网页操作](../frontend/e2e/settings.spec.ts)回归用例。所有测试使用临时工作区或模拟接口，不验证真实账户状态、显卡性能或云端 CI。

## Phase 6.4 统一日志与异常管理

体验步骤见[运行日志与异常排查](logs.md)。要理解一次报错如何出现在页面上，可以按顺序读下面四处代码。

1. [请求中间件](../backend/app/events/http.py)为 API 请求分配追踪号，通过响应头 `X-MarketFlow-Trace` 返回。服务按已注册的路由、状态码和已知错误分类。[前端请求封装](../frontend/src/shared/api.ts)把合法追踪号附到报错提示中。后台任务可沿用提交请求的追踪号。
2. [事件词表](../backend/app/events/catalog.py)把固定代码映射为级别、说明和处理建议。添加新事件时，先定义代码，再在对应操作处传入已验证的编号和数值。禁止将异常对象、请求内容、路径或上游返回的文字拼进日志。
3. [日志存储](../backend/app/events/store.py)随[工作区](../backend/app/jobs/workspace.py)打开和关闭。只把结构化事件写入独立文件，读取时再校验。内存列表供查询使用，日志库不可用时继续接收新事件。业务数据库无需为日志增加迁移。
4. [运行日志页](../frontend/src/features/logs/LogCenter.tsx)通过 [日志接口](../backend/app/events/api.py) 的 `GET /api/settings/logs` 按时间、级别、来源和关键词筛选，每次读取 25 条。下一页传回上次收到的 `next_cursor` 作为 `cursor`，游标过期返回 409。仅在用户确认后，向 `POST /api/settings/logs/report` 提交 `confirmed: true` 和筛选条件，服务重新匹配并限制报告大小。

回归入口包括[日志接口与隐私边界](../backend/tests/test_event_log.py)、[并发、重启和故障降级](../backend/tests/test_event_store.py)、[任务追踪与服务异常分类](../backend/tests/test_job_diagnostics.py)和[浏览器查询与导出](../frontend/e2e/logs.spec.ts)。模拟异常时仅使用临时工作区与虚构标记，同时检查响应、日志文件和导出报告。

本轮在 Windows 本机运行 `py -3.15 check.py`，224 个后端测试和 41 个浏览器测试通过。使用模拟响应覆盖授权失败、余额不足、服务限流和主动取消，未连接真实模型服务。

## Phase 6.5 模型供应商管理

配置示例与操作步骤见[供应商说明](providers.md)。沿着一次写稿请求可以看到模型配置如何影响实际调用。

1. [本机配置](../backend/app/providers/configuration.py)读取允许使用的服务。[供应商目录](../backend/app/providers/catalog.py)分别定义内部配置和网页可见信息。前端从 `GET /api/settings` 读取 `providers`，选择 `generator` 和 `planning_generator`。旧设置缺少策划选项时，按默认值 `null` 跟随写稿。已有设置表可容纳这两个选项。
2. [设置页](../frontend/src/features/settings/ProviderOptions.tsx)显示模型、接收地址和估算费率。只有用户确认查询后，[设置接口](../backend/app/system/api.py)才处理 `POST /api/settings/providers/{provider_id}/check`，校验 `version` 和 `confirmed`，从后端取出目标地址。返回内容仅用于判断模型列表中是否有指定模型。
3. [写稿提示](../backend/app/writing/prompt.py)和[策划提示](../backend/app/planning/prompt.py)分别组织消息。[确认页](../frontend/src/features/writing/ReviewCost.tsx)按预览显示本次接收方和请求明细。提交、排队和批量派发时会复查配置，避免将旧授权用于新的地址、密钥或费率。
4. [请求适配器](../backend/app/providers/client.py)发送单次非流式请求，禁止跟随重定向和自动切换供应商。本地模型不带云端密钥。云端费率在程序中按每百万 token 多少分钱记录。每次调用的估算金额向上取整到微元。写稿和策划共用预算，模型切换不重算旧账。

本轮在 Windows 本机运行 `py -3.15 check.py`，257 个后端测试和 45 个浏览器测试通过。离线验证入口包括[供应商接口](../backend/tests/test_providers.py)、[地址、凭据与费用边界](../backend/tests/test_provider_limits.py)、[本机 HTTP 适配器](../backend/tests/test_provider_demo.py)、[设置页操作](../frontend/e2e/providers.spec.ts)和[写稿与策划确认](../frontend/e2e/provider-workflow.spec.ts)。测试使用临时配置和模拟响应，不验证真实账户、可用模型或实际账单。

## 工作区外观和可更换背景

首次打开默认使用深色模式。浏览器已有的 `mf.theme` 偏好优先，侧栏底部可切换。右上角「更换背景」在窄屏显示为图片图标。四种内置背景由 [CSS](../frontend/src/styles/background.css) 绘制，不依赖网络。

1. [背景选择器](../frontend/src/features/appearance/BackgroundPicker.tsx) 分开保存当前设置和预览状态。拖动浓度滑块能立即预览，设为 0% 可隐藏背景。取消、关闭和 Esc 都会放弃预览。保存失败时保留预览并提示重试。
2. [图片处理与存储](../frontend/src/features/appearance/background.ts) 在浏览器内解码 JPG、PNG、WebP，单个文件上限 10 MiB。长边超过 2560 像素时等比例缩小，以静态 WebP 保存。只保留一张自选图片，切换预设仍可选回。移除图片或恢复默认后，需要点「保存背景」才会清除已存副本。
3. 背景与浓度写入浏览器的 IndexedDB。同一浏览器配置、同一站点和端口下的项目共用外观。更换浏览器、端口或清除站点数据后需重新设置。图片不进入后端、SQLite 备份、模型请求或稿件导出。
4. [外观测试](../frontend/e2e/theme.spec.ts) 在临时工作区检验窄屏交互、背景持久化、取消回滚、无效文件、存储故障和网络请求。运行方法见上方「自动化测试」。

## Phase 6.6 运营数据仪表盘

操作说明和统计口径见[运营概览](dashboard.md)。本轮复用现有表，不增加迁移、定时器或第三方分析服务。

1. [仪表盘接口](../backend/app/dashboard/api.py)先开启一次 SQLite 只读查询事务，再检查项目和计算北京时间窗口。读取期间即使后台任务完成，各面板也使用同一份快照。
2. [内容与任务](../backend/app/dashboard/operations.py)通过最新稿件版本和最后审核事件汇总状态，将北京时间的日期边界换算成后台任务使用的 UTC 时间。写稿与策划按各自的用量回执和预留统计。
3. [渠道查询](../backend/app/dashboard/channels.py)仅取有效账号和所选日期的日报，单独聚合发布登记。跨帖合计可能超出 JavaScript 安全整数范围，因此以十进制字符串传输。前端[统计函数](../frontend/src/features/dashboard/statistics.ts)用 BigInt 计算账号合计。
4. [页面](../frontend/src/features/dashboard/Dashboard.tsx)按项目、天数和刷新次数区分请求，切换时丢弃旧结果。查看[接口测试](../backend/tests/test_dashboard.py)、[渠道测试](../backend/tests/test_dashboard_channels.py)、[任务与费用测试](../backend/tests/test_dashboard_operations.py)及[浏览器测试](../frontend/e2e/dashboard.spec.ts)了解边界条件。

## Phase 6.7 素材资源管理

用户操作见[素材中心](assets.md)。从一张图片在不同稿件间的复用，可以了解数据库里的「引用」如何节省存储并保留审核历史。

1. [0014 迁移](../backend/migrations/versions/0014_assets.py)沿着版本、封面、后续图片和排版底图找到所属项目。它只新增索引记录，图片字节仍保存在原表。新作品由[登记函数](../backend/app/assets/catalog.py)在保存稿件的同一事务内处理。[0015 迁移](../backend/migrations/versions/0015_templates.py)单独存储品牌模板。
2. [图片查询](../backend/app/assets/images.py)按项目筛选和分页，列表不加载图片二进制。浏览器只为可见图片请求缩略图，点击后再请求原图。列表与审核选择器共用 [AssetBrowser](../frontend/src/features/assets/AssetBrowser.tsx)。
3. [复用接口](../backend/app/assets/api.py)接收素材条目编号、素材版本、目标稿件和位置。锁定稿件后校验项目归属、当前稿件版本和最新审核事件，将原有图片交给通用配图保存流程。删除时也先获取写锁，再检查全部引用。条目编号自增且不重复使用，避免旧确认误删新素材。
4. [品牌模板](../backend/app/assets/templates.py)将选中的模板值复制为当前项目的默认设置。默认设置和已保存方案都有各自的快照，删除模板不会改变它们。
5. 回归入口包括[历史迁移](../backend/tests/test_asset_catalog.py)、[图片接口与并发](../backend/tests/test_asset_images.py)、[模板接口](../backend/tests/test_asset_templates.py)、[图库操作](../frontend/e2e/assets.spec.ts)、[跨稿复用](../frontend/e2e/asset-picker.spec.ts)和[模板预览](../frontend/e2e/asset-templates.spec.ts)。

## Phase 6.8 提示词管理

用户操作见[提示词与版本指南](prompts.md)。可以顺着一次「启用旧版」来理解两个编号的区别。

1. [数据库迁移](../backend/migrations/versions/0016_prompts.py)为每个项目、用途和平台保留版本历史。版本号标记文字，启用序号标记选择动作。从 v1 切换到 v2 再回到 v1，文字相同，启用序号已经改变。旧确认不能继续使用。
2. 在 `/api/products/{product_id}/prompts` 下，GET 返回每项历史，POST 新增并启用，PUT 指向已有版本，版本号 0 恢复内置规则。[版本服务](../backend/app/prompts/service.py)在写入事务内核对启用序号。两个窗口同时修改时，后保存的窗口收到 409。POST `/example` 使用固定虚构样本和真实消息构造函数，不签发确认凭证。
3. [写稿](../backend/app/writing/service.py)把写作和对应平台的偏好放进用户数据，[策划](../backend/app/planning/service.py)只加图文策划偏好。系统约束保持在服务端。估算和调用使用同一份消息。确认、队列执行和逐份发出前核对版本，批次中途变化时保留已完成结果并结算剩余预留。
4. AI 写稿记录保留写作和平台提示词版本号。编号 0 表示内置，空值表示旧记录或模板。初稿对比从写稿时的目标平台与项目历史找回自定义文字，不追溯旧程序的系统消息。策划建议按原有临时预览规则处理。
5. 回归测试覆盖[存储与迁移](../backend/tests/test_prompt_versions.py)、[写稿与预算](../backend/tests/test_prompt_writing.py)、[策划兼容性](../backend/tests/test_prompt_planning.py)、[编辑和冲突处理](../frontend/e2e/prompts.spec.ts)与[初稿对比](../frontend/e2e/prompt-comparison.spec.ts)。

## Phase 6.9 统一内容日历与排期

先按[日历指南](calendar.md)做一次模拟发布，再撤销。两次操作中，排期表里的计划时间始终未变。页面根据发布记录是否有效，选择要显示的日期。

1. [0017 迁移](../backend/migrations/versions/0017_calendar.py)新增排期表。独立选题保存主题、平台与稿型，关联稿件只引用不可变版本。数据库约束保证二者互斥。取消标记解除唯一性限制，同时保留取消历史。
2. 在 `/api/products/{product_id}/calendar` 下，GET 读取当前项目，POST 新建计划，PUT `/{plan_id}` 修改，POST `/{plan_id}/cancel` 确认取消。[写入服务](../backend/app/calendar/service.py)先取得 SQLite 写锁，再核对排期版本和目标。关联稿件还需核对稿件版号和审核事件。已经有发布记录的计划不能直接改动。
3. [读取逻辑](../backend/app/calendar/read.py)在同一数据库快照中取独立选题、最新稿件、仍有关联的旧版和有效发布记录。只读取必要字段，排期没有单独维护一份审核状态。新增项目或新建稿件不需要提前创建日历记录。
4. [前端日期计算](../frontend/src/features/calendar/entries.ts)按北京时间归类，使用纯日期计算月份和星期。已登记的排期只计入登记日，未登记的排期仍显示在计划日。打开页面时定期更新逾期标记，无后台发布任务。
5. 回归入口包括[接口与迁移](../backend/tests/test_calendar.py)和[日历浏览器流程](../frontend/e2e/calendar.spec.ts)。测试以临时工作区、虚构资料和模拟发布记录验证跨项目、版本变更、重复操作、闰年、时区和移动端布局。

## Phase 6.10 运营项目与场景设置

操作步骤和边界见[项目指南](projects.md)。维护时可从“把校园摄影社改名”这个操作开始读代码。

1. [0018 迁移](../backend/migrations/versions/0018_projects.py)创建可选的一对一表 `project_profiles`。项目编号仍用 `products.id`，旧资料和审核记录的关联不变。旧项目第一次读取设置时得到版本 0，不写入默认数据。数据库中已有项目配置时，降级会中止以免丢失设置。
2. [创建接口](../backend/app/library/api.py)继续接受只含名称的请求，也接受完整的 `profile`。名称与偏好在同一个事务中保存。GET `/api/products` 保持原返回结构，列表不附带各项目的偏好。GET 和 PUT `/api/products/{product_id}/profile` 读取和更新当前项目的名称及偏好。
3. [保存逻辑](../backend/app/projects/service.py)用 `BEGIN IMMEDIATE` 取得写入机会，再核对浏览器带回的 `revision`。版本不一致时返回 409。实际改动才升版，即使内容后来改回原值，旧页面也不能覆盖已保存的设置。发生异常时名称和偏好一同回滚。
4. [项目设置](../frontend/src/features/projects/ProjectDialog.tsx)区分选择场景与主动套用建议。[写稿表单](../frontend/src/features/writing/Writer.tsx)和[排期表单](../frontend/src/features/calendar/PlanDialog.tsx)只用项目偏好初始化新输入。手选值、旧稿和已保存计划优先。
5. 勾选写稿偏好后，浏览器仅增加 `project_revision`。[写稿服务](../backend/app/writing/service.py)核对版本，按白名单把五项偏好加入用户消息。预览、费用估算、模型调用共用相同消息。[确认逻辑](../backend/app/writing/confirmations.py)对每次写稿绑定项目名及设置版本，在确认、队列执行和逐份发出前复查。初稿的 `prompt_versions.project` 仅记录实际采用的偏好版本号。
6. 回归测试覆盖[项目与升级](../backend/tests/test_projects.py)、[模型预览和批次中断](../backend/tests/test_project_writing.py)与[浏览器操作](../frontend/e2e/projects.spec.ts)。测试使用隔离数据库、虚构资料和模拟模型。

## Phase 6.11 Windows 发行工程

普通用户使用[安装版](windows.md)。维护者在 Windows x64 的 Git 工作副本中准备 Python 3.15 x64、Node.js 24、Chrome、.NET Framework 4.8，再从仓库根目录运行以下命令。构建脚本用 Git 跟踪列表筛选源码，新增文件需先提交。最后一条命令会实际执行安装程序，仅在隔离验收环境运行。

```powershell
py -3.15 run.py --setup-only
py -3.15 check.py
.\.venv\Scripts\python.exe -m ruff check windows --config backend/pyproject.toml
.\.venv\Scripts\python.exe -m ruff format --check windows --config backend/pyproject.toml
.\.venv\Scripts\python.exe windows/build.py
.\.venv\Scripts\python.exe windows/verify.py
```

1. [构建脚本](../windows/build.py)在临时目录中从选定源码重建前端，不复制开发工作区的 `.env`、`var`、已有构建产物或虚拟环境。首次构建会下载 [CPython 3.15.3 Windows x64 嵌入包](https://www.python.org/downloads/release/python-3153/)、[NSIS 3.13](https://nsis.sourceforge.io/Download) 和依赖。构建缓存位于 `build/win-cache`，安装器及 SHA-256 文件位于 `dist/windows`。
2. [运行依赖锁](../windows/runtime.lock)从后端版本锁中排除开发工具，限定 Windows x64 对应的 wheel 和 SHA-256。更新依赖时同步核对具体发行文件的校验值。后端版本、前端版本、嵌入式解释器与依赖平台要一致。[许可汇总](../windows/notices.py)从实际构建使用的库读取许可文件。
3. [安装脚本](../windows/setup.nsi)仅为当前 Windows 用户写入程序、快捷方式和卸载项。升级前取得和启动器相同的互斥锁，先解压到新目录，再切换程序文件。个人目录与安装目录分开，卸载保留用户数据。
4. [原生启动器](../windows/MarketFlow.cs)负责系统托盘、单实例和打开浏览器。[本机服务入口](../windows/desktop.py)先绑定回环地址，优先 17860，遇到冲突会另选端口。健康检查通过才通知托盘打开页面。托盘通过标准输入通知服务退出，不增加 HTTP 关机接口。
5. [安装包验收](../windows/verify.py)在临时中文路径运行同一安装包的隔离模式，代替真实的桌面、开始菜单和卸载注册表写入。运行阶段从 PATH 排除系统开发工具，验证冲突保护、健康检查、重新安装、配置错误和卸载保留数据。[网页验收](../windows/verify_ui.cjs)使用构建机 Chrome 打开安装版，拦截所有非本机请求并检查写稿、审核、导出及日历。首次引导截图保存在 `build/windows-welcome.png`。
6. 正式对外发布前，另在干净的 Windows 桌面实测可见安装向导、真实快捷方式、默认浏览器、任务栏托盘和系统「已安装的应用」卸载入口。确认版本号、签名状态、更新说明、授权和随包许可。若签名或重建改变二进制，重新生成校验文件并复测。

## Phase 6.12 开源规范与发行安全

[发行指南](releasing.md)说明了从测试到草稿的操作。查看[工作流](../.github/workflows/ci.yml)、[版本与附件检查](../windows/release.py)、[草稿任务](../windows/draft.py)和[许可汇总](../windows/notices.py)。构建产物和 GitHub 草稿分开，公开发行需要人工确认。

在项目根目录运行 `.\.venv\Scripts\python.exe -m pytest windows -q` 可单独执行[许可测试](../windows/test_notices.py)和[发行测试](../windows/test_release.py)。它们使用临时文件、虚构附件和模拟 GitHub 响应，不会安装程序或上传文件。完整检查 `py -3.15 check.py` 也包含这些用例。

## Phase 6.13 稿件版本对比

阅读[使用说明](releases/0.1.0-rc.3.md)。比较以本次打开稿件时读到的当前版为准。打开对比窗口只读取既有快照，切换到配图时按需加载图片。无需数据库迁移或模型调用。

![虚构示例，左侧为已批准的历史版，右侧为修改后的草稿](images/review-compare.png)

1. [读取稿件](../backend/app/review/read.py)按素材首次出现顺序分配 `image_key`，最后按新到旧的顺序返回历史。编号只在同一稿件里可比。[配图对比](../frontend/src/features/review/ImageChanges.tsx)先匹配原位置，再从剩余图片里查找调序的素材，避免复用同一张图时重复匹配。
2. [文本比较](../frontend/src/features/review/textDiff.ts)按用户看到的字符切分，避免拆开组合表情。先去掉相同的开头和结尾，再用最多 128 步的 Myers 算法找变化。大幅改写时改为标出较大的区块，避免长文占用过多内存。浏览器不支持字符切分时整块显示差异。
3. [对比窗口](../frontend/src/features/review/RevisionCompare.tsx)仅将旧标题和正文带入[原编辑器](../frontend/src/features/review/ReviewPage.tsx)。继续使用当前版号和审核事件校验保存请求。取消不会写入，保存会产生待重新审核的草稿。遇到版本冲突，页面保留输入，用户可复制后刷新。

在前端目录运行 `npm test -- text-diff.spec.ts revision-compare.spec.ts gallery.spec.ts`，检查文字还原、长文折叠、窄屏、配图调序、复用旧稿和跨窗口冲突。完整回归在仓库根目录运行 `py -3.15 check.py`。

## Phase 6.14 自动备份与工作区恢复

阅读[操作指南](reliability.md)和[本轮更新](releases/0.1.0-rc.4.md)。没有新增运行依赖或业务库迁移。

- [备份接口](../backend/app/system/backups.py)只接受当前工作区已识别的备份文件名。[文件检查](../backend/app/system/backup_files.py)排除重定向目录、多重硬链接和未知文件。备份列表每页 20 份，校验时重新解析文件名。
- [每日计划](../backend/app/system/schedule.py)跟随工作区启动和停止。多窗口共用一个调度线程。计划与恢复记录放在业务库外，以临时文件写入后替换，恢复旧库不回退计划。
- [工作区](../backend/app/jobs/workspace.py)持有系统文件锁。安排恢复时检查在途写请求及后台任务，确认后仅允许读取、校验与撤销。浏览器随请求携带首次连接时的会话编号，防止旧标签页跨重启保存。该编号用于识别过期窗口，不提供登录认证。
- [恢复实现](../backend/app/system/recovery.py)在服务启动、业务库首次连接前执行。先将待处理标记改为执行中，再将候选文件复制到同盘临时目录，核对 SHA-256、完整性和版本，必要时升级副本。当前库备份校验通过后才替换。中断不会重放已开始的请求。文件摘要只用于核对与确认时的一致性。

在仓库根目录运行 `.\.venv\Scripts\python.exe -m pytest backend/tests/test_recovery.py backend/tests/test_schedule.py backend/tests/test_system_backups.py`，在前端目录运行 `npm run build` 和 `npm test -- backups.spec.ts settings.spec.ts`。恢复演练只使用临时目录，调度测试使用可控时钟，避免改动本机时间与真实数据。

本轮另在 Windows 临时工作区进行三次独立服务启动的浏览器演练。备份两个示例项目，添加第三个项目后安排恢复。第二次启动核对项目数回到两个，选择「恢复前」备份。第三次启动确认三个项目和新增项目名称均已恢复。见[恢复结果](images/backup-center.png)。

## Phase 6.15 市场情报与智能选题

阅读[使用指南](intelligence.md)和[第十五轮说明](releases/0.1.0-rc.5.md)。本轮未引入新的运行依赖。

1. [迁移 0019](../backend/migrations/versions/0019_intelligence.py)增加情报、选题、引用与费用四张表。情报原文保存后只能归档和恢复。选题通过关联表按顺序引用情报，不复制整段资料。存在数据时禁止直接回退此迁移。
2. [选题接口](../backend/app/intelligence/api.py)以项目编号限定访问。[模板和模型提示词](../backend/app/intelligence/prompt.py)使用相同的候选结构。[调用流程](../backend/app/intelligence/generation.py)使用独立确认票和策划模型，检查预算、先保存预留，再释放数据库写锁调用模型。收到回执后先记用量，再检查结果和来源。选题为单次同步请求，不进入任务队列。
3. [选题服务](../backend/app/intelligence/service.py)对人工决策检查版本号。加入日历时和[日历服务](../backend/app/calendar/service.py)共用重复检查，在一个事务内完成排期和选题关联。只有仍然匹配的独立选题排期才会带入写稿页作为待关联计划。取消后的排期不阻止重新安排。
4. [前端入口](../frontend/src/features/intelligence/Intelligence.tsx)按需加载。七天分类统计只在浏览器中计算，使用后端返回的北京时间。用户可以从最新 Markdown 资料中摘录一段，核对后作为独立情报保存。写稿仍由用户选择产品事实依据。

后端定向检查在根目录运行 `.\.venv\Scripts\python.exe -m pytest backend/tests/test_intelligence.py backend/tests/test_intelligence_ai.py backend/tests/test_calendar.py`。前端在 `frontend` 目录运行 `npm run build` 和 `npm test -- intelligence.spec.ts`。模型测试使用内存模拟服务，验证预算、引用与错误处理，无需密钥。

## Phase 6.16 RSS 订阅与自动采集

参阅[使用指南](feeds.md)、[更新说明](releases/0.1.0-rc.6.md)与[迁移 0020](../backend/migrations/versions/0020_feeds.py)。本轮沿用现有依赖。

1. [订阅接口](../backend/app/feeds/api.py)按项目管理订阅和收件箱。数据库分别约束同项目的文章链接与同来源的条目标识。入库在同一事务中保存情报并绑定引用。删除订阅只级联删除收件箱。
2. [下载模块](../backend/app/feeds/transport.py)检查所有解析结果，固定连接通过检查的公网地址，按原主机名校验证书。条件请求只回送格式有效的缓存标记。[解析模块](../backend/app/feeds/parser.py)限制文档复杂度，将条目清理为纯文本。文章链接只用于显示和去重。
3. 每个工作区共享一个[采集器](../backend/app/feeds/collector.py)和一个[定时线程](../backend/app/feeds/schedule.py)。每轮按到期时间最多取五个来源，依次执行，等待 30 秒再检查。网络操作期间释放数据库连接。定时请求先记下下一次时间，避免写入失败时每 30 秒重发。等待恢复时禁止采集，恢复的临时副本会暂停定时来源。
4. [前端](../frontend/src/features/intelligence/Feeds.tsx)在原市场情报页切换视图。开发时使用虚构数据。[浏览器测试工厂](../backend/tests/browser_app.py)只在 Playwright 服务进程替换下载函数，未识别的源直接报错。生产入口不能导入测试工厂。

执行 `.\.venv\Scripts\python.exe -m pytest backend/tests -k feed` 检查订阅模块。前端在 `frontend` 目录执行 `npm run build` 与 `npm test -- feeds.spec.ts`。全套回归在根目录运行 `py -3.15 check.py`。

## Phase 6.17 每日营销简报

先看[每日简报操作指南](briefings.md)和[更新说明](releases/0.1.0-rc.7.md)。本轮沿用现有依赖。

1. [查询模块](../backend/app/briefings/read.py)在同一事务读取项目偏好、当天未归档情报与 RSS 数量。[本地分析](../backend/app/briefings/analysis.py)只对入库情报评分。用于核对版本的指纹由规则版本、项目编号、日期、定位和有序情报编号生成。情报原文不可变。只有入选依据或定位变化时才产生新输入。
2. [迁移 0021](../backend/migrations/versions/0021_briefings.py)增加版本、引用、采纳关系三张表和按项目、日期统计收件箱的索引。旧费用默认归到智能选题。简报与选题共用[计费处理](../backend/app/intelligence/billing.py)，每次确认先写预留，释放数据库写锁后才请求模型。记录回执后再解析内容并重查输入。每日简报与智能选题各自使用独立的确认票。
3. [自动留存](../backend/app/briefings/rollover.py)只使用本地规则。在启动和北京时间跨日时检查昨天，每个项目独立处理。等待工作区恢复时暂停写入。失败或其他操作占用时，约 15 分钟后再检查。后台留存和人工保存共用每个项目、日期的互斥锁和每日版本上限。
4. [简报服务](../backend/app/briefings/service.py)只接受已保存简报的编号和推荐序号。采纳时检查来源的项目、日期和归档状态，在单个事务中关联选题。重复采纳返回已有关系，不修改既有选题状态。
5. [前端视图](../frontend/src/features/intelligence/Briefing.tsx)支持日期、版本、来源、去收件箱和费用确认。[Markdown 导出](../frontend/src/features/intelligence/briefingExport.ts)将来源和模型文字作为缩进文本块写入文件，避免直接渲染外部 HTML、链接或配图。

根目录运行 `.\.venv\Scripts\python.exe -m pytest backend/tests -k brief` 验证简报分析、迁移、恢复、确认票和并发。前端在 `frontend` 运行 `npm run build` 和 `npm test -- briefing.spec.ts`。使用虚构项目及模拟模型，无需真实密钥。

## Phase 6.18 营销活动与推广计划

参阅[使用指南](campaigns.md)和[更新说明](releases/0.1.0-rc.8.md)。沿用现有依赖，未新增后台任务或外部接口。

1. [迁移 0022](../backend/migrations/versions/0022_campaigns.py)新增五张表。排期编号和独立发布记录编号分别作为关联表的主键，从数据库层面防止一份内容被两个活动同时认领。活动引用情报编号，支出用整数分记账，撤销保留原行。
2. [活动写入](../backend/app/campaigns/service.py)在取得 SQLite 写锁后核对项目、版本和活动状态。成功写入时版本递增。用两个窗口打开同一活动，先保存一个窗口的费用，再在另一个窗口保存，后一次会收到 409，请刷新后核对。
3. [计划服务](../backend/app/campaigns/plans.py)复用日历的稿件版本和审核事件校验、选题库的收藏逻辑。新排期、选题状态和活动归属同一事务提交，任何一步失败都会回滚。解除归属不会改原排期的版本。关联后日历能读到活动名称。
4. [成效统计](../backend/app/campaigns/progress.py)以稿件版本和有效发布记录为准。计划状态通过两次批量查询计算，不复制正文、图片或历史指标。分项缺失返回空值，数值合计返回十进制字符串，前端用 BigInt 格式化，避免大数丢失精度。
5. [活动工作台](../frontend/src/features/campaigns/Campaigns.tsx)通过项目编号隔离活动。编辑时防误离开，切换页面后用会话存储恢复活动选择。只有明确点选操作才创建排期、关联已有内容或跳转到写稿与发布中心。

从根目录运行 `.\.venv\Scripts\python.exe -m pytest backend/tests -k "campaign or calendar or intelligence"`，再在 `frontend` 运行 `npm test -- campaigns.spec.ts`。浏览器测试使用虚构活动和临时工作区，核对人工登记与模拟数据隔离、费用、稿件版本及窄屏布局。
