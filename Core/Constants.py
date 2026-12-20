"""全局常量集中收口：文件路径、扩展系统约定与内置插件前缀。

仅依赖标准库，任何模块都可安全导入（避免循环导入）。
"""

from enum import StrEnum
from pathlib import Path

# ===== 配置文件 =====
CONFIG_TOML_PATH = Path('Config.toml')
COMMANDS_CONFIG_PATH = Path('Config') / 'Commands.toml'
CUSTOM_COMMANDS_CONFIG_PATH = Path('Config') / 'CustomCommands.toml'
CUSTOM_COMMANDS_SERVICE_NAME = 'custom_commands'
CUSTOM_COMMAND_ID_PREFIX = 'custom:'
GROUP_SERVER_CONFIG_PATH = Path('Config') / 'GroupServers.toml'
ENV_PATH = Path('.env')
PYPROJECT_PATH = Path('pyproject.toml')
# 语言包根目录（Core/Locales/，zh/en 双语；置于 Core 内防止用户误改）
# - System.*.toml：系统内置文案（系统指令 + 扩展/插件名称 + WebUI 界面 api.*），随核心分发
# - Messages.*.toml：机器人消息默认文案（事件播报、其余指令、扩展消息等）
LOCALES_DIR = Path('Core') / 'Locales'
SYSTEM_ZH_PATH = LOCALES_DIR / 'System.zh.toml'
SYSTEM_EN_PATH = LOCALES_DIR / 'System.en.toml'
MESSAGES_ZH_PATH = LOCALES_DIR / 'Messages.zh.toml'
MESSAGES_EN_PATH = LOCALES_DIR / 'Messages.en.toml'
# 语言 -> 系统/消息默认文件映射（供加载器复用，避免散落各处）
SYSTEM_PATHS = {'zh': SYSTEM_ZH_PATH, 'en': SYSTEM_EN_PATH}
MESSAGE_PATHS = {'zh': MESSAGES_ZH_PATH, 'en': MESSAGES_EN_PATH}
# 用户消息覆盖层（仅保存用户改过的键，可覆盖任意命名空间含 api.* / ext.*，缺失即视为无覆盖）
CONFIG_MESSAGES_ZH_PATH = Path('Config') / 'Messages.zh.toml'
CONFIG_MESSAGES_EN_PATH = Path('Config') / 'Messages.en.toml'
OVERRIDE_MESSAGE_PATHS = {'zh': CONFIG_MESSAGES_ZH_PATH, 'en': CONFIG_MESSAGES_EN_PATH}
# 注：旧消息包路径与迁移标记已随迁移逻辑迁出到独立脚本 `Scripts/migrate_messages.py`

# ===== 运行时数据 =====
DATA_DIR = Path('Data')
STATISTICS_FILE = DATA_DIR / 'Statistics.json'

# ===== 扩展系统约定 =====
EXTENSIONS_DIR = Path('Extensions')
MANIFEST_FILE = 'Extension.toml'
# 扩展启停记录（enabled 标志，重启生效）
CONFIG_EXTENSIONS_FILE = Path('Config') / 'Extensions.toml'
# NoneBot 插件登记与启停的运行时存储（替代 pyproject.toml 的 [tool.nonebot].plugins）
CONFIG_PLUGINS_FILE = Path('Config') / 'Plugins.toml'
# 扩展安装状态（来源/版本/sha256/依赖归属，由框架独占维护）
STATES_PATH = DATA_DIR / 'Extension' / 'States.toml'
# 市场数据缓存时长（秒），插件市场与扩展市场共用同一刷新周期
MARKET_CACHE_TTL = 600

# ===== 插件 =====
# 框架内置插件模块前缀：内置插件不允许经 WebUI 禁用或删除
BUILTIN_PLUGIN_PREFIX = 'Core.'


# ===== WebUI 用户角色 =====
class UserRole(StrEnum):
    """WebUI 账户角色。成员值即用户记录与 JWT 中 `role` 字段使用的角色码。"""

    admin = 'admin'  # 管理员：全部读写权限
    operator = 'operator'  # 操作员：可执行服务器指令与广播
    viewer = 'viewer'  # 观察者：只读


# ===== 后台任务类型（任务中心） =====


class TaskKind(StrEnum):
    """后台任务类型（`task_center.submit(kind, ...)` 的 kind）。

    成员值是后端与 WebUI 之间的契约：必须与前端 `WebUi/src/utils/task.js` 的
    图标表、语言包 `task_center.kind_*` 一一对应，新增成员需同步这两处。
    任务体（做什么 / 返回什么）由提交方各自维护，不放在这里。
    """

    dependency_sync = 'dependency_sync'
    extension_install = 'extension_install'
    extension_uninstall = 'extension_uninstall'
    extension_reload = 'extension_reload'
    adapter_install = 'adapter_install'
    adapter_uninstall = 'adapter_uninstall'
    studio_launch = 'studio_launch'
    plugin_install = 'plugin_install'
    plugin_upgrade = 'plugin_upgrade'
    plugin_uninstall = 'plugin_uninstall'
    bot_update = 'bot_update'


# ===== QQ 官方机器人事件订阅（Intent）字段 =====
# WebUI 表单与扫码登录默认订阅共用此清单（单一来源，防止两处漂移）
QQ_INTENT_FIELDS = [
    {'key': 'guilds', 'label': '频道事件', 'type': 'boolean', 'default': False},
    {'key': 'guild_members', 'label': '频道成员事件', 'type': 'boolean', 'default': False},
    {'key': 'guild_messages', 'label': '频道消息事件', 'type': 'boolean', 'default': False},
    {'key': 'guild_message_reactions', 'label': '频道消息表态事件', 'type': 'boolean', 'default': False},
    {'key': 'direct_message', 'label': '频道私信事件', 'type': 'boolean', 'default': False},
    {'key': 'open_forum_event', 'label': '频道公域论坛事件', 'type': 'boolean', 'default': False},
    {'key': 'audio_live_member', 'label': '频道音频或直播成员事件', 'type': 'boolean', 'default': False},
    {
        'key': 'c2c_group_at_messages',
        'label': '私聊与群聊 @ 消息事件',
        'type': 'boolean',
        'default': True,
    },
    {'key': 'interaction', 'label': '互动事件', 'type': 'boolean', 'default': False},
    {'key': 'message_audit', 'label': '频道消息审核事件', 'type': 'boolean', 'default': False},
    {'key': 'forum_event', 'label': '频道私域论坛事件', 'type': 'boolean', 'default': False},
    {'key': 'audio_action', 'label': '频道音频操作事件', 'type': 'boolean', 'default': False},
    {'key': 'at_messages', 'label': '频道 @ 机器人消息事件', 'type': 'boolean', 'default': False},
]

# ===== QQ 官方机器人开放接口（OpenAPI） =====
# 凭证与业务接口统一走 https://api.bot.qq.com（官方文档：获取访问凭证 / 自定义菜单与指令面板）
QQ_OPEN_API_BASE = 'https://api.bot.qq.com'
QQ_OPEN_API_TOKEN_PATH = '/app/getAppAccessToken'
QQ_OPEN_API_PANELS_PATH = '/v2/panels'
# access_token 有效期约 7200 秒，提前 5 分钟刷新
QQ_PANEL_TOKEN_REFRESH_MARGIN_SECONDS = 300
