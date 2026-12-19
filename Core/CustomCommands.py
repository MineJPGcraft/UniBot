"""自定义指令的配置模型，供扩展服务和 WebUI 共用。"""

from string import Formatter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

REPLY_PLACEHOLDERS = frozenset({'server', 'response'})
REPLY_TEMPLATE_ERROR = '回复模板支持 {server}、{response} 占位符'


class MinecraftCommandAction(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, str_strip_whitespace=True)

    type: Literal['minecraft_command'] = 'minecraft_command'
    server: str = Field(min_length=1, max_length=128)
    command: str = Field(min_length=1, max_length=2048)
    reply: str = Field(default='{response}', min_length=1, max_length=2000)

    @field_validator('command')
    @classmethod
    def validate_command(cls, value: str) -> str:
        command = value.removeprefix('/').strip()
        if not command or command.startswith('/') or any(not character.isprintable() for character in command):
            raise ValueError('请输入单行 Minecraft 控制台指令')
        return command

    @field_validator('reply')
    @classmethod
    def validate_reply(cls, value: str) -> str:
        try:
            fields = list(Formatter().parse(value))
        except ValueError as error:
            raise ValueError(REPLY_TEMPLATE_ERROR) from error
        if any(
            field_name is not None and (field_name not in REPLY_PLACEHOLDERS or format_spec or conversion)
            for _, field_name, format_spec, conversion in fields
        ):
            raise ValueError(REPLY_TEMPLATE_ERROR)
        return value


class CustomCommand(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    name: str = Field(pattern=r'^[a-z0-9_]{1,40}$')
    description: str = Field(default='', max_length=200)
    enabled: StrictBool = True
    admin_only: StrictBool = True
    action: MinecraftCommandAction

    @field_validator('description')
    @classmethod
    def normalize_description(cls, value: str) -> str:
        return value.strip()


class CustomCommandSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    commands: tuple[CustomCommand, ...] = Field(default=(), max_length=100)

    @field_validator('commands')
    @classmethod
    def validate_names(cls, commands: tuple[CustomCommand, ...]) -> tuple[CustomCommand, ...]:
        if len({command.name for command in commands}) != len(commands):
            raise ValueError('自定义指令名称必须唯一')
        return commands


class CustomCommandSnapshot(CustomCommandSettings):
    """持久化配置及其版本，供读取与保存接口返回。"""

    revision: int
    load_failed: bool = False
