"""
配置相关的 FastAPI 路由。

负责 `Config.toml`、`.env`、`pyproject.toml`（NoneBot 适配器/插件）的读写接口。
"""

import asyncio
from copy import deepcopy

from fastapi import APIRouter, Depends, Request

from Core.Config import CONFIG_TOML_PATH, Config, config, reload_config, validate_config_content
from Core.Constants import BUILTIN_PLUGIN_PREFIX, TaskKind, UserRole
from Core.Extension.Runtime.Dependencies import apply_main_dependency_changes
from Core.Files import atomic_write
from Core.I18n import register_all
from Core.Managers import config_manager, plugin_registry, task_center
from Core.Managers.TaskCenter import TaskContext

from ...Body import parse_json_object
from ...Locale import text
from ...Schemas import (
    InstallAdapterRequest,
    MessagesPatchRequest,
    NoneBotItemRequest,
    RawConfigPatchRequest,
    UninstallAdapterRequest,
)
from ..Auth import get_current_user, require_role
from .Adapters import ADAPTER_CATALOG, PROTECTED_ADAPTER_MODULES
from .CustomCommands import router as custom_commands_router
from .Driver import compute_redundant_drivers, driver_packages, format_driver, merge_driver, shrink_driver
from .GroupServers import router as group_servers_router
from .Helpers import deep_merge, sanitize_none
from .Messages import build_message_tree, save_overrides
from .Schema import build_config_groups, build_config_schema, build_env_groups, build_env_schema

router = APIRouter(prefix='/api/config', tags=['Config'])
router.include_router(group_servers_router)
router.include_router(custom_commands_router)


async def run_adapter_install_task(context: TaskContext, adapter: dict, name: str) -> str:
    """任务体：登记适配器 + 合并 DRIVER 配置，并用 uv 安装适配器包与驱动底层包。"""
    context.set_message('task_center.msg_installing_adapter', name=name)
    config_manager.add_adapter(adapter['name'], adapter['module_name'])

    packages = [adapter['package']]
    if adapter.get('drivers'):
        new_driver, added_drivers = merge_driver(adapter['drivers'])
        if added_drivers:
            packages.extend(driver_packages(added_drivers))
            context.log(f'DRIVER updated to {new_driver} (added: {format_driver(added_drivers)})')

    context.set_message('task_center.msg_syncing_dependencies')
    await apply_main_dependency_changes(packages, [], context.log)
    # 适配器加载需要重启：前端据此询问用户是否立即重启
    context.set_result(restart_required=True)
    return 'task_center.msg_adapter_installed'


async def run_adapter_uninstall_task(context: TaskContext, adapter: dict, name: str) -> str:
    """任务体：移除适配器登记与依赖包，并收缩 DRIVER 配置。"""
    context.set_message('task_center.msg_uninstalling_adapter', name=name)
    config_manager.remove_adapter(adapter['module_name'])

    redundant = compute_redundant_drivers(adapter['module_name'])
    if redundant:
        new_driver, removed_drivers = shrink_driver(redundant)
        if removed_drivers:
            context.log(f'DRIVER updated to {new_driver} (removed: {format_driver(removed_drivers)})')

    context.set_message('task_center.msg_syncing_dependencies')
    await apply_main_dependency_changes([], [adapter['package']], context.log)
    context.set_result(restart_required=True)
    return 'task_center.msg_adapter_uninstalled'


# tomlkit 不支持 None 值，写盘前替换为空字符串
# NoneBot 内置配置字段（port/superusers/command_start）在 .env 中管理，不写入 Config.toml
# （超级用户由 Config.toml 的 bot_superusers 单独维护，可正常写入）
_TOML_SKIP_KEYS = ('port', 'superusers', 'command_start')


