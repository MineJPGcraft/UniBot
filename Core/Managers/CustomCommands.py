"""自定义聊天指令的配置模型与持久化。"""

from pathlib import Path
from string import Formatter
from threading import Lock
from typing import Literal

import tomlkit
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from tomlkit.exceptions import TOMLKitError

from Core.Constants import CUSTOM_COMMANDS_CONFIG_PATH
from Core.Files import atomic_write
from Core.Logging import logger

ALL_SERVERS = '*'
REPLY_PLACEHOLDERS = frozenset({'server', 'response'})
REPLY_TEMPLATE_ERROR = '回复模板支持 {server}、{response} 占位符'


def validate_reply_template(value: str) -> str:
    """确认回复模板只引用 {server} 与 {response} 占位符。"""
    try:
        fields = list(Formatter().parse(value))
    except ValueError as error:
        raise ValueError(REPLY_TEMPLATE_ERROR) from error
    invalid = any(
        field_name is not None
        and (field_name not in REPLY_PLACEHOLDERS or format_spec or conversion)
        for _, field_name, format_spec, conversion in fields
    )
    if invalid:
        raise ValueError(REPLY_TEMPLATE_ERROR)
    return value


def render_reply_template(template: str, *, server: str, response: str) -> str:
    """替换回复模板中的 {server} 与 {response} 占位符。"""
    return template.format(server=server, response=response)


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
        return validate_reply_template(value)


class CustomCommand(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    name: str = Field(pattern=r'^[a-z0-9_]{1,40}$')
    enabled: StrictBool = True
    admin_only: StrictBool = True
    action: MinecraftCommandAction


class CustomCommandSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    commands: tuple[CustomCommand, ...] = Field(default=(), max_length=100)

    @field_validator('commands')
    @classmethod
    def validate_names(cls, commands: tuple[CustomCommand, ...]) -> tuple[CustomCommand, ...]:
        if len({command.name for command in commands}) != len(commands):
            raise ValueError('自定义指令名称必须唯一')
        return commands


class CustomCommandConflictError(Exception):
    """配置已更新或当前文件读取失败。"""


class CustomCommandManager:
    """保存成功后一次性替换运行时指令。"""

    def __init__(self, path: Path = CUSTOM_COMMANDS_CONFIG_PATH) -> None:
        self.path = path
        self._lock = Lock()
        self._commands: dict[str, CustomCommand] = {}
        self._revision = 0
        self._load_failed = False

    def load(self) -> None:
        """读取本地配置，缺失时使用空列表。"""
        with self._lock:
            try:
                try:
                    contents = self.path.read_text('utf-8')
                except FileNotFoundError:
                    contents = ''
                settings = CustomCommandSettings.model_validate(tomlkit.parse(contents).unwrap())
            except (OSError, ValueError, TOMLKitError) as error:
                self._load_failed = True
                logger.error(f'无法加载自定义指令配置 {self.path}：{error}')
                return
            self._commands = {command.name: command for command in settings.commands}
            self._load_failed = False
            self._revision += 1

    def get(self, name: str) -> CustomCommand | None:
        return self._commands.get(name)

    def snapshot(self) -> dict:
        with self._lock:
            return {
                'revision': self._revision,
                'load_failed': self._load_failed,
                'commands': tuple(self._commands.values()),
            }

    def save(self, settings: CustomCommandSettings, revision: int) -> dict:
        with self._lock:
            if self._load_failed or self._revision != revision:
                raise CustomCommandConflictError
            commands = {command.name: command for command in settings.commands}
            atomic_write(self.path, tomlkit.dumps(settings.model_dump(mode='json', include={'commands'})))
            self._commands = commands
            self._revision += 1
            return {'revision': self._revision, 'load_failed': False, 'commands': settings.commands}


custom_command_manager = CustomCommandManager()
