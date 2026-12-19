"""自定义指令保存、匹配与 Minecraft 回包的回归测试。"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from Core.Builtin.Plugins import CustomCommands
from Core.Config import config
from Core.Extension import Command, extension_manager
from Core.I18n import text
from Core.Managers import CustomCommands as storage
from Core.Web.Routers.Auth import get_current_user
from Core.Web.Routers.Config import CustomCommands as routes
from Core.Web.Routers.Config.Router import router as config_router

COMMAND = {
    'name': 'online',
    'action': {'server': 'survival', 'command': '/list', 'reply': '[{server}] {response}'},
}


@pytest.fixture
def manager(tmp_path, monkeypatch):
    manager = storage.CustomCommandManager(tmp_path / 'CustomCommands.toml')
    manager.load()
    monkeypatch.setattr(routes, 'custom_command_manager', manager)
    monkeypatch.setattr(CustomCommands, 'custom_command_manager', manager)
    return manager


def test_save_validates_permissions_names_and_revision(manager, monkeypatch):
    app = FastAPI()
    app.include_router(config_router)
    client = TestClient(app)
    path = '/api/config/custom-commands'
    monkeypatch.setattr(config, 'command_start', ['/', '//'])
    body = {'revision': manager.snapshot()['revision'], 'commands': [COMMAND]}
    app.dependency_overrides[get_current_user] = lambda: {'role': 'operator'}
    assert client.get(path).status_code == 403
    assert client.put(path, json=body).status_code == 403

    app.dependency_overrides[get_current_user] = lambda: {'role': 'admin'}
    duplicate_body = {**body, 'commands': [COMMAND, COMMAND]}
    assert client.put(path, json=duplicate_body).status_code == 422
    assert client.get(path).json()['data']['commands'] == []

    builtin = type('BuiltinCommand', (Command,), {'name': 'list', 'aliases': ('online',)})
    extension_manager.command_manager.register_command(builtin(), 'builtin:list')
    assert client.put(path, json=body).status_code == 409
    extension_manager.command_manager.clear()

    response = client.put(path, json=body)
    assert response.status_code == 200
    revision = response.json()['data']['revision']
    assert client.put(path, json=body).status_code == 409
    assert CustomCommands.match_custom_command('/online').action.command == 'list'
    assert CustomCommands.match_custom_command('//online').name == 'online'
    assert CustomCommands.match_custom_command('online') is None
    assert CustomCommands.match_custom_command('/online other') is None

    reloaded = storage.CustomCommandManager(manager.path)
    reloaded.load()
    assert reloaded.get('online') == manager.get('online')
    assert client.put(path, json={'revision': revision, 'commands': []}).status_code == 200
    assert CustomCommands.match_custom_command('/online') is None


def test_console_reply_checks_chat_permission_and_command_policy(monkeypatch):
    server = SimpleNamespace(send_rcon_command=AsyncMock(return_value='§a2 players online'))
    service = SimpleNamespace(servers={'survival': server})
    session = SimpleNamespace(user=SimpleNamespace(id='123'), member=None)
    monkeypatch.setattr(CustomCommands.runtime_state, 'server_service', service)
    monkeypatch.setattr(config, 'superusers', [])
    monkeypatch.setattr(config, 'bot_superusers', [])
    monkeypatch.setattr(config, 'command_minecraft_whitelist', [])
    monkeypatch.setattr(config, 'command_minecraft_blacklist', [])
    command = storage.CustomCommand.model_validate(COMMAND)

    assert asyncio.run(CustomCommands.execute_custom_command(command, session)) == text(
        'core.commands.command.no_permission'
    )
    server.send_rcon_command.assert_not_awaited()
    monkeypatch.setattr(config, 'bot_superusers', ['123'])
    assert asyncio.run(CustomCommands.execute_custom_command(command, session)) == '[survival] 2 players online'
    server.send_rcon_command.assert_awaited_once_with(command='list')

    server.send_rcon_command.reset_mock()
    namespaced = command.model_copy(update={'action': command.action.model_copy(update={'command': 'minecraft:list'})})
    monkeypatch.setattr(config, 'command_minecraft_blacklist', ['LIST'])
    assert asyncio.run(CustomCommands.execute_custom_command(namespaced, session)) == text(
        'core.commands.command.command_forbidden', command='minecraft:list'
    )
    server.send_rcon_command.assert_not_awaited()

    monkeypatch.setattr(config, 'command_minecraft_whitelist', ['list'])
    server.send_rcon_command.return_value = ''
    assert asyncio.run(CustomCommands.execute_custom_command(command, session)) == (
        '[survival] ' + text('core.commands.command.no_return')
    )
    service.servers.clear()
    assert asyncio.run(CustomCommands.execute_custom_command(command, session)) == text(
        'core.commands.command.server_not_found', server_flag='survival'
    )


def test_all_servers_custom_command(monkeypatch):
    first = SimpleNamespace(send_rcon_command=AsyncMock(return_value='§a2 players online'))
    second = SimpleNamespace(send_rcon_command=AsyncMock(return_value=''))
    broken = SimpleNamespace(send_rcon_command=AsyncMock(side_effect=RuntimeError('offline')))
    service = SimpleNamespace(servers={'survival': first, 'creative': second, 'broken': broken})
    session = SimpleNamespace(user=SimpleNamespace(id='123'), member=None)
    monkeypatch.setattr(CustomCommands.runtime_state, 'server_service', service)
    monkeypatch.setattr(config, 'superusers', [])
    monkeypatch.setattr(config, 'bot_superusers', ['123'])
    monkeypatch.setattr(config, 'command_minecraft_whitelist', [])
    monkeypatch.setattr(config, 'command_minecraft_blacklist', [])
    command = storage.CustomCommand.model_validate(
        {**COMMAND, 'action': {**COMMAND['action'], 'server': '*', 'reply': '[{server}] {response}'}}
    )

    assert asyncio.run(CustomCommands.execute_custom_command(command, session)) == '\n'.join(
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
    assert asyncio.run(CustomCommands.execute_custom_command(command, session)) == text(
        'core.commands.command.no_server'
    )


def test_reply_template_placeholders(monkeypatch):
    server = SimpleNamespace(send_rcon_command=AsyncMock(return_value='2 players online'))
    service = SimpleNamespace(servers={'survival': server})
    session = SimpleNamespace(user=SimpleNamespace(id='123'), member=None)
    monkeypatch.setattr(CustomCommands.runtime_state, 'server_service', service)
    monkeypatch.setattr(config, 'superusers', [])
    monkeypatch.setattr(config, 'bot_superusers', ['123'])
    monkeypatch.setattr(config, 'command_minecraft_whitelist', [])
    monkeypatch.setattr(config, 'command_minecraft_blacklist', [])
    command = storage.CustomCommand.model_validate(
        {
            **COMMAND,
            'action': {**COMMAND['action'], 'reply': '{{server}} {server}: {response}'},
        }
    )
    assert asyncio.run(CustomCommands.execute_custom_command(command, session)) == (
        '{server} survival: 2 players online'
    )

    for invalid in ('{unknown}', '{server:>10}', '{server!r}', '{}', '{server!'):
        with pytest.raises(ValueError):
            storage.CustomCommand.model_validate(
                {**COMMAND, 'action': {**COMMAND['action'], 'reply': invalid}}
            )


def test_write_failure_keeps_active_commands(manager, monkeypatch):
    settings = storage.CustomCommandSettings(commands=(storage.CustomCommand.model_validate(COMMAND),))
    revision = manager.save(settings, manager.snapshot()['revision'])['revision']
    original = manager.path.read_text('utf-8')

    def fail_write(_path, _contents):
        raise OSError('write failed')

    monkeypatch.setattr(storage, 'atomic_write', fail_write)
    with pytest.raises(OSError):
        manager.save(storage.CustomCommandSettings(), revision)
    assert manager.path.read_text('utf-8') == original
    assert manager.get('online') == settings.commands[0]
    assert manager.snapshot()['revision'] == revision
