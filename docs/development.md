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
- 数据库保存原文和各版本记录，默认路径为 `var/marketflow.sqlite3`。它没有加密。备份时先停止服务，将整个数据目录复制到仓库外的受保护位置。不要把备份提交到 Git。

## 从一次导入读懂项目

假设为“松页笔记”添加第二版说明。浏览器选中的文件只会在按下「保存新版本」后发送给本机后端。

1. [Forms.tsx](../frontend/src/features/library/Forms.tsx) 处理选文件、拖放和输入提示。[api.ts](../frontend/src/shared/api.ts) 把文件与来源说明放在同一个请求中。
2. [main.py](../backend/app/main.py) 限制本机来源和请求大小。[api.py](../backend/app/library/api.py) 接收文件，把工作交给 [markdown.py](../backend/app/library/markdown.py) 校验编码、字节数和内容。导入后按标题与段落读取，并记录起始行。
3. [service.py](../backend/app/library/service.py) 先验证产品归属，再比较内容摘要。摘要用于判断重复，Windows 与 Unix 的不同换行方式不会产生两个版本。UTF-8 BOM 会在读取时去除。原文保留原来的换行。
4. [models.py](../backend/app/library/models.py) 定义产品、资料、资料版本三张表。一次写入使用一个事务。即使中途失败，也不会留下只创建了资料名称、却没有正文的记录。
5. [Reader.tsx](../frontend/src/features/library/Reader.tsx) 用产品 ID、资料 ID 和版本号重新取回快照。阅读模式展示标题、段落和代码块，不会解析远程图片和内嵌 HTML。列表标记等排版以「原文」视图为准。

可以尝试改动入门教程的一个句子，用「添加版本」导入副本，然后再切回原版。观察为什么版本号会变、产品与资料的 ID 保持不变。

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

后端用临时数据库。浏览器测试使用独立的本机端口 18761、临时资料目录和本机 Chrome。要改用已安装的 Edge，在当前 PowerShell 中设置 `$env:MF_TEST_BROWSER = 'msedge'`。测试只操作虚构数据。浏览器测试读取最近一次构建结果，因此在测试前应先构建。

## 交接记录

Phase 1 已完成本地资料库、首次迁移和 Windows 启动入口。已验证同名资料隔离、无效文件处理、内容去重、并发顺序编号、重启后读取旧版本、明暗主题、窄屏导航和预览不发外部请求。

当前没有删除、覆盖或跨产品移动资料的入口。产品名创建后暂不能修改。多个浏览器窗口之间需要手动刷新。Phase 2 将先实现按版本选段，再创建一个选题下的两份独立草稿，最后接入任务看板。真实业务资料、付费模型、账号与平台发布不在当前范围内。
