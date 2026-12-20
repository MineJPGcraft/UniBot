"""玩家绑定的持久化数据结构。"""

from typing import TypedDict


class PlayerData(TypedDict):
    """账号映射到玩家列表的索引。"""

    accounts: dict[str, int]
    players: list[list[str]]