def _localized_adapter(adapter: dict) -> dict:
    """返回注入了请求语言译名的适配器目录条目副本（注册等逻辑仍使用原始数据）。"""
    adapter_slug = adapter['id'].replace('-', '_').replace(' ', '_').lower()
    return {
        **adapter,
        'name': text(f'adapters.catalog.{adapter_slug}_name'),
        'description': text(f'adapters.catalog.{adapter_slug}_description'),
    }


def _apply_language_change(previous_language: str) -> str | None:
    """
    机器人消息语言变更后重载消息包（与 WebUI 界面语言无关）。
    新语言包缺失时回退旧语言（含写回磁盘），返回错误提示；无需处理返回 None。
    """
    if config.language == previous_language:
        return None
    try:
        register_all()
    except FileNotFoundError as error:
        config.language = previous_language
        config_manager.update_config({'language': previous_language})
        return str(error)
    return None


@router.get('', summary='获取配置')
async def get_config(current_user: dict = Depends(get_current_user)):
    """获取完整配置。"""
    return {
        'code': 0,
        'data': config.model_dump(),
        'message': 'ok',
    }


@router.get('/schema', summary='获取配置 Schema')
async def get_config_schema(current_user: dict = Depends(get_current_user)):
    """获取配置的 JSON Schema，供前端动态渲染表单。"""
    return {
        'code': 0,
        'data': {
            'schema': build_config_schema(),
            'groups': build_config_groups(),
        },
        'message': 'ok',
    }


@router.patch('', summary='更新配置')
async def patch_config(request: Request, current_user: dict = Depends(require_role(UserRole.admin))):
    """部分更新配置，深合并后写回 Config.toml 并热更新。"""
    patch_data = await parse_json_object(request)
    previous_language = config.language

    merged_data = deep_merge(config.model_dump(), patch_data)
    toml_output = deepcopy(merged_data)
    for key in _TOML_SKIP_KEYS:
        toml_output.pop(key, None)

    # 先经模型校验再写盘：非法配置直接返回错误，避免非法内容落盘后与内存配置不一致
    try:
        updated_config = Config.model_validate(merged_data)
    except Exception as error:
        return {'code': 1, 'data': None, 'message': text('config.validate.failed', error=error)}

    try:
        config_manager.update_config(sanitize_none(toml_output))
    except Exception as error:
        return {'code': 1, 'data': None, 'message': text('config.write.failed', error=error)}

    # 热更新内存中的配置对象（嵌套配置保持为 Pydantic 子模型而非 dict）
    for field_name in Config.model_fields:
        setattr(config, field_name, getattr(updated_config, field_name))

    if error_message := _apply_language_change(previous_language):
        return {'code': 1, 'data': None, 'message': error_message}
    return {'code': 0, 'data': None, 'message': 'ok'}


# ===== Messages.toml 消息文本 =====


@router.get('/messages', summary='获取消息文本分组树')
async def get_messages(language: str | None = None, current_user: dict = Depends(get_current_user)):
    """获取某语言的消息分组树（默认/生效值、占位符、是否已修改）。"""
    return {
        'code': 0,
        'data': build_message_tree(language),
        'message': 'ok',
    }


@router.patch('/messages', summary='保存消息文本覆盖层')
async def patch_messages(body: MessagesPatchRequest, current_user: dict = Depends(require_role(UserRole.admin))):
    """保存用户改动到覆盖层（仅存改动键）并热更新。"""
    try:
        count = save_overrides(body.language, body.overrides)
    except Exception as error:
        return {'code': 1, 'data': None, 'message': text('config.messages.write_failed', error=error)}
    return {'code': 0, 'data': {'modified_count': count}, 'message': text('config.messages.saved')}


# ===== .env 环境变量配置 =====


@router.get('/env', summary='获取环境变量配置')
async def get_env_config(current_user: dict = Depends(get_current_user)):
    """获取 .env 中的配置项。"""
    return {
        'code': 0,
        'data': {
            'values': config_manager.read_env(),
            'schema': build_env_schema(),
            'groups': build_env_groups(),
        },
        'message': 'ok',
    }


