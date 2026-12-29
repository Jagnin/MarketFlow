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
- `py -3.15 run.py --build --setup-only` 按锁文件重新安装依赖、构建页面，适合拉取前端改动后使用。
- 首次启动默认导入虚构资料。复制 `.env.example` 为 `.env` 可修改配置。进程环境变量优先，其次是 `.env`，最后使用代码默认值。已有产品时不会再次填充演示资料。
- 想试空白资料库时，在独立的 PowerShell 窗口设置 `$env:MARKETFLOW_DATA_DIR = 'var/blank'` 和 `$env:MARKETFLOW_DEMO = 'false'`，然后启动。原数据库会保留。关闭该窗口后，其他会话不受影响。
- 数据库保存原文和各版本记录，默认路径为 `var/marketflow.sqlite3`。它没有加密。备份时先停止服务，将数据库及同名日志文件一起复制到仓库外的受保护位置。已采用的配图、账号统计、模拟发布记录、手动登记的笔记链接和单篇数据保存在同一数据库中。可单独重新下载的绘图模型放在 `var/local-art/`，无需随每次数据库备份复制。不要把备份提交到 Git。

## 从一次导入读懂项目

假设为“松页笔记”添加第二版说明。浏览器选中的文件只会在按下「保存新版本」后发送给本机后端。

1. [Forms.tsx](../frontend/src/features/library/Forms.tsx) 处理选文件、拖放和输入提示。[api.ts](../frontend/src/shared/api.ts) 把文件与来源说明放在同一个请求中。
2. [main.py](../backend/app/main.py) 限制本机来源和请求大小。[api.py](../backend/app/library/api.py) 接收文件，把工作交给 [markdown.py](../backend/app/library/markdown.py) 校验编码、字节数和内容。导入后按标题与段落读取，并记录起始行。
3. [service.py](../backend/app/library/service.py) 先验证产品归属，再比较内容摘要。摘要用于判断重复，Windows 与 Unix 的不同换行方式不会产生两个版本。UTF-8 BOM 会在读取时去除。原文保留原来的换行。
4. [models.py](../backend/app/library/models.py) 定义产品、资料、资料版本三张表。一次写入使用一个事务。即使中途失败，也不会留下只创建了资料名称、却没有正文的记录。
5. [Reader.tsx](../frontend/src/features/library/Reader.tsx) 用产品 ID、资料 ID 和版本号重新取回快照。阅读模式展示标题、段落和代码块，不会解析远程图片和内嵌 HTML。列表标记等排版以「原文」视图为准。

可以尝试改动入门教程的一个句子，用「添加版本」导入副本，然后再切回原版。观察为什么版本号会变、产品与资料的 ID 保持不变。

## 从一份稿件读懂审核

1. [工作台](../frontend/src/features/review/Workbench.tsx) 根据当前产品查询看板。点击卡片打开 [审核页](../frontend/src/features/review/ReviewPage.tsx)。直达链接形如 `#review/1/3`，代表产品 1 下的稿件 3。
2. [读取逻辑](../backend/app/review/read.py) 用最新稿件版本及其最后一条审核记录计算状态。版本没有决定时处于草稿状态，退回后同样回到草稿。
3. [操作规则](../backend/app/review/service.py) 同时核对稿件版本号和最后一条审核记录的编号。在两个窗口打开同一份待审核稿，一边退回再提审，另一边仍会被拒绝批准。虽然正文版本没有变化，审批记录已经变化。
4. [审核测试](../backend/tests/test_review.py) 直接访问接口，检查未批准导出、跨产品修改和旧版操作都会被拒绝。[浏览器测试](../frontend/e2e/review.spec.ts) 从表单开始，检查下载文件与批准的内容一致。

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
| 确认付费 | `POST /plan/confirm` | 携带预览凭据和 `confirm_charge: true`。[策划服务](../backend/app/planning/service.py)再次检查稿件、审核状态和共享预算，预留后调用一次 DeepSeek。校验 JSON 字段、张数和当前稿件状态，返回建议供编辑，不自动保存方案 |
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

1. [前端接口](../frontend/src/features/publishing/api.ts) 读取当前产品的队列、记录和可选账号。[发布预览](../frontend/src/features/publishing/Preview.tsx) 按稿件编号和版本号读取原文及配图，沿用审核模块的导出检查。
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

```powershell
.\.venv\Scripts\python.exe -m pytest backend -q
.\.venv\Scripts\python.exe -m ruff check backend
.\.venv\Scripts\python.exe -m ruff format --check backend
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test
```

后端使用临时数据库和模拟 HTTP 传输，验证适配器的请求和回执。浏览器测试强制关闭真实的文本和绘图模型，付费确认用例在浏览器内模拟服务器响应。浏览器测试使用独立的本机端口 18761、临时资料目录和本机 Chrome。要改用已安装的 Edge，在当前 PowerShell 中设置 `$env:MF_TEST_BROWSER = 'msedge'`。测试只操作虚构数据。浏览器测试读取最近一次构建结果，因此在测试前应先构建。

## 交接记录

Phase 1 已完成本地资料库、首次迁移和 Windows 启动入口。已验证同名资料隔离、无效文件处理、内容去重、并发顺序编号、重启后读取旧版本、明暗主题、窄屏导航和预览不发外部请求。

