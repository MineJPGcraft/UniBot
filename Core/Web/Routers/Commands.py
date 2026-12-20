"""WebUI 指令管理接口。"""

from typing import TYPE_CHECKING, cast

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StrictBool

from Core.Builtin.Models.CustomCommands import CustomCommandSettings
from Core.Constants import CUSTOM_COMMAND_ID_PREFIX, CUSTOM_COMMANDS_SERVICE_NAME, UserRole
from Core.Extension import CommandError, StorageError, extension_manager
from Core.Logging import logger
from Core.Managers.GroupServers import group_server_manager
from Core.RuntimeState import runtime_state
from Core.Web.Locale import text

from .Auth import require_role

if TYPE_CHECKING:
    from Core.Builtin.Services.CustomCommands import CustomCommandService

router = APIRouter(prefix='/api/commands', tags=['Commands'], dependencies=[Depends(require_role(UserRole.admin))])


class CustomCommandUpdate(CustomCommandSettings):
    revision: int = Field(ge=0)


class CommandStatusUpdate(BaseModel):
    enabled: StrictBool


def _get_custom_command_service() -> 'CustomCommandService | None':
    return cast('CustomCommandService | None', extension_manager.get_service(CUSTOM_COMMANDS_SERVICE_NAME))


@router.get('', summary='获取已注册指令')
async def get_commands() -> dict:
    manager = extension_manager.command_manager
    configure = extension_manager.configure
    service = _get_custom_command_service()
    records = extension_manager.records
    commands = []
    for command_id, command in sorted(manager.get_command_nodes().items(), key=lambda item: (item[1].name, item[0])):
        owner_id = manager.get_command_owner(command_id)
        record = records.get(owner_id)
        metadata = record.metadata if record is not None else None
        custom = command_id.startswith(CUSTOM_COMMAND_ID_PREFIX)
        builtin = manager.is_builtin(command_id)
        commands.append(
            {
                'id': command_id,
                'name': command.name,
                'description': str(command.description or ''),
                'aliases': command.aliases,
                'extension_id': owner_id,
                'extension_name': str(metadata.name) if metadata else owner_id,
                'enabled': manager.is_enabled(command_id, command),
                'builtin': builtin,
                'editable': (
                    service is not None and service.running and service.get_custom_command(command.name) is not None
                )
                if custom
                else not builtin and not configure.commands_load_failed,
            }
        )
    return {
        'code': 0,
        'data': {'commands': commands, 'load_failed': configure.commands_load_failed},
        'message': 'ok',
    }


@router.patch('/{command_id}', summary='启停单条已注册指令')
async def update_command_status(command_id: str, body: CommandStatusUpdate) -> dict:
    manager = extension_manager.command_manager
    try:
        if command_id.startswith(CUSTOM_COMMAND_ID_PREFIX):
            command = manager.get_command(command_id)
            if command is None:
                raise HTTPException(404, text('commands.not_found'))
            service = _get_custom_command_service()
            enabled = await service.set_enabled(command.name, body.enabled) if service is not None else None
        else:
            enabled = await manager.set_enabled(command_id, body.enabled)
    except KeyError as error:
        raise HTTPException(404, text('commands.not_found')) from error
    except CommandError as error:
        raise HTTPException(409, text('commands.builtin_managed_by_extension')) from error
    except StorageError as error:
        logger.error(f'指令开关写入失败：{error}')
        raise HTTPException(500, text('commands.write_failed')) from error
    if enabled is None:
        raise HTTPException(409, text('commands.configuration_conflict'))
    return {'code': 0, 'data': {'enabled': enabled}, 'message': 'ok'}


@router.get('/custom', summary='获取自定义指令配置')
async def get_custom_commands() -> dict:
    service = _get_custom_command_service()
    if service is None:
        raise HTTPException(503, text('commands.custom_service_unavailable'))
    snapshot = service.snapshot
    server_service = runtime_state.server_service
    connected = set(server_service.servers) if server_service is not None else set()
    data = snapshot.model_dump()
    data['server_ids'] = sorted(group_server_manager.server_ids(connected))
    return {'code': 0, 'data': data, 'message': 'ok'}


@router.put('/custom', summary='保存自定义指令配置')
async def save_custom_commands(body: CustomCommandUpdate) -> dict:
    service = _get_custom_command_service()
    if service is None:
        raise HTTPException(503, text('commands.custom_service_unavailable'))
    try:
        snapshot = await service.save_custom_commands(body.commands, body.revision)
    except CommandError as error:
        raise HTTPException(409, text('commands.name_conflict', names=str(error))) from error
    except StorageError as error:
        logger.error(f'自定义指令写入失败：{error}')
        raise HTTPException(500, text('commands.write_failed')) from error
    if snapshot is None:
        raise HTTPException(409, text('commands.configuration_conflict'))
    return {'code': 0, 'data': snapshot, 'message': 'ok'}
