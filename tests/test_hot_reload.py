"""热重载测试：matcher 注销、模块缓存清理、语法预检与完整 reload 循环。"""

import asyncio
import sys
import types
from pathlib import Path

import pytest

from Core.Extension import Command, Extension, ExtensionState, extension_manager
from Core.Extension.Runtime.Loader import ExtensionLoader

# 单个内置命令的 NoneBot 优先级（Command.py 固定 priority=0）
_MATCHER_PRIORITY = 0

# 命令管理器（单例）：由 ExtensionManager 持有，测试统一经此访问
command_manager = extension_manager.command_manager


class _ReloadCommand(Command):
    name = 'greet'
    description = 'v1'

    async def handler(self) -> str:
        return 'hello v1'


# ===== CommandManager.cleanup_matchers =====


class TestCleanupMatchers:
    def test_reset_unregisters_existing_matchers(self):
        from nonebot.internal.matcher import matchers as nonebot_matchers

        command_manager.register_command(_ReloadCommand(), 'extension:Reload:greet')
        command_manager.build()
        matcher = command_manager._matchers[0]
        extension_manager.reset()
        assert matcher not in nonebot_matchers[_MATCHER_PRIORITY]
        assert command_manager._matchers == []

    def test_build_failure_cleans_partially_created_matchers(self, monkeypatch):
        from nonebot.internal.matcher import matchers as nonebot_matchers

        command_manager.register_command(_ReloadCommand(), 'extension:Reload:greet')
        created = []

        def fail_after_matcher(matcher, *args):
            created.append(matcher)
            raise RuntimeError('handler assignment failed')

        monkeypatch.setattr(command_manager, '_route', fail_after_matcher)
        with pytest.raises(RuntimeError, match='handler assignment failed'):
            command_manager.build()
        assert created
        assert all(matcher not in nonebot_matchers[_MATCHER_PRIORITY] for matcher in created)
        assert command_manager._matchers == []
        assert command_manager._built is False
        assert command_manager.get_command('extension:Reload:greet') is not None

    def test_command_dispatch_checks_owner_state(self):
        class Matcher:
            async def finish(self, message):
                return message

        extension = Extension(id='Reload')
        from Core.Extension import ExtensionMetadata, parse_manifest
        from Core.Extension.Runtime.Registries import ExtensionRecord

        manifest = parse_manifest("""
            [extension]
            id = "Reload"
            name = "Reload"
            version = "1.0.0"
            types = ["command"]
        """)
        extension._set_metadata(ExtensionMetadata(manifest))
        extension_manager._registries.extensions.register_record(
            'Reload', ExtensionRecord(manifest, Path(), False, True, instance=extension)
        )
        command = _ReloadCommand()
        command_id = 'extension:Reload:greet'
        command_manager.register_command(command, command_id, owner_id='Reload')
        dispatched = command_manager._route(Matcher(), command, command_id, command)
        for state in (ExtensionState.loaded, ExtensionState.failed, ExtensionState.blocked, ExtensionState.disabled):
            extension.state = state
            assert asyncio.run(dispatched()) is None
        extension.state = ExtensionState.enabled
        assert asyncio.run(dispatched()) == 'hello v1'

    def test_cleanup_removes_matchers_and_resets_state(self):
        from arclet.alconna import command_manager as alconna_manager
        from nonebot.internal.matcher import matchers as nonebot_matchers

        command_manager.register_command(_ReloadCommand(), 'extension:Reload:greet')
        command_manager.build()
        matcher = command_manager._matchers[0]
        assert matcher in nonebot_matchers[_MATCHER_PRIORITY]
        assert command_manager._built is True
        assert command_manager.get_command_nodes()

        command_manager.cleanup_matchers()

        assert matcher not in nonebot_matchers[_MATCHER_PRIORITY]
        assert command_manager._built is False
        assert command_manager._matchers == []
        assert command_manager.get_command_nodes() == {}
        # arclet 的命令登记一并清除：get_command 未找到时抛 ValueError
        with pytest.raises(ValueError):
            alconna_manager.get_command('greet')

    def test_cleanup_twice_is_noop(self):
        command_manager.register_command(_ReloadCommand(), 'extension:Reload:greet')
        command_manager.build()
        command_manager.cleanup_matchers()
        # 第二次清理：_matchers 已空，不抛错
        command_manager.cleanup_matchers()
        assert command_manager._built is False


