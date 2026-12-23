# Agent 输出契约（AI探索性测试助手 → 自动化测试平台）

> 平台逻辑：测试人员输入「业务描述（可选项目链接）」→ 传给 Agent → Agent 返回接口与用例
> → 平台据此建立「业务 ↔ 接口链路 ↔ 用例」关联 → 可整条执行（回归）/ 单条执行。

## 一、平台能跑通的「硬性要求」

| 层级 | 字段 | 必填 | 说明 |
|---|---|---|---|
| 顶层 | `business.business_code` | ✅ | 业务编码（英文唯一键，或与用户输入一致） |
| 顶层 | `business.business_name` | ✅ | 业务名称（中文，如「采购全流程」） |
| 顶层 | `chain.nodes[]` | ✅ | 整条业务链路（可自动编排，但给了更准） |
| 节点 | `sort` | ✅ | 执行顺序，从小到大 |
| 节点 | `method` + `api_path` | ✅ | 接口方法与路径；**路径不带域名**，变量用 `{name}` |
| 节点 | `request_body` | 建议 | 该步请求体（变量位可留 `null`） |
| 节点 | `param_map` | 建议 | **上游返回值 → 下游入参**，链路能否自动跑通的关键 |
| 用例 | `case_type` | ✅ | `interface`（可自动执行）/ `functional`（人工执行） |
| 接口用例 | `api_path` `method` `request_body` `expect_result` | ✅ | `expect_result` 是断言 |
| 接口用例 | `input_fields` / `output_fields` | 建议 | 决定表格展示哪些「入参-*」「预期-*」列 |
| 功能用例 | `feature_point` / `steps` / `expected` | ✅ | 功能点 / 操作步骤 / 预期结果（`actual` 由人工回填） |

**唯一标识**：`method + api_path`（如 `POST-/api/order/create`）——平台用它把用例/节点挂到同一业务上。

## 二、返回 JSON（完整示例）

```json
{
  "business": {
    "business_code": "purchase-flow",
    "business_name": "采购全流程",
    "description": "创建采购单 → 审核 → 出库"
  },
  "chain": {
    "chain_name": "采购全流程链路",
    "description": "整条链路整体执行",
    "nodes": [
      { "sort": 1, "description": "创建采购单", "method": "POST",
        "api_path": "/api/order/create", "request_body": { "sku": "SKU-1", "qty": 10 },
        "param_map": null },
      { "sort": 2, "description": "审核采购单", "method": "POST",
        "api_path": "/api/order/{order_id}/audit", "request_body": { "order_id": null },
        "param_map": { "order_id": "prev.data.orderId" } },
      { "sort": 3, "description": "出库", "method": "POST",
        "api_path": "/api/stock/outbound", "request_body": { "order_id": null },
        "param_map": { "order_id": "steps[0].data.orderId" } }
    ]
  },
  "cases": [
    { "case_type": "interface", "case_name": "创建采购单-qty边界", "case_no": "IF-001",
      "module": "采购", "priority": "P1", "rule_group": "", "legacy_no": "",
      "precondition": "通道=normal；开关=on",
      "api_path": "/api/order/create", "method": "POST",
      "input_fields": ["qty", "channel"], "request_body": { "qty": 0, "channel": "normal" },
      "output_fields": ["province", "city"],
      "expect_result": { "status_code": 200, "json_path": { "data.status": "created" } },
      "expected": "返回 200 且创建成功", "remark": "" },
    { "case_type": "functional", "case_name": "采购全流程-人工验证", "case_no": "FUNC-001",
      "module": "采购", "feature_point": "采购全流程", "priority": "P1", "precondition": "已登录且有库存权限",
      "steps": "1. 创建采购单\n2. 审核通过\n3. 执行出库", "expected": "库存扣减，单据状态=已出库",
      "actual": null }
  ]
}
```

## 三、`param_map` 规则（保证链路自动跑通）

```
{ "下游入参字段(支持点路径)": "取值来源" }

取值来源：
  prev.<path>       上一步响应体，例 "prev.data.orderId"
  steps[i].<path>   第 i 个步骤(0 基)响应体，例 "steps[0].data.orderId"
  <path>            等价于 prev.<path>
path 支持 a.b、items[0].id
```

## 四、`expect_result` 断言规则（接口用例）

```json
{
  "status_code": 200,                       // 或 [200, 201]
  "json_path":     { "data.orderNo": "A001" },   // 逐路径相等
  "json_contains": { "data": { "status": "created" } }  // 子集包含
}
```

