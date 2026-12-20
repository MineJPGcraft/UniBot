"""测试全局配置：初始化 NoneBot 并准备扩展系统测试环境。"""

import sys
from pathlib import Path

import pytest

# 确保 UniBot 根目录在 sys.path 中，使 `from Core...` 可导入
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import nonebot  # noqa: E402

# 必须在任何 Core 模块导入前初始化（Config.py 顶层调用 get_plugin_config）
nonebot.init()

# 注册语言包：内置插件在模块导入期即用 i18n_deferred 注册延迟名，须在任何测试模块导入前完成
from Core.I18n import register_all as _register_locales  # noqa: E402

_register_locales()


@pytest.fixture(scope='session', autouse=True)
def _init_nonebot():
    """所有测试开始前初始化 NoneBot。"""
    nonebot.init()


@pytest.fixture(autouse=True)
def _isolate_extension_manager(tmp_path, monkeypatch):
    """每个测试前清空扩展管理器状态，避免测试间相互污染。"""
    from Core import Constants
    from Core.Extension import extension_manager

    monkeypatch.setattr(Constants, 'CUSTOM_COMMANDS_CONFIG_PATH', tmp_path / 'CustomCommands.toml')
    monkeypatch.setattr(Constants, 'CONFIG_EXTENSIONS_FILE', tmp_path / 'Extensions.toml')
    monkeypatch.setattr(Constants, 'COMMANDS_CONFIG_PATH', tmp_path / 'Commands.toml')
    extension_manager.reset()
    yield
    extension_manager.reset()
