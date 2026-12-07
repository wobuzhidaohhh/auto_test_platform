-- =============================================================================
-- 自动化测试平台 - 数据库初始化脚本 (MySQL 8.0)
-- 用途：在 Navicat 中一键执行，创建全部业务表
-- 表清单(共 9 张)：
--   business                 业务表
--   environment              环境表
--   snapshot_chain           快照链路主表
--   snapshot_node            快照链路节点表
--   test_case                测试用例表(接口自动化 / 功能测试)
--   script_info              回归脚本表(接口 / UI 共用)
--   task_record              任务执行记录表
--   ai_generation_record     AI 生成记录表
--   feishu_doc_check_record  飞书文档巡检记录表
-- 统一约定：
--   1) 主键 `id` 为 BIGINT UNSIGNED AUTO_INCREMENT 自增；
--   2) 所有 json 字段统一使用 json 类型；
--   3) 所有 datetime 默认当前时间 DEFAULT CURRENT_TIMESTAMP；
--   4) 每个字段均带注释 COMMENT；
--   5) 外键关联字段与 business_code 均建立索引；
--   6) 引擎 InnoDB，字符集 utf8mb4；
--   7) status 枚举：待确认 / 成功 / 失败
--      task_type 枚举：snapshot / case / script_interface / script_ui
--      script_type 枚举：interface / ui
-- =============================================================================

SET NAMES utf8mb4;

-- 建库(库名可按需修改) ------------------------------------------------------
CREATE DATABASE IF NOT EXISTS `auto_test_platform`
    DEFAULT CHARACTER SET utf8mb4
    DEFAULT COLLATE utf8mb4_general_ci;

USE `auto_test_platform`;


