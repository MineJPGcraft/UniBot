"""内置服务：自定义指令的配置、注册与执行。"""

import asyncio
from contextlib import suppress
from time import monotonic_ns
from typing import TYPE_CHECKING, cast, override

from nonebot.adapters.minecraft import Bot
from nonebot_plugin_uninfo import Uninfo

from Core.Builtin.Models.CustomCommands import CustomCommand, CustomCommandSettings, CustomCommandSnapshot
from Core.Config import config, is_minecraft_command_allowed
from Core.Constants import CUSTOM_COMMANDS_CONFIG_PATH, CUSTOM_COMMANDS_EXTENSION_ID, CUSTOM_COMMANDS_SERVICE_NAME
from Core.Extension import (
    Command,
    CommandError,
    Extension,
    ExtensionConfigStore,
    Service,
    StorageError,
    extension_manager,
)
from Core.I18n import i18n_deferred, text
from Core.Logging import logger
from Core.Utils import get_permission, strip_minecraft_color, turn_message_text

if TYPE_CHECKING:
    from Core.Builtin.Services.Servers import ServerService


ALL_SERVERS = '*'


extension = Extension(
    id=CUSTOM_COMMANDS_EXTENSION_ID,
    name=i18n_deferred('builtin.custom_commands.name'),
    description=i18n_deferred('builtin.custom_commands.description'),
    version='1.0.0',
    types=('api', 'command'),
)


async def send_server_command(server_name: str, server: Bot, command: CustomCommand) -> str:
    """执行单台服务器的控制台指令并生成聊天回复。"""
    action = command.action
    try:
        result = await server.send_rcon_command(command=action.command)
    except Exception as error:
        logger.warning(f'自定义指令 {command.name} 在服务器 {server_name} 上执行失败：{error}')
        return text('core.commands.custom.execution_failed', server=server_name)

    response = strip_minecraft_color(result) if result else ''
    return action.reply.format(server=server_name, response=response or text('core.commands.command.no_return'))


@extension.register_service
class CustomCommandService(Service):
    """管理自定义指令的配置和执行。"""

    name = CUSTOM_COMMANDS_SERVICE_NAME

    def __init__(self) -> None:
        self.path = CUSTOM_COMMANDS_CONFIG_PATH
        self._write_lock = asyncio.Lock()
        self._accepts_writes = False
        self._config_store = self._load_config_store()
        commands = self._config_store.value.commands if self._config_store is not None else ()
        self._snapshot = CustomCommandSnapshot(
            revision=monotonic_ns() // 1_000,
            load_failed=self._config_store is None,
            commands=commands,
        )
        # 扩展实例可在加载失败恢复时复用，命令处理器需要绑定本次加载的服务。
        extension.commands.clear()
        for definition in commands:
            if definition.enabled:
                self._register_command(definition)

    def _load_config_store(self) -> ExtensionConfigStore[CustomCommandSettings] | None:
        try:
            return ExtensionConfigStore(self.path.parent, self.path.stem, CustomCommandSettings)
        except (OSError, ValueError, StorageError) as error:
            logger.error(f'无法加载自定义指令配置 {self.path}：{error}')
            return None

    @staticmethod
    def _check_command_names(settings: CustomCommandSettings) -> None:
        reserved_names = extension_manager.command_manager.get_command_names(exclude_owner=extension.id)
        conflicts = sorted({command.name for command in settings.commands if command.enabled} & reserved_names)
        if conflicts:
            raise CommandError(', '.join(conflicts))

    async def _save(self, settings: CustomCommandSettings, revision: int) -> CustomCommandSnapshot | None:
        async with self._write_lock:
            store = self._config_store
            if not self._accepts_writes or store is None or self._snapshot.revision != revision:
                return None
            self._check_command_names(settings)
            saved = await asyncio.to_thread(store.update, settings.model_dump(mode='json'))
            self._snapshot = CustomCommandSnapshot(
                revision=max(revision + 1, monotonic_ns() // 1_000),
                commands=saved.commands,
            )
            return self._snapshot

    def _register_command(self, definition: CustomCommand) -> None:
        """为一条已启用的配置生成并声明命令类。"""

        service = self

        @extension.register_command
        class ConfiguredCommand(Command):
            name = definition.name
            description = definition.description

            @override
            async def handler(self, session: Uninfo) -> str | None:
                # 配置保存后立即停止已删除或停用的指令，重载时再移除登记。
                current = service.get(self.name)
                if current is None or not current.enabled or session.user.id == session.self_id:
                    return None
                return await service.execute(current, session)

    @staticmethod
    async def _execute_all_servers(command: CustomCommand, server_service: 'ServerService') -> str:
        """向所有已连接服务器并发发送指令，并按服务器逐行渲染回复。"""
        servers = list(server_service.servers.items())
        if not servers:
            return text('core.commands.command.no_server')
        replies = await asyncio.gather(*(send_server_command(name, server, command) for name, server in servers))
        return await turn_message_text(replies)

    @override
    async def on_enable(self) -> None:
        self._accepts_writes = True

    @override
    async def on_disable(self) -> None:
        """停止接收写入，并等待进行中的写入提交。"""
        self._accepts_writes = False
        async with self._write_lock:
            pass

    def get(self, name: str) -> CustomCommand | None:
        return next((command for command in self._snapshot.commands if command.name == name), None)

    def snapshot(self) -> CustomCommandSnapshot:
        return self._snapshot

    async def save(self, settings: CustomCommandSettings, revision: int) -> CustomCommandSnapshot | None:
        """保存配置，配置不可写或版本过期时返回 None。"""
        # 请求取消时仍需完成写盘和快照更新，扩展停用会等候同一把锁。
        saving = asyncio.create_task(self._save(settings, revision))
        try:
            return await asyncio.shield(saving)
        except asyncio.CancelledError:
            with suppress(CommandError, StorageError):
                await asyncio.shield(saving)
            raise

    async def execute(self, command: CustomCommand, session: Uninfo) -> str:
        """向配置指定的服务器发送指令并生成聊天回复。"""
        if command.admin_only and not get_permission(session):
            return text('core.commands.command.no_permission')

        action = command.action
        command_name = action.command.split(maxsplit=1)[0].lower()
        unqualified_name = command_name.rsplit(':', 1)[-1]
        qualified_allowed = is_minecraft_command_allowed(command_name)
        unqualified_allowed = is_minecraft_command_allowed(unqualified_name)
        allowed = (
            qualified_allowed or unqualified_allowed
            if config.command_minecraft_whitelist
            else qualified_allowed and unqualified_allowed
        )
        if not allowed:
            return text('core.commands.command.command_forbidden', command=action.command)

        # 每次执行时从服务注册表读取当前的服务器服务。
        server_service = cast('ServerService | None', extension.api.get('server'))
        if server_service is None:
            return text('core.commands.command.no_server')
        if action.server == ALL_SERVERS:
            return await self._execute_all_servers(command, server_service)
        server = server_service.servers.get(action.server)
        if server is None:
            return text('core.commands.command.server_not_found', server_flag=action.server)

        return await send_server_command(action.server, server, command)
