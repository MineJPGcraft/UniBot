"""自定义指令保存、匹配与 Minecraft 回包的回归测试。"""

import asyncio
from importlib import import_module
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from Core.Builtin.Commands.Help import HelpCommand
from Core.Builtin.Models.CustomCommands import CustomCommand, CustomCommandSettings
from Core.Config import config
from Core.Constants import CUSTOM_COMMANDS_EXTENSION_ID, CUSTOM_COMMANDS_SERVICE_NAME
from Core.Extension import Command, CommandError, StorageError, extension_manager
from Core.I18n import text
from Core.Web.Routers.Auth import get_current_user
from Core.Web.Routers.Config.Router import router as config_router

COMMAND = {
    'name': 'online',
    'action': {'server': 'survival', 'command': '/list', 'reply': '[{server}] {response}'},
}


@pytest.fixture
def load_custom_commands_service(tmp_path, monkeypatch):
    service_module = import_module('Core.Builtin.Services.CustomCommands')
    monkeypatch.setattr(service_module, 'CUSTOM_COMMANDS_CONFIG_PATH', tmp_path / 'CustomCommands.toml')
    monkeypatch.setattr('Core.Extension.Runtime.Loader.CONFIG_ROOT', tmp_path / 'Extensions')
    monkeypatch.setattr('Core.Extension.Runtime.Loader.DATA_ROOT', tmp_path / 'ExtensionData')
    monkeypatch.setattr('Core.Extension.Runtime.Loader.ExtensionLoader._read_enabled', lambda *_: True)
    extension_file = Path(__file__).resolve().parents[1] / 'Core' / 'Builtin' / 'Services' / 'CustomCommands.py'

    def load_service(server_service=None):
        extension_manager.reset()
        if server_service is not None:
            extension_manager.register_service('server', server_service)
        extension_manager.loader._discover_single_file(extension_file, builtin=True)
        extension_manager.loader._import_and_load([CUSTOM_COMMANDS_EXTENSION_ID])
        service = extension_manager.get_service(CUSTOM_COMMANDS_SERVICE_NAME)
        assert service is not None
        asyncio.run(service.on_enable())
        return service

    return load_service


@pytest.fixture
def service(load_custom_commands_service):
    return load_custom_commands_service()


def test_extension_registers_enabled_commands_and_description(service, load_custom_commands_service):
    assert service.path.is_file()
    settings = CustomCommandSettings.model_validate(
        {
            'commands': [
                {**COMMAND, 'description': ' 查询在线玩家 '},
                {**COMMAND, 'name': 'hidden', 'enabled': False},
            ]
        }
    )
    saved = asyncio.run(service.save(settings, service.snapshot().revision))
    assert saved is not None
    original_revision = saved.revision
    service = load_custom_commands_service()
    assert asyncio.run(service.save(settings, original_revision)) is None
    command_manager = extension_manager.command_manager
    matchers = command_manager.build()
    node = command_manager.get_command('builtin:online')
    assert node is not None
    assert matchers[0].command().meta.description == '查询在线玩家'
    assert HelpCommand().get_command_detail('online')['description'] == '查询在线玩家'
    assert command_manager.get_command('builtin:hidden') is None

    asyncio.run(service.save(CustomCommandSettings(), service.snapshot().revision))
    session = SimpleNamespace(user=SimpleNamespace(id='123'), self_id='456')
    assert asyncio.run(node.handler(session)) is None


