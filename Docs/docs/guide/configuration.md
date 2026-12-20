---
title: 配置指南
date: 2026-08-04
description: Minecraft UniBot 配置详解：.env 框架配置与 Config.toml 业务配置的双文件体系，覆盖端口、指令、图片渲染、WebUI 等全部配置项说明。
---

# 配置指南

UniBot 采用 **双配置文件** 体系，分别管理框架层与业务层配置，各司其职。

## 配置文件概览

::: table title="配置文件概览" copy="all"
| 文件 | 位置 | 用途 | 格式 |
|------|------|------|------|
| `.env` | 项目根目录 | NoneBot 框架配置与适配器配置 | INI 风格 |
| `Config.toml` | 项目根目录 | 机器人自定义配置（指令、消息、图片等） | TOML |
| `Config/Extensions.toml` | `Config/` 目录 | 扩展启停开关（每扩展一个键） | TOML |
| `Config/Extensions/<id>.toml` | `Config/Extensions/` 目录 | 各扩展的独立配置（每扩展一个文件） | TOML |
| `Config/Messages.{zh,en}.toml` | `Config/` 目录 | 用户对消息文案的覆盖（仅保存改过的键），保存即热生效 | TOML |
| `Core/Locales/System.{zh,en}.toml` | `Core/Locales/` 目录 | 系统内置文案（系统指令 + 扩展/插件名称 + `api.*` 界面文案），只读、不可覆盖 | TOML |
| `Core/Locales/Messages.{zh,en}.toml` | `Core/Locales/` 目录 | 消息文案的默认译文（系统自带） | TOML |
:::

==日常使用中，绝大多数配置都能在 WebUI 里可视化完成，无需手动编辑这些文件。== 本页面向需要深入调整或手动部署的场景。

---

## `.env` — 框架与适配器

`.env` 用于配置 NoneBot 框架本身，以及各平台的适配器。

### 框架配置

::: collapse expand
- 配置示例

  ```ini
  # 监听端口与主机
  PORT=8000
  HOST="127.0.0.1"

  # 超级用户（管理员账号，可多个）
  SUPERUSERS=["1234567890"]

  # 命令起始字符与分隔符
  COMMAND_START=["#"]
  COMMAND_SEP=[" "]

  # 日志级别
  LOG_LEVEL="INFO"
  ```
:::

::: tip 超级用户分两处
`.env` 的 `SUPERUSERS` 供 NoneBot 框架识别（框架层权限）；`Config.toml` 的
`bot_superusers` 由机器人自行维护（`/bot superusers` 指令与令牌授权写入），两者合并生效。
:::

### Minecraft 服务器配置

```ini
# Minecraft WebSocket 地址（支持多服）
# 格式：{服务器名}: [{地址列表}]
MINECRAFT_WS_URLS={"server1": ["ws://127.0.0.1:8080/mc"]}

# 服务器接入鉴权 Token（需与鹊桥插件一致）
MINECRAFT_ACCESS_TOKEN=""
```

### 平台适配器配置

以 OneBot V11（QQ）为例：

```ini
# OneBot 连接方式（forward / ws / reverse 等）
ONEBOT_ACCESS_TOKEN=""
ONEBOT_WS_URLS=["ws://127.0.0.1:6700"]
```

其他平台（Telegram、Discord、Kook 等）可参考对应适配器的文档，在 `.env` 中配置对应的 `BOT_TOKEN` 等字段。

---

## `Config.toml` — 机器人配置

`Config.toml` 是机器人业务层的主要配置，采用 TOML 格式。嵌套表会自动展平成配置字段（例如 `[image]` 下的 `mode` → `image_mode`）。

管理面板（WebUI）为**内置功能**，随机器人常驻开启，无需在 `Config.toml` 中开关。

### 基础配置

