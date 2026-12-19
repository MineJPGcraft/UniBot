"""群服路由规则、节点发现和差异配置。"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import tomlkit
from pydantic import BaseModel, ConfigDict, StrictBool
from tomlkit.exceptions import TOMLKitError

from Core.Config import config
from Core.Constants import GROUP_SERVER_CONFIG_PATH
from Core.Files import atomic_write
from Core.Logging import logger

NodeKind = Literal['group', 'server']


class GroupSettings(BaseModel):
    model_config = ConfigDict(extra='forbid')

    server_ids: list[str] | None = None
    send_group_chat: StrictBool | None = None
    receive_game_chat: StrictBool | None = None
    receive_player_broadcast: StrictBool | None = None
    receive_server_broadcast: StrictBool | None = None
    receive_update: StrictBool | None = None


class ServerSettings(BaseModel):
    model_config = ConfigDict(extra='forbid')

    group_ids: list[str] | None = None
    send_game_chat: StrictBool | None = None
    broadcast_player: StrictBool | None = None
    broadcast_server: StrictBool | None = None
    receive_group_chat: StrictBool | None = None


class GroupServerSettings(BaseModel):
    model_config = ConfigDict(extra='forbid')

    groups: dict[str, GroupSettings] = {}
    servers: dict[str, ServerSettings] = {}


@dataclass(frozen=True)
class Route:
    name: str
    source_kind: NodeKind
    send_setting: str | None
    receive_setting: str
    authorization: Literal['message', 'command'] = 'message'
    automatic_setting: str | None = None


GROUP_CHAT = Route('group_chat', 'group', 'send_group_chat', 'receive_group_chat')
GROUP_COMMAND = Route('group_command', 'group', None, 'receive_group_chat', 'command')
GAME_CHAT = Route('game_chat', 'server', 'send_game_chat', 'receive_game_chat')
GAME_COMMAND = Route(
    'game_command', 'server', None, GAME_CHAT.receive_setting, automatic_setting=GAME_CHAT.send_setting
)
PLAYER_BROADCAST = Route('player_broadcast', 'server', 'broadcast_player', 'receive_player_broadcast')
SERVER_BROADCAST = Route('server_broadcast', 'server', 'broadcast_server', 'receive_server_broadcast')
ROUTES = (GROUP_CHAT, GROUP_COMMAND, GAME_CHAT, GAME_COMMAND, PLAYER_BROADCAST, SERVER_BROADCAST)


class GroupServerManager:
    def __init__(self, path: Path = GROUP_SERVER_CONFIG_PATH) -> None:
        self.path = path
        self.settings = GroupServerSettings()
        self.revision = 0
        self.load_failed = False
        self.groups: dict[str, str] = {}
        self.servers: set[str] = set()

    def load(self) -> None:
        """启动时读取覆盖值。无法读取时暂停群服路由，避免按更宽的默认范围投递。"""
        try:
            contents = self.path.read_text('utf-8') if self.path.exists() else ''
            self.settings = self._parse_settings(contents)
        except (OSError, ValueError, TOMLKitError) as error:
            self.load_failed = True
            logger.error(f'无法加载群服配置 {self.path}：{error}')
            return
        self.load_failed = False
        self.revision += 1

    @staticmethod
    def _parse_settings(contents: str) -> GroupServerSettings:
        document = tomlkit.parse(contents).unwrap()
        servers = document.get('servers')
        if isinstance(servers, dict):
            for server_id, values in list(servers.items()):
                if isinstance(values, dict) and 'send_game_command' in values:
                    values.pop('send_game_command')
                    if not values:
                        del servers[server_id]
        return GroupServerSettings.model_validate(document)

    def defaults(self, kind: NodeKind) -> dict[str, bool]:
        if kind == 'group':
            return {
                'send_group_chat': config.sync_all_qq_message,
                'receive_game_chat': True,
                'receive_player_broadcast': True,
                'receive_server_broadcast': True,
                'receive_update': True,
            }
        return {
            'send_game_chat': config.sync_all_game_message,
            'broadcast_player': config.broadcast_player,
            'broadcast_server': config.broadcast_server,
            'receive_group_chat': True,
        }

    def overrides(self, kind: NodeKind, node_id: str) -> dict:
        nodes = self.settings.groups if kind == 'group' else self.settings.servers
        settings = nodes.get(node_id)
        return settings.model_dump(exclude_none=True) if settings is not None else {}

    def enabled(self, kind: NodeKind, node_id: str, setting: str) -> bool:
        nodes = self.settings.groups if kind == 'group' else self.settings.servers
        value = getattr(nodes.get(node_id), setting, None)
        return self.defaults(kind)[setting] if value is None else value

    def save(self, kind: NodeKind, node_id: str, settings: GroupSettings | ServerSettings) -> None:
        """只保存当前节点的差异。写盘成功后切换运行时配置。"""
        values = settings.model_dump(exclude_none=True)
        association_field = 'server_ids' if kind == 'group' else 'group_ids'
        if association_field in values:
            values[association_field] = list(dict.fromkeys(values[association_field]))
        for field, default in self.defaults(kind).items():
            if values.get(field) == default:
                values.pop(field)
        candidate = self.settings.model_copy(deep=True)
        if kind == 'group':
            candidate.groups.pop(node_id, None)
            if values:
                candidate.groups[node_id] = GroupSettings.model_validate(values)
        else:
            candidate.servers.pop(node_id, None)
            if values:
                candidate.servers[node_id] = ServerSettings.model_validate(values)
        self._commit(candidate)

    def reset(self) -> None:
        """清除全部群服覆盖值，恢复继承默认设置。"""
        self._commit(GroupServerSettings())

    def _commit(self, candidate: GroupServerSettings) -> None:
        document = {kind: nodes for kind, nodes in candidate.model_dump(exclude_none=True).items() if nodes}
        if document:
            atomic_write(self.path, tomlkit.dumps(document))
        else:
            self.path.unlink(missing_ok=True)
        self.settings = candidate
        self.revision += 1

    def remember_group(self, group_id: str, name: str | None) -> None:
        """记录群名，缺少名称时保留已有名称。"""
        if name or group_id not in self.groups:
            self.groups[group_id] = name or group_id

    def group_ids(self) -> set[str]:
        return (
            set(config.message_groups)
            | set(config.command_groups)
            | self.groups.keys()
            | self.settings.groups.keys()
            | {group_id for settings in self.settings.servers.values() for group_id in settings.group_ids or ()}
        )

    def server_ids(self, connected: set[str]) -> set[str]:
        return (
            connected
            | self.servers
            | self.settings.servers.keys()
            | {server_id for settings in self.settings.groups.values() for server_id in settings.server_ids or ()}
        )

    def linked(self, group_id: str, server_id: str) -> bool:
        group_servers = getattr(self.settings.groups.get(group_id), 'server_ids', None)
        server_groups = getattr(self.settings.servers.get(server_id), 'group_ids', None)
        if group_servers is None and server_groups is None:
            return group_id in config.message_groups or group_id in config.command_groups
        return (group_servers is None or server_id in group_servers) and (
            server_groups is None or group_id in server_groups
        )

    def decision(self, route: Route, group_id: str, server_id: str) -> str:
        if self.load_failed:
            return 'configuration_unavailable'
        authorized_groups = config.command_groups if route.authorization == 'command' else config.message_groups
        if group_id not in authorized_groups or not self.linked(group_id, server_id):
            return 'outside_scope'
        source_id, target_id = (group_id, server_id) if route.source_kind == 'group' else (server_id, group_id)
        target_kind = 'server' if route.source_kind == 'group' else 'group'
        if route.send_setting and not self.enabled(route.source_kind, source_id, route.send_setting):
            return 'source_disabled'
        if route.automatic_setting and self.enabled(route.source_kind, source_id, route.automatic_setting):
            return 'automatic'
        if not self.enabled(target_kind, target_id, route.receive_setting):
            return 'target_disabled'
        return 'allowed'

    def target_groups(self, route: Route, server_id: str) -> list[str]:
        return [
            group_id
            for group_id in dict.fromkeys(config.message_groups)
            if self.decision(route, group_id, server_id) == 'allowed'
        ]

    def target_servers(self, route: Route, group_id: str, connected: set[str]) -> set[str]:
        return {server_id for server_id in connected if self.decision(route, group_id, server_id) == 'allowed'}

    def update_groups(self) -> list[str]:
        if self.load_failed:
            return []
        return [
            group_id
            for group_id in dict.fromkeys(config.message_groups)
            if self.enabled('group', group_id, 'receive_update')
        ]


group_server_manager = GroupServerManager()
