# 自动化测试平台 Demo 业务说明（已补充新增需求，完整版）
> 先读本文件，再写代码

编写FastAPI的 config.py 和 database.py，连接本地MySQL，参数如下：
host: 127.0.0.1
port: 3306
user: root
password: <你的本地 MySQL 密码（真实密码写在 .env，不要提交）>
database: test_platform
字符集：utf8mb4
数据库引擎：InnoDB
ORM框架：SQLAlchemy，驱动用pymysql

要求：
1. config.py 单独存放数据库配置变量；
2. database.py 读取config里面的配置，生成 engine、SessionLocal、Base；
3. 增加一段连通测试代码，运行后可以打印是否连接成功；
4. 适配MySQL8.0，支持JSON类型字段；
5. 代码注释清晰，不要把密码硬写在别的地方；
6. 遵循我们之前的项目目录：backend/ 下面。


## 1. 平台定位
- 这是一个本地跑通的 MVP Demo，单人开发，技术栈 FastAPI + SQLAlchemy + MySQL + Streamlit。
- 目标：验证「长链路快照断点执行 + AI 生成用例 + 脚本回归 + 飞书文档变更巡检+定时巡检飞书文档」逻辑可行。
- AI 模型当前未接入，代码先做 Mock 预留，将来对接 本公司自研产品 只替换 ai_client.py。


## 2. 四大模块
1. 接口自动化 - 日常测试：同事输入业务提示词和项目链接 → 模型进行检索 → 生成整条有序链路 + 成套用例 → 人工预览确认 → 可分别保存到快照模块 / 用例库；用例可直接执行出报告。
能力入口：同一 AI 入口，支持【查询/巡检接口变更】，提交业务编码 business_code，触发 AI 对比飞书文档新旧版本，识别改动接口。
2. 接口自动化 - 回归：上传自己写好的接口自动化脚本，手动执行（定时 cron 二期再做）。
3. UI 自动化：上传 Playwright 脚本，逻辑同接口回归，手动执行。
4. 功能测试用例生成：同事输入业务提示词和该项目的链接，模型进行检索，生成功能测试用例，支持修改，用例存入测试用例库的功能测试用例里。
5. 测试用例库（分为接口自动化测试用例和功能测试用例）：存放 AI 生成 / 手动新增的业务用例，接口自动化用例列表每条带执行按钮，执行出报告。
接口变更触发后，AI 识别受影响用例，提供两种更新方式：**整套业务用例覆盖 / 只更新受影响单条用例**，人工确认后落库。
6. 单元快照模块（可以支持测试人员自己定制入参模板，例如id字段，每个测试人员都可以保存自己的名字）：保存整条业务链路（如采购→入库→出库），整条链路作为一个整体存储；可指定执行到第 N 个接口（stop_step）停止，保留中间业务单据状态；支持版本号与回退。
接口变更触发后，AI 识别链路里被改动的节点，提供两种更新方式：**整条链路覆盖 / 仅更新受影响的单个快照节点**，人工确认后落库；更新自动生成新版本，支持撤回回退。

以下的数据库表应该会有新增  因为我开发的时候有新增的需求，例如下面的表就没有功能测试用例生成并保存这一部分  一会执行的时候要多注意
## 3. 环境模块
- 存 base_url + 公共 headers/token，支持多环境隔离；列表接口不返回完整 headers，详情才返回。

## 4. 数据库 8 张表
### environment（环境）
id, env_name, base_url, headers(json), remark, create_user, create_time

### snapshot_chain（快照链路主表）
id, chain_name, business_code, description, version, create_user, create_time

### snapshot_node（快照链路节点）
id, chain_id, sort, api_path, method, request_body(json), param_map(json), description

### test_case（测试用例）
id, case_name, business_code, api_path, method, request_body(json), expect_result(json), remark, create_time

### script_info（回归脚本，接口/UI 共用一张表）
id, script_name, script_type(interface/ui), script_content, cron_expr, remark, create_time

### task_record（所有执行统一任务记录）
id, task_type(snapshot/case/script_interface/script_ui), rel_id, env_id, status, run_log(text), report(json), start_time, end_time

### ai_generation_record（AI 生成留痕）
id, business_code, prompt(text), model_name, ai_raw_output(json), status(待确认/成功/失败), error_message, snapshot_id, case_id, create_user, create_time

###  feishu_doc_check_record（飞书文档巡检记录）
id, business_code, doc_url, old_doc_content(text), new_doc_content(text), change_detail(json), affected_api_list(json), affected_snapshot_ids(json), affected_case_ids(json), check_status(待处理/已确认更新/忽略), create_user, create_time
> change_detail：AI 识别的变更详情（哪个接口改了、入参/出参变化）
> affected_api_list：变更接口数组（method-path）
> affected_snapshot_ids：关联快照id数组
> affected_case_ids：关联用例id数组

## 5. 关键标识与规则（原有规则 + 新增变更规则）
- business_code：业务编码，英文唯一键，中文仅展示；贯穿快照、用例、AI 记录、飞书巡检记录。
- 单个接口唯一标识 = method + path 拼接（如 POST-/api/purchase/create），不带域名/base_url；路径变量保持模板 /api/{order_id}/audit，不填真实 ID。
- 链路节点顺序靠 sort 字段，断点执行靠 stop_step。
- param_map：把上游接口返回的字段提取出来，填充到下游入参。
- 版本：每次更新快照生成新版本记录，旧版本完整保留，回退不覆盖旧数据；create_user / update_user 留痕。
- AI 生成结果、巡检识别到的变更更新，**都必须人工确认后才落库**，不能自动写快照表/用例表。
- ✅ 变更匹配规则：通过 `method-path` 唯一标识匹配接口，找到归属同 business_code 的快照节点、测试用例；只命中受影响的内容，不改动无关用例/节点。
- ✅ 更新选项：
  1）快照更新：整条链路覆盖 / 仅更新单个受影响节点
  2）用例更新：整套业务用例全部覆盖 / 仅更新受影响单条用例

## 6. 统一接口返回格式
{"code": 200, "msg": "success", "data": xxx}

## 7. 执行逻辑（原有执行逻辑 + 巡检更新流程）
- 通用 HTTP 执行引擎复用给快照、用例、调试接口；串行执行，捕获超时、连接失败、解析失败。
- 每次执行写一条 task_record，返回 task_id，去任务页面看日志和报告。
- ✅ 巡检完整流程：
  1. 手动触发 / 定时触发飞书文档拉取
  2. 读取该 business_code 绑定的飞书文档地址，拉取最新文档内容
  3. 和上一次巡检存档内容对比，送入 CodeM AI 识别接口变更
  4. AI 输出变更清单，匹配 method-path，关联同业务下的快照节点、测试用例
  5. 写入 feishu_doc_check_record，状态=待处理，前端页面展示变更清单
  6. 测试人员查看变更，选择更新方案（单条/整套）
  7. AI 根据选择重新生成对应快照节点/链路、测试用例，进入人工预览确认
  8. 确认后更新数据库，快照自动升版本，巡检记录改为【已确认更新】；也可以选择忽略本次变更，状态改为【忽略】

## 8. 页面交互补充（给前端/Streamlit 参考）
1. AI 输入框是统一入口，支持两类指令：
   - 指令A：根据业务描述生成链路+用例
   - 指令B：巡检该业务（business_code）关联飞书文档，检查接口变更
2. 巡检结果页面：展示变更接口、受影响快照、受影响用例，操作按钮：【查看AI分析】、【更新整套】、【仅更新受影响项】、【忽略】
3. 快照链路页面：保留版本列表、回退（撤回）按钮，回退后快照恢复历史版本
