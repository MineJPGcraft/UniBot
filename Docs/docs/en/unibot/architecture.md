---
title: "Architecture"
date: 2026-08-21
description: "Minecraft UniBot architecture: NoneBot2 event-driven design, separation of core and extension system, and how chat platform adapters plus the QueQiao protocol connect multiple MC servers."
---

# Architecture

UniBot uses a **NoneBot2 event-driven** architecture, with the core framework separated from the extension system, keeping responsibilities clear.

## Overall Architecture

```file-tree
UniBot
├── nonebot2 core                 # Asynchronous event-driven framework
├── nonebot-adapter-minecraft     # Minecraft WebSocket communication
├── nonebot-plugin-alconna        # Cross-platform command parsing
├── nonebot-plugin-uninfo         # Unified session info
├── Plugins/
│   ├── Commands/                 # Built-in commands (declared as Command classes)
│   │   ├── Bot.py                # Bot management (about / check update / update / restart / superusers)
│   │   ├── Bound.py              # Whitelist binding
│   │   ├── Command.py            # Remote command execution
│   │   ├── Help.py               # Help system
│   │   ├── List.py               # Online player query
│   │   ├── Luck.py               # Daily fortune
│   │   ├── Send.py               # Message sending
│   │   └── Server.py             # Server status
│   └── Events.py                 # MC event processing hub
├── Core/
│   ├── Managers/
│   │   ├── Config.py             # Config read/write
│   │   ├── Statistics.py         # Statistics
│   │   ├── Plugin.py             # Plugin management and PluginRegistry
│   │   ├── TaskCenter.py         # Background task center engine
│   │   └── Version.py            # Version management
│   ├── Extension/                # Extension framework (root = definition layer; Runtime/ and Market/ are subpackages)
│   │   ├── (Errors / Manifest / Storage / TemplateConfig / Extension / Command / Service / Renderer)
│   │   ├── Runtime/              # Runtime engine: Manager (top-level composer) / Loader / Dependencies at root
│   │   │   ├── Registries/       # Pure registries for the five extension types (extension/service/command/renderer/template/resources) + Bundle
│   │   │   └── Managers/         # Per-type managers (Command / Service / Renderer)
│   │   └── Market/               # Extension market: Models (data shapes) / Manager (cache, extraction, install/uninstall transactions)
│   ├── I18n/                     # Unified I18n subsystem (Engine + Loader)
│   │   ├── Engine/               # Pure engine (Foundation, zero-dependency, no disk I/O)
│   │   └── Loader.py             # Locale disk loading (Infrastructure)
│   ├── Locales/                  # Language packs (System read-only / Messages editable)
│   ├── Web/                      # WebUI REST API routes
│   │   ├── Auth.py               # Login authentication (JWT / Cookie)
│   │   ├── Config/               # Config management
│   │   ├── Players.py            # Player management
│   │   ├── Servers.py            # Server management
│   │   ├── Plugins.py            # Plugin management
│   │   ├── Extensions.py         # Extension management
│   │   ├── Logs.py               # Log viewing
│   │   ├── Status.py             # Status monitoring
│   │   ├── Users.py              # User management
│   │   ├── WebSocket.py          # WebSocket push
│   │   └── Schemas.py            # Data models and validation
│   ├── Builtin/                  # Built-in commands / services / plugins / locales
│   ├── Config.py                 # Config model definitions
│   ├── RuntimeState.py           # Runtime shared state singleton
│   ├── Network.py                # Network request utilities
│   └── Utils.py                  # Utility functions
├── Extensions/                   # Extension packages (local / marketplace)
│   ├── Html2Pic/                 # Rendering engine extension (distributed via official marketplace)
│   ├── Default/                  # Default template + resources combined package
│   └── ...
└── WebUi/                        # Vue 3 admin panel frontend (git submodule: MineJPGcraft/UniBot.WebUi)
    ├── src/
    │   ├── views/                # Feature pages
    │   ├── stores/               # Pinia state management
    │   ├── router/               # Router configuration
    │   ├── utils/                # Utility functions
    │   └── composables/          # Composition API
    └── assets/                   # Static assets
```

## Communication Flow

