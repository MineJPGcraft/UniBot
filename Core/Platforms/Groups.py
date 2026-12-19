"""聊天平台群聊的标识与发现。"""

import asyncio

from nonebot import get_bots
from nonebot.adapters import Bot
from nonebot.adapters.minecraft import Adapter as MinecraftAdapter
from nonebot_plugin_uninfo import SceneType, SupportScope, Uninfo
from nonebot_plugin_uninfo.params import get_interface

from Core.Logging import logger

GROUP_SCENES = (SceneType.GROUP, SceneType.GUILD, SceneType.CHANNEL_TEXT)


def platform_group_id(scope: SupportScope | str, scene_id: str) -> str:
    """生成与配置授权名单一致的群聊标识。"""
    return f'{SupportScope(scope).name}:{scene_id}'


def session_group_id(session: Uninfo) -> str:
    """返回会话对应的群聊标识。"""
    return platform_group_id(session.scope, session.scene.id)


async def _discover_bot_groups(bot: Bot) -> dict[str, str]:
    """通过适配器的群聊查询补齐从未发过消息的群。"""
    groups: dict[str, str] = {}
    if isinstance(bot.adapter, MinecraftAdapter):
        return groups
    try:
        interface = get_interface(bot)
        if interface is None:
            return groups
        scope = interface.basic_info()['scope']
        async with asyncio.timeout(5):
            async for scene in interface.iter_scenes():
                if scene.type in GROUP_SCENES and scene.id:
                    group_id = platform_group_id(scope, scene.id)
                    if scene.name or group_id not in groups:
                        groups[group_id] = scene.name or ''
    except Exception as error:
        logger.debug(f'群聊枚举未完成 [{bot.adapter.get_name()}]：{error}')
    return groups


async def discover_groups() -> dict[str, str]:
    """并行查询聊天平台，合并群名并保留已获取的结果。"""
    groups: dict[str, str] = {}
    results = await asyncio.gather(*(_discover_bot_groups(bot) for bot in get_bots().values()))
    for discovered in results:
        for group_id, name in discovered.items():
            if name or group_id not in groups:
                groups[group_id] = name
    return groups
