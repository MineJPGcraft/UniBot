import asyncio
import re
from collections.abc import AsyncIterable, Iterable
from typing import Any

from nonebot_plugin_alconna import SupportScope as AlconnaSupportScope
from nonebot_plugin_alconna import Target
from nonebot_plugin_uninfo import SupportScope as UninfoSupportScope

from Core.Logging import logger

from .Config import config

regex = re.compile(r'[A-Z0-9_]+|\.[A-Z0-9_]+', re.IGNORECASE)
minecraft_color_pattern = re.compile(r'§x(?:§[0-9a-f]){6}|§[0-9a-fk-orx]', re.IGNORECASE)
scope_mapping = {
    str(UninfoSupportScope.qq_client): 'QQ',
    str(UninfoSupportScope.qq_api): 'QQ',
    str(UninfoSupportScope.qq_guild): 'QQ',
    str(UninfoSupportScope.telegram): 'Telegram',
    str(UninfoSupportScope.discord): 'Discord',
    str(UninfoSupportScope.dodo): 'DoDo',
    str(UninfoSupportScope.kook): 'Kook',
    str(UninfoSupportScope.wechat): 'WX',
    str(UninfoSupportScope.wecom): 'WX',
    str(UninfoSupportScope.minecraft): 'MC',
}


async def turn_message_text(iterator: AsyncIterable[str] | Iterable[str]) -> str:
    if isinstance(iterator, Iterable):
        return '\n'.join(iterator)
    return '\n'.join([text async for text in iterator])


def strip_minecraft_color(text: str) -> str:
    """去除字符串中的 Minecraft 颜色与格式代码。"""
    return minecraft_color_pattern.sub('', text)


def flatten_minecraft_component(component: Any) -> str:
    """
    将 Minecraft JSON 文本组件递归展平为纯文本。

        兼容字符串、组件对象（text / translate / extra）与组件数组三种形态。
    """
    if component is None:
        return ''
    if isinstance(component, str):
        return component
    if isinstance(component, (list, tuple)):
        return ''.join(flatten_minecraft_component(item) for item in component)
    if not isinstance(component, dict):
        return str(component)
    parts: list[str] = []
    if isinstance(component.get('text'), str):
        parts.append(component['text'])
    elif isinstance(component.get('translate'), str):
        parts.append(component['translate'])
        with_list = component.get('with')
        if isinstance(with_list, list):
            parts.extend(flatten_minecraft_component(item) for item in with_list)
    extra = component.get('extra')
    if isinstance(extra, list):
        parts.extend(flatten_minecraft_component(item) for item in extra)
    return ''.join(parts)


def flatten_minecraft_motd(description: Any) -> str:
    """将服务器 MOTD（字符串或 JSON 组件）转为去除颜色代码的单行纯文本。"""
    text = flatten_minecraft_component(description)
    return ' '.join(strip_minecraft_color(text).split())


def check_player(player: str) -> bool:
    return len(player) <= 16 and get_player_name(player) == player


def check_message(message: str) -> bool:
    return any(word in message for word in config.sync_sensitive_words)


def get_player_name(name: str) -> str | None:
    if result := regex.search(name):
        return result.group()
    return None


def get_platform_name(scope: str) -> str:
    """获取平台的可读名称。"""
    return scope_mapping.get(scope, '未知平台')


async def send_message_to_groups(message: str, group_ids: Iterable[str] | None = None) -> bool:
    """向指定群聊发送消息，未指定时使用全局消息群。"""
    send_tasks = []
    try:
        for group_info in dict.fromkeys(config.message_groups if group_ids is None else group_ids):
            platform, separator, group_id = group_info.partition(':')
            if not separator or not group_id:
                logger.warning(f'Invalid message group config: {group_info}')
                continue
            scope = getattr(AlconnaSupportScope, platform.lower(), None)
            if scope is None:
                logger.warning(f'Unsupported platform type: {platform}, please check the config file.')
                continue
            send_tasks.append(Target.group(group_id, scope).send(message))
        if send_tasks:
            results = await asyncio.gather(*send_tasks, return_exceptions=True)
            for result in results:
                if isinstance(result, Exception):
                    logger.warning(f'群聊消息发送失败：{result}')
            return not any(isinstance(result, BaseException) for result in results)
    except Exception as error:
        logger.warning(f'Failed to send group message: {error}')
        return False
    return True


def get_permission(session) -> bool:
    """检查用户是否为超级用户或管理员。"""
    uid = str(session.user.id)
    if uid in config.all_superusers:
        return True
    if config.admin_superusers and session.member and session.member.role:
        return session.member.role.id in ('OWNER', 'ADMINISTRATOR')
    return False