@router.patch('/env', summary='更新环境变量配置')
async def patch_env_config(request: Request, current_user: dict = Depends(require_role(UserRole.admin))):
    """部分更新 .env 配置，写回文件（需重启生效）。"""
    patch_data = await parse_json_object(request)
    config_manager.update_env(patch_data)
    return {'code': 0, 'data': None, 'message': text('config.ok.restart_required')}


# ===== 原始文件直接编辑 =====


def _read_raw_files() -> dict:
    """读取 Config.toml 与 .env 原始文本（同步阻塞 IO，调用方放入线程执行）。"""
    return {
        'config_toml': CONFIG_TOML_PATH.read_text('Utf-8'),
        'env': config_manager.env_path.read_text('Utf-8'),
    }


def _save_raw_config_toml(content: str) -> None:
    """写入 Config.toml 并热更新内存配置（同步阻塞 IO，调用方放入线程执行）。"""
    atomic_write(CONFIG_TOML_PATH, content)
    reload_config()


@router.get('/raw', summary='获取原始配置文件内容')
async def get_raw_config(current_user: dict = Depends(get_current_user)):
    """获取 Config.toml 与 .env 的原始文本内容。"""
    return {'code': 0, 'data': await asyncio.to_thread(_read_raw_files), 'message': 'ok'}


@router.patch('/raw', summary='保存原始配置文件内容')
async def patch_raw_config(body: RawConfigPatchRequest, current_user: dict = Depends(require_role(UserRole.admin))):
    """以原始文本方式保存 Config.toml / .env（.env 改动需重启生效）。"""
    hints = []
    previous_language = config.language
    if body.config_toml is not None:
        if error_message := validate_config_content(body.config_toml):
            return {'code': 1, 'data': None, 'message': error_message}
        await asyncio.to_thread(_save_raw_config_toml, body.config_toml)
        if error_message := _apply_language_change(previous_language):
            return {'code': 1, 'data': None, 'message': error_message}
        hints.append(text('config.hint.config_toml_reloaded'))

    if body.env is not None:
        config_manager.write_env_raw(body.env)
        hints.append(text('config.hint.env_saved'))

    if not hints:
        return {'code': 1, 'data': None, 'message': text('config.nothing.to_save')}
    return {'code': 0, 'data': None, 'message': text('config.hint.separator').join(hints)}


# ===== pyproject.toml NoneBot 插件/适配器管理 =====


@router.get('/nonebot', summary='获取 NoneBot 插件与适配器列表')
async def get_nonebot_config(current_user: dict = Depends(get_current_user)):
    """获取 pyproject.toml 中的 NoneBot 适配器和插件配置。"""
    project_data = config_manager.read_pyproject()
    nonebot_section = project_data.get('tool', {}).get('nonebot', {})
    adapters = [
        {**adapter, 'removable': adapter.get('module_name') not in PROTECTED_ADAPTER_MODULES}
        for adapter in nonebot_section.get('adapters', [])
        if isinstance(adapter, dict)
    ]
    registered_modules = {adapter.get('module_name') for adapter in adapters}
    installed_packages = config_manager.get_dependency_packages()
    catalog = [
        {
            **_localized_adapter(adapter),
            'registered': adapter['module_name'] in registered_modules,
            'installed': adapter['package'] in installed_packages,
            'removable': adapter['module_name'] not in PROTECTED_ADAPTER_MODULES,
        }
        for adapter in ADAPTER_CATALOG
    ]
    return {
        'code': 0,
        'data': {
            'adapters': adapters,
            'plugins': plugin_registry.list_plugins(),
            'adapter_catalog': catalog,
        },
        'message': 'ok',
    }