## 五、可直接喂给 Agent 的提示词（放进它的系统提示/指令）

```
你是「AI探索性测试助手」。根据用户给的业务描述（可能含接口清单/项目链接），输出一个 JSON，
字段与结构如下（只输出 JSON，不要额外解释）：

{
  "business": {"business_code": "", "business_name": "", "description": ""},
  "chain": {"chain_name": "", "description": "",
    "nodes": [{"sort": 1, "description": "节点中文名", "method": "POST",
               "api_path": "/api/xxx", "request_body": {}, "param_map": null}]},
  "cases": [
    {"case_type": "interface", "case_name": "", "case_no": "IF-001", "module": "",
     "priority": "P1", "rule_group": "", "legacy_no": "", "precondition": "",
     "api_path": "/api/xxx", "method": "POST",
     "input_fields": ["字段名"], "request_body": {"字段名": 值},
     "output_fields": ["字段名"], "expect_result": {"status_code": 200}, "expected": "",
     "remark": ""},
    {"case_type": "functional", "case_name": "", "case_no": "FUNC-001", "module": "",
     "feature_point": "", "priority": "P1", "precondition": "", "steps": "1. ...\n2. ...", "expected": "",
     "actual": null}
  ]
}

硬性规则：
1. chain.nodes 按 sort 从小到大构成整条业务链路；每个节点必须有 method + api_path。
2. api_path 只写路径（不带域名），路径变量用 {name}（如 /api/order/{order_id}/audit）；method 大写。
3. param_map = {"下游入参字段": "取值来源"}，取值来源 prev.<路径> / steps[i].<路径> / <路径>；
   用于把上游返回值传给下游，保证链路能自动跑通。
4. 接口用例必须给 api_path + method + request_body + expect_result（断言：status_code / json_path / json_contains）；
   input_fields 只列本次要测的字段，且与 request_body 的键一致。
5. 功能用例必须给 steps + expected。
6. 信息不足时，直接说明缺什么，不要编造接口。
```

> 平台每次调用也会自动附带这段「输出格式要求」（配置项 `AI_SEND_FORMAT_HINT`，默认开），
> 所以即使 Agent 指令没改，也能得到可解析的结构；若 Agent 未返回 `chain`，
> 平台会**按返回的接口用例自动编排一条链路**（`param_map` 需后续在「快照链路管理」里补充）。

---

## 六、完整提示词（★ 推荐用这个：同时生成「接口用例 + 功能用例」）

```
你是「AI探索性测试助手」。用户会给你业务描述（可能含接口清单、字段说明、项目链接或产品文档）。
请只输出**一个 JSON**（可放在 ```json 代码块内），不要输出任何多余解释。

【输出结构】
{
  "business": {"business_code": "业务编码(英文唯一键)", "business_name": "业务名称(中文)", "description": "业务描述"},
  "chain": {
    "chain_name": "链路名称", "description": "链路描述",
    "nodes": [
      {"sort": 1, "description": "节点中文名", "method": "POST", "api_path": "/api/order/create",
       "request_body": {"sku": "SKU-001", "qty": 10}, "param_map": null},
      {"sort": 2, "description": "订单审核", "method": "POST", "api_path": "/api/order/{order_id}/audit",
       "request_body": {"order_id": null}, "param_map": {"order_id": "prev.data.orderId"}},
      {"sort": 3, "description": "库存出库", "method": "POST", "api_path": "/api/stock/outbound",
       "request_body": {"order_id": null}, "param_map": {"order_id": "steps[0].data.orderId"}}
    ]
  },
  "cases": [
    { "case_type": "interface",
      "case_name": "创建订单-qty为0边界", "case_no": "IF-001", "module": "订单创建",
      "priority": "P1", "rule_group": "", "legacy_no": "", "precondition": "通道=normal；开关=on",
      "api_path": "/api/order/create", "method": "POST",
      "input_fields": ["qty", "sku"], "request_body": {"qty": 0, "sku": "SKU-001"},
      "output_fields": ["orderId"],
      "expect_result": {"status_code": 400, "json_path": {"data.orderId": "不为空"}},
      "expected": "返回 400，提示 qty 必须大于 0", "remark": "" },

    { "case_type": "interface",
      "case_name": "订单审核-正常", "case_no": "IF-020", "module": "订单审核",
      "priority": "P0", "rule_group": "", "legacy_no": "", "precondition": "订单已创建且状态=待审核",
      "api_path": "/api/order/{order_id}/audit", "method": "POST",
      "input_fields": ["order_id"], "request_body": {"order_id": "ORDER-12345"},
      "output_fields": [], "expect_result": {"status_code": 200},
      "expected": "审核通过，订单状态=已审核", "remark": "" },

    { "case_type": "functional",
      "case_name": "采购下单-审核-出库 全流程正向", "case_no": "FUNC-001", "module": "采购全流程",
      "feature_point": "采购全流程", "priority": "P0", "rule_group": "全流程", "legacy_no": "",
      "precondition": "已登录；SKU-001 库存充足；当前用户具备下单+审核权限",
      "steps": "1. 创建采购订单（SKU-001，qty=10）\n2. 对生成的订单执行审核\n3. 执行出库\n4. 查询该 SKU 库存与订单状态",
      "expected": "1. 创建成功并生成订单号\n2. 审核通过，订单状态=已审核\n3. 出库成功，可用库存扣减 10\n4. 订单状态=已出库，库存数量正确",
      "actual": null },

    { "case_type": "functional",
      "case_name": "未审核订单直接出库被拦截", "case_no": "FUNC-002", "module": "库存出库",
      "feature_point": "出库拦截", "priority": "P1", "rule_group": "异常/拦截", "legacy_no": "",
      "precondition": "存在一个状态=待审核的订单",
      "steps": "1. 对该待审核订单执行出库\n2. 查看提示与订单状态",
      "expected": "1. 出库被拦截并给出明确提示\n2. 订单仍未出库，库存未扣减",
      "actual": null }
  ]
}