# ===== Loader.purge_modules / check_syntax =====


@pytest.fixture(autouse=True)
def _protect_builtin_modules():
    """快照并恢复内置扩展模块身份，防止热重载后其他测试的模块引用不匹配。"""
    snapshot = {name: sys.modules[name] for name in sys.modules if name.startswith('Core.Builtin')}
    yield
    for name, module in snapshot.items():
        sys.modules[name] = module


class TestPurgeModules:
    def test_purge_removes_only_extension_modules(self):
        # 直接注册假扩展模块，模拟已导入的用户扩展（无需真实文件）
        fake_package = types.ModuleType('Extensions')
        fake_module = types.ModuleType('Extensions.Greet')
        sys.modules['Extensions'] = fake_package
        sys.modules['Extensions.Greet'] = fake_module

        loader = ExtensionLoader(
            extension_manager._registries, extension_manager.renderer_manager, extension_manager.command_manager
        )
        try:
            loader.purge_modules()
        finally:
            sys.modules.pop('Extensions', None)
            sys.modules.pop('Extensions.Greet', None)

        assert 'Extensions.Greet' not in sys.modules
        # 框架模块不受影响
        assert 'Core.Extension' in sys.modules
        assert 'Core.Extension.Runtime.Loader' in sys.modules


class TestCheckSyntax:
    def test_check_syntax_detects_bad_extension(self, tmp_path, monkeypatch):
        bad_dir = tmp_path / 'Extensions'
        bad_dir.mkdir()
        (bad_dir / 'Broken.py').write_text('def broken(:\n', encoding='Utf-8')
        (bad_dir / 'Good.py').write_text('x = 1\n', encoding='Utf-8')
        monkeypatch.setattr('Core.Extension.Runtime.Loader.EXTENSIONS_DIR', bad_dir)

        loader = ExtensionLoader(
            extension_manager._registries, extension_manager.renderer_manager, extension_manager.command_manager
        )
        broken = loader.check_syntax()

        assert len(broken) == 1
        assert 'Broken.py' in broken[0]


# ===== 完整 reload 循环（真实单文件扩展） =====

_GREET_V1 = '''\
"""v1"""
from Core.Extension import Command, Extension

extension = Extension(id="Greet", name="Greet", version="1.0.0", types=("command",))


@extension.register_command
class GreetCommand(Command):
    name = "greet"
    description = "v1 description"

    async def handler(self) -> str:
        return "hello v1"
'''

_GREET_V2 = '''\
"""v2"""
from Core.Extension import Command, Extension

extension = Extension(id="Greet", name="Greet", version="2.0.0", types=("command",))


@extension.register_command
class GreetCommand(Command):
    name = "greet"
    description = "v2 description"

    async def handler(self) -> str:
        return "hello v2"
'''


@pytest.fixture
def greet_extension_dir(tmp_path, monkeypatch):
    """构造隔离的临时扩展环境（内置目录重定向为空目录，避免热重载真实内置扩展）。"""
    extension_dir = tmp_path / 'Extensions'
    extension_dir.mkdir()
    builtin_dir = tmp_path / 'Builtin'
    (builtin_dir / 'Commands').mkdir(parents=True)
    (builtin_dir / 'Services').mkdir()
    config_root = tmp_path / 'Config'
    config_root.mkdir()
    data_root = tmp_path / 'Data'
    sys.path.insert(0, str(tmp_path))
    monkeypatch.setattr('Core.Extension.Runtime.Loader.EXTENSIONS_DIR', extension_dir)
    monkeypatch.setattr('Core.Extension.Runtime.Loader.BUILTIN_DIR', builtin_dir)
    monkeypatch.setattr('Core.Extension.Runtime.Loader.CONFIG_ROOT', config_root)
    monkeypatch.setattr('Core.Extension.Runtime.Loader.DATA_ROOT', data_root)
    yield extension_dir
    # 清理用户扩展模块与已构建 matcher（内置模块由 _protect_builtin_modules 恢复）
    for name in list(sys.modules):
        if name.startswith('Extensions.'):
            sys.modules.pop(name, None)
    command_manager.cleanup_matchers()
    sys.path.remove(str(tmp_path))