def test_save_validates_permissions_names_and_revision(service, load_custom_commands_service):
    app = FastAPI()
    app.include_router(config_router)
    client = TestClient(app)
    path = '/api/config/custom-commands'
    body = {'revision': service.snapshot().revision, 'commands': [COMMAND]}
    app.dependency_overrides[get_current_user] = lambda: {'role': 'operator'}
    assert client.get(path).status_code == 403
    assert client.put(path, json=body).status_code == 403

    app.dependency_overrides[get_current_user] = lambda: {'role': 'admin'}
    duplicate_body = {**body, 'commands': [COMMAND, COMMAND]}
    assert client.put(path, json=duplicate_body).status_code == 422
    assert client.get(path).json()['data']['commands'] == []

    builtin = type('BuiltinCommand', (Command,), {'name': 'list', 'aliases': ('online',)})
    extension_manager.command_manager.register_command(builtin(), 'builtin:list')
    settings = CustomCommandSettings.model_validate({'commands': [COMMAND]})
    with pytest.raises(CommandError, match='^online$'):
        asyncio.run(service.save(settings, body['revision']))
    assert client.put(path, json=body).status_code == 409
    extension_manager.command_manager.clear()

    response = client.put(path, json=body)
    assert response.status_code == 200
    revision = response.json()['data']['revision']
    assert client.put(path, json=body).status_code == 409
    assert service.get('online').action.command == 'list'
    assert service.get('online').description == ''

    asyncio.run(service.on_disable())
    assert asyncio.run(service.save(CustomCommandSettings(), revision)) is None
    reloaded = load_custom_commands_service()
    assert reloaded.get('online').model_dump() == service.get('online').model_dump()
    assert client.put(path, json={'revision': revision, 'commands': []}).status_code == 409
    current = client.get(path).json()['data']['revision']
    response = client.put(path, json={'revision': current, 'commands': [{**COMMAND, 'description': '在线玩家'}]})
    assert response.status_code == 200
    assert reloaded.get('online').description == '在线玩家'
    current = response.json()['data']['revision']
    assert client.put(path, json={'revision': current, 'commands': []}).status_code == 200
    assert reloaded.get('online') is None


def test_console_reply_checks_chat_permission_and_command_policy(load_custom_commands_service, monkeypatch):
    server = SimpleNamespace(send_rcon_command=AsyncMock(return_value='§a2 players online'))
    service = SimpleNamespace(servers={'survival': server})
    session = SimpleNamespace(user=SimpleNamespace(id='123'), member=None)
    custom_command_service = load_custom_commands_service(service)
    monkeypatch.setattr(config, 'superusers', [])
    monkeypatch.setattr(config, 'bot_superusers', [])
    monkeypatch.setattr(config, 'command_minecraft_whitelist', [])
    monkeypatch.setattr(config, 'command_minecraft_blacklist', [])
    command = CustomCommand.model_validate(COMMAND)

    assert asyncio.run(custom_command_service.execute(command, session)) == text('core.commands.command.no_permission')
    server.send_rcon_command.assert_not_awaited()
    monkeypatch.setattr(config, 'bot_superusers', ['123'])
    assert asyncio.run(custom_command_service.execute(command, session)) == '[survival] 2 players online'
    server.send_rcon_command.assert_awaited_once_with(command='list')

    server.send_rcon_command.reset_mock()
    namespaced = command.model_copy(update={'action': command.action.model_copy(update={'command': 'minecraft:list'})})
    monkeypatch.setattr(config, 'command_minecraft_blacklist', ['LIST'])
    assert asyncio.run(custom_command_service.execute(namespaced, session)) == text(
        'core.commands.command.command_forbidden', command='minecraft:list'
    )
    server.send_rcon_command.assert_not_awaited()

    monkeypatch.setattr(config, 'command_minecraft_whitelist', ['list'])
    server.send_rcon_command.return_value = ''
    assert asyncio.run(custom_command_service.execute(command, session)) == (
        '[survival] ' + text('core.commands.command.no_return')
    )
    service.servers.clear()
    assert asyncio.run(custom_command_service.execute(command, session)) == text(
        'core.commands.command.server_not_found', server_flag='survival'
    )


