# 自动化测试平台（auto-test-platform）

> 一个**本地可跑**的测试平台：接口用例 / 快照链路 / 回归脚本 / 执行记录 / 测试报告，
> 以及（重点）**平台内的 AI 探索性测试**——输入一句目标，AI 自己取业务知识、选工具执行、出报告。

## 技术栈
- **后端**：FastAPI + Uvicorn + SQLAlchemy 2.0 + MySQL 8（PyMySQL）+ Pydantic v2（pydantic-settings 读 `.env`）
- **前端**：Streamlit（自定义深色主题，`?page=xxx` 多页导航）
- **AI**：自研 Agent 平台（`POST /messages`，SSE 流）+ 远程 **MCP**（Streamable HTTP / JSON-RPC）
- **其他**：requests、python-docx（解析 Word）、APScheduler、pytest（回归）、httpx/sqlglot（自测）

## 目录结构
```
app/
  api/v1/           # 路由：ai/agent/tools/mcp/case/snapshot/script/task/environment/business/feishu
  services/         # 业务：http_engine / script_runner / agent_loop / ai_client /
                    #        pm_mcp_client / snapshot_service / task_service
  services/tools/   # 工具集：contract + registry + pfpt_* + marketing_* + knowledge(pm)
  crud/ db/models/ schemas/ core/config.py
frontend/           # Streamlit 页面：ai/explore/chat/snapshot/case/tools/script/task/report/env
scripts/            # 迁移(migrate_vN)、导入(seed_*)、自测(verify_*)、回填(backfill_*)
docs/               # 启动指南、Agent 契约/提示词（agent_prompt_v3 / agent_planner_prompt）
sql/init.sql
```

## 快速开始
```powershell
# 1) 依赖
python -m pip install -r requirements.txt

# 2) 配置（.env 不入库，含密钥）
Copy-Item .env.example .env      # 填 DB、AI、PM MCP、MARKETING_AUTOTEST_PATH、PFPT_AUTOTEST_PATH

# 3) 建库 + 迁移（迁移幂等，可重复跑）
#    执行 sql/init.sql 建库建表；然后：
python scripts/migrate_v6.py     # 快照节点加 base_url/headers（跨域）
python scripts/migrate_v7.py     # task_record 加 session_id（对话）

# 4) 启动（一键）
start_all.bat                    # 后端 8000 + 前端 8501（并清理残留进程）
#   或手工： uvicorn app.main:app --reload   /   streamlit run frontend/app.py

# 5) 内网共享（给同事，无需域名）
open_lan_access.bat              # 右键“以管理员身份运行”：放行 8501，并打印分享地址
```

## 核心能力
- **环境 / 业务 / 测试用例库**：接口用例（可自动执行）+ 功能用例（人工执行）
- **快照链路管理**：整条业务链路整体存储、**带版本可回退**；节点可带**自身 `base_url/headers`**（支持 OMS+WMS 等**跨域整链**一键执行）
- **回归脚本管理**：来源 `text / path / git`；**真实子进程执行**（pytest 解析 junitxml / Playwright），产物回收到 `data/artifacts`
- **执行记录（task_record）/ 测试报告**：报告**独立页**集中展示、可下载（.md/.json）
- **飞书文档巡检**：拉文档→对比→AI 识别变更→匹配受影响项→人工确认更新
- **AI 探索性测试**（新增，见下）
- **工具集**：REST `GET/POST /api/v1/tools*` + **MCP Server `POST /api/v1/mcp`**；含 pfpt(批发批退)、marketing(营销)、pm(产品经理知识)

## AI 探索性测试（怎么用）
| 入口 | 说明 |
|---|---|
| **自主探索**（?page=explore） | 输入目标 → AI 取知识/选工具/执行/看结果/再决策 → 出报告；可限定命名空间、`allow_write` |
| **漏测分析**（同一页一键） | 产品经理(业务应测) × 回归用例(已测) → 漏测清单；报告自动附**接口真实性核对**（不在接口登记表里的标“未核实”） |
| **按漏测自动测** | 基于已有漏测报告：**能测的自动测**（记录入参/出参/判定），**不能测的出“待人工测试清单”** |
| **测试助手**（?page=chat） | **多轮对话**，可追问（“寄样那块具体缺哪些”“按 P0 重列”） |
| **测试报告**（?page=report） | 集中查看/下载所有 AI 报告（漏测分析 / 自动测试结果 / 探索 / 对话） |

**规划器**：默认复用 AI 那个 Agent；可在 `.env` 配置**专用规划器**
（`AGENT_PLANNER_INVOKE_PATH` / `AGENT_PLANNER_API_KEY`，提示词见 `docs/agent_planner_prompt.md`）。

## 常用脚本
```powershell
# 录入类（幂等）
python scripts/seed_scripts.py           # 把本地脚本项目登记进「回归脚本管理」
python scripts/seed_snapshot_chains.py   # 把 pfpt/营销链路按域录入「快照链路管理」+ 各域环境
python scripts/backfill_interface_check.py  # 给历史报告补“接口真实性核对”段
# 自测类（起 TestClient 打自家接口）
python scripts/verify_tools.py / verify_pfpt_tools.py / verify_agent_loop.py / verify_planner.py / verify_pm_mcp.py
```

## 注意
- **`.env` / `local_settings.py` 不入库**（数据库密码、token、Agent 地址都在里面）。
- **写/链路工具会真实造数**（测试环境）；`allow_write` 默认关，需显式开启。
- 长任务（漏测分析含产品经理调用，数分钟）目前是**同步等待**（异步/进度为待办）。
- AI 可能“编造接口”，平台已加**接口白名单核对**缓解，但关键结论仍建议人工抽检。

> 更细的启动/排错见 `docs/启动指南.md`；Agent 输出契约见 `docs/agent_contract.md`、`docs/agent_prompt_v3.md`。
