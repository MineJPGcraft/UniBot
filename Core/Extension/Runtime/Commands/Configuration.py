"""已注册指令的全局开关配置。"""

import asyncio
from contextlib import suppress
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from Core.Logging import logger

from ...Errors import StorageError
from ...Storage import ExtensionConfigStore
from ..Registries import CommandRegistry


class CommandSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    disabled_commands: tuple[str, ...] = ()


class CommandConfiguration:
    """维护已注册指令的全局开关，并串行提交配置变更。"""

    def __init__(self, path: Path, registry: CommandRegistry) -> None:
        self.path = path
        self._registry = registry
        self._write_lock = asyncio.Lock()
        self.reset()

    @property
    def load_failed(self) -> bool:
        return self._store is None

    async def _set_enabled(self, command_id: str, enabled: bool) -> bool | None:
        async with self._write_lock:
            store = self._store
            if not self._accepts_writes or store is None:
                return None
            if command_id not in self._registry:
                raise KeyError(command_id)
            disabled = self._disabled_commands
            updated = disabled - {command_id} if enabled else disabled | {command_id}
            if updated != disabled:
                await asyncio.to_thread(store.update, {'disabled_commands': sorted(updated)})
                self._disabled_commands = updated
            return enabled

    def reset(self) -> None:
        self._accepts_writes = False
        self._store: ExtensionConfigStore[CommandSettings] | None = None
        self._disabled_commands: frozenset[str] = frozenset()

    def load(self) -> None:
        try:
            self._store = ExtensionConfigStore(self.path.parent, self.path.stem, CommandSettings)
        except (OSError, StorageError) as error:
            logger.error(f'无法加载指令开关配置 {self.path}：{error}')
            return
        self._disabled_commands = frozenset(self._store.value.disabled_commands)

    def start(self) -> None:
        self._accepts_writes = True

    async def stop(self) -> None:
        """停止接收写入，并等待进行中的写入提交。"""
        self._accepts_writes = False
        async with self._write_lock:
            pass

    def is_enabled(self, command_id: str) -> bool:
        return command_id not in self._disabled_commands

    async def set_enabled(self, command_id: str, enabled: bool) -> bool | None:
        saving = asyncio.create_task(self._set_enabled(command_id, enabled))
        try:
            return await asyncio.shield(saving)
        except asyncio.CancelledError:
            with suppress(KeyError, StorageError):
                await asyncio.shield(saving)
            raise
