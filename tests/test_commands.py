"""自定义指令保存、匹配与 Minecraft 回包的回归测试。"""

import asyncio
import sys
from importlib import import_module
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from nonebot.rule import Rule

from Core import Constants
from Core.Builtin.Commands.Help import HelpCommand
from Core.Builtin.Models.CustomCommands import CustomCommand, CustomCommandSettings
from Core.Builtin.Services.CustomCommands import ConfiguredCommand
from Core.Config import config
from Core.Constants import CUSTOM_COMMANDS_SERVICE_NAME
from Core.Extension import Command, CommandError, StorageError, extension_manager
from Core.I18n import text
from Core.RuntimeState import runtime_state
from Core.Web.Routers.Auth import get_current_user
from Core.Web.Routers.Commands import router as commands_router

COMMAND = {
    'name': 'online',
    'action': {'server': 'survival', 'command': '/list', 'reply': '[{server}] {response}'},
}


@pytest.fixture
def load_custom_command_service(monkeypatch):
    loader = extension_manager.loader

    def discover():
        path = Path(__file__).resolve().parents[1] / 'Core' / 'Builtin' / 'Services' / 'CustomCommands.py'
        loader._discover_single_file(path, builtin=True)

    monkeypatch.setattr(loader, '_discover', discover)

    def load_service(server_service=None):
        asyncio.run(extension_manager.shutdown())
        extension_manager.load()
        if server_service is not None:
            extension_manager.register_service('server', server_service)
        asyncio.run(extension_manager.start())
        return extension_manager.get_service(CUSTOM_COMMANDS_SERVICE_NAME)

    return load_service


@pytest.fixture
def configuration(load_custom_command_service):
    return load_custom_command_service()


def test_extension_registers_custom_commands_and_description(configuration, load_custom_command_service):
    assert configuration.path.is_file()
    settings = CustomCommandSettings.model_validate(
        {
            'commands': [
                {**COMMAND, 'description': ' 查询在线玩家 '},
                {**COMMAND, 'name': 'hidden', 'enabled': False},
            ]
        }
    )
    saved = asyncio.run(configuration.save_custom_commands(settings.commands, configuration.snapshot.revision))
    assert saved is not None
    original_revision = saved.revision
    configuration = load_custom_command_service()
    assert asyncio.run(configuration.save_custom_commands(settings.commands, original_revision)) is None
    command_manager = extension_manager.command_manager
    matchers = command_manager.build()
    node = command_manager.get_command('custom:online')
    assert node is not None
    assert matchers[0].command().meta.description == '查询在线玩家'
    assert HelpCommand().get_command_detail('online')['description'] == '查询在线玩家'
    hidden = command_manager.get_command('custom:hidden')
    assert hidden is not None
    assert not command_manager.is_enabled('custom:hidden', hidden)

    asyncio.run(configuration.save_custom_commands((), configuration.snapshot.revision))
    session = SimpleNamespace(user=SimpleNamespace(id='123'), self_id='456')
    assert asyncio.run(node.handler(session)) is None


