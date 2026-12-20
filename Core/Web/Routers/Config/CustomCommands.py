"""WebUI 自定义指令管理接口。"""

from typing import TYPE_CHECKING, cast

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field

from Core.Builtin.Models.CustomCommands import CustomCommandSettings
from Core.Constants import CUSTOM_COMMANDS_SERVICE_NAME, UserRole
from Core.Extension import CommandError, StorageError, extension_manager
from Core.Logging import logger
from Core.Managers.GroupServers import group_server_manager
from Core.RuntimeState import runtime_state
from Core.Web.Locale import text

from ..Auth import require_role

if TYPE_CHECKING:
    from Core.Builtin.Services.CustomCommands import CustomCommandService

router = APIRouter(prefix='/custom-commands', dependencies=[Depends(require_role(UserRole.admin))])


class CustomCommandUpdate(CustomCommandSettings):
    revision: int = Field(ge=0)


def get_custom_command_service() -> 'CustomCommandService':
    service = extension_manager.get_service(CUSTOM_COMMANDS_SERVICE_NAME)
    if service is None:
        raise HTTPException(503, text('custom_commands.service_unavailable'))
    return cast('CustomCommandService', service)


@router.get('', summary='获取自定义指令配置')
async def get_custom_commands() -> dict:
    snapshot = get_custom_command_service().snapshot()
    server_service = runtime_state.server_service
    connected = set(server_service.servers) if server_service is not None else set()
    data = snapshot.model_dump()
    data['server_ids'] = sorted(group_server_manager.server_ids(connected))
    return {'code': 0, 'data': data, 'message': 'ok'}


@router.put('', summary='保存自定义指令配置')
async def save_custom_commands(body: CustomCommandUpdate) -> dict:
    service = get_custom_command_service()
    settings = CustomCommandSettings(commands=body.commands)
    try:
        snapshot = await service.save(settings, body.revision)
    except CommandError as error:
        raise HTTPException(409, text('custom_commands.name_conflict', names=str(error))) from error
    except StorageError as error:
        logger.error(f'自定义指令写入失败：{error}')
        raise HTTPException(500, text('custom_commands.write_failed')) from error
    if snapshot is None:
        raise HTTPException(409, text('custom_commands.configuration_conflict'))
    return {'code': 0, 'data': snapshot, 'message': 'ok'}