Phase 2 实现单份和多平台起草，见 [写稿、预算与排错](writing.md)。测试覆盖选段、旧版引用、跨产品隔离、刷新恢复、整组预算预留、单次确认、无回执与中途失败。真实模型的质量和账单需在授权后另行评估。

Phase 3 实现看板、独立改稿、退回、批准和导出。迁移 [0003_review](../backend/migrations/versions/0003_review.py) 将旧库中成功的原稿建立为第 1 版草稿，保留原文、引用与生成记录。失败或未完成的调用不会出现在看板。升级前应先备份数据库。回退迁移会删除审核和改稿历史。

Phase 4 增加 [0004_accounts](../backend/migrations/versions/0004_accounts.py) 和 [0005_covers](../backend/migrations/versions/0005_covers.py)。账号中心只保存名称与手工输入的数据。测试用临时库验证归档恢复、重复录入和跨产品隔离。配图测试覆盖审批失效、图片校验、超时、历史图片和逐字节导出。浏览器测试模拟生成耗时，检查切到工作台后能返回原稿采用配图。

[0006_cover_text](../backend/migrations/versions/0006_cover_text.py) 给配图增加可空的底图引用和排版参数。旧配图可以作为底图继续排版。前端的 [lettering.ts](../frontend/src/features/review/lettering.ts) 负责排版，[CaptionEditor.tsx](../frontend/src/features/review/CaptionEditor.tsx) 负责用户操作。后端 [lettering.py](../backend/app/review/lettering.py) 处理识别、采用和恢复。Windows 识别组件不可用时仍能手动校正。

浏览器用例 `lettering.spec.ts` 默认使用本机测试页截图模拟识别，验证预览和下载的 PNG 字节、改字重审、底图恢复、手动框选和窄屏布局。若要单独实测 Windows OCR，可在当前 PowerShell 中将 `MF_ART_FIXTURE` 指向一张只有顶部约 25% 区域含单行中文的虚构 PNG，再运行 `npm.cmd --prefix frontend test -- lettering.spec.ts`。测试输出在已忽略的 `frontend/test-results/`。结束后执行 `Remove-Item Env:MF_ART_FIXTURE`。

绘图安装与实测方法见 [账号与本机绘图](local-art.md)。自动化测试不下载权重，不消耗 GPU。若默认软件镜像缺少锁定的 Pillow 或 WinRT 安装包，可以在独立 PowerShell 中设置 `$env:PIP_INDEX_URL = 'https://pypi.org/simple'`，再执行 `py -3.15 run.py --setup-only`。

Phase 5 新增[本机模拟发布中心](publishing.md)。迁移 [0007_publishing](../backend/migrations/versions/0007_publishing.py) 建立 `publication_simulations` 表和索引。升级时不填充模拟记录，已有批准稿按当前状态进入队列。回退此迁移会删除模拟记录和单篇数据。发布中心没有平台客户端，功能验收见 A12 至 A15。

Phase 5.1 新增[小红书发布助手](publishing.md#小红书发布助手)。迁移 [0008_xhs_assistant](../backend/migrations/versions/0008_xhs_assistant.py) 为 `publication_simulations` 增加可空的 `note_url` 字段和唯一索引。旧模拟记录的链接为空。仍有笔记链接时迁移会拒绝回退，避免旧程序把手动登记误标为模拟。功能验收见 A16 至 A18。

Phase 5.2 新增[小红书多图](local-art.md#小红书多图)。迁移 [0009_gallery](../backend/migrations/versions/0009_gallery.py) 保留已有的 `revisions.cover_id` 作为第 1 张，新增 `revision_images` 关联第 2 至 9 张。审核表增加可空的 `review_events.checked_images`。旧单图稿件及审批不需要重写。只要当前或历史版本存在多图，迁移就会拒绝回退，即使最新一版已减至一张。功能验收见 A19 至 A24。

Phase 5.3 新增 [AI 图文策划](local-art.md#ai-图文策划)。迁移 [0010_planning](../backend/migrations/versions/0010_planning.py) 按稿件版本保存 `saved_plans`，用 `plan_charges` 记录付费尝试和用量，不保存完整请求或原始回包。任一表有记录时拒绝回退迁移，避免丢失方案或费用记录。

后续按 [验收清单](mvp.md) 完成整机断网演练和人工耗时记录。当前没有删除、覆盖或跨产品移动资料的入口。产品名创建后暂不能修改。多个浏览器窗口之间需要手动刷新。请继续使用虚构样例。

## Phase 5.4 智能排版

[迁移 0011](../backend/migrations/versions/0011_brand.py) 新增 `product_brands` 和 `saved_plans.brand`。产品下的 `GET /brand` 与 `POST /brand` 读取和保存带版本号的默认值。方案另存一份样式。采用时，服务端按方案逐张核对文字、品牌、版式、要点和页码，只复用当前稿件同位置且字节一致的原件。已保存成图不依赖后续默认值。SQLite 在同一事务内执行整条迁移链，遇到会丢失数据的降级会拒绝并回滚。

[版式选择](../frontend/src/features/review/brand.ts)、[文字适配](../frontend/src/features/review/brandText.ts)和[画布绘制](../frontend/src/features/review/brandPaint.ts)均在浏览器运行。测试使用临时数据库。操作见[品牌设置](brand.md)。

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_brand.py backend/tests/test_brand_series.py -q
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test -- brand.spec.ts
```