def test_save_validates_permissions_names_and_revision(configuration, load_custom_command_service):
    app = FastAPI()
    app.include_router(commands_router)
    client = TestClient(app)
    path = '/api/commands/custom'
    body = {'revision': configuration.snapshot.revision, 'commands': [COMMAND]}
    app.dependency_overrides[get_current_user] = lambda: {'role': 'operator'}
    assert client.get(path).status_code == 403
    assert client.put(path, json=body).status_code == 403

    app.dependency_overrides[get_current_user] = lambda: {'role': 'admin'}
    duplicate_body = {**body, 'commands': [COMMAND, COMMAND]}
    assert client.put(path, json=duplicate_body).status_code == 422
    assert client.get(path).json()['data']['commands'] == []

    builtin = type('BuiltinCommand', (Command,), {'name': 'list', 'aliases': ('online',)})
    extension_manager.command_manager.register_command(builtin(), 'builtin:list', owner_id='List')
    settings = CustomCommandSettings.model_validate({'commands': [COMMAND]})
    with pytest.raises(CommandError, match='^online$'):
        asyncio.run(configuration.save_custom_commands(settings.commands, body['revision']))
    assert client.put(path, json=body).status_code == 409
    extension_manager.command_manager.unregister_by_owner('List')

    response = client.put(path, json=body)
    assert response.status_code == 200
    revision = response.json()['data']['revision']
    assert client.put(path, json=body).status_code == 409
    assert configuration.get_custom_command('online').action.command == 'list'
    assert configuration.get_custom_command('online').description == ''

    asyncio.run(configuration.on_disable())
    assert asyncio.run(configuration.save_custom_commands((), revision)) is None
    saved_command = configuration.get_custom_command('online')
    reloaded = load_custom_command_service()
    assert reloaded.get_custom_command('online') == saved_command
    assert client.put(path, json={'revision': revision, 'commands': []}).status_code == 409
    current = client.get(path).json()['data']['revision']
    response = client.put(path, json={'revision': current, 'commands': [{**COMMAND, 'description': '在线玩家'}]})
    assert response.status_code == 200
    assert reloaded.get_custom_command('online').description == '在线玩家'
    current = response.json()['data']['revision']
    assert client.put(path, json={'revision': current, 'commands': []}).status_code == 200
    assert reloaded.get_custom_command('online') is None


def register_custom_command(configuration, command):
    assert asyncio.run(configuration.save_custom_commands((command,), configuration.snapshot.revision))
    manager = extension_manager.command_manager
    for command_id, configured in configuration.build_commands(manager.get_command_nodes).items():
        manager.register_command(configured, command_id, owner_id='CustomCommands')
    node = manager.get_command(f'custom:{command.name}')
    assert isinstance(node, ConfiguredCommand)
    return node


def test_console_reply_checks_chat_permission_and_command_policy(load_custom_command_service, monkeypatch):
    server = SimpleNamespace(send_rcon_command=AsyncMock(return_value='§a2 players online'))
    service = SimpleNamespace(servers={'survival': server})
    session = SimpleNamespace(user=SimpleNamespace(id='123'), member=None, self_id='456')
    configuration = load_custom_command_service(service)
    monkeypatch.setattr(config, 'superusers', [])
    monkeypatch.setattr(config, 'bot_superusers', [])
    monkeypatch.setattr(config, 'command_minecraft_whitelist', [])
    monkeypatch.setattr(config, 'command_minecraft_blacklist', [])
    command = CustomCommand.model_validate(COMMAND)
    node = register_custom_command(configuration, command)

    assert asyncio.run(node.handler(session)) == text('core.commands.command.no_permission')
    server.send_rcon_command.assert_not_awaited()
    monkeypatch.setattr(config, 'bot_superusers', ['123'])
    assert asyncio.run(node.handler(session)) == '[survival] 2 players online'
    server.send_rcon_command.assert_awaited_once_with(command='list')

    server.send_rcon_command.reset_mock()
    namespaced = command.model_copy(update={'action': command.action.model_copy(update={'command': 'minecraft:list'})})
    monkeypatch.setattr(config, 'command_minecraft_blacklist', ['LIST'])
    assert asyncio.run(configuration.save_custom_commands((namespaced,), configuration.snapshot.revision))
    assert asyncio.run(node.handler(session)) == text(
        'core.commands.command.command_forbidden', command='minecraft:list'
    )
    server.send_rcon_command.assert_not_awaited()

    monkeypatch.setattr(config, 'command_minecraft_whitelist', ['list'])
    assert asyncio.run(configuration.save_custom_commands((command,), configuration.snapshot.revision))
    server.send_rcon_command.return_value = ''
    assert asyncio.run(node.handler(session)) == ('[survival] ' + text('core.commands.command.no_return'))
    service.servers.clear()
    assert asyncio.run(node.handler(session)) == text('core.commands.command.server_not_found', server_flag='survival')


