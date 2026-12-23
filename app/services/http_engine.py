"""通用 HTTP 执行引擎（快照 / 用例 / 调试接口复用）。

- 串行执行；
- 捕获超时、连接失败、解析失败；
- 支持 param_map：把上游接口返回的字段提取出来填充到下游入参。

param_map 约定：
    { "下游入参字段(支持点路径)": "取值来源" }
    取值来源：
        prev.<path>        -> 上一个步骤响应体（如 prev.data.orderNo）
        steps[i].<path>    -> 第 i 个步骤(0 基)响应体
        <path>             -> 等价于 prev.<path>
    path 支持 a.b、items[0].id 形式。
"""
from __future__ import annotations

import copy
import re
import time
from dataclasses import asdict, dataclass, field
from typing import Any

import requests

DEFAULT_TIMEOUT = 30
_TOKEN_RE = re.compile(r"([^.\[\]]+)|\[(\d+)\]")


@dataclass
class StepSpec:
    api_path: str
    method: str = "GET"
    request_body: dict | None = None
    headers: dict | None = None
    param_map: dict | None = None
    base_url: str | None = None      # 节点自定义域名（跨域链路用）；为空则用链路/环境 base_url
    expect: dict | None = None
    description: str | None = None


@dataclass
class StepResult:
    sort: int
    api_path: str
    method: str
    url: str
    request_body: dict | None = None
    status_code: int | None = None
    response_body: Any = None
    elapsed_ms: int = 0
    success: bool = False
    error: str | None = None
    assertions: list[dict] = field(default_factory=list)
    description: str | None = None


@dataclass
class ChainResult:
    success: bool = False
    steps: list[StepResult] = field(default_factory=list)
    run_log: str = ""
    report: dict = field(default_factory=dict)


# --------------------------------------------------------------------------- #
# 路径取值 / 赋值
# --------------------------------------------------------------------------- #
def get_by_path(obj: Any, path: str) -> Any:
    cur = obj
    for key, idx in _TOKEN_RE.findall(path):
        if key:
            if not isinstance(cur, dict) or key not in cur:
                raise KeyError(f"路径不存在: {path}")
            cur = cur[key]
        else:
            cur = cur[int(idx)]
    return cur


def set_by_path(obj: dict, path: str, value: Any) -> None:
    parts = path.split(".")
    cur = obj
    for part in parts[:-1]:
        cur = cur.setdefault(part, {})
    cur[parts[-1]] = value


def resolve_source(source: str, steps: list[StepResult]) -> Any:
    if not steps:
        raise ValueError("param_map 无上游步骤可取")
    if source.startswith("steps["):
        idx_str, _, rest = source[len("steps["):].partition("]")
        base = steps[int(idx_str)].response_body
        rest = rest.lstrip(".")
        return get_by_path(base, rest) if rest else base
    rest = source[len("prev"):].lstrip(".") if source.startswith("prev") else source
    base = steps[-1].response_body
    return get_by_path(base, rest) if rest else base


# --------------------------------------------------------------------------- #
# 断言
# --------------------------------------------------------------------------- #
def evaluate_assertions(expect: dict | None, status_code: int | None, body: Any) -> list[dict]:
    """支持 status_code / json_path（逐路径相等） / json_contains（子集包含）。"""
    results: list[dict] = []
    if not expect:
        return results
    if "status_code" in expect:
        exp = expect["status_code"]
        passed = status_code in exp if isinstance(exp, list) else status_code == exp
        results.append({"type": "status_code", "expected": exp, "actual": status_code, "passed": passed})
    for path, exp in (expect.get("json_path") or {}).items():
        try:
            actual = get_by_path(body, path)
        except Exception as exc:  # noqa: BLE001
            actual = f"<取值失败: {exc}>"
        results.append({"type": f"json_path:{path}", "expected": exp, "actual": actual, "passed": actual == exp})
    for path, exp in (expect.get("json_contains") or {}).items():
        try:
            actual = get_by_path(body, path) if path else body
        except Exception:  # noqa: BLE001
            actual = None
        if isinstance(actual, dict) and isinstance(exp, dict):
            passed = all(actual.get(k) == v for k, v in exp.items())
        elif isinstance(actual, list) and isinstance(exp, list):
            passed = all(item in actual for item in exp)
        else:
            passed = actual == exp
        results.append({"type": f"json_contains:{path}", "expected": exp, "actual": actual, "passed": passed})
    return results


