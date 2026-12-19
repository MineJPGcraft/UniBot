"""群服路由优先级及差异配置回归测试。"""

import pytest
import tomlkit
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from Core.Config import config
from Core.Managers.GroupServers import (
    GAME_CHAT,
    GAME_COMMAND,
    GROUP_CHAT,
    GROUP_COMMAND,
    PLAYER_BROADCAST,
    GroupServerManager,
    GroupSettings,
    ServerSettings,
)
from Core.Web.Routers.Config import GroupServers
from Core.Web.Routers.Config import router as config_router

SURVIVAL_GROUP = 'qq_client:123'
MANAGEMENT_GROUP = 'qq_client:456'


@pytest.fixture
def manager(tmp_path, monkeypatch) -> GroupServerManager:
    monkeypatch.setattr(config, 'message_groups', [SURVIVAL_GROUP, MANAGEMENT_GROUP, SURVIVAL_GROUP])
    monkeypatch.setattr(config, 'command_groups', [MANAGEMENT_GROUP])
    monkeypatch.setattr(config, 'broadcast_player', False)
    monkeypatch.setattr(config, 'sync_all_game_message', False)
    monkeypatch.setattr(config, 'sync_all_qq_message', True)
    manager = GroupServerManager(tmp_path / 'GroupServers.toml')
    monkeypatch.setattr(GroupServers, 'group_server_manager', manager)
    return manager


def test_player_broadcast_requires_source_and_target(manager) -> None:
    assert manager.target_groups(PLAYER_BROADCAST, 'survival') == []
    manager.save('server', 'survival', ServerSettings(broadcast_player=True))
    manager.save('group', MANAGEMENT_GROUP, GroupSettings(receive_player_broadcast=False))

    assert manager.target_groups(PLAYER_BROADCAST, 'survival') == [SURVIVAL_GROUP]
    assert manager.decision(PLAYER_BROADCAST, MANAGEMENT_GROUP, 'survival') == 'target_disabled'
    assert manager.target_groups(PLAYER_BROADCAST, 'creative') == []


def test_scope_intersection_and_separate_command_authorization(manager) -> None:
    manager.save('server', 'survival', ServerSettings(group_ids=[SURVIVAL_GROUP]))
    manager.save('group', MANAGEMENT_GROUP, GroupSettings(server_ids=['creative']))
    connected = {'survival', 'creative'}

    assert manager.target_servers(GROUP_CHAT, SURVIVAL_GROUP, connected) == connected
    assert manager.target_servers(GROUP_CHAT, MANAGEMENT_GROUP, connected) == {'creative'}
    assert manager.target_servers(GROUP_COMMAND, MANAGEMENT_GROUP, connected) == {'creative'}
    assert manager.target_servers(GROUP_COMMAND, SURVIVAL_GROUP, connected) == set()
    assert manager.target_servers(GROUP_CHAT, 'qq_client:999', connected) == set()


def test_config_round_trip_keeps_false_and_empty_but_drops_defaults(manager) -> None:
    manager.save('group', SURVIVAL_GROUP, GroupSettings(server_ids=[], send_group_chat=False, receive_update=True))
    manager.save('server', 'survival.realm', ServerSettings(broadcast_player=False, receive_group_chat=False))
    assert tomlkit.parse(manager.path.read_text()).unwrap() == {
        'groups': {SURVIVAL_GROUP: {'server_ids': [], 'send_group_chat': False}},
        'servers': {'survival.realm': {'receive_group_chat': False}},
    }

    restored = GroupServerManager(manager.path)
    restored.load()
    assert not restored.linked(SURVIVAL_GROUP, 'survival.realm')
    assert not restored.enabled('server', 'survival.realm', 'receive_group_chat')
    restored.save('group', SURVIVAL_GROUP, GroupSettings())
    restored.save('server', 'survival.realm', ServerSettings())
    assert not manager.path.exists()
    assert restored.linked(SURVIVAL_GROUP, 'survival.realm')


def test_explicit_connection_is_visible_before_message_authorization(manager) -> None:
    group_id = 'qq_client:999'
    assert not manager.linked(group_id, 'survival')
    manager.save('group', group_id, GroupSettings(server_ids=['survival']))

    link = next(link for link in GroupServers.topology()['links'] if link['group_id'] == group_id)
    assert link['server_id'] == 'survival'
    assert set(link['routes'].values()) == {'outside_scope'}
    assert manager.target_servers(GROUP_CHAT, group_id, {'survival'}) == set()