class TestReloadCycle:
    def test_reload_keeps_disabled_extension_and_its_dependents_blocked(self, greet_extension_dir, tmp_path, monkeypatch):
        (greet_extension_dir / 'Base.py').write_text(_GREET_V1.replace('Greet', 'Base'), encoding='Utf-8')
        dependent_dir = greet_extension_dir / 'Dependent'
        dependent_dir.mkdir()
        (dependent_dir / 'Extension.toml').write_text(
            """
[extension]
id = "Dependent"
name = "Dependent"
version = "1.0.0"
types = ["api"]

[dependencies]
extensions = ["Base"]
""",
            encoding='Utf-8',
        )
        (dependent_dir / '__init__.py').write_text(
            """
from Core.Extension import Extension

extension = Extension(id="Dependent", name="Dependent", version="1.0.0", types=("api",))
""",
            encoding='Utf-8',
        )
        from Core.Extension.Runtime import Dependencies

        config_file = tmp_path / 'Extensions.toml'
        monkeypatch.setattr(Dependencies, 'CONFIG_EXTENSIONS_FILE', config_file)
        config_file.write_text('[Base]\nenabled = false\n', encoding='Utf-8')
        result = asyncio.run(extension_manager.reload())

        assert result.success is True
        assert extension_manager.records['Base'].state is ExtensionState.disabled
        assert extension_manager.records['Dependent'].state is ExtensionState.blocked

    @pytest.mark.parametrize(
        ('source', 'stage'),
        [
            (_GREET_V2 + '\nraise RuntimeError("import failed")\n', 'load'),
            (_GREET_V2.replace('name = "greet"', 'name = "INVALID"'), 'build'),
            (_GREET_V2 + '\nasync def fail():\n    raise RuntimeError("start failed")\nextension.on_enable = fail\n', 'start'),
        ],
    )
    def test_reload_failure_restores_previous_code(self, greet_extension_dir, source, stage):
        (greet_extension_dir / 'Greet.py').write_text(_GREET_V1, encoding='Utf-8')
        extension_manager.load()
        command_manager.build()
        asyncio.run(extension_manager.start())
        (greet_extension_dir / 'Greet.py').write_text(source, encoding='Utf-8')

        result = asyncio.run(extension_manager.reload())

        assert result.success is False
        assert result.failed_stage == stage
        assert result.recovered is True
        assert extension_manager.registry['Greet'].metadata.version == '1.0.0'
        command = command_manager.get_command('extension:Greet:greet')
        assert command is not None
        assert asyncio.run(command.handler()) == 'hello v1'

    def test_reload_picks_up_code_changes(self, greet_extension_dir):
        from nonebot.internal.matcher import matchers as nonebot_matchers

        (greet_extension_dir / 'Greet.py').write_text(_GREET_V1, encoding='Utf-8')

        extension_manager.load()
        command_manager.build()
        asyncio.run(extension_manager.start())
        assert extension_manager.registry['Greet'].metadata.version == '1.0.0'
        greet_command = command_manager.get_command('extension:Greet:greet')
        assert greet_command is not None
        assert greet_command.description == 'v1 description'
        old_matcher = command_manager._matchers[0]
        registry_count = len(nonebot_matchers[_MATCHER_PRIORITY])

        # 修改扩展代码并热重载
        (greet_extension_dir / 'Greet.py').write_text(_GREET_V2, encoding='Utf-8')
        asyncio.run(extension_manager.reload())

        # 新代码生效：版本、命令描述、处理器输出均更新
        assert extension_manager.registry['Greet'].metadata.version == '2.0.0'
        command = command_manager.get_command('extension:Greet:greet')
        assert command is not None
        assert command.description == 'v2 description'
        assert asyncio.run(command.handler()) == 'hello v2'
        # matcher 已替换为新的类对象，且注册表数量无净增长（无泄漏）
        new_matcher = command_manager._matchers[0]
        assert new_matcher is not old_matcher
        assert old_matcher not in nonebot_matchers[_MATCHER_PRIORITY]
        assert new_matcher in nonebot_matchers[_MATCHER_PRIORITY]
        assert len(nonebot_matchers[_MATCHER_PRIORITY]) == registry_count

    def test_reload_aborts_on_syntax_error_keeping_old_state(self, greet_extension_dir):
        from nonebot.internal.matcher import matchers as nonebot_matchers

        (greet_extension_dir / 'Greet.py').write_text(_GREET_V1, encoding='Utf-8')
        extension_manager.load()
        command_manager.build()
        asyncio.run(extension_manager.start())
        old_extension = extension_manager.registry['Greet']
        old_matcher = command_manager._matchers[0]

        # 写入语法错误的代码
        (greet_extension_dir / 'Greet.py').write_text('def broken(:\n', encoding='Utf-8')
        result = asyncio.run(extension_manager.reload())

        # 语法预检失败早退：返回结构化结果且旧状态完整保留
        assert result.success is False
        assert result.failed_stage == 'syntax'
        assert result.recovered is True
        assert extension_manager.registry['Greet'] is old_extension
        greet_command = command_manager.get_command('extension:Greet:greet')
        assert greet_command is not None
        assert greet_command.description == 'v1 description'
        assert old_matcher in nonebot_matchers[_MATCHER_PRIORITY]
        assert command_manager._built is True


