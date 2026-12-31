"""Only this fixed vocabulary can supply text to the journal or diagnostic reports."""

from typing import Literal, NamedTuple

Source = Literal[
    "system",
    "settings",
    "backup",
    "database",
    "dashboard",
    "assets",
    "calendar",
    "campaigns",
    "intelligence",
    "prompts",
    "projects",
    "library",
    "writing",
    "planning",
    "image",
    "review",
    "publishing",
    "accounts",
    "jobs",
    "api",
]
Level = Literal["info", "warning", "error"]


class Description(NamedTuple):
    level: Level
    message: str
    hint: str = ""


RECHECK = "请刷新页面，核对操作结果后再决定是否重新提交。"
BILLING = "请在任务中心核对已有结果和用量。已发出的付费请求仍可能计费。"
DATABASE = "请运行系统诊断，核对磁盘空间、数据库和最近的备份。"


CATALOG = {
    "service_started": Description("info", "本机工作区已启动"),
    "service_stopped": Description("info", "本机工作区已停止"),
    "startup_failed": Description("error", "工作区启动失败", DATABASE),
    "storage_unavailable": Description(
        "warning",
        "日志存储不可用，已切换到内存",
        "请检查数据目录下的 logs 文件夹、剩余空间和权限，修复后重启服务。",
    ),
    "settings_saved": Description("info", "已保存工作区设置"),
    "briefing_failed": Description(
        "warning", "昨日简报自动留存未完成", "请核对本机磁盘、数据库或稍后在每日简报中手动保存。"
    ),
    "feed_failed": Description(
        "warning", "订阅源采集未完成", "请到市场情报的 RSS 订阅中核对来源、网络和最近采集结果。"
    ),
    "settings_reset": Description("info", "已恢复本机默认设置"),
    "backup_created": Description("info", "已创建并校验数据库备份"),
    "backup_verified": Description("info", "备份完整性校验通过"),
    "backup_schedule": Description("info", "已更新自动备份计划"),
    "restore_pending": Description("warning", "已确认恢复，等待重启"),
    "restore_cancelled": Description("info", "已取消恢复"),
    "restore_applied": Description("info", "已恢复工作区并保留恢复前备份"),
    "restore_failed": Description("error", "恢复失败，保留了原工作区", DATABASE),
    "restore_unconfirmed": Description("warning", "未能记录恢复结果，请核对工作区和备份"),
    "backup_failed": Description(
        "error", "备份操作未完成", "请检查可用空间和目录权限。校验未通过的备份暂勿用于恢复。"
    ),
    "diagnostics_passed": Description("info", "本机数据库诊断通过"),
    "diagnostics_failed": Description(
        "error", "本机数据库诊断未通过", "请保留原始数据，核对数据库版本、磁盘空间和最近的备份。"
    ),
    "database_busy": Description(
        "warning", "数据库正忙", "请等待其他写入结束，刷新并核对上一次操作结果。"
    ),
    "database_write_failed": Description("error", "数据库无法写入", DATABASE),
    "database_unavailable": Description("error", "业务数据库不可用", DATABASE),
    "database_error": Description("error", "数据库操作失败", DATABASE),
    "validation_failed": Description(
        "warning", "请求参数校验未通过", "请核对必填项、格式和允许的取值范围。"
    ),
    "source_rejected": Description(
        "warning", "本机来源检查未通过", "请从本机工作区打开页面，确认使用正确的服务地址。"
    ),
    "record_conflict": Description(
        "warning",
        "记录已变化或操作状态冲突",
        "请先刷新并核对最新版本，避免覆盖其他窗口保存的内容。",
    ),
    "payload_too_large": Description(
        "warning", "请求内容超过限制", "请核对文件大小或减少单次提交的内容。"
    ),
    "operation_denied": Description(
        "warning", "当前操作未获允许", "请核对当前设置、任务授权和审核状态。"
    ),
    "not_found": Description(
        "warning", "未找到请求的记录或资源", "请核对所属项目和记录是否仍存在。"
    ),
    "expired": Description("warning", "临时结果已失效", "临时预览可能已被释放，请先核对已有稿件。"),
    "request_rejected": Description("warning", "请求未被接受", RECHECK),
    "queue_full": Description(
        "warning", "本机队列已满", "请等待已有任务完成，或取消未开始的任务。"
    ),
    "provider_checked": Description("info", "模型列表包含所选模型"),
    "provider_overrun": Description(
        "warning",
        "模型用量回执超过预留，已停止后续请求",
        "请核对模型标识、费率与服务商账单。已保存的稿件仍可查看。",
    ),
    "provider_error": Description("error", "文本服务请求失败", BILLING),
    "provider_auth": Description(
        "error", "文本服务拒绝了本次授权", "请在本机核对密钥和模型权限。不要在报告中附上密钥。"
    ),
    "provider_balance": Description(
        "warning",
        "文本服务账户余额不足",
        "请先核对服务商的账户余额和最近用量。本机预算上限与账户余额分别计算。",
    ),
    "provider_limit": Description(
        "warning", "文本服务限制了请求频率", "请稍后再试，重新提交前先核对已有结果和用量。"
    ),
    "budget_exceeded": Description(
        "warning", "可用预算不足，已阻止本次调用", "请核对本机用量、待确认预留以及每日和每月上限。"
    ),
    "image_error": Description(
        "error", "本机绘图未完成", "请检查绘图开关、模型文件、显存和磁盘空间。"
    ),
    "timeout": Description("error", "操作等待超时", RECHECK),
    "service_unavailable": Description(
        "error", "本机服务暂时不可用", "请核对系统设置和本机服务状态。"
    ),
    "unexpected_error": Description(
        "error",
        "服务发生未预期的异常",
        "请先核对数据和操作结果。可按追踪号定位记录，再导出诊断报告。",
    ),
    "job_started": Description("info", "后台任务开始执行"),
    "job_completed": Description("info", "后台任务已完成"),
    "job_cancelled": Description(
        "info", "后台任务已取消", "已经开始的步骤可能完成，请以实际保存结果为准。"
    ),
    "job_partial": Description("warning", "后台任务部分完成", BILLING),
    "job_expired": Description(
        "warning", "排队超时，未发出付费请求", "如仍需生成，请重新预览并确认。"
    ),
    "job_interrupted": Description("warning", "后台任务中断，未自动重试", BILLING),
    "job_failed": Description(
        "error", "后台任务执行失败", "请在任务中心核对任务日志及已完成的步骤。"
    ),
    "job_conflict": Description("warning", "任务所需的版本、配置或预算已变化", BILLING),
    "job_finalize_failed": Description(
        "error",
        "后台任务状态未能保存",
        "请核对数据库与用量，重启后检查恢复结果。不要重复提交付费请求。",
    ),
}


def job_source(kind: str) -> Source:
    return {"writing": "writing", "template": "writing", "image": "image", "plan": "planning"}.get(
        kind, "jobs"
    )
