"""内置服务：自定义指令的配置、登记与执行。"""

import asyncio
from collections.abc import Callable, Coroutine, Iterable, Mapping
from contextlib import suppress
from time import monotonic_ns
from typing import TYPE_CHECKING, Annotated, Any, TypeVar, cast, override

from arclet.alconna import Arparma
from nonebot.adapters.minecraft import Bot
from nonebot_plugin_alconna import AlconnaMatches
from nonebot_plugin_uninfo import Uninfo

from Core import Constants
from Core.Builtin.Models.CustomCommands import (
    SENDER_PLAYER,
    CustomCommand,
    CustomCommandSettings,
    CustomCommandSnapshot,
)
from Core.Config import config, is_minecraft_command_allowed
from Core.Constants import CUSTOM_COMMAND_ID_PREFIX, CUSTOM_COMMANDS_SERVICE_NAME
from Core.Extension import Command, CommandError, Extension, ExtensionConfigStore, Service, StorageError
from Core.I18n import i18n_deferred, text
from Core.Logging import logger
from Core.RuntimeState import runtime_state
from Core.Utils import get_permission, strip_minecraft_color, turn_message_text

if TYPE_CHECKING:
    from .Servers import ServerService

WriteResult = TypeVar('WriteResult')

extension = Extension(
    id='CustomCommands',
    name=i18n_deferred('builtin.custom_commands.name'),
    version='1.0.0',
    types=('api', 'command'),
)


async def _send_server_command(
    server_name: str, server: Bot, command: CustomCommand, rendered_command: str, variables: dict[str, str]
) -> str:
    """执行单台服务器的控制台指令并生成聊天回复。"""
    try:
        result = await server.send_rcon_command(command=rendered_command)
    except Exception as error:
        logger.warning(f'自定义指令 {command.name} 在服务器 {server_name} 上执行失败：{error}')
        return text('core.commands.custom.execution_failed', server=server_name)

    response = strip_minecraft_color(result) if result else ''
    return command.action.reply.format(
        **variables, server=server_name, response=response or text('core.commands.command.no_return')
    )


