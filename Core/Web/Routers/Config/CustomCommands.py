"""WebUI 自定义指令管理接口。"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field

from Core.Builtin.Plugins.CustomCommands import registered_command_names
from Core.Constants import UserRole
from Core.Logging import logger
from Core.Managers.CustomCommands import CustomCommandConflictError, CustomCommandSettings, custom_command_manager
from Core.Managers.GroupServers import group_server_manager
from Core.RuntimeState import runtime_state
from Core.Web.Locale import text

from ..Auth import require_role

router = APIRouter(prefix='/custom-commands', dependencies=[Depends(require_role(UserRole.admin))])


class CustomCommandUpdate(CustomCommandSettings):
    revision: int = Field(ge=0)


@router.get('', summary='获取自定义指令配置')
async def get_custom_commands():
    server_service = runtime_state.server_service
    connected = set(server_service.servers) if server_service is not None else set()
    snapshot = custom_command_manager.snapshot()
    snapshot['server_ids'] = sorted(group_server_manager.server_ids(connected))
    return {'code': 0, 'data': snapshot, 'message': 'ok'}


def check_command_names(settings: CustomCommandSettings) -> None:
    conflicts = sorted({command.name for command in settings.commands if command.enabled} & registered_command_names())
    if conflicts:
        raise HTTPException(409, text('custom_commands.name_conflict', names=', '.join(conflicts)))


@router.put('', summary='保存自定义指令配置')
def save_custom_commands(body: CustomCommandUpdate):
    check_command_names(body)
    try:
        snapshot = custom_command_manager.save(body, body.revision)
    except CustomCommandConflictError as error:
        raise HTTPException(409, text('custom_commands.configuration_conflict')) from error
    except OSError as error:
        logger.error(f'自定义指令写入失败：{error}')
        raise HTTPException(500, text('custom_commands.write_failed')) from error
    return {'code': 0, 'data': snapshot, 'message': 'ok'}
