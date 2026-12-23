"""全局配置：从 .env / 环境变量读取，供数据库、飞书、AI 等模块复用。

用法：
    from app.core.config import settings
    settings.database_url
"""
from functools import lru_cache
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- 应用 ----
    APP_NAME: str = "自动化测试平台"
    DEBUG: bool = True

    # ---- MySQL ----
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = "123456"
    DB_NAME: str = "auto_test_platform"
    DB_CHARSET: str = "utf8mb4"
    DB_ECHO: bool = False

    # ---- AI 接入（自研 Agent 平台：AI探索性测试助手）----
    AI_MODE: str = "mock"                     # mock | agent
    AI_BASE_URL: str = ""                     # 例如 https://agent.internal
    AI_INVOKE_PATH: str = ""                  # 例如 /api/v1/agents/invoke
    AI_AGENT_CODE: str = "case_generation_assistant"
    AI_API_KEY: str = ""
    AI_AUTH_HEADER: str = "Authorization"
    AI_AUTH_PREFIX: str = "Bearer"
    AI_USER_ID: str = "tester"                 # Agent /messages 需要的 user_id
    AI_TIMEOUT: int = 180                      # Agent 跑起来较慢，给足超时
    AI_SEND_FORMAT_HINT: bool = True            # 每次调用是否附带「输出格式要求」（保证返回可解析）
    AI_DOC_MAX_CHARS: int = 20000               # 上传 Word 文档提取文本的最大字符数（超长截断，避免超出 Agent 消息长度）

    # ---- 工具集（营销业务工具依赖的本地脚本项目路径）----
    MARKETING_AUTOTEST_PATH: str = ""           # qa-scripts/Marketing_Full_Regression_Test/auto_test（含 marketing/ 包）
    PFPT_AUTOTEST_PATH: str = ""                # qa-scripts/pifapitui（含 pfpt/ 包：批发批退）

    # ---- 产品经理远程 MCP（知识工具 pm.ask_product_manager）----
    PM_MCP_URL: str = ""                        # 例如 https://malo.vsigo.cn/api/v1/agents/<id>/mcp
    PM_MCP_TOOL: str = "call_fims-prd"          # 产品经理暴露的工具名
    PM_MCP_TOKEN: str = ""                      # 可选：malo 平台 token（当前产品经理无需鉴权）
    PM_MCP_TIMEOUT: int = 600                   # 产品经理跑推理较慢，给足超时

    # ---- Agent Loop 专用规划器（可选；留空则复用 AI_* 的 Agent 当规划器）----
    AGENT_PLANNER_INVOKE_PATH: str = ""         # 例如 /api/v1/agents/<planner_id>/messages
    AGENT_PLANNER_API_KEY: str = ""



    # ---- 回归脚本执行 ----
    SCRIPT_TIMEOUT: int = 300                   # 脚本单次执行超时（秒），超时强制终止并判失败
    SCRIPT_RUN_DIR: str = ""                    # 脚本运行目录（留空=系统临时目录下的 auto_test_script_runs）
    GIT_EXE: str = ""                           # git 可执行文件路径（留空=自动探测 PATH 与常见安装位置）

    @property
    def database_url(self) -> str:
        """SQLAlchemy 连接串（密码做 URL 编码，避免特殊字符出错）。"""
        return (
            f"mysql+pymysql://{self.DB_USER}:{quote_plus(self.DB_PASSWORD)}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset={self.DB_CHARSET}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
