"""扩展运行时的指令与扩展启停配置。"""

import asyncio
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path
from threading import Lock

import tomlkit
from pydantic import BaseModel, ConfigDict, ValidationError

from Core import Constants
from Core.Files import atomic_write
from Core.Logging import logger

from ..Errors import StorageError


class CommandSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    disabled_commands: tuple[str, ...] = ()


class Configure:
    """维护指令开关，并统一读写扩展启停配置。"""

    _extension_write_lock = Lock()

    def __init__(self) -> None:
        self._command_write_lock = asyncio.Lock()
        self.reset_commands()

    @property
    def commands_load_failed(self) -> bool:
        return self._disabled_commands is None

    @staticmethod
    def _read_config(path: Path) -> tomlkit.TOMLDocument | None:
        """读取 TOML。缺失或为空时返回 None，读取或解析失败时抛出异常。"""
        try:
            content = path.read_text('Utf-8')
            return tomlkit.parse(content) if content else None
        except FileNotFoundError:
            return None
        except (OSError, UnicodeError, tomlkit.exceptions.ParseError) as error:
            raise StorageError(f'无法读取配置 {path}：{error}') from error

    @staticmethod
    def _write_config(path: Path, document: Mapping) -> None:
        try:
            atomic_write(path, tomlkit.dumps(document))
        except OSError as error:
            raise StorageError(f'无法保存配置 {path}：{error}') from error

    async def _save_disabled_commands(self, disabled: frozenset[str]) -> None:
        await asyncio.to_thread(
            self._write_config, Constants.COMMANDS_CONFIG_PATH, {'disabled_commands': sorted(disabled)}
        )
        self._disabled_commands = disabled

    def reset_commands(self) -> None:
        self._accepts_writes = False
        self._disabled_commands: frozenset[str] | None = None

    def load_commands(self) -> None:
        path = Constants.COMMANDS_CONFIG_PATH
        try:
            data = self._read_config(path)
            settings = CommandSettings() if data is None else CommandSettings.model_validate(data.unwrap())
            if data is None:
                self._write_config(path, settings.model_dump(mode='json'))
        except (StorageError, ValidationError) as error:
            self._disabled_commands = None
            logger.error(f'无法加载指令开关配置 {path}：{error}')
            return
        self._disabled_commands = frozenset(settings.disabled_commands)

    def start_command_writes(self) -> None:
        self._accepts_writes = True

    async def stop_command_writes(self) -> None:
        """停止接收写入，并等待进行中的写入提交。"""
        self._accepts_writes = False
        async with self._command_write_lock:
            pass

    def is_command_enabled(self, command_id: str) -> bool:
        disabled = self._disabled_commands
        return disabled is None or command_id not in disabled

    async def set_command_enabled(self, command_id: str, enabled: bool) -> bool | None:
        async with self._command_write_lock:
            disabled = self._disabled_commands
            if not self._accepts_writes or disabled is None:
                return None
            updated = disabled - {command_id} if enabled else disabled | {command_id}
            if updated == disabled:
                return enabled
            saving = asyncio.create_task(self._save_disabled_commands(updated))
            try:
                await asyncio.shield(saving)
            except asyncio.CancelledError:
                with suppress(StorageError):
                    await asyncio.shield(saving)
                raise
            return enabled

    @classmethod
    def read_disabled_extensions(cls) -> frozenset[str]:
        """读取磁盘上的扩展开关，缺失的扩展默认启用。"""
        try:
            data = cls._read_config(Constants.CONFIG_EXTENSIONS_FILE)
        except StorageError as error:
            logger.warning(str(error))
            return frozenset()
        return frozenset(
            extension_id
            for extension_id, settings in (data or {}).items()
            if isinstance(settings, Mapping) and not settings.get('enabled', True)
        )

    @classmethod
    def set_extension_enabled(cls, extension_id: str, enabled: bool) -> None:
        """保存扩展启停意图，下次加载时生效。"""
        path = Constants.CONFIG_EXTENSIONS_FILE
        with cls._extension_write_lock:
            data = cls._read_config(path)
            if data is None:
                data = tomlkit.document()
            if not isinstance(data.get(extension_id), Mapping):
                data[extension_id] = tomlkit.table()
            data[extension_id]['enabled'] = enabled
            cls._write_config(path, data)