@extension.register_service
class CustomCommandService(Service):
    """管理自定义指令的配置与运行状态。"""

    name = CUSTOM_COMMANDS_SERVICE_NAME

    def __init__(self) -> None:
        self.path = Constants.CUSTOM_COMMANDS_CONFIG_PATH
        self.running = False
        self._write_lock = asyncio.Lock()
        self._registered_commands: Callable[[], dict[str, Command]] = dict
        try:
            self._store = ExtensionConfigStore(self.path.parent, self.path.stem, CustomCommandSettings)
        except (OSError, StorageError) as error:
            logger.error(f'无法加载自定义指令配置 {self.path}：{error}')
            self._store = None
        self.snapshot = CustomCommandSnapshot(
            revision=monotonic_ns() // 1_000,
            load_failed=self._store is None,
            commands=self._store.value.commands if self._store is not None else (),
        )

    def _find_name_conflicts(self, commands: tuple[CustomCommand, ...]) -> set[str]:
        reserved_names = {
            name
            for command_id, command in self._registered_commands().items()
            if not command_id.startswith(CUSTOM_COMMAND_ID_PREFIX)
            for name in (command.name, *command.aliases)
        }
        return {command.name for command in commands} & reserved_names

    async def _commit(self, commands: tuple[CustomCommand, ...]) -> None:
        store = self._store
        assert store is not None
        saved = await asyncio.to_thread(store.update, {'commands': [command.model_dump() for command in commands]})
        if saved.commands != self.snapshot.commands:
            self.snapshot = CustomCommandSnapshot(
                revision=max(self.snapshot.revision + 1, monotonic_ns() // 1_000),
                commands=saved.commands,
            )

    async def _save(self, commands: tuple[CustomCommand, ...], revision: int) -> CustomCommandSnapshot | None:
        async with self._write_lock:
            if not self.running or self._store is None or self.snapshot.revision != revision:
                return None
            if conflicts := sorted(self._find_name_conflicts(commands)):
                raise CommandError(', '.join(conflicts))
            await self._commit(commands)
            return self.snapshot

    async def _set_enabled(self, name: str, enabled: bool) -> bool | None:
        async with self._write_lock:
            if not self.running or self._store is None:
                return None
            definition = self.get_custom_command(name)
            if definition is None:
                raise KeyError(name)
            if definition.enabled != enabled:
                changed = definition.model_copy(update={'enabled': enabled})
                await self._commit(
                    tuple(changed if command is definition else command for command in self.snapshot.commands)
                )
            return enabled

    @staticmethod
    async def _complete_write(operation: Coroutine[Any, Any, WriteResult]) -> WriteResult:
        # 请求取消时，仍需完成写盘和快照更新。
        saving = asyncio.create_task(operation)
        try:
            return await asyncio.shield(saving)
        except asyncio.CancelledError:
            with suppress(CommandError, KeyError, StorageError):
                await asyncio.shield(saving)
            raise

    def build_commands(self, registered_commands: Callable[[], dict[str, Command]]) -> dict[str, Command]:
        """为当前配置生成命令实例，跳过与已登记名称或别名冲突的定义。"""
        self._registered_commands = registered_commands
        commands = self.snapshot.commands
        conflicts = self._find_name_conflicts(commands)
        for name in sorted(conflicts):
            logger.warning(f'自定义指令 {name} 与已注册指令或别名冲突，已跳过注册。')
        return {
            f'{CUSTOM_COMMAND_ID_PREFIX}{definition.name}': ConfiguredCommand(definition, self)
            for definition in commands
            if definition.name not in conflicts
        }

    @override
    async def on_enable(self) -> None:
        self.running = True

    @override
    async def on_disable(self) -> None:
        self.running = False
        async with self._write_lock:
            pass

    def get_custom_command(self, name: str) -> CustomCommand | None:
        return next((command for command in self.snapshot.commands if command.name == name), None)

    async def save_custom_commands(
        self, commands: tuple[CustomCommand, ...], revision: int
    ) -> CustomCommandSnapshot | None:
        return await self._complete_write(self._save(commands, revision))

    async def set_enabled(self, name: str, enabled: bool) -> bool | None:
        return await self._complete_write(self._set_enabled(name, enabled))

    async def execute(
        self,
        name: str,
        session: Uninfo,
        registered_parameters: tuple[str, ...] = (),
        arguments: Mapping[str, Any] | None = None,
    ) -> str | None:
        """按当前配置检查权限并执行自定义指令。"""
        command = self.get_custom_command(name)
        if not self.running or command is None or not command.enabled or session.user.id == session.self_id:
            return None
        if command.admin_only and not get_permission(session):
            return text('core.commands.command.no_permission')

        player_service = runtime_state.player_service
        players = player_service.players.get(str(session.user.id), ()) if player_service is not None else ()
        sender_player = next(iter(players), '')
        if command.require_binding and not sender_player:
            return text('core.commands.custom.binding_required')
        if command.parameters != registered_parameters:
            return text('core.commands.custom.parameters_changed')

        arguments = arguments or {}
        variables = {SENDER_PLAYER: sender_player}
        for parameter in command.parameters:
            value = arguments.get(parameter)
            if not isinstance(value, str) or not value.strip() or not value.isprintable():
                return text('core.commands.command.invalid_param')
            variables[parameter] = value

        action = command.action
        rendered_command = action.render_command(variables)
        if len(rendered_command) > 2048 or not rendered_command.isprintable():
            return text('core.commands.command.invalid_param')
        command_name = rendered_command.split(maxsplit=1)[0].lower()
        unqualified_name = command_name.rsplit(':', 1)[-1]
        qualified_allowed = is_minecraft_command_allowed(command_name)
        unqualified_allowed = is_minecraft_command_allowed(unqualified_name)
        allowed = (
            qualified_allowed or unqualified_allowed
            if config.command_minecraft_whitelist
            else qualified_allowed and unqualified_allowed
        )
        if not allowed:
            return text('core.commands.command.command_forbidden', command=rendered_command)

        return await self._dispatch_to_servers(command, rendered_command, variables)

    @staticmethod
    async def _dispatch_to_servers(
        command: CustomCommand, rendered_command: str, variables: dict[str, str]
    ) -> str | None:
        action = command.action
        # 每次执行时从服务注册表读取当前的服务器服务。
        server_service = cast('ServerService | None', extension.api.get('server'))
        if server_service is None:
            return text('core.commands.command.no_server')
        if action.server == '*':
            servers = list(server_service.servers.items())
            if not servers:
                return text('core.commands.command.no_server')
            replies = await asyncio.gather(
                *(
                    _send_server_command(server_name, server, command, rendered_command, variables)
                    for server_name, server in servers
                )
            )
            return await turn_message_text(reply for reply in replies if reply) or None
        server = server_service.servers.get(action.server)
        if server is None:
            return text('core.commands.command.server_not_found', server_flag=action.server)

        return await _send_server_command(action.server, server, command, rendered_command, variables) or None


class ConfiguredCommand(Command):
    """将已登记的指令名称关联到服务中的当前配置。"""

    def __init__(self, definition: CustomCommand, service: CustomCommandService) -> None:
        self.name = definition.name
        self.description = definition.description
        self._parameters = definition.parameters
        self._service = service
        super().__init__()

    @override
    def declare(self) -> None:
        for parameter in self._parameters:
            self.register_arg(parameter)

    @override
    def is_enabled(self) -> bool:
        definition = self._service.get_custom_command(self.name)
        return self._service.running and definition is not None and definition.enabled

    @override
    async def handler(self, session: Uninfo, result: Annotated[Arparma | None, AlconnaMatches()] = None) -> str | None:
        return await self._service.execute(
            self.name, session, self._parameters, result.all_matched_args if result else None
        )


@extension.register_command_provider
def provide_commands(registered_commands: Callable[[], dict[str, Command]]) -> Iterable[tuple[str, Command]]:
    service = extension.api.get(CustomCommandService)
    assert service is not None
    return service.build_commands(registered_commands).items()
