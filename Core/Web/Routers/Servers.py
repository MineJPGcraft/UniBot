import asyncio

from fastapi import APIRouter, Depends

from Core.Config import config
from Core.Constants import UserRole
from Core.Logging import logger
from Core.RuntimeState import runtime_state
from Core.Utils import strip_minecraft_color

from ..Locale import text
from ..Schemas import BroadcastRequest, ExecuteCommandRequest
from .Auth import get_current_user, require_role

router = APIRouter(prefix='/api/servers', tags=['Servers'])


def check_command_allowed(command: str) -> bool:
    """检查指令是否在白名单/黑名单约束内。"""
    command_name = command.strip().split()[0].lower() if command.strip() else ''
    if config.command_minecraft_whitelist:
        return command_name in [item.lower() for item in config.command_minecraft_whitelist]
    if config.command_minecraft_blacklist:
        return command_name not in [item.lower() for item in config.command_minecraft_blacklist]
    return True


@router.get('', summary='获取服务器列表')
async def get_servers(current_user: dict = Depends(get_current_user)):
    """获取所有服务器状态。"""
    server_service = runtime_state.server_service
    if server_service is None:
        return {'code': 1, 'data': [], 'message': text('servers.service_unavailable')}
    servers = server_service.servers
    statuses = await asyncio.gather(*(server_service.get_status(server) for server in servers.values()))
    server_list = [{'name': name, **status} for name, status in zip(servers, statuses)]
    return {'code': 0, 'data': server_list, 'message': 'ok'}


@router.get('/{name}', summary='获取服务器详情')
async def get_server_detail(name: str, current_user: dict = Depends(get_current_user)):
    """获取单个服务器详情。"""
    server_service = runtime_state.server_service
    if server_service is None:
        return {'code': 1, 'data': None, 'message': text('servers.service_unavailable')}
    servers = server_service.servers
    if name not in servers:
        return {'code': 1, 'data': None, 'message': text('servers.not_found', name=name)}
    status, player_data = await asyncio.gather(
        server_service.get_status(servers[name]),
        server_service.get_player_list(servers[name]),
    )
    players, max_players = player_data
    if not status['max_players']:
        status['max_players'] = max_players
    status['players'] = len(players)
    return {
        'code': 0,
        'data': {
            'name': name,
            **status,
            'player_list': players,
        },
        'message': 'ok',
    }


@router.get('/{name}/players', summary='获取服务器在线玩家')
async def get_server_players(name: str, current_user: dict = Depends(get_current_user)):
    """获取指定服务器的在线玩家列表。"""
    server_service = runtime_state.server_service
    if server_service is None:
        return {'code': 1, 'data': None, 'message': text('servers.service_unavailable')}
    servers = server_service.servers
    if name not in servers:
        return {'code': 1, 'data': None, 'message': text('servers.not_found', name=name)}
    players, max_players = await server_service.get_player_list(servers[name])
    return {
        'code': 0,
        'data': {'server': name, 'players': players, 'count': len(players), 'max_players': max_players},
        'message': 'ok',
    }


@router.post('/{name}/execute', summary='执行 RCON 指令')
async def execute_command(
    name: str,
    body: ExecuteCommandRequest,
    current_user: dict = Depends(require_role(UserRole.admin, UserRole.operator)),
):
    """在指定服务器执行 RCON 指令，name 为 all 时广播。"""
    if not body.command:
        return {'code': 1, 'data': None, 'message': text('servers.command_empty')}
    if not check_command_allowed(body.command):
        return {'code': 1, 'data': None, 'message': text('servers.command_not_allowed')}

    server_service = runtime_state.server_service
    if server_service is None:
        return {'code': 1, 'data': None, 'message': text('servers.service_unavailable')}

    if name == 'all':
        results = await server_service.execute(body.command)
        return {'code': 0, 'data': results or {}, 'message': 'ok'}

    bot = server_service.get_server(name)
    if bot is None:
        return {'code': 1, 'data': None, 'message': text('servers.not_found', name=name)}

    try:
        result = await bot.send_rcon_command(command=body.command)
    except Exception as error:
        logger.warning(f'Failed to send command to server [{name}]: {error}')
        return {'code': 1, 'data': None, 'message': text('servers.execute_failed', error=error)}
    response_text = strip_minecraft_color(result) if result else ''
    return {'code': 0, 'data': {'response': response_text}, 'message': 'ok'}


@router.post('/broadcast', summary='广播消息')
async def broadcast_message(
    body: BroadcastRequest, current_user: dict = Depends(require_role(UserRole.admin, UserRole.operator))
):
    """向显式选择的在线服务器广播，旧客户端默认选择全部。"""
    if not body.message:
        return {'code': 1, 'data': None, 'message': text('servers.message_empty')}
    server_service = runtime_state.server_service
    if server_service is None:
        return {'code': 1, 'data': None, 'message': text('servers.service_unavailable')}
    targets = set(body.server_ids) if body.server_ids is not None else None
    if targets is not None and (not targets or not targets <= server_service.servers.keys()):
        return {'code': 1, 'data': None, 'message': text('servers.invalid_broadcast_targets')}
    await server_service.broadcast(body.message, target_ids=targets)
    logger.info(f'WebUI broadcast message: {body.message}')
    return {'code': 0, 'data': None, 'message': 'ok'}
