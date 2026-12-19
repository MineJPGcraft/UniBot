"""WebUI 群服关系查询与节点配置。"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from Core.Config import config
from Core.Constants import UserRole
from Core.Logging import logger
from Core.Managers.GroupServers import ROUTES, GroupSettings, NodeKind, ServerSettings, group_server_manager
from Core.Platforms.Groups import discover_groups
from Core.RuntimeState import runtime_state

from ...Locale import text
from ..Auth import get_current_user, require_role

router = APIRouter(prefix='/group-servers')


class GroupUpdate(BaseModel):
    id: str
    revision: int
    settings: GroupSettings


class ServerUpdate(BaseModel):
    id: str
    revision: int
    settings: ServerSettings


class GroupServersReset(BaseModel):
    revision: int


def connected_server_ids() -> set[str]:
    server_service = runtime_state.server_service
    return set(server_service.servers) if server_service is not None else set()


def topology() -> dict:
    connected = connected_server_ids()
    group_ids = sorted(group_server_manager.group_ids())
    server_ids = sorted(group_server_manager.server_ids(connected))
    return {
        'revision': group_server_manager.revision,
        'load_failed': group_server_manager.load_failed,
        'defaults': {kind: group_server_manager.defaults(kind) for kind in ('group', 'server')},
        'groups': [
            {
                'id': group_id,
                'name': group_server_manager.groups.get(group_id, group_id),
                'scope': group_id.partition(':')[0],
                'messages': group_id in config.message_groups,
                'commands': group_id in config.command_groups,
                'settings': group_server_manager.overrides('group', group_id),
            }
            for group_id in group_ids
        ],
        'servers': [
            {
                'id': server_id,
                'name': server_id,
                'online': server_id in connected,
                'settings': group_server_manager.overrides('server', server_id),
            }
            for server_id in server_ids
        ],
        'links': [
            {
                'group_id': group_id,
                'server_id': server_id,
                'routes': {route.name: group_server_manager.decision(route, group_id, server_id) for route in ROUTES},
            }
            for group_id in group_ids
            for server_id in server_ids
            if group_server_manager.linked(group_id, server_id)
        ],
    }


@router.get('', summary='获取群服关系')
async def get_topology(current_user: dict = Depends(get_current_user)):
    for group_id, name in (await discover_groups()).items():
        group_server_manager.remember_group(group_id, name)
    return {'code': 0, 'data': topology(), 'message': 'ok'}


def check_revision(revision: int) -> None:
    if group_server_manager.load_failed:
        raise HTTPException(409, text('group_servers.load_failed'))
    if revision != group_server_manager.revision:
        raise HTTPException(409, text('group_servers.stale'))


def save_node(kind: NodeKind, body: GroupUpdate | ServerUpdate) -> dict:
    check_revision(body.revision)
    known_nodes = (
        group_server_manager.group_ids() if kind == 'group' else group_server_manager.server_ids(connected_server_ids())
    )
    if body.id not in known_nodes:
        raise HTTPException(404, text('group_servers.not_found'))
    try:
        group_server_manager.save(kind, body.id, body.settings)
    except OSError as error:
        logger.error(f'群服配置写入失败：{error}')
        raise HTTPException(500, text('group_servers.write_failed')) from error
    return {'code': 0, 'data': topology(), 'message': 'ok'}


@router.put('/groups', summary='保存群聊配置')
async def save_group(body: GroupUpdate, current_user: dict = Depends(require_role(UserRole.admin))):
    return save_node('group', body)


@router.put('/servers', summary='保存服务器配置')
async def save_server(body: ServerUpdate, current_user: dict = Depends(require_role(UserRole.admin))):
    return save_node('server', body)


@router.post('/reset', summary='恢复全部群服默认配置')
async def reset_settings(body: GroupServersReset, current_user: dict = Depends(require_role(UserRole.admin))):
    check_revision(body.revision)
    try:
        group_server_manager.reset()
    except OSError as error:
        logger.error(f'群服配置重置失败：{error}')
        raise HTTPException(500, text('group_servers.write_failed')) from error
    return {'code': 0, 'data': topology(), 'message': 'ok'}