# --------------------------------------------------------------------------- #
# 执行
# --------------------------------------------------------------------------- #
def run_single_request(
    url: str,
    method: str,
    headers: dict | None = None,
    body: dict | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> tuple[int | None, Any, int, str | None]:
    """执行单个 HTTP 请求，返回 (status_code, response_body, elapsed_ms, error)。"""
    started = time.perf_counter()
    try:
        resp = requests.request(
            method=method.upper(),
            url=url,
            headers=headers or {},
            json=body,
            timeout=timeout,
        )
    except requests.exceptions.Timeout:
        return None, None, int((time.perf_counter() - started) * 1000), f"请求超时(>{timeout}s)"
    except requests.exceptions.ConnectionError as exc:
        return None, None, int((time.perf_counter() - started) * 1000), f"连接失败: {exc}"
    except requests.exceptions.RequestException as exc:
        return None, None, int((time.perf_counter() - started) * 1000), f"请求异常: {exc}"

    elapsed = int((time.perf_counter() - started) * 1000)
    is_json = "json" in (resp.headers.get("Content-Type") or "").lower()
    try:
        data = resp.json()
    except ValueError:
        if is_json:
            return resp.status_code, resp.text, elapsed, "响应JSON解析失败"
        data = resp.text
    return resp.status_code, data, elapsed, None


def run_step(
    spec: StepSpec,
    base_url: str,
    default_headers: dict | None,
    prev: list[StepResult],
    timeout: int,
    sort: int,
) -> StepResult:
    base = spec.base_url or base_url or ""
    url = base.rstrip("/") + "/" + (spec.api_path or "").lstrip("/")
    had_body = spec.request_body is not None
    body = copy.deepcopy(spec.request_body) if had_body else None
    headers = {**(default_headers or {}), **(spec.headers or {})}
    result = StepResult(
        sort=sort,
        api_path=spec.api_path,
        method=spec.method.upper(),
        url=url,
        description=spec.description,
    )
    try:
        if spec.param_map:
            if body is None:
                body = {}
            for target, source in spec.param_map.items():
                value = resolve_source(source, prev)
                placeholder = "{" + target + "}"
                if placeholder in url:
                    # 目标是路径变量（如 /api/order/{order_id}/audit）→ 替换到 URL
                    url = url.replace(placeholder, str(value))
                    # 请求体里若已有同名字段（占位 null），一并填入，页面上能直接看到实际值
                    root = target.split(".")[0]
                    if isinstance(body, dict) and root in body:
                        set_by_path(body, target, value)
                else:
                    # 目标是请求体字段 → 注入请求体
                    set_by_path(body, target, value)
            if not had_body and not body:
                body = None
        result.url = url
        result.request_body = body
    except Exception as exc:  # noqa: BLE001
        result.error = f"param_map 解析失败: {exc}"
        return result

    status_code, resp_body, elapsed, error = run_single_request(url, spec.method, headers, body, timeout)
    result.status_code = status_code
    result.response_body = resp_body
    result.elapsed_ms = elapsed
    result.error = error

    base_ok = error is None and status_code is not None and 200 <= status_code < 400
    if error is None and spec.expect:
        result.assertions = evaluate_assertions(spec.expect, status_code, resp_body)
        base_ok = base_ok and all(a["passed"] for a in result.assertions)
    result.success = base_ok
    return result


def run_chain(
    base_url: str,
    specs: list[StepSpec],
    default_headers: dict | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    stop_on_fail: bool = True,
) -> ChainResult:
    """串行执行整条链路，返回 ChainResult（含 run_log 与 report）。"""
    results: list[StepResult] = []
    for i, spec in enumerate(specs):
        res = run_step(spec, base_url, default_headers, results, timeout, i + 1)
        results.append(res)
        if not res.success and stop_on_fail:
            break

    all_executed = len(results) == len(specs)
    success = all_executed and all(r.success for r in results)
    passed = sum(1 for r in results if r.success)

    lines: list[str] = []
    for r in results:
        flag = "OK" if r.success else "FAIL"
        detail = f" - {r.error}" if r.error else ""
        lines.append(f"[{r.sort}] {r.method} {r.api_path} -> {r.status_code} ({r.elapsed_ms}ms) {flag}{detail}")
        if r.request_body is not None:
            lines.append(f"    request : {r.request_body}")
        if r.response_body is not None:
            lines.append(f"    response: {r.response_body}")
        for a in r.assertions:
            mark = "PASS" if a["passed"] else "FAIL"
            lines.append(f"    assert  [{mark}] {a['type']} expect={a['expected']} actual={a['actual']}")
    run_log = "\n".join(lines)

    report = {
        "total": len(specs),
        "executed": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "success": success,
        "steps": [asdict(r) for r in results],
    }
    return ChainResult(success=success, steps=results, run_log=run_log, report=report)