::: collapse expand
- 配置示例

  ```toml
  # 机器人消息语言：zh / en，决定加载哪个 Messages 消息包
  # 仅影响机器人发送的消息；WebUI 面板语言在面板内独立切换
  language = "zh"

  # 是否将所有的管理员视为超级用户
  admin_superusers = true

  # 超级用户（拥有管理权限的用户标识，如 QQ 号），与 .env 的 SUPERUSERS 合并生效
  # 该列表由 /bot superusers 指令与令牌授权自动维护
  bot_superusers = []

  # 假人前缀，list 指令的分类依据，以及进服广播的判定依据
  # 无假人或不想分类时留空
  bot_prefix = ""

  # 指令群：机器人只响应这些群的指令
  # 格式 "{平台}:{群ID}"
  command_groups = ["qq_client:123456789"]

  # 消息群：发送消息到游戏、以及同步游戏消息到群的群
  message_groups = ["qq_client:123456789"]

  # 可通过指令远程执行的命令白名单 / 黑名单
  command_minecraft_whitelist = []
  command_minecraft_blacklist = ["kill"]
  ```
:::

::: note 更快的授权方式
`command_groups` / `message_groups` / `bot_superusers` 也可以通过 WebUI「快速开始」引导的**令牌授权**自动完成：在任意平台群聊中发送认证令牌即可。详见 [功能特性](/guide/features.html)。
:::

### 消息同步

::: collapse expand
- 配置示例

  ```toml
  # 是否播报服务器开启/关闭
  broadcast_server = true

  # 是否播报玩家进入/离开
  broadcast_player = true

  # 是否把 UniBot 指令同步为 QQ 官方机器人的群指令面板
  # 关闭后机器人连接时会删除之前同步遗留的面板
  sync_command_panels = true

  # 是否把消息群内的所有消息转发到服务器内
  sync_all_qq_message = true

  # 是否把服务器内消息转发到 QQ 群
  sync_all_game_message = false

  # 是否把服务器内消息转发到其他服务器
  sync_message_between_servers = false

  # 敏感词过滤（命中后不转发，并提醒违禁）
  sync_sensitive_words = ["敏感词", "你妈", "色图"]

  # 转发消息颜色（支持 16 种 MC 颜色或 #hex）
  sync_color_source = "gray"
  sync_color_player = "gray"
  sync_color_message = "gray"

  # 绑定 QQ 号的最大数量，0 表示不限制
  qq_bound_max_number = 1
  ```
:::

### 白名单配置

```toml
# 白名单指令名称
whitelist_command = "whitelist"

# 获取玩家列表的兼容模式（默认用鹊桥 get_player_list 接口；开启后监听玩家进出更新，
# 适用于不支持该接口的旧版服务端，可能不准确）
list_compatible_mode = false
```

### 管理面板（WebUI）

WebUI 为内置功能，默认随机器人启动，访问 `http://<你的IP>:<PORT>/webui` 即可，无需任何配置项。
前端源码位于 `WebUi/` 子模块（独立仓库 `MineJPGcraft/UniBot.WebUi`）；发布包把产物直放 `WebUi/`（`index.html` + `assets/`），自行部署源码时需先执行 `git submodule update --init --recursive`，再在 `WebUi/` 下执行 `bun install && bun run build`，产物输出到 `WebUi/dist/`。

### 匿名数据上报（Telemetry）

UniBot 默认启用匿名运行数据上报，定期向官方服务器发送聚合统计（不含消息内容或用户身份信息）。如需关闭，在 `Config.toml` 中添加：

```toml
[telemetry]
enabled = false
```

关闭后 UniBot 功能不受影响，但不会出现在官方统计面板中。

### 图片渲染

图片渲染的 `[image]` 配置、启用步骤与外观调整，见 [图片渲染](/guide/image-rendering.html)。

---

## `Config/Extensions.toml` — 扩展启停

该文件记录每个扩展是否启用，由 WebUI 或机器人自动维护，一般无需手动编辑。

```toml
[Default]
enabled = true

# 图片模式所需的渲染引擎与默认模板扩展（随官方市场分发，安装后自动登记）
[Html2Pic]
enabled = true
```

---