def test_all_servers_custom_command(load_custom_command_service, monkeypatch):
    first = SimpleNamespace(send_rcon_command=AsyncMock(return_value='§a2 players online'))
    second = SimpleNamespace(send_rcon_command=AsyncMock(return_value=''))
    broken = SimpleNamespace(send_rcon_command=AsyncMock(side_effect=RuntimeError('offline')))
    service = SimpleNamespace(servers={'survival': first, 'creative': second, 'broken': broken})
    session = SimpleNamespace(user=SimpleNamespace(id='123'), member=None, self_id='456')
    configuration = load_custom_command_service(service)
    monkeypatch.setattr(config, 'superusers', [])
    monkeypatch.setattr(config, 'bot_superusers', ['123'])
    monkeypatch.setattr(config, 'command_minecraft_whitelist', [])
    monkeypatch.setattr(config, 'command_minecraft_blacklist', [])
    command = CustomCommand.model_validate(
        {**COMMAND, 'action': {**COMMAND['action'], 'server': '*', 'reply': '[{server}] {response}'}}
    )

    node = register_custom_command(configuration, command)
    assert asyncio.run(node.handler(session)) == '\n'.join(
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
    assert asyncio.run(node.handler(session)) == text('core.commands.command.no_server')


def test_reply_template_placeholders(load_custom_command_service, monkeypatch):
    server = SimpleNamespace(send_rcon_command=AsyncMock(return_value='2 players online'))
    service = SimpleNamespace(servers={'survival': server})
    session = SimpleNamespace(user=SimpleNamespace(id='123'), member=None, self_id='456')
    configuration = load_custom_command_service(service)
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
    node = register_custom_command(configuration, command)
    assert asyncio.run(node.handler(session)) == ('{server} survival: 2 players online')

    for invalid in ('{unknown}', '{server:>10}', '{server!r}', '{}', '{server!'):
        with pytest.raises(ValueError):
            CustomCommand.model_validate({**COMMAND, 'action': {**COMMAND['action'], 'reply': invalid}})


def test_custom_command_parameters_and_sender_player(load_custom_command_service, monkeypatch):
    server = SimpleNamespace(send_rcon_command=AsyncMock(return_value='Done'))
    service = SimpleNamespace(servers={'survival': server})
    session = SimpleNamespace(user=SimpleNamespace(id='123'), self_id='456')
    configuration = load_custom_command_service(service)
    monkeypatch.setattr(config, 'command_minecraft_whitelist', ['say'])
    monkeypatch.setattr(runtime_state, 'player_service', None)
    command = CustomCommand.model_validate(
        {
            **COMMAND,
            'admin_only': False,
            'require_binding': True,
            'parameters': ['count', 'note'],
            'action': {
                **COMMAND['action'],
                'command': 'say {sender_player} {count} {note} {color:"red"}',
                'reply': '{sender_player}|{count}|{note}|{server}|{response}',
            },
        }
    )
    node = register_custom_command(configuration, command)
    matcher = extension_manager.command_manager.build()[0].command()
    prefix = (matcher.prefixes or [''])[0]
    result = matcher.parse(f'{prefix}online 3 "hello world"')
    assert result.matched
    assert not matcher.parse(f'{prefix}online 3').matched
    assert asyncio.run(node.handler(session, result)) == text('core.commands.custom.binding_required')
    server.send_rcon_command.assert_not_awaited()

    monkeypatch.setattr(runtime_state, 'player_service', SimpleNamespace(players={'123': ['Steve', 'Alex']}))
    assert asyncio.run(node.handler(session, result)) == 'Steve|3|hello world|survival|Done'
    server.send_rcon_command.assert_awaited_once_with(command='say Steve 3 hello world {color:"red"}')

    monkeypatch.setattr(runtime_state, 'player_service', None)
    optional = command.model_copy(update={'require_binding': False})
    assert asyncio.run(configuration.save_custom_commands((optional,), configuration.snapshot.revision))
    assert asyncio.run(node.handler(session, result)) == '|3|hello world|survival|Done'
    server.send_rcon_command.assert_awaited_with(command='say  3 hello world {color:"red"}')

    reordered = optional.model_copy(update={'parameters': ('note', 'count')})
    assert asyncio.run(configuration.save_custom_commands((reordered,), configuration.snapshot.revision))
    server.send_rcon_command.reset_mock()
    assert asyncio.run(node.handler(session, result)) == text('core.commands.custom.parameters_changed')
    server.send_rcon_command.assert_not_awaited()


def test_custom_command_parameter_validation():
    for names in (['sender_player'], ['server'], ['response'], ['x', 'x'], ['1x']):
        with pytest.raises(ValueError, match='parameters'):
            CustomCommand.model_validate({**COMMAND, 'parameters': names})
    with pytest.raises(ValueError, match='名称必须固定'):
        CustomCommand.model_validate(
            {**COMMAND, 'parameters': ['verb'], 'action': {**COMMAND['action'], 'command': '{verb} list'}}
        )


def test_write_failure_keeps_active_commands(configuration, monkeypatch):
    settings = CustomCommandSettings(commands=(CustomCommand.model_validate(COMMAND),))
    saved = asyncio.run(configuration.save_custom_commands(settings.commands, configuration.snapshot.revision))
    assert saved is not None
    revision = saved.revision
    original = configuration.path.read_text('utf-8')
    active_command = configuration.get_custom_command('online')

    def fail_write(_path, _contents):
        raise OSError('write failed')

    monkeypatch.setattr('Core.Extension.Storage.atomic_write', fail_write)
    with pytest.raises(StorageError):
        asyncio.run(configuration.save_custom_commands((), revision))
    assert configuration.path.read_text('utf-8') == original
    assert configuration.get_custom_command('online') is active_command
    assert configuration.snapshot.revision == revision


def test_stopping_service_waits_for_cancelled_save(configuration, monkeypatch):
    settings = CustomCommandSettings.model_validate({'commands': [COMMAND]})
    revision = configuration.snapshot.revision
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
        saving = asyncio.create_task(configuration.save_custom_commands(settings.commands, revision))
        try:
            await asyncio.wait_for(writing.wait(), timeout=5)
            saving.cancel()
            stopping = asyncio.create_task(extension_manager.shutdown())
            await asyncio.sleep(0)
            assert not stopping.done()
            assert configuration.snapshot.revision == revision
        finally:
            release_write.set()

        with pytest.raises(asyncio.CancelledError):
            await saving
        await stopping
        committed = configuration.snapshot
        assert committed.commands == settings.commands
        assert committed.revision != revision
        assert await configuration.save_custom_commands((), committed.revision) is None

    asyncio.run(save_then_stop())


def purge_custom_command_modules(monkeypatch):
    # 重新导入被测服务和模型，避免使其他测试已导入的内置类失效。
    for package_name in ('Core.Builtin.Services', 'Core.Builtin.Models'):
        package = sys.modules[package_name]
        monkeypatch.delattr(package, 'CustomCommands')
        monkeypatch.delitem(sys.modules, f'{package_name}.CustomCommands')


def test_registered_command_toggle_applies_before_parsing_and_persists(
    configuration, load_custom_command_service, monkeypatch
):
    async def allowed_group() -> bool:
        return True

    monkeypatch.setattr('Core.Extension.Runtime.Managers.Command.command_group_rule', Rule(allowed_group))
    settings = CustomCommandSettings.model_validate({'commands': [COMMAND]})
    assert (
        asyncio.run(configuration.save_custom_commands(settings.commands, configuration.snapshot.revision)) is not None
    )
    configuration = load_custom_command_service()

    manager = extension_manager.command_manager
    command_id = 'extension:Weather:weather'
    command = type('WeatherCommand', (Command,), {'name': 'weather', 'aliases': ('forecast',)})()
    manager.register_command(command, command_id, owner_id='Weather')
    matcher = manager.build()[-1]

    def can_match():
        return asyncio.run(matcher._rule.before_rules(None, None, {}))

    app = FastAPI()
    app.include_router(commands_router)
    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: {'role': 'operator'}
    assert client.get('/api/commands').status_code == 403
    assert client.patch(f'/api/commands/{command_id}', json={'enabled': False}).status_code == 403

    app.dependency_overrides[get_current_user] = lambda: {'role': 'admin'}
    entries = {entry['id']: entry for entry in client.get('/api/commands').json()['data']['commands']}
    assert (entries[command_id]['extension_id'], entries[command_id]['aliases']) == ('Weather', ['forecast'])
    assert entries['custom:online']['extension_id'] == 'CustomCommands'
    assert entries['custom:online']['extension_name'] == text('builtin.custom_commands.name')
    assert can_match()

    assert client.patch(f'/api/commands/{command_id}', json={'enabled': False}).status_code == 200
    assert not can_match()
    assert command not in manager.get_enabled_commands()
    assert client.patch('/api/commands/custom:online', json={'enabled': False}).status_code == 200
    assert client.patch('/api/commands/builtin:missing', json={'enabled': False}).status_code == 404
    revised = CustomCommandSettings.model_validate({'commands': [{**COMMAND, 'enabled': False, 'description': '在线'}]})
    assert (
        asyncio.run(configuration.save_custom_commands(revised.commands, configuration.snapshot.revision)) is not None
    )

    load_extensions = extension_manager.loader.load

    def register_weather():
        manager.register_command(type(command)(), command_id, owner_id='Weather')
        return load_extensions()

    monkeypatch.setattr(extension_manager.loader, 'load', register_weather)
    monkeypatch.setattr(extension_manager.loader, 'check_syntax', lambda: [])
    monkeypatch.setattr(extension_manager.loader, 'purge_modules', lambda: purge_custom_command_modules(monkeypatch))
    assert asyncio.run(extension_manager.reload()).success

    custom = manager.get_command('custom:online')
    weather = manager.get_command(command_id)
    assert custom is not None and custom.description == '在线'
    assert not manager.is_enabled('custom:online', custom)
    assert weather is not None and not manager.is_enabled(command_id, weather)
    assert client.patch(f'/api/commands/{command_id}', json={'enabled': True}).status_code == 200
    assert manager.is_enabled(command_id, weather)
    assert not manager.is_enabled('custom:online', custom)

    # 热重载后，路由仍使用启动时导入的请求模型。
    snapshot = client.get('/api/commands/custom').json()['data']
    response = client.put(
        '/api/commands/custom',
        json={'revision': snapshot['revision'], 'commands': [{**COMMAND, 'description': '新描述'}]},
    )
    assert response.status_code == 200
    assert manager.is_enabled('custom:online', custom)


def test_disabled_custom_service_leaves_registered_commands_editable(load_custom_command_service):
    extension_manager.set_enabled('CustomCommands', False)
    assert load_custom_command_service() is None

    manager = extension_manager.command_manager
    command_id = 'extension:Weather:weather'
    command = type('WeatherCommand', (Command,), {'name': 'weather'})()
    manager.register_command(command, command_id)

    app = FastAPI()
    app.include_router(commands_router)
    app.dependency_overrides[get_current_user] = lambda: {'role': 'admin'}
    client = TestClient(app)
    assert client.get('/api/commands/custom').status_code == 503
    assert client.patch(f'/api/commands/{command_id}', json={'enabled': False}).status_code == 200
    assert not manager.is_enabled(command_id, command)


def test_builtin_command_is_controlled_by_its_extension(monkeypatch):
    loader = extension_manager.loader
    help_path = Path(__file__).resolve().parents[1] / 'Core' / 'Builtin' / 'Commands' / 'Help.py'
    monkeypatch.setattr(loader, '_discover', lambda: loader._discover_single_file(help_path, builtin=True))
    previous_settings = 'disabled_commands = ["builtin:help"]\n'
    Constants.COMMANDS_CONFIG_PATH.write_text(previous_settings, encoding='Utf-8')
    extension_manager.load()

    app = FastAPI()
    app.include_router(commands_router)
    app.dependency_overrides[get_current_user] = lambda: {'role': 'admin'}
    client = TestClient(app)
    entry = client.get('/api/commands').json()['data']['commands'][0]
    assert entry['id'] == 'builtin:help'
    assert entry['extension_id'] == 'Help'
    assert entry['builtin'] and entry['enabled'] and not entry['editable']
    for enabled in (False, True):
        response = client.patch('/api/commands/builtin:help', json={'enabled': enabled})
        assert response.status_code == 409
        assert response.json()['detail'] == text('api.commands.builtin_managed_by_extension')
    assert Constants.COMMANDS_CONFIG_PATH.read_text(encoding='Utf-8') == previous_settings

    extension_manager.set_enabled('Help', False)
    extension_manager.load()
    assert client.get('/api/commands').json()['data']['commands'] == []
