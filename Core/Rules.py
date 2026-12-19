from nonebot.rule import Rule
from nonebot_plugin_uninfo import Uninfo

from .Config import config
from .Platforms.Groups import session_group_id


def is_message_group(session: Uninfo):
    return session_group_id(session) in config.message_groups


def is_command_group(session: Uninfo):
    return session_group_id(session) in config.command_groups


message_group_rule = Rule(is_message_group)
command_group_rule = Rule(is_command_group)
