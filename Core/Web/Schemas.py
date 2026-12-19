from typing import Any

from pydantic import BaseModel, Field

from Core.Constants import UserRole

# ===== Auth =====


class SetupRequest(BaseModel):
    username: str
    password: str
    nickname: str = '管理员'


class LoginRequest(BaseModel):
    username: str
    password: str


class RefreshRequest(BaseModel):
    # 可选，服务端优先从 cookie 读取
    refresh_token: str = ''


class LogoutRequest(BaseModel):
    # 可选，服务端优先从 cookie 读取
    refresh_token: str = ''


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class UpdateProfileRequest(BaseModel):
    nickname: str


# ===== Users =====


class CreateUserRequest(BaseModel):
    username: str
    password: str
    nickname: str
    role: UserRole = UserRole.viewer


class UpdateUserRequest(BaseModel):
    nickname: str | None = None
    role: UserRole | None = None


class ResetPasswordRequest(BaseModel):
    password: str


# ===== Servers =====


class ExecuteCommandRequest(BaseModel):
    command: str


class BroadcastRequest(BaseModel):
    message: str
    server_ids: list[str] | None = None


# ===== Players =====


class BindPlayerRequest(BaseModel):
    user: str
    player: str


# ===== Plugins =====


class InstallPluginRequest(BaseModel):
    name: str
    version: str = ''


class UpgradePluginRequest(BaseModel):
    name: str


# ===== Extensions =====


class MarketInstallRequest(BaseModel):
    """扩展市场安装请求；version 为 null 表示自动选择兼容当前核心版本的最新发布。"""

    id: str
    version: str | None = None


class NameSwitchRequest(BaseModel):
    name: str


class MessagesPatchRequest(BaseModel):
    """消息文本保存请求：language 为目标语言，overrides 为「点路径 → 新值」改动映射。"""

    language: str | None = None
    overrides: dict[str, Any] = Field(default_factory=dict)


class RawConfigPatchRequest(BaseModel):
    config_toml: str | None = None
    env: str | None = None


# ===== Config / Environment =====


class NoneBotItemRequest(BaseModel):
    name: str
    module_name: str


class InstallAdapterRequest(BaseModel):
    adapter_id: str


class UninstallAdapterRequest(BaseModel):
    name: str
    module_name: str