```mermaid
flowchart LR
    subgraph SERVERS["Minecraft Servers"]
        mc1["Server A<br/>(QueQiao plugin · WebSocket)"]
        mc2["Server B<br/>(QueQiao plugin · WebSocket)"]
        mc3["Server C<br/>(QueQiao plugin · WebSocket)"]
    end

    core["UniBot Core<br/>(NoneBot2 event-driven framework)"]
    ac["Alconna<br/>Cross-platform command parsing"]

    subgraph PLATFORMS["Chat Platforms"]
        qq["QQ / QQ Channels<br/>(OneBot protocol)"]
        tg["Telegram<br/>(Telegram adapter)"]
        dc["Discord<br/>(Discord adapter)"]
        kk["Kook<br/>(Kook adapter)"]
    end

    mc1 --> core
    mc2 --> core
    mc3 --> core
    core --> ac
    ac --> qq
    ac --> tg
    ac --> dc
    ac --> kk
```

## Core Mechanisms

### Event-Driven

The bot is based on NoneBot2's event-driven model. `Plugins/Events.py` acts as the event processing hub: it receives server events from the MC adapter (player join/leave, chat, death, etc.) and dispatches them to the corresponding sync logic.

### Manager Singletons

All managers use the **singleton pattern**, instantiated at the bottom of their files and exported uniformly through `Core/Managers/__init__.py`:

- `data_manager`: data persistence (players, servers, user data)
- `server_manager`: server connection management
- `plugin_manager`: plugin management
- `version_manager`: version management
- `webui_manager`: WebUI route mounting and frontend static file hosting
- `config_manager`: configuration management
- `task_center`: background Task Center (unified registry and progress push for dependency sync, market installs, hot reloads, etc.)

### Dual-Entry Startup

- **`Bot.py`**: initializes NoneBot, registers adapters, loads plugins, loads extensions, builds commands, mounts the WebUI, then runs.
- **`Watchdog.py`**: a watchdog process that starts a `Bot.py` child process, monitors abnormal exits and restarts automatically, and handles WebUI restart requests as well as restarts after version updates (dependency sync runs inside the bot process via the Task Center).

==`Watchdog.py` is recommended for daily use==: the bot restarts automatically after an abnormal exit, and it can also handle WebUI restart requests.

### Load Order

On startup, the bot completes initialization in the following order:

1. Initialize the config manager and register each platform's adapters.
2. Load NoneBot plugins (generic ecosystem plugins).
3. **Load extensions**: discover, validate, topologically sort, import and bind, register capabilities.
4. **Build commands**: uniformly validate and build all command matchers (built-in + extensions).
5. Run the NoneBot main loop.

Command building must be submitted in one pass after all command declarations are complete; if any command's definition, arguments, or handler fail validation, no partial matchers may be registered.

### Extension System

The extension system is UniBot's native capability framework, strictly separated from the NoneBot plugin system. Extensions have full access to internal capabilities (config, managers, rendering, and messaging utilities) and expose commands, services, rendering engines, templates, and resources to the framework through declarative registration. See [Extension System](/en/unibot/extension-system.html).

UniBot fully preserves the NoneBot2 ecosystem at its core: ready-made plugins from the NB Plugin Store integrate seamlessly and work alongside native extensions.

Core components:

- **Loader**: scans the `Extensions/` directory, parses manifests, builds the dependency graph and topologically sorts it, then imports and binds extension instances.
- **ExtensionManager**: the extension registry and state management (`enabled` / `disabled` / `blocked` / `failed`).
- **CommandManager**: collects command definitions uniformly, validates them, and builds Alconna matchers.
- **ServiceRegistry**: the global service registry (with owning-extension tracking) for service registration and retrieval.
- **RendererManager**: the unified orchestration entry for rendering engines, templates, and resources.

### Image Rendering

The rendering system consists of three orthogonal layers: the rendering engine (renders pages into images), templates (provide layout), and resources (provide static materials). `RendererManager` is the sole orchestration entry, completing the full pipeline of "select template → inject config and resource functions → render the page → delegate to the rendering engine for the final image". See [Extension System](/en/unibot/extension-system.html#rendering-system).

### Data Persistence

Player, server, and user data is stored under the `Data/` directory in JSON format, managed through `data_manager`, UTF-8 encoded.

## Security Design

- JWT authentication: `access_token` (2h) and `refresh_token` (7d) are delivered via HttpOnly Cookies.
- `get_current_user` reads the Cookie first, falling back to the `Authorization: Bearer` Header.
- WebSocket authentication is carried automatically via Cookie.
- The frontend fetch enables `credentials: 'include'`.