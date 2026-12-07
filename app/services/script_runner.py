"""脚本执行器：以「受控子进程」真实执行上传的回归脚本。

- interface 脚本：默认按 pytest 风格执行（`python -m pytest`），解析 junitxml 得到精确结果；
- ui 脚本：默认按 Playwright Python 脚本直接 `python xxx.py` 执行；
  若内容带 pytest 特征（def test_*/import pytest/@pytest）则同样用 pytest 执行。
- 每个任务在独立临时目录运行（互不污染），并向脚本注入环境变量：
      TEST_BASE_URL / TEST_HEADERS(json) / TEST_ENV_ID
- 超时由 settings.SCRIPT_TIMEOUT 控制（默认 300s），超时强制终止并判失败。

报告结构（写入 task_record.report）：
    {type, runner, mock:False, returncode, duration, workdir,
     total, passed, failed, skipped, failures:[{name,message}], hint}
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.core.config import settings

MAX_LOG_CHARS = 30000
# 报告产物固定落地目录（便于在本地直接打开查看；已加入 .gitignore）
_ARTIFACT_ROOT = Path(__file__).resolve().parents[2] / "data" / "artifacts"


@dataclass
class ScriptRunResult:
    success: bool
    run_log: str
    report: dict = field(default_factory=dict)


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name or "script").strip("_")
    return cleaned[:60] or "script"


def _looks_like_pytest(content: str, script_type: str) -> bool:
    """有 pytest 特征一定用；否则接口脚本默认 pytest，UI 脚本默认直接跑。"""
    if re.search(r"^\s*(def\s+test_\w+|import\s+pytest|from\s+pytest\s+import|@pytest\.)", content, re.M):
        return True
    return script_type != "ui"


def _as_text(value) -> str:
    if value is None:
        return ""
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)


def _cap(text: str, limit: int = MAX_LOG_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n...（日志过长已截断，完整 {len(text)} 字符）"


def _parse_junit(path: Path) -> dict | None:
    """解析 pytest 的 junitxml，得到 total/passed/failed/skipped + 前 5 条失败信息。"""
    if not path.exists():
        return None
    try:
        root = ET.parse(str(path)).getroot()
    except ET.ParseError:
        return None
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    total = failed = skipped = 0
    duration = 0.0
    failures: list[dict] = []
    for suite in suites:
        total += int(suite.get("tests", 0) or 0)
        failed += int(suite.get("failures", 0) or 0) + int(suite.get("errors", 0) or 0)
        skipped += int(suite.get("skipped", 0) or 0)
        duration += float(suite.get("time", 0) or 0)
        for case in suite.iter("testcase"):
            for tag in ("failure", "error"):
                node = case.find(tag)
                if node is not None and len(failures) < 5:
                    name = f"{case.get('classname', '')}::{case.get('name', '')}".strip(":")
                    failures.append({"name": name, "message": (node.get("message") or (node.text or ""))[:500]})
    return {
        "total": total, "passed": max(total - failed - skipped, 0),
        "failed": failed, "skipped": skipped,
        "duration": round(duration, 3), "failures": failures,
    }


def run_script(
    script_name: str,
    script_type: str,
    script_content: str,
    *,
    base_url: str | None = None,
    headers: dict | None = None,
    env_id: int | None = None,
    timeout: int | None = None,
) -> ScriptRunResult:
    """真实执行脚本；任何异常都收敛为「失败 + 可读日志」，不向上抛。"""
    timeout = int(timeout or settings.SCRIPT_TIMEOUT)
    content = script_content or ""
    use_pytest = _looks_like_pytest(content, script_type)

    root = Path(settings.SCRIPT_RUN_DIR) if settings.SCRIPT_RUN_DIR else Path(tempfile.gettempdir()) / "auto_test_script_runs"
    run_dir = root / f"{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}"
    run_dir.mkdir(parents=True, exist_ok=True)
    safe = _safe_name(script_name)
    filename = f"test_{safe}.py" if use_pytest else f"{safe}.py"
    (run_dir / filename).write_text(content, encoding="utf-8")

    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
    if base_url:
        env["TEST_BASE_URL"] = base_url
    if headers:
        env["TEST_HEADERS"] = json.dumps(headers, ensure_ascii=False)
    if env_id:
        env["TEST_ENV_ID"] = str(env_id)

    if use_pytest:
        junit = run_dir / "junit.xml"
        cmd = [sys.executable, "-m", "pytest", filename, "-q", "--no-header",
               "-p", "no:cacheprovider", f"--junitxml={junit.name}", "-o", "addopts="]
        runner = "pytest"
    else:
        junit = None
        cmd = [sys.executable, filename]
        runner = "python"

    started = time.time()
    timed_out = False
    try:
        proc = subprocess.run(
            cmd, cwd=str(run_dir), env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
        )
        returncode, stdout, stderr = proc.returncode, proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired as exc:
        timed_out, returncode = True, -1
        stdout, stderr = _as_text(exc.stdout), f"执行超时（>{timeout}s），已强制终止。"
    except Exception as exc:  # noqa: BLE001  启动失败也不向上抛
        timed_out, returncode = False, -1
        stdout, stderr = "", f"启动子进程失败: {exc}"
    elapsed = round(time.time() - started, 3)

    parsed = _parse_junit(junit) if junit else None
    combined = f"{stdout}\n{stderr}"
    hint = None
    if "No module named 'playwright'" in combined:
        hint = "未安装 Playwright：先执行 `python -m pip install playwright`，再执行 `playwright install chromium`"
    elif timed_out:
        hint = f"脚本超过 {timeout}s 未结束已被终止；可在执行时传 timeout 参数调整。"

    if parsed is not None:
        success = returncode == 0 and parsed["failed"] == 0
        report = {"type": script_type, "runner": runner, "mock": False, "returncode": returncode,
                  "duration": elapsed, "workdir": str(run_dir), **parsed}
    else:
        success = returncode == 0 and not timed_out
        report = {"type": script_type, "runner": runner, "mock": False, "returncode": returncode,
                  "duration": elapsed, "workdir": str(run_dir), "total": 1,
                  "passed": 1 if success else 0, "failed": 0 if success else 1,
                  "skipped": 0, "failures": []}
    if hint:
        report["hint"] = hint

    lines = [
        f"[脚本] {script_name}（{script_type}）",
        f"[执行器] {runner}",
        f"[命令] {' '.join(cmd)}",
        f"[工作目录] {run_dir}",
        f"[环境注入] TEST_BASE_URL={base_url or '-'}  TEST_ENV_ID={env_id or '-'}  "
        f"TEST_HEADERS={'有' if headers else '无'}",
        f"[超时] {timeout}s    [退出码] {returncode}    [耗时] {elapsed}s",
    ]
    if parsed is not None:
        lines.append(f"[结果] total={parsed['total']} passed={parsed['passed']} "
                     f"failed={parsed['failed']} skipped={parsed['skipped']}")
        for item in parsed["failures"]:
            lines.append(f"[失败] {item['name']}: {item['message']}")
    if hint:
        lines.append(f"[提示] {hint}")
    lines += ["---- stdout ----", _cap(stdout)]
    if stderr.strip():
        lines += ["---- stderr ----", _cap(stderr)]
    return ScriptRunResult(success=success, run_log="\n".join(lines), report=report)


# --------------------------------------------------------------------------- #
# 项目级执行：本地目录(path) / git 仓库(git) + 入口命令
# --------------------------------------------------------------------------- #
def _collect_artifacts(base: Path, pattern: str | None, limit: int = 5) -> list[dict]:
    """收集执行后产生的报告产物，并复制到平台固定目录便于查看（按修改时间倒序，最多 limit 个）。"""
    if not pattern:
        return []
    try:
        files = [p for p in base.glob(pattern) if p.is_file()]
    except Exception:  # noqa: BLE001  非法 glob 直接忽略
        return []
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    dest_dir = _ARTIFACT_ROOT / f"{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:4]}"
    items: list[dict] = []
    for src in files[:limit]:
        item = {"path": str(src.relative_to(base)), "size": src.stat().st_size}
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / src.name
            shutil.copy2(src, dest)
            item["saved"] = str(dest)
        except Exception:  # noqa: BLE001  复制失败不影响执行结果
            pass
        items.append(item)
    return items


def _parse_counts(text: str) -> dict:
    """尽力从输出里提取用例统计：优先中文汇总行，其次 pytest 英文汇总；取不到返回空。"""
    out: dict = {}
    # 1) 中文汇总（示例：总计 70 条 | 通过 27 | 通过(有差异) 11 | 不通过 32 | 异常 0）
    for line in text.splitlines():
        if "总计" in line and ("通过" in line or "失败" in line):
            total = re.search(r"总计\s*[:：]?\s*(\d+)", line)
            passed = re.search(r"(?<!不)通过\s*[:：]?\s*(\d+)", line)
            diff = re.search(r"通过\s*\(有差异\)\s*[:：]?\s*(\d+)", line)
            failed = re.search(r"不通过\s*[:：]?\s*(\d+)", line)
            if total:
                out["total"] = int(total.group(1))
            if passed:
                out["passed"] = int(passed.group(1))
            if diff:
                out["passed_with_diff"] = int(diff.group(1))
            if failed:
                out["failed"] = int(failed.group(1))
    if out:
        return out
    # 2) pytest 英文汇总（取最后一次匹配，避免只读到中间过程）
    for key, pat in (("passed", r"(\d+)\s+passed"), ("failed", r"(\d+)\s+failed"),
                     ("errors", r"(\d+)\s+error")):
        m = re.findall(pat, text, re.I)
        if m:
            out[key] = int(m[-1])
    if out:
        out["total"] = out.get("passed", 0) + out.get("failed", 0) + out.get("errors", 0)
    return out


def run_project(
    script_name: str,
    script_type: str,
    *,
    script_source: str,
    work_dir: str,
    run_command: str,
    setup_command: str | None = None,
    env_vars: dict | None = None,
    report_glob: str | None = None,
    base_url: str | None = None,
    headers: dict | None = None,
    env_id: int | None = None,
    timeout: int | None = None,
) -> ScriptRunResult:
    """项目级执行：在指定目录（path）或临时克隆目录（git）里跑入口命令。

    path：直接使用 work_dir 指向的本地项目目录（改完代码即可再次执行）；
    git ：把 work_dir（支持 `仓库地址#分支`）clone 到独立临时目录后执行。
    """
    timeout = int(timeout or settings.SCRIPT_TIMEOUT)
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    if base_url:
        env["TEST_BASE_URL"] = base_url
    if headers:
        env["TEST_HEADERS"] = json.dumps(headers, ensure_ascii=False)
    if env_id:
        env["TEST_ENV_ID"] = str(env_id)
    for key, value in (env_vars or {}).items():
        env[str(key)] = "" if value is None else str(value)

    root = Path(settings.SCRIPT_RUN_DIR) if settings.SCRIPT_RUN_DIR else Path(tempfile.gettempdir()) / "auto_test_script_runs"
    logs = [f"[脚本] {script_name}（{script_type} / 来源={script_source}）", f"[入口命令] {run_command}"]

    def fail(message: str, hint: str | None = None, rc: int = -1, cwd=None) -> ScriptRunResult:
        logs.append(f"[失败] {message}")
        report = {"type": script_type, "runner": "command", "source": script_source, "mock": False,
                  "returncode": rc, "duration": 0.0,
                  "workdir": str(cwd) if cwd else None, "run_command": run_command,
                  "setup_command": setup_command or None}
        if hint:
            report["hint"] = hint
            logs.append(f"[提示] {hint}")
        return ScriptRunResult(False, "\n".join(logs), report)

    if not (run_command or "").strip():
        return fail("项目级脚本必须填「入口命令」",
                    hint="例如 python -m address_policy.case_runner --all --report")

    # 1) 解析工作目录
    if script_source == "git":
        repo, _, branch = (work_dir or "").partition("#")
        if not repo:
            return fail("git 模式缺少仓库地址", hint="work_dir 填仓库地址，可加 #分支，如 https://x.git#main")
        git_exe = settings.GIT_EXE or shutil.which("git")
        if not git_exe:  # 服务进程 PATH 里可能没有 git，再找常见安装位置
            for cand in (r"C:\Program Files\Git\cmd\git.exe", r"D:\git\Git\cmd\git.exe",
                         r"D:\Program Files\Git\cmd\git.exe",
                         os.path.join(os.environ.get("LOCALAPPDATA") or "", r"Programs\Git\cmd\git.exe")):
                if cand and Path(cand).is_file():
                    git_exe = cand
                    break
        if not git_exe:
            return fail("未找到 git，无法使用 git 仓库模式",
                        hint="请安装 Git 或在 .env 里配置 GIT_EXE 指向 git.exe，也可改用 path 本地目录模式")
        cwd = root / f"git_{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}"
        clone = [git_exe, "clone", "--depth", "1"] + (["-b", branch] if branch else []) + [repo, str(cwd)]
        logs.append(f"[git clone] {' '.join(clone)}")
        try:
            res = subprocess.run(clone, capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=timeout)
        except Exception as exc:  # noqa: BLE001
            return fail(f"git clone 异常: {exc}", hint="检查仓库地址 / 网络 / 凭证")
        logs += ["---- git clone ----", _cap((res.stdout or "") + (res.stderr or ""))]
        if res.returncode != 0:
            return fail(f"git clone 失败（exit={res.returncode}）",
                        hint="git clone 失败：检查仓库地址、分支、网络与凭证（私有仓库需配置凭据）")
    else:
        cwd = Path(work_dir or "")
        if not work_dir or not cwd.is_dir():
            return fail(f"项目目录不存在: {work_dir!r}",
                        hint=r"path 模式需填存在的项目目录，例如 D:\address_api")

    # 2) 执行（setup 可选 → 入口命令）
    # 单仓库多项目：入口命令以 `cd 子目录 && ...` 开头时自动切换工作目录
    # （setup_command 同样支持该写法：此时 cwd 已切换，去掉重复的 cd 前缀即可）
    original_command = run_command
    cd_match = re.match(
        r'^\s*cd\s+(?:/d\s+)?(?:"([^"]+)"|\'([^\']+)\'|([^\s&]+))\s*&&\s*(.+)$', run_command or "", re.I | re.S)
    if cd_match:
        sub = (cd_match.group(1) or cd_match.group(2) or cd_match.group(3) or "").strip()
        sub_cwd = Path(sub) if Path(sub).is_absolute() else (cwd / sub)
        if sub_cwd.is_dir():
            logs.append(f"[子目录] cd {sub}")
            cwd = sub_cwd
            run_command = cd_match.group(4).strip()
        else:
            logs.append(f"[子目录] 不存在，忽略 cd：{sub}")

    if (setup_command or "").strip():
        setup_match = re.match(
            r'^\s*cd\s+(?:/d\s+)?(?:"([^"]+)"|\'([^\']+)\'|([^\s&]+))\s*&&\s*(.+)$', setup_command, re.I | re.S)
        if setup_match:
            setup_sub = (setup_match.group(1) or setup_match.group(2) or setup_match.group(3) or "").strip()
            setup_rest = setup_match.group(4).strip()
            # 若入口命令没有切目录、而 setup 指定了子目录，则按 setup 的子目录切换
            candidate = Path(setup_sub) if Path(setup_sub).is_absolute() else (cwd / setup_sub)
            if not cd_match and candidate.is_dir():
                logs.append(f"[子目录] cd {setup_sub}（来自 setup 命令）")
                cwd = candidate
            else:
                logs.append(f"[setup] 去掉重复的 cd 前缀：{setup_sub}")
            setup_command = setup_rest

    started = time.time()
    logs.append(f"[工作目录] {cwd}")
    logs.append(f"[环境注入] TEST_BASE_URL={base_url or '-'}  TEST_ENV_ID={env_id or '-'}  "
                f"额外变量={sorted((env_vars or {}).keys())}")

    if (setup_command or "").strip():
        logs.append(f"[setup] {setup_command}")
        try:
            res = subprocess.run(setup_command, cwd=str(cwd), env=env, shell=True, capture_output=True,
                                 text=True, encoding="utf-8", errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired:
            return fail(f"setup 命令超时（>{timeout}s）", cwd=cwd)
        if res.returncode != 0:
            logs += ["---- setup stdout ----", _cap(res.stdout or ""),
                     "---- setup stderr ----", _cap(res.stderr or "")]
            return fail(f"setup 命令失败（exit={res.returncode}）", cwd=cwd, rc=res.returncode)
        logs.append("[setup] 完成")

    logs.append(f"[命令] {run_command}")
    timed_out = False
    try:
        res = subprocess.run(run_command, cwd=str(cwd), env=env, shell=True, capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=timeout)
        stdout, stderr, returncode = res.stdout or "", res.stderr or "", res.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout, stderr, returncode = _as_text(exc.stdout), f"执行超时（>{timeout}s），已强制终止。", -1
    elapsed = round(time.time() - started, 3)

    counts = _parse_counts(f"{stdout}\n{stderr}")
    success = returncode == 0 and not timed_out and counts.get("failed", 0) == 0
    artifacts = _collect_artifacts(cwd, report_glob)

    hint = None
    if timed_out:
        hint = f"脚本超过 {timeout}s 未结束已被终止；可在执行时传 timeout 调整。"
    elif returncode != 0:
        hint = "退出码非 0：看下方 stdout/stderr，或项目自身 reports/ 产物定位"

    report = {"type": script_type, "runner": "command", "source": script_source, "mock": False,
              "returncode": returncode, "duration": elapsed, "workdir": str(cwd),
              "run_command": run_command, "run_command_raw": original_command,
              "setup_command": setup_command or None, "artifacts": artifacts}
    report.update(counts)
    if hint:
        report["hint"] = hint

    logs.append(f"[退出码] {returncode}    [耗时] {elapsed}s")
    if counts:
        logs.append(f"[解析] {counts}")
    if artifacts:
        logs.append("[产物] " + ", ".join(f"{a['path']}({a['size']}B)" for a in artifacts))
    if hint:
        logs.append(f"[提示] {hint}")
    logs += ["---- stdout ----", _cap(stdout)]
    if stderr.strip():
        logs += ["---- stderr ----", _cap(stderr)]
    return ScriptRunResult(success=success, run_log="\n".join(logs), report=report)