def test_game_command_fallback_and_update_recipient(manager) -> None:
    assert manager.decision(GAME_CHAT, SURVIVAL_GROUP, 'survival') == 'source_disabled'
    assert manager.decision(GAME_COMMAND, SURVIVAL_GROUP, 'survival') == 'allowed'
    manager.save('server', 'survival', ServerSettings(send_game_chat=True))
    assert manager.decision(GAME_CHAT, SURVIVAL_GROUP, 'survival') == 'allowed'
    assert manager.decision(GAME_COMMAND, SURVIVAL_GROUP, 'survival') == 'automatic'
    manager.save('group', MANAGEMENT_GROUP, GroupSettings(receive_update=False))
    assert manager.update_groups() == [SURVIVAL_GROUP]


def test_load_ignores_removed_game_command_setting_without_losing_other_overrides(manager) -> None:
    original = '[servers.survival]\nsend_game_command = false\nbroadcast_player = true\n'
    manager.path.write_text(original)

    manager.load()

    assert not manager.load_failed
    assert manager.target_groups(GAME_COMMAND, 'survival') == [SURVIVAL_GROUP, MANAGEMENT_GROUP]
    assert GroupServers.topology()['servers'][0]['settings'] == {'broadcast_player': True}
    assert manager.path.read_text() == original
    manager.save('group', SURVIVAL_GROUP, GroupSettings(receive_game_chat=False))
    assert manager.target_groups(GAME_COMMAND, 'survival') == [MANAGEMENT_GROUP]
    assert 'send_game_command' not in manager.path.read_text()


def test_api_returns_effective_rules_and_rejects_stale_updates(manager) -> None:
    manager.servers.add('survival')
    body = GroupServers.ServerUpdate(id='survival', revision=manager.revision, settings={'broadcast_player': True})
    data = GroupServers.save_node('server', body)['data']
    assert 'send_game_command' not in data['defaults']['server']
    assert data['servers'] == [
        {'id': 'survival', 'name': 'survival', 'online': False, 'settings': {'broadcast_player': True}}
    ]
    assert all(link['routes']['player_broadcast'] == 'allowed' for link in data['links'])
    with pytest.raises(HTTPException) as error:
        GroupServers.save_node('server', body)
    assert error.value.status_code == 409


def test_api_reset_restores_defaults_and_checks_role_and_revision(manager) -> None:
    manager.servers.add('survival')
    manager.save('group', SURVIVAL_GROUP, GroupSettings(server_ids=[], receive_update=False))
    manager.save('server', 'survival', ServerSettings(broadcast_player=True))
    app = FastAPI()
    app.include_router(config_router)
    app.dependency_overrides[GroupServers.get_current_user] = lambda: {'role': 'operator'}
    client = TestClient(app)
    endpoint = '/api/config/group-servers/reset'
    revision = manager.revision

    assert client.post(endpoint, json={'revision': revision}).status_code == 403
    app.dependency_overrides[GroupServers.get_current_user] = lambda: {'role': 'admin'}
    assert client.post(endpoint, json={'revision': revision - 1}).status_code == 409
    assert manager.path.exists()
    assert not manager.linked(SURVIVAL_GROUP, 'survival')

    response = client.post(endpoint, json={'revision': revision})
    assert response.status_code == 200
    data = response.json()['data']
    assert data['revision'] == revision + 1
    assert all(not node['settings'] for node in data['groups'] + data['servers'])
    assert not manager.path.exists()
    assert manager.linked(SURVIVAL_GROUP, 'survival')
    assert not manager.enabled('server', 'survival', 'broadcast_player')


def test_reset_write_failure_preserves_active_settings(manager, tmp_path) -> None:
    manager.save('group', SURVIVAL_GROUP, GroupSettings(server_ids=[]))
    revision = manager.revision
    manager.path = tmp_path

    with pytest.raises(OSError):
        manager.reset()

    assert manager.revision == revision
    assert manager.overrides('group', SURVIVAL_GROUP) == {'server_ids': []}


def test_invalid_file_disables_group_routes_without_replacing_file(manager) -> None:
    manager.path.write_text('[groups.broken')
    manager.load()
    assert manager.load_failed
    assert manager.target_groups(PLAYER_BROADCAST, 'survival') == []
    assert manager.target_servers(GROUP_CHAT, SURVIVAL_GROUP, {'survival'}) == set()
    assert manager.path.read_text() == '[groups.broken'