## `Config/Extensions/` — 扩展配置

每个启用配置的扩展对应一个独立配置文件 `Config/Extensions/<扩展ID>.toml`。扩展在清单中声明了配置项后，文件会自动创建，包含全部配置项的默认值；在 WebUI 或机器人中修改后自动写回。

修改配置后，扩展会立即校验并生效；校验失败时保留原配置不变。

---

## 语言包与用户覆盖

机器人的所有文本由统一 I18n 引擎承载，支持 `{占位符}` 格式化。**语言包默认值与用户覆盖相互分离**：语言包统一放在 `Core/Locales/` 下（置于 `Core/` 内以防止用户直接误改），用户改动则单独存放在 `Config/` 下。

### 语言包默认值（系统自带）

- **系统层 `Core/Locales/System.{zh,en}.toml`**（系统自带，**只读**且**不可覆盖**）：包含**系统指令**（`/bot`）、**所有扩展/插件的名称、描述**，以及 **WebUI 后端 `api.*` 界面文案**。
- **消息层 `Core/Locales/Messages.{zh,en}.toml`**（系统自带，作为默认译文）：除系统键以外的全部消息（事件播报、其余指令等）。
- 扩展语言包位于 `Extensions/<id>/Locales/{zh,en}.toml`，命名空间 `ext.<id>.*`。

### 用户覆盖（`Config/Messages.{zh,en}.toml`）

用户在 WebUI「消息文本」编辑器中的改动**不再直接改写语言包**，而是独立写入覆盖层文件：

```
Config/Messages.zh.toml     # 用户对中文消息的覆盖
Config/Messages.en.toml     # 用户对英文消息的覆盖
```

- 覆盖文件**只保存用户改动过的键**，未改动的键不会写入；改动回退到默认译文时对应键会被自动移除。
- 生效优先级为：**用户覆盖 → 默认消息层 → 系统层 / 扩展**。系统层键（系统指令、扩展/插件名称、`api.*` 界面文案）**受保护、不可覆盖**。
- 覆盖性按**文件来源**判定：凡由 `System.*.toml` 提供的键即视为系统键（受保护）；由 `Messages.*.toml` 或扩展语言包提供的键均可被用户覆盖。
- 保存后**立即热生效**，无需重启。`language = "zh"` 时读取 `zh` 包与其覆盖，`language = "en"` 时读取 `en` 包与其覆盖。

```toml
# Config/Messages.zh.toml（仅含用户改过的键）
[core.events]
player_join = "玩家 {player} 上线啦！"

[core.commands.send]
sent = "已向服务器发送消息：{content}。"
```

::: tip 界面语言与消息语言相互独立
WebUI 管理面板的界面语言（中/英）在面板右上角切换、仅保存在浏览器本地；
机器人 API 返回的动态提示会跟随浏览器语言自动切换，均与 `language` 字段无关。
另：「消息文本」编辑器编辑的语言跟随**面板界面语言**（中文面板编辑中文覆盖、英文面板编辑英文覆盖），无需单独切换。
:::

---

## 依赖与可选功能

WebUI 管理面板的依赖（`psutil` / `PyJWT` / `bcrypt` / `cryptography` / `qrcode`）已并入主依赖组，`uv sync` 即可完成安装。
扩展声明的 Python 依赖聚合在 `extensions` 可选组：

```bash
# 核心 + 扩展依赖
uv sync --no-dev --extra extensions
```

==扩展依赖尚未安装时，扩展可能无法正常启用==；扩展安装流程会自动触发依赖同步。

图片渲染的 Python 依赖由**渲染引擎扩展自身声明**（`Extension.toml` 的 `[dependencies].python`），安装扩展后通过 `extensions` extra 统一同步，==无需单独的 image extra==。

依赖同步由机器人内部的**任务中心**负责（可在 WebUI 右上角「任务中心」手动触发，或在安装/卸载扩展、插件、适配器时自动触发）；写入一律通过 `uv add` / `uv remove`，无需手工编辑 `pyproject.toml`。