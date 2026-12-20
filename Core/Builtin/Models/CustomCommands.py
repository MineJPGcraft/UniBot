"""自定义指令定义与配置快照。"""

import re
from string import Formatter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, field_validator, model_validator

SENDER_PLAYER = 'sender_player'
REPLY_PLACEHOLDERS = frozenset({'server', 'response', SENDER_PLAYER})
COMMAND_PLACEHOLDER = re.compile(r'\{([a-z][a-z0-9_]{0,39})\}')
ParameterName = Annotated[str, StringConstraints(pattern=r'^[a-z][a-z0-9_]{0,39}$')]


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

    def render_command(self, variables: dict[str, str]) -> str:
        # 保留 Minecraft 的 JSON、SNBT 等语法，仅替换已声明的变量。
        return COMMAND_PLACEHOLDER.sub(lambda match: variables.get(match[1], match[0]), self.command).rstrip()


class CustomCommand(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    name: str = Field(pattern=r'^[a-z0-9_]{1,40}$')
    description: str = Field(default='', max_length=200)
    enabled: StrictBool = True
    admin_only: StrictBool = True
    require_binding: StrictBool = False
    parameters: tuple[ParameterName, ...] = Field(default=(), max_length=16)
    action: MinecraftCommandAction

    @field_validator('description')
    @classmethod
    def normalize_description(cls, value: str) -> str:
        return value.strip()

    @field_validator('parameters')
    @classmethod
    def validate_parameters(cls, names: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(names)) != len(names):
            raise ValueError('参数名称必须唯一')
        if REPLY_PLACEHOLDERS.intersection(names):
            raise ValueError('参数名称不能使用 sender_player、server 或 response')
        return names

    @model_validator(mode='after')
    def validate_templates(self) -> 'CustomCommand':
        command_name = self.action.command.split(maxsplit=1)[0]
        command_variables = {SENDER_PLAYER, *self.parameters}
        if command_variables.intersection(COMMAND_PLACEHOLDER.findall(command_name)):
            raise ValueError('Minecraft 控制台指令的名称必须固定，变量只能用于参数部分')

        reply_variables = REPLY_PLACEHOLDERS.union(self.parameters)
        try:
            fields = list(Formatter().parse(self.action.reply))
        except ValueError as error:
            raise ValueError('回复模板含有无效的占位符') from error
        for _, name, format_spec, conversion in fields:
            if name is not None and (name not in reply_variables or format_spec or conversion):
                raise ValueError('回复模板只能直接引用已声明的变量')
        return self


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