def test_all_servers_custom_command(load_custom_commands_service, monkeypatch):
    first = SimpleNamespace(send_rcon_command=AsyncMock(return_value='§a2 players online'))
    second = SimpleNamespace(send_rcon_command=AsyncMock(return_value=''))
    broken = SimpleNamespace(send_rcon_command=AsyncMock(side_effect=RuntimeError('offline')))
    service = SimpleNamespace(servers={'survival': first, 'creative': second, 'broken': broken})
    session = SimpleNamespace(user=SimpleNamespace(id='123'), member=None)
    custom_command_service = load_custom_commands_service(service)
    monkeypatch.setattr(config, 'superusers', [])
    monkeypatch.setattr(config, 'bot_superusers', ['123'])
    monkeypatch.setattr(config, 'command_minecraft_whitelist', [])
    monkeypatch.setattr(config, 'command_minecraft_blacklist', [])
    command = CustomCommand.model_validate(
        {**COMMAND, 'action': {**COMMAND['action'], 'server': '*', 'reply': '[{server}] {response}'}}
    )

    assert asyncio.run(custom_command_service.execute(command, session)) == '\n'.join(
        [
            '[survival] 2 players online',
            '[creative] ' + text('core.commands.command.no_return'),
            text('core.commands.custom.execution_failed', server='broken'),
        ]
    )
    first.send_rcon_command.assert_awaited_once_with(command='list')
    second.send_rcon_command.assert_awaited_once_with(command='list')
    broken.send_rcon_command.assert_awaited_once_with(command='list')

    service.servers.clear()
    assert asyncio.run(custom_command_service.execute(command, session)) == text('core.commands.command.no_server')


def test_reply_template_placeholders(load_custom_commands_service, monkeypatch):
    server = SimpleNamespace(send_rcon_command=AsyncMock(return_value='2 players online'))
    service = SimpleNamespace(servers={'survival': server})
    session = SimpleNamespace(user=SimpleNamespace(id='123'), member=None)
    custom_command_service = load_custom_commands_service(service)
    monkeypatch.setattr(config, 'superusers', [])
    monkeypatch.setattr(config, 'bot_superusers', ['123'])
    monkeypatch.setattr(config, 'command_minecraft_whitelist', [])
    monkeypatch.setattr(config, 'command_minecraft_blacklist', [])
    command = CustomCommand.model_validate(
        {
            **COMMAND,
            'action': {**COMMAND['action'], 'reply': '{{server}} {server}: {response}'},
        }
    )
    assert asyncio.run(custom_command_service.execute(command, session)) == ('{server} survival: 2 players online')

    for invalid in ('{unknown}', '{server:>10}', '{server!r}', '{}', '{server!'):
        with pytest.raises(ValueError):
            CustomCommand.model_validate({**COMMAND, 'action': {**COMMAND['action'], 'reply': invalid}})


def test_write_failure_keeps_active_commands(service, monkeypatch):
    settings = CustomCommandSettings(commands=(CustomCommand.model_validate(COMMAND),))
    saved = asyncio.run(service.save(settings, service.snapshot().revision))
    assert saved is not None
    revision = saved.revision
    original = service.path.read_text('utf-8')
    active_command = service.get('online')

    def fail_write(_path, _contents):
        raise OSError('write failed')

    monkeypatch.setattr('Core.Extension.Storage.atomic_write', fail_write)
    with pytest.raises(StorageError):
        asyncio.run(service.save(CustomCommandSettings(), revision))
    assert service.path.read_text('utf-8') == original
    assert service.get('online') is active_command
    assert service.snapshot().revision == revision


def test_stopping_service_waits_for_cancelled_save(service, monkeypatch):
    settings = CustomCommandSettings.model_validate({'commands': [COMMAND]})
    revision = service.snapshot().revision
    storage_module = import_module('Core.Extension.Storage')
    atomic_write = storage_module.atomic_write

    async def save_then_stop():
        writing = asyncio.Event()
        release_write = Event()
        loop = asyncio.get_running_loop()

        def pause_write(path, contents):
            loop.call_soon_threadsafe(writing.set)
            assert release_write.wait(timeout=5)
            atomic_write(path, contents)

        monkeypatch.setattr(storage_module, 'atomic_write', pause_write)
        saving = asyncio.create_task(service.save(settings, revision))
        try:
            await asyncio.wait_for(writing.wait(), timeout=5)
            saving.cancel()
            stopping = asyncio.create_task(service.on_disable())
            await asyncio.sleep(0)
            assert not stopping.done()
            assert service.snapshot().revision == revision
        finally:
            release_write.set()

        with pytest.raises(asyncio.CancelledError):
            await saving
        await stopping
        committed = service.snapshot()
        assert committed.commands == settings.commands
        assert committed.revision != revision
        assert await service.save(CustomCommandSettings(), committed.revision) is None

    asyncio.run(save_then_stop())