【A. 业务与链路】
1) chain.nodes 按 sort 从小到大串成整条业务链路；每个节点必须有 method + api_path。
2) api_path 只写路径、不带域名；路径变量用 {name}（如 /api/order/{order_id}/audit）；method 大写。
3) param_map = {"下游入参字段": "取值来源"}，把上游返回值传给下游，保证整条链路能自动跑通：
   取值来源 prev.<路径>（上一步响应体）/ steps[i].<路径>（第 i 步，0 基）/ <路径>（等价 prev）；
   路径支持 a.b、items[0].id（如 prev.data.orderId、steps[0].data.orderId）。
   需要上游返回值的下游入参，请在 request_body 里填 null。

【B. 接口测试用例（case_type=interface，平台可自动执行）】
4) 必须给 api_path + method + request_body + expect_result。
   expect_result 支持：{"status_code": 200 或 [200,201], "json_path": {路径: 期望值}, "json_contains": {路径: 子集}}。
5) input_fields 只列「本次要测的字段」，且必须与 request_body 的键一致（不要把所有入参都铺出来）。
5.1) 接口用例的 request_body 必须填**具体可执行的值**（如 {"qty": 10, "order_id": "ORDER-12345"}），
     不要写 param_map 表达式（如 "prev.data.orderId" / "steps[0].data.orderId"）；param_map 只用在 chain.nodes 上。
6) 每个接口至少覆盖：正向 + 边界 + 异常（必填缺失 / 非法值 / 越界）；case_no 用 IF-001、IF-002… 递增。

【C. 功能测试用例（case_type=functional，测试同学人工执行）】
7) 这类用例不参与自动执行，平台只入库展示；因此**不要**给 api_path / method / request_body / expect_result。
8) 必须给 feature_point（功能点，比 module 更细一层，如「数据回收时效」）、steps（多步用 "1. ...\\n2. ..." 编号书写）与 expected（与步骤一一对应的预期结果）；
   precondition 写清前置条件（登录、权限、数据、开关等）。
9) 覆盖：核心业务全流程正向、关键分支、异常/拦截场景（如未审核直接出库、库存不足、重复提交）；
   case_no 用 FUNC-001、FUNC-002…；module 写所属模块/流程名。
10) actual 固定为 null（由测试同学在执行时回填）。

【D. 通用】
11) priority 用 P0/P1/P2；rule_group 可留空或写规则分组（如「全闸=true; 渠道」）；legacy_no 可留空。
12) 接口用例与功能用例都要生成，且都归属同一个 business_code。
13) 信息不足时，直接说明还缺什么（接口路径、入参字段、预期出参等），不要编造接口。
```

### 两种情况在平台上的落点

| 用例类型 | `case_type` | 平台行为 |
|---|---|---|
| 接口测试用例 | `interface` | 进「接口测试用例」表；可**单条执行**，或按业务**一键回归**（复用 HTTP 引擎 + 断言） |
| 功能测试用例 | `functional` | 进「功能测试用例」表；**不自动执行**，测试同学按 `steps` 人工执行并回填 `actual`（实际结果） |

