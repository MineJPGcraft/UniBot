"""内置 NoneBot 插件的公共声明。"""

from typing import cast

from nonebot.plugin import PluginMetadata

from Core.I18n import i18n_deferred


def localized_plugin_metadata(prefix: str) -> PluginMetadata:
    """为内置插件注册随当前语言解析的元数据。"""
    # NoneBot 的数据类直接保存字段值，UniBot 在展示时用 str() 解析译文。
    return PluginMetadata(
        name=cast(str, i18n_deferred(f'{prefix}.name')),
        description=cast(str, i18n_deferred(f'{prefix}.description')),
        usage=cast(str, i18n_deferred(f'{prefix}.usage')),
    )
