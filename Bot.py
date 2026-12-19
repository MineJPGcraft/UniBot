import asyncio
import importlib
import signal
from pathlib import Path

import nonebot
from pydantic import ValidationError

from Core import Process
from Core.Logging import configure_handlers, configure_logging, logger

LOG_PATH = Path('Logs/')

# 在 NoneBot 初始化前配置日志处理器，保证启动早期日志格式统一
configure_handlers(LOG_PATH)
nonebot.init()
driver = nonebot.get_driver()


@driver.on_startup
async def startup() -> None:
    from Core.Config import config
    from Core.Extension import extension_manager
    from Core.Managers import background_manager, version_manager
    from Core.Managers.CustomCommands import custom_command_manager
    from Core.Managers.GroupServers import group_server_manager
    from Core.Telemetry import telemetry

    if config.telemetry.enabled:
        telemetry.init()

    asyncio.create_task(version_manager.init())

    await background_manager.start()
    await asyncio.to_thread(custom_command_manager.load)
    await extension_manager.start()

    # 启动钩子在 main() 插件加载完成后执行，此时导入 Core.Web 是安全的
    from Core.Web.Limiter import rate_limiter
    from Core.Web.Managers import data_manager, webui_manager

    data_manager.load()
    rate_limiter.start()
    webui_manager.init()
    group_server_manager.load()


@driver.on_shutdown
async def shutdown() -> None:
    from Core.Config import config
    from Core.Extension import extension_manager
    from Core.Managers import background_manager
    from Core.Telemetry import telemetry
    from Core.Web.Limiter import rate_limiter
    from Core.Web.Managers import data_manager

    if config.telemetry.enabled:
        await telemetry.stop()
    await extension_manager.shutdown()
    await background_manager.stop()

    rate_limiter.stop()
    await data_manager.save()


@driver.on_bot_connect
async def notify_update_on_connect() -> None:
    """机器人连接时若开启播报且检测到新版本，向消息群推送一次更新提醒。"""
    from Core.Managers import version_manager
    from Core.Platforms.Panels import sync_panels_for_all_bots

    await version_manager.try_notify_update()
    # 连接时把 UniBot 指令同步为 QQ 群指令面板（对所有群生效，失败仅告警不阻断）
    await sync_panels_for_all_bots()


def fix_config_type(driver, error: ValidationError) -> list[str]:
    """
    把被 NoneBot 按 JSON 误解析为数字/布尔的适配器字符串配置修正回字符串。

    .env 中 MINECRAFT_ACCESS_TOKEN="123456" 这类值：dotenv 解析时剥掉外层引号，
    NoneBot 对额外配置项会再做一次 JSON 解析，纯数字/true/false 会变成 int/bool，
    导致适配器声明的 str 字段校验失败。这里按校验错误定位顶层字段，优先使用
    config_manager 保留的原始字符串修正 driver.config，返回修正的字段名列表。
    """
    driver_config = getattr(driver, 'config', None)
    if driver_config is None:
        return []
    fixed_fields: list[str] = []
    for item in error.errors():
        # 仅处理顶层额外字段的字符串类型错误，嵌套结构（如 QQ_BOTS 列表项）不自动修正
        if item.get('type') != 'string_type' or len(item.get('loc', [])) != 1:
            continue
        field_name = str(item['loc'][0])
        if field_name in fixed_fields:
            continue
        print(item)
        value = getattr(driver_config, field_name, None)
        if value is None:
            fixed_value = ''
        elif isinstance(value, bool):
            fixed_value = str(value).lower()
        else:
            fixed_value = str(value)
        setattr(driver_config, field_name, fixed_value)
        fixed_fields.append(field_name)
    return fixed_fields


def register_adapters(driver, adapters: list[dict]) -> None:
    """注册已配置的 NoneBot 适配器，单个适配器加载失败不影响其他适配器。"""
    for adapter in adapters:
        module_name = adapter['module_name']
        adapter_class = None
        try:
            module = importlib.import_module(module_name)
            adapter_class = getattr(module, 'Adapter', None)
            if adapter_class is None:
                logger.warning(f'Adapter module {module_name} does not contain an Adapter class, skipped.')
                continue
            logger.info(f'Registering <blue>{adapter_class}</blue> adapter.')
            driver.register_adapter(adapter_class)
        except ValidationError as error:
            # 纯数字/布尔配置被 NoneBot 解析为非字符串时，自动转为字符串并重试一次
            if adapter_class is not None and (fixed_fields := fix_config_type(driver, error)):
                logger.warning(
                    f'Adapter {module_name} config {fixed_fields} was parsed as non-string, '
                    'converted to string automatically.'
                )
                try:
                    driver.register_adapter(adapter_class)
                    continue
                except Exception as retry_error:
                    error = retry_error
            logger.warning(f'Failed to load adapter {module_name}, skipped. Reason: {error}')
        except Exception as error:
            logger.warning(f'Failed to load adapter {module_name}, skipped. Reason: {error}')


def load_plugins(modules: list[str]) -> None:
    """程序化加载已启用的 NoneBot 插件（来自 Config/Plugins.toml）。"""
    for module_name in modules:
        if not module_name:
            continue
        nonebot.load_plugin(module_name)


def exit_on_sigterm(_signal_number: int, _frame: object) -> None:
    """使用预期退出码结束机器人进程。"""
    raise SystemExit(Process.get_exit_code())


def main():
    """初始化并运行机器人进程。"""
    # NoneBot 初始化必须在本地模块导入之前完成。
    from Core.I18n import register_all as register_locales
    from Core.Managers import config_manager, plugin_registry
    from Scripts.migrate_messages import run_startup_migrations

    configure_logging()
    config_manager.init()

    # 先执行历史数据迁移（独立脚本，纯文件级；旧消息包 → Core/Locales/Messages.*，幂等）
    run_startup_migrations()
    # 再注册核心/内置语言包并同步语言上下文（引擎自身不读磁盘，读取迁移后的文件）
    register_locales()

    register_adapters(driver, config_manager.nonebot_config.get('adapters', []))

    # 框架内置插件随源码分发，必须先于用户插件加载（保证 startup 钩子先注册先执行）
    nonebot.load_plugin('Core.Builtin.Plugins.Extensions')
    for builtin_plugin in (
        'Core.Builtin.Plugins.Collector',
        'Core.Builtin.Plugins.CustomCommands',
        'Core.Builtin.Plugins.Events',
        'Core.Builtin.Plugins.Token',
    ):
        nonebot.load_plugin(builtin_plugin)
    # 用户/市场插件登记在 Config/Plugins.toml（运行时状态，不写入 pyproject.toml）
    load_plugins(plugin_registry.enabled_modules())

    # 函数内延迟导入：Core.Web 聚合全部路由，部分模块顶层依赖插件托管包，
    # 必须等插件加载完成后再导入，避免 uninfo 等被抢先注册为普通模块
    from Core.Web.Managers import webui_manager

    webui_manager.mount(nonebot.get_app())

    signal.signal(signal.SIGTERM, exit_on_sigterm)
    nonebot.run()


if __name__ == '__main__':
    main()
