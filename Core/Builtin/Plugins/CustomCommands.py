"""聊天自定义指令的监听、匹配与动作执行。"""

import asyncio

from nonebot import on_message
from nonebot.rule import Rule
from nonebot.typing import T_State
from nonebot_plugin_alconna.uniseg import UniMessage, UniMsg
from nonebot_plugin_uninfo import Uninfo

from Core.Config import config, is_minecraft_command_allowed
from Core.Extension import extension_manager
from Core.I18n import text
from Core.Logging import logger
from Core.Managers.CustomCommands import (
    ALL_SERVERS,
    CustomCommand,
    custom_command_manager,
    render_reply_template,
)
from Core.Rules import command_group_rule
from Core.RuntimeState import runtime_state
from Core.Utils import get_permission, strip_minecraft_color

from . import localized_plugin_metadata

__plugin_meta__ = localized_plugin_metadata('builtin.custom_commands')


def registered_command_names() -> set[str]:
    return {
        name
        for command in extension_manager.command_manager.get_command_nodes().values()
        for name in (command.name, *command.aliases)
    }


def match_custom_command(message: str) -> CustomCommand | None:
    """用现有聊天前缀匹配完整指令名。"""
    message = message.strip()
    for prefix in sorted(config.command_start, key=len, reverse=True):
        if message.startswith(prefix):
            name = message[len(prefix) :]
            command = custom_command_manager.get(name)
            if command and command.enabled and name not in registered_command_names():
                return command
            return None
    return None


async def send_server_command(name: str, server, command: CustomCommand) -> tuple[bool, str]:
    """向单个服务器发送控制台指令，返回是否成功与回复内容。"""
    try:
        result = await server.send_rcon_command(command=command.action.command)
    except Exception as error:
        logger.warning(f'Failed to execute custom command [{command.name}] on server [{name}]: {error}')
        return False, text('core.commands.custom.execution_failed', server=name)

    response = strip_minecraft_color(result) if result else ''
    return True, response or text('core.commands.command.no_return')


async def execute_custom_command(command: CustomCommand, session: Uninfo) -> str:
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

    server_service = runtime_state.server_service
    if server_service is None:
        return text('core.commands.command.no_server')
    if action.server == ALL_SERVERS:
        return await execute_all_servers(command, server_service)
    server = server_service.servers.get(action.server)
    if server is None:
        return text('core.commands.command.server_not_found', server_flag=action.server)

    succeeded, response = await send_server_command(action.server, server, command)
    if not succeeded:
        return response
    return render_reply_template(action.reply, server=action.server, response=response)


async def execute_all_servers(command: CustomCommand, server_service) -> str:
    """向所有已连接服务器并发发送指令，并按服务器逐行渲染回复。"""
    servers = list(server_service.servers.items())
    if not servers:
        return text('core.commands.command.no_server')
    results = await asyncio.gather(*(send_server_command(name, server, command) for name, server in servers))
    lines = [
        render_reply_template(command.action.reply, server=name, response=response) if succeeded else response
        for (name, _), (succeeded, response) in zip(servers, results)
    ]
    return '\n'.join(lines)


def custom_command_rule(message: UniMsg, session: Uninfo, state: T_State) -> bool:
    if session.user.id == session.self_id:
        return False
    if command := match_custom_command(message.extract_plain_text()):
        state['custom_command'] = command
        return True
    return False


custom_command_matcher = on_message(rule=command_group_rule & Rule(custom_command_rule), priority=1, block=True)


@custom_command_matcher.handle()
async def handle_custom_command(session: Uninfo, state: T_State) -> None:
    response = await execute_custom_command(state['custom_command'], session)
    await UniMessage.text(response).finish()
