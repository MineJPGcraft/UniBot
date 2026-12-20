"""Minecraft 服务器状态的数据结构。"""

from typing import TypedDict


class ServerStatus(TypedDict):
    """服务器在线状态、玩家人数和资源使用情况。"""

    online: bool
    server_type: str
    players: int
    max_players: int
    version: str
    motd: str
    cpu_load: float
    memory_percent: float
    jvm_memory_used: float
    jvm_memory_max: float
