"""回归脚本服务：真实执行脚本并把结果落 task_record。"""
from sqlalchemy.orm import Session

from app.crud import environment as env_crud
from app.db.models.script import ScriptInfo
from app.db.models.task import TaskRecord
from app.services import script_runner, task_service


def execute_script(
    db: Session,
    script: ScriptInfo,
    env_id: int | None = None,
    base_url: str | None = None,
    headers: dict | None = None,
    timeout: int | None = None,
) -> TaskRecord:
    """执行脚本；接口脚本 -> script_interface，UI 脚本 -> script_ui。

    环境的 base_url/headers 会以环境变量注入脚本：TEST_BASE_URL / TEST_HEADERS / TEST_ENV_ID，
    脚本内可直接 os.environ["TEST_BASE_URL"] 取目标地址，无需写死。
    """
    task_type = "script_ui" if script.script_type == "ui" else "script_interface"

    env_base_url: str | None = None
    env_headers: dict | None = None
    if env_id:
        env = env_crud.get(db, env_id)
        if env is None:
            raise ValueError(f"环境不存在: id={env_id}")
        env_base_url, env_headers = env.base_url, env.headers

    merged_headers = {**(env_headers or {}), **(headers or {})}
    source = (script.script_source or "text").strip().lower()

    if source in ("path", "git"):
        # 项目级执行：本地目录 / git 仓库 + 入口命令
        if not (script.run_command or "").strip():
            raise ValueError("项目级脚本必须填「入口命令」（如 python -m address_policy.case_runner --all --report）")
        result = script_runner.run_project(
            script.script_name,
            script.script_type,
            script_source=source,
            work_dir=script.work_dir or "",
            run_command=script.run_command or "",
            setup_command=script.setup_command,
            env_vars=script.env_vars,
            report_glob=script.report_glob,
            base_url=base_url or env_base_url,
            headers=merged_headers,
            env_id=env_id,
            timeout=timeout,
        )
    else:
        result = script_runner.run_script(
            script.script_name,
            script.script_type,
            script.script_content,
            base_url=base_url or env_base_url,
            headers=merged_headers,
            env_id=env_id,
            timeout=timeout,
        )
    return task_service.record_result(
        db,
        task_type=task_type,
        rel_id=script.id,
        env_id=env_id,
        success=result.success,
        run_log=result.run_log,
        report=result.report,
    )