-- ---------------------------------------------------------------------------
-- 1. environment 环境表
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS `environment`;
CREATE TABLE `environment` (
    `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键id',
    `env_name`    VARCHAR(100)    NOT NULL                COMMENT '环境名称',
    `base_url`    VARCHAR(255)    NOT NULL                COMMENT '环境基础地址(base_url)',
    `headers`     JSON            DEFAULT NULL            COMMENT '公共请求头 / Token(json)',
    `remark`      VARCHAR(500)    DEFAULT NULL            COMMENT '备注',
    `create_user` VARCHAR(50)     DEFAULT NULL            COMMENT '创建人',
    `create_time` DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_env_name` (`env_name`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '环境表';
-- 自增主键；env_name 唯一索引


-- ---------------------------------------------------------------------------
-- 2. snapshot_chain 快照链路主表
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS `snapshot_chain`;
CREATE TABLE `snapshot_chain` (
    `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键id',
    `chain_name`    VARCHAR(100)    NOT NULL                COMMENT '链路名称',
    `business_code` VARCHAR(64)     NOT NULL                COMMENT '业务编码(英文唯一键)',
    `description`   VARCHAR(500)    DEFAULT NULL            COMMENT '链路描述',
    `version`       VARCHAR(20)     NOT NULL DEFAULT 'v1.0' COMMENT '版本号',
    `create_user`   VARCHAR(50)     DEFAULT NULL            COMMENT '创建人',
    `create_time`   DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_business_code` (`business_code`),
    KEY `idx_bc_version` (`business_code`, `version`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '快照链路主表';
-- 自增主键；business_code 索引；business_code+version 联合索引


-- ---------------------------------------------------------------------------
-- 3. snapshot_node 快照链路节点表
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS `snapshot_node`;
CREATE TABLE `snapshot_node` (
    `id`           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键id',
    `chain_id`     BIGINT UNSIGNED NOT NULL                COMMENT '所属快照链路id(snapshot_chain.id)',
    `sort`         INT             NOT NULL DEFAULT 0      COMMENT '节点顺序(执行顺序，从小到大)',
    `api_path`     VARCHAR(255)    NOT NULL                COMMENT '接口路径(如 /api/{order_id}/audit)',
    `method`       VARCHAR(10)     NOT NULL                COMMENT '请求方法(GET/POST/PUT/DELETE)',
    `request_body` JSON            DEFAULT NULL            COMMENT '请求体(json)',
    `param_map`    JSON            DEFAULT NULL            COMMENT '上下游参数映射(json)',
    `description`  VARCHAR(500)    DEFAULT NULL            COMMENT '节点描述',
    PRIMARY KEY (`id`),
    KEY `idx_chain_id` (`chain_id`),
    KEY `idx_chain_sort` (`chain_id`, `sort`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '快照链路节点表';
-- 自增主键；chain_id 外键关联字段索引；chain_id+sort 联合索引


-- ---------------------------------------------------------------------------
-- 4. test_case 测试用例表(接口自动化 / 功能测试)
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS `test_case`;
CREATE TABLE `test_case` (
    `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键id',
    `case_name`     VARCHAR(200)    NOT NULL                COMMENT '用例名称',
    `case_type`     VARCHAR(20)     NOT NULL DEFAULT 'interface' COMMENT '用例类型：interface接口自动化/functional功能测试',
    `business_code` VARCHAR(64)     NOT NULL                COMMENT '业务编码',
    `api_path`      VARCHAR(255)    DEFAULT NULL            COMMENT '接口路径(功能测试用例为空)',
    `method`        VARCHAR(10)     DEFAULT NULL            COMMENT '请求方法(功能测试用例为空)',
    `request_body`  JSON            DEFAULT NULL            COMMENT '请求体(json；功能测试用例可存前置条件/测试步骤)',
    `expect_result` JSON            DEFAULT NULL            COMMENT '预期结果(json；接口用例断言)',
    `rule_group`    VARCHAR(200)    DEFAULT NULL            COMMENT '规则分组',
    `legacy_no`     VARCHAR(100)    DEFAULT NULL            COMMENT '关联老逻辑编号',
    `priority`      VARCHAR(20)     DEFAULT NULL            COMMENT '优先级',
    `input_fields`  JSON            DEFAULT NULL            COMMENT '入参字段(有序；决定表格展示的入参列)',
    `output_fields` JSON            DEFAULT NULL            COMMENT '预期出参字段(有序；决定表格展示的出参列)',
    `case_no`       VARCHAR(50)     DEFAULT NULL            COMMENT '用例编号',
    `module`        VARCHAR(100)    DEFAULT NULL            COMMENT '所属模块',
    `feature_point` VARCHAR(200)    DEFAULT NULL            COMMENT '功能点',
    `precondition`  VARCHAR(500)    DEFAULT NULL            COMMENT '前置条件',
    `steps`         TEXT            DEFAULT NULL            COMMENT '操作步骤',
    `expected`      TEXT            DEFAULT NULL            COMMENT '预期结果',
    `actual`        TEXT            DEFAULT NULL            COMMENT '实际结果',
    `remark`        VARCHAR(500)    DEFAULT NULL            COMMENT '备注',
    `create_time`   DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_business_code` (`business_code`),
    KEY `idx_case_type` (`case_type`),
    KEY `idx_bc_type` (`business_code`, `case_type`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '测试用例表';
-- 自增主键；business_code 索引；case_type 索引；business_code+case_type 联合索引


-- ---------------------------------------------------------------------------
-- 5. script_info 回归脚本表(接口 / UI 共用)
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS `script_info`;
CREATE TABLE `script_info` (
    `id`             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键id',
    `script_name`    VARCHAR(200)    NOT NULL                COMMENT '脚本名称',
    `script_type`    VARCHAR(20)     NOT NULL                COMMENT '脚本类型：interface接口/ui',
    `script_content` LONGTEXT        NOT NULL                COMMENT '脚本内容',
    `script_source`  VARCHAR(20)     NOT NULL DEFAULT 'text' COMMENT '脚本来源：text代码/path本地目录/git仓库',
    `work_dir`       VARCHAR(500)    DEFAULT NULL            COMMENT 'path=项目目录；git=仓库地址(可用#分支)',
    `run_command`    VARCHAR(500)    DEFAULT NULL            COMMENT '入口命令，如 python -m xxx.main',
    `setup_command`  VARCHAR(500)    DEFAULT NULL            COMMENT '执行前命令(可选)，如 pip install -r requirements.txt',
    `env_vars`       JSON            DEFAULT NULL            COMMENT '额外环境变量(JSON)，注入脚本进程',
    `report_glob`    VARCHAR(200)    DEFAULT NULL            COMMENT '执行后收集的产物(glob，相对项目目录)',
    `cron_expr`      VARCHAR(50)     DEFAULT NULL            COMMENT '定时表达式(cron，二期启用)',
    `remark`         VARCHAR(500)    DEFAULT NULL            COMMENT '备注',
    `create_time`    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_script_type` (`script_type`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '回归脚本表(接口/UI共用)';
-- 自增主键；script_type 索引


-- ---------------------------------------------------------------------------
-- 6. task_record 任务执行记录表
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS `task_record`;
CREATE TABLE `task_record` (
    `id`                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键id',
    `task_type`          VARCHAR(20)     NOT NULL                COMMENT '任务类型：snapshot快照/case用例/script_interface接口脚本/script_ui ui脚本',
    `rel_id`             BIGINT UNSIGNED NOT NULL                COMMENT '关联业务id(快照链路id/用例id/脚本id)',
    `env_id`             BIGINT UNSIGNED DEFAULT NULL            COMMENT '执行环境id(environment.id)',
    `status`             VARCHAR(20)     NOT NULL DEFAULT '待确认' COMMENT '任务状态：待确认/执行中/成功/失败',
    `run_log`            LONGTEXT        DEFAULT NULL            COMMENT '执行日志(text)',
    `report`             JSON            DEFAULT NULL            COMMENT '执行报告(json)',
    `ai_analysis`        TEXT            DEFAULT NULL            COMMENT 'AI分析结果/风险总结(text)',
    `feishu_send_status` TINYINT         NOT NULL DEFAULT 0      COMMENT '飞书推送状态：0未推送/1已推送/2推送失败',
    `start_time`         DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '开始时间',
    `end_time`           DATETIME        DEFAULT NULL            COMMENT '结束时间',
    PRIMARY KEY (`id`),
    KEY `idx_task_type` (`task_type`),
    KEY `idx_rel_id` (`rel_id`),
    KEY `idx_env_id` (`env_id`),
    KEY `idx_type_rel` (`task_type`, `rel_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '任务执行记录表';
-- 自增主键；task_type 索引；rel_id 外键关联字段索引；env_id 外键关联字段索引


-- ---------------------------------------------------------------------------
-- 7. ai_generation_record AI 生成记录表
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS `ai_generation_record`;
CREATE TABLE `ai_generation_record` (
    `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键id',
    `business_code` VARCHAR(64)     NOT NULL                COMMENT '业务编码',
    `prompt`        TEXT            DEFAULT NULL            COMMENT '输入提示词(prompt)',
    `model_name`    VARCHAR(100)    DEFAULT NULL            COMMENT '模型名称(如 自研CodeM)',
    `ai_raw_output` JSON            DEFAULT NULL            COMMENT 'AI原始输出(json)',
    `status`        VARCHAR(20)     NOT NULL DEFAULT '待确认' COMMENT '状态：待确认/成功/失败',
    `error_message` VARCHAR(1000)   DEFAULT NULL            COMMENT '错误信息',
    `snapshot_id`   BIGINT UNSIGNED DEFAULT NULL            COMMENT '关联快照链路id(snapshot_chain.id)',
    `case_id`       BIGINT UNSIGNED DEFAULT NULL            COMMENT '关联测试用例id(test_case.id)',
    `create_user`   VARCHAR(50)     DEFAULT NULL            COMMENT '创建人',
    `create_time`   DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_business_code` (`business_code`),
    KEY `idx_snapshot_id` (`snapshot_id`),
    KEY `idx_case_id` (`case_id`),
    KEY `idx_status` (`status`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = 'AI生成记录表';
-- 自增主键；business_code 索引；snapshot_id/case_id 外键关联字段索引；status 索引


-- ---------------------------------------------------------------------------
-- 8. feishu_doc_check_record 飞书文档巡检记录表
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS `feishu_doc_check_record`;
CREATE TABLE `feishu_doc_check_record` (
    `id`                    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键id',
    `business_code`         VARCHAR(64)     NOT NULL                COMMENT '业务编码',
    `doc_url`               VARCHAR(500)    NOT NULL                COMMENT '飞书文档地址',
    `old_doc_content`       LONGTEXT        DEFAULT NULL            COMMENT '上一次巡检存档的文档内容',
    `new_doc_content`       LONGTEXT        DEFAULT NULL            COMMENT '本次拉取的最新文档内容',
    `change_detail`         JSON            DEFAULT NULL            COMMENT 'AI识别的变更详情(json：哪个接口改了、入参/出参变化)',
    `affected_api_list`     JSON            DEFAULT NULL            COMMENT '受影响接口数组(method-path)',
    `affected_snapshot_ids` JSON            DEFAULT NULL            COMMENT '受影响快照id数组',
    `affected_case_ids`     JSON            DEFAULT NULL            COMMENT '受影响用例id数组',
    `check_status`          VARCHAR(20)     NOT NULL DEFAULT '待处理' COMMENT '巡检状态：待处理/已确认更新/忽略',
    `create_user`           VARCHAR(50)     DEFAULT NULL            COMMENT '创建人',
    `create_time`           DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_business_code` (`business_code`),
    KEY `idx_check_status` (`check_status`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '飞书文档巡检记录表';
-- 自增主键；business_code 索引；check_status 索引


-- ---------------------------------------------------------------------------
-- 9. business 业务表
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS `business`;
CREATE TABLE `business` (
    `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键id',
    `business_code` VARCHAR(64)     NOT NULL                COMMENT '业务编码(唯一)',
    `business_name` VARCHAR(200)    NOT NULL                COMMENT '业务名称',
    `description`   VARCHAR(500)    DEFAULT NULL            COMMENT '业务描述',
    `create_user`   VARCHAR(50)     DEFAULT NULL            COMMENT '创建人',
    `create_time`   DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_business_code` (`business_code`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '业务表';
-- 自增主键；business_code 唯一索引


-- =============================================================================
-- 脚本执行完成：共创建 9 张表
-- =============================================================================