# ===== 服务类型扩展重载 =====

_SERVICE_V1 = """\
from Core.Extension import Extension, Service

extension = Extension(id="Svc", name="Svc", version="1.0.0", types=("api",))


@extension.register_service
class GreetService(Service):
    name = "greet"

    def __init__(self) -> None:
        self.disabled = False

    async def on_disable(self) -> None:
        self.disabled = True

    def say(self) -> str:
        return "hello v1"
"""

_SERVICE_V2 = """\
from Core.Extension import Extension, Service

extension = Extension(id="Svc", name="Svc", version="2.0.0", types=("api",))


@extension.register_service
class GreetService(Service):
    name = "greet"

    def __init__(self) -> None:
        self.disabled = False

    async def on_disable(self) -> None:
        self.disabled = True

    def say(self) -> str:
        return "hello v2"
"""


class TestReloadServices:
    def test_reload_replaces_service_instances(self, greet_extension_dir):
        (greet_extension_dir / 'Svc.py').write_text(_SERVICE_V1, encoding='Utf-8')

        extension_manager.load()
        command_manager.build()
        asyncio.run(extension_manager.start())
        old_extension = extension_manager.registry['Svc']
        old_service = extension_manager.get_service('greet')
        assert old_service is not None
        assert old_service.say() == 'hello v1'  # pyright: ignore[reportAttributeAccessIssue]

        (greet_extension_dir / 'Svc.py').write_text(_SERVICE_V2, encoding='Utf-8')
        asyncio.run(extension_manager.reload())

        new_service = extension_manager.get_service('greet')
        assert new_service is not None
        assert new_service is not old_service
        assert new_service.say() == 'hello v2'  # pyright: ignore[reportAttributeAccessIssue]
        assert old_service.disabled is True  # pyright: ignore[reportAttributeAccessIssue]  # 旧服务已完成 on_disable
        assert extension_manager.registry['Svc'] is not old_extension
        assert extension_manager.registry['Svc'].metadata.version == '2.0.0'


# ===== 渲染器类型扩展重载（目录式） =====

_RENDERER_TOML = """\
[manifest]
schema_version = 1

[extension]
id = "Rend"
name = "Rend"
version = "1.0.0"
types = ["renderer"]

[renderer]
name = "test_renderer"
"""

_RENDERER_CODE = """\
from Core.Extension import Extension
from Core.Extension.Renderer import BaseRenderer

extension = Extension(id="Rend", name="Rend", version="1.0.0", types=("renderer",))


@extension.register_renderer
class TestRenderer(BaseRenderer):
    name = "test_renderer"
"""


