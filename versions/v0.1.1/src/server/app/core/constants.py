"""应用级常量与基础配置。

仅覆盖阶段 1（S1-02）所需：应用标识、版本、API 前缀与网关前缀。
不读取、不输出环境变量值，避免健康响应或日志泄露部署细节。
"""

from __future__ import annotations

# 应用标识（任务书 18.1：稳定小写标识 fnmmeb）
APP_NAME = "fnmmeb"

# 应用版本（契约：阶段 1 固定 0.1.0）
APP_VERSION = "0.1.0"

# 统一 API 前缀（任务书 16.1）
API_PREFIX = "/api/v1"

# fnOS 统一网关公开路径前缀（任务书 18.2）
GATEWAY_PREFIX = "/app/fnmmeb"

# 健康检查路径（契约：/health 与 /app/fnmmeb/health 同响应）
HEALTH_PATH = "/health"

# 阶段 1 数据库状态：尚未实现数据库层
DATABASE_NOT_INITIALIZED = "not_initialized"

# 响应头：请求 ID
REQUEST_ID_HEADER = "X-Request-ID"