@router.post('/nonebot/adapters/install', summary='安装并注册适配器')
async def install_adapter(body: InstallAdapterRequest, current_user: dict = Depends(require_role(UserRole.admin))):
    """提交适配器安装任务（登记适配器 + uv add 适配器包与所需驱动依赖）。

    依赖安装与 `.env` 的 DRIVER 维护都在任务中心执行，接口立即返回任务快照，
    进度与日志在 WebUI 右上角「任务中心」查看。
    """
    adapter = next((item for item in ADAPTER_CATALOG if item['id'] == body.adapter_id), None)
    if adapter is None:
        return {'code': 1, 'data': None, 'message': text('config.adapter.not_found')}
    localized = _localized_adapter(adapter)
    task = task_center.submit(
        TaskKind.adapter_install,
        lambda context: run_adapter_install_task(context, adapter, localized['name']),
        title_params={'name': localized['name']},
    )
    return {'code': 0, 'data': task, 'message': text('task_center.submitted')}


@router.post('/nonebot/adapters', summary='添加适配器')
async def add_adapter(body: NoneBotItemRequest, current_user: dict = Depends(require_role(UserRole.admin))):
    """向 pyproject.toml 添加适配器。"""
    if config_manager.add_adapter(body.name, body.module_name):
        return {'code': 0, 'data': None, 'message': text('config.ok.restart_required')}
    return {'code': 1, 'data': None, 'message': text('config.adapter.already_exists')}


@router.delete('/nonebot/adapters', summary='移除适配器注册')
async def remove_adapter(body: NoneBotItemRequest, current_user: dict = Depends(require_role(UserRole.admin))):
    """从 pyproject.toml 移除适配器注册（不删除依赖包）。"""
    if body.module_name in PROTECTED_ADAPTER_MODULES:
        return {'code': 1, 'data': None, 'message': text('config.adapter.protected')}
    config_manager.remove_adapter(body.module_name)
    return {'code': 0, 'data': None, 'message': text('config.adapter.disabled')}


@router.delete('/nonebot/adapters/uninstall', summary='彻底卸载适配器')
async def uninstall_adapter(body: UninstallAdapterRequest, current_user: dict = Depends(require_role(UserRole.admin))):
    """提交适配器卸载任务（移除登记 + uv remove 依赖包 + 收缩 DRIVER）。"""
    if body.module_name in PROTECTED_ADAPTER_MODULES:
        return {'code': 1, 'data': None, 'message': text('config.adapter.protected')}
    adapter = next(
        (item for item in ADAPTER_CATALOG if item['module_name'] == body.module_name),
        None,
    )
    if adapter is None:
        return {'code': 1, 'data': None, 'message': text('config.adapter.uninstall_not_found')}
    task = task_center.submit(
        TaskKind.adapter_uninstall,
        lambda context: run_adapter_uninstall_task(context, adapter, body.name or body.module_name),
        title_params={'name': body.name or body.module_name},
    )
    return {'code': 0, 'data': task, 'message': text('task_center.submitted')}


@router.post('/nonebot/plugins', summary='添加插件')
async def add_plugin(body: NoneBotItemRequest, current_user: dict = Depends(require_role(UserRole.admin))):
    """向 Config/Plugins.toml 登记插件。"""
    if plugin_registry.add(body.module_name):
        return {'code': 0, 'data': None, 'message': text('config.ok.restart_required')}
    return {'code': 1, 'data': None, 'message': text('config.plugin.already_exists')}


@router.delete('/nonebot/plugins', summary='移除插件')
async def remove_plugin(body: NoneBotItemRequest, current_user: dict = Depends(require_role(UserRole.admin))):
    """从 Config/Plugins.toml 移除插件登记。"""
    if body.module_name.startswith(BUILTIN_PLUGIN_PREFIX):
        return {'code': 1, 'data': None, 'message': text('config.plugin.builtin_protected')}
    plugin_registry.remove(body.module_name)
    return {'code': 0, 'data': None, 'message': text('config.ok.restart_required')}
