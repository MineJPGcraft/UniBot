import tomlkit
from nonebot import get_driver
from pydantic import BaseModel, model_validator

from Core.Constants import CONFIG_TOML_PATH


def _merge_unique(*groups: list[str]) -> list[str]:
    """按顺序合并多组用户标识并去重（保留首次出现顺序）。"""
    merged: list[str] = []
    for group in groups:
        merged.extend(str(item) for item in group if str(item) not in merged)
    return merged


class ImageConfig(BaseModel):
    mode: bool = False
    # 当前使用的渲染引擎 name（大小写不敏感）；留空时按模板声明的渲染引擎自动协商
    renderer: str = ''
    template: str = 'Default'  # 当前模板包（template 扩展 id，'Default' = 内置默认模板）
    font: str = ''  # 自定义字体文件路径；留空自动从资源扩展根目录查找 Font.ttf


class TelemetryConfig(BaseModel):
    enabled: bool = True


class Config(BaseModel):
    # NoneBot 内置配置（从 .env / 环境变量读取）
    port: int = 8000
    superusers: list[str] = []
    command_start: list[str] = ['.']

    # 自定义配置（从 Config.toml 读取）
    language: str = 'zh'
    bot_prefix: str = ''
    admin_superusers: bool = True
    # Config.toml 维护的超级用户，与 .env 的 SUPERUSERS 合并生效（见 all_superusers）
    bot_superusers: list[str] = []

    command_groups: list[str] = []
    message_groups: list[str] = []

    command_minecraft_whitelist: list[str] = []
    command_minecraft_blacklist: list[str] = []

    broadcast_server: bool = True
    broadcast_player: bool = True
    broadcast_update: bool = True

    sync_command_panels: bool = True

    sync_all_qq_message: bool = True
    sync_all_game_message: bool = False
    sync_message_between_servers: bool = True
    sync_sensitive_words: list[str] = []

    list_compatible_mode: bool = False
    whitelist_command: str = 'whitelist'

    sync_color_source: str = 'gray'
    sync_color_player: str = 'gray'
    sync_color_message: str = 'gray'

    qq_bound_max_number: int = 1

    image: ImageConfig = ImageConfig()
    telemetry: TelemetryConfig = TelemetryConfig()

    @property
    def all_superusers(self) -> list[str]:
        """生效的超级用户：.env 的 SUPERUSERS 与 Config.toml 的 bot_superusers 合并去重。"""
        return _merge_unique(self.superusers, self.bot_superusers)

    @model_validator(mode='after')
    def normalize(self):
        if self.language not in ('zh', 'en'):
            raise ValueError(f'Unsupported language [{self.language}], only zh / en are allowed.')
        self.bot_prefix = self.bot_prefix.upper() if self.bot_prefix else ''
        return self


def _merge_toml(content: str) -> dict:
    """解析 Config.toml 文本内容，并合并到模型默认值上。

    优先级：Config.toml > .env / 环境变量 > 模型默认值；超级用户例外，
    .env 的 SUPERUSERS 与 Config.toml 的 superusers / bot_superusers 合并生效。
    基础层取自 NoneBot 全局配置（get_driver().config），它已包含 .env / 环境变量
    注入的框架字段（port / superusers / command_start 等），但不会对自定义字段
    （如 language）做校验，因此不会因系统环境变量（如 Debian 的 LANGUAGE）污染
    自定义字段而在合并前崩溃。
    """
    base = get_driver().config.model_dump()
    parsed = tomlkit.parse(content)
    # 历史版本可能在 Config.toml 里写过 superusers：与 .env 合并生效，而非覆盖
    if parsed.get('superusers'):
        parsed['superusers'] = _merge_unique(base.get('superusers', []), parsed['superusers'])
    return {**base, **parsed}


config = Config.model_validate(_merge_toml(CONFIG_TOML_PATH.read_text('Utf-8')))


def is_minecraft_command_allowed(command: str) -> bool:
    """按控制台指令的首个单词匹配远程执行名单。"""
    name = command.strip().split(maxsplit=1)[0].lower() if command.strip() else ''
    if config.command_minecraft_whitelist:
        return name in [item.lower() for item in config.command_minecraft_whitelist]
    return name not in [item.lower() for item in config.command_minecraft_blacklist]


def validate_config_content(content: str) -> str | None:
    """校验 Config.toml 文本内容是否可被正确加载，返回错误信息（合法返回 None）。"""
    try:
        Config.model_validate(_merge_toml(content))
    except Exception as error:
        return f'配置校验失败：{error}'
    return None


def reload_config():
    """从磁盘重新读取 Config.toml，热更新全局 config 对象（保持对象引用不变）。"""
    updated_config = Config.model_validate(_merge_toml(CONFIG_TOML_PATH.read_text('Utf-8')))
    for field_name in Config.model_fields:
        setattr(config, field_name, getattr(updated_config, field_name))