class TestReloadRenderers:
    def test_reload_replaces_renderer_instances(self, greet_extension_dir, monkeypatch):
        from Core.Config import config

        monkeypatch.setattr(config.image, 'mode', True)
        monkeypatch.setattr(config.image, 'renderer', 'test_renderer')
        render_dir = greet_extension_dir / 'Rend'
        render_dir.mkdir()
        (render_dir / 'Extension.toml').write_text(_RENDERER_TOML, encoding='Utf-8')
        (render_dir / '__init__.py').write_text(_RENDERER_CODE, encoding='Utf-8')

        extension_manager.load()
        command_manager.build()
        asyncio.run(extension_manager.start())
        old_renderer = extension_manager.renderers['test_renderer']
        old_extension = extension_manager.registry['Rend']

        (render_dir / 'Extension.toml').write_text(_RENDERER_TOML.replace('1.0.0', '2.0.0'), encoding='Utf-8')
        (render_dir / '__init__.py').write_text(_RENDERER_CODE.replace('1.0.0', '2.0.0'), encoding='Utf-8')
        asyncio.run(extension_manager.reload())

        new_renderer = extension_manager.renderers['test_renderer']
        assert new_renderer is not old_renderer
        assert extension_manager.registry['Rend'] is not old_extension
        assert extension_manager.registry['Rend'].metadata.version == '2.0.0'


# ===== 无代码扩展包重载（template + resources） =====

_TEMPLATE_TOML_V1 = """\
[manifest]
schema_version = 1

[extension]
id = "Tpl"
name = "Tpl"
version = "1.0.0"
types = ["template"]

[template]
entry = "Templates"
support_renders = ["*"]

[template.config_schema.title]
type = "string"
default = "v1"
"""

_TEMPLATE_TOML_V2 = _TEMPLATE_TOML_V1.replace('1.0.0', '2.0.0')

_RESOURCES_TOML = """\
[manifest]
schema_version = 1

[extension]
id = "Res"
name = "Res"
version = "1.0.0"
types = ["resources"]

[resources]
root = "Resources"
"""


class TestReloadNoCodePackages:
    def test_reload_template_package_keeps_config(self, greet_extension_dir):
        tpl_dir = greet_extension_dir / 'Tpl'
        (tpl_dir / 'Templates').mkdir(parents=True)
        (tpl_dir / 'Extension.toml').write_text(_TEMPLATE_TOML_V1, encoding='Utf-8')

        extension_manager.load()
        command_manager.build()
        asyncio.run(extension_manager.start())
        old_registration = extension_manager.templates['Tpl']
        assert extension_manager.no_code_info['Tpl']['version'] == '1.0.0'
        assert old_registration.config_store.value.title == 'v1'

        (tpl_dir / 'Extension.toml').write_text(_TEMPLATE_TOML_V2, encoding='Utf-8')
        asyncio.run(extension_manager.reload())

        new_registration = extension_manager.templates['Tpl']
        assert new_registration is not old_registration
        assert extension_manager.no_code_info['Tpl']['version'] == '2.0.0'
        # 配置持久化在磁盘，重载不丢失
        assert new_registration.config_store.value.title == 'v1'

    def test_reload_resources_package(self, greet_extension_dir):
        res_dir = greet_extension_dir / 'Res'
        (res_dir / 'Resources').mkdir(parents=True)
        (res_dir / 'Extension.toml').write_text(_RESOURCES_TOML, encoding='Utf-8')

        extension_manager.load()
        command_manager.build()
        asyncio.run(extension_manager.start())
        assert extension_manager.resources['Res'] == res_dir / 'Resources'

        (res_dir / 'Extension.toml').write_text(_RESOURCES_TOML.replace('1.0.0', '2.0.0'), encoding='Utf-8')
        asyncio.run(extension_manager.reload())

        assert extension_manager.resources['Res'] == res_dir / 'Resources'
        assert extension_manager.no_code_info['Res']['version'] == '2.0.0'
