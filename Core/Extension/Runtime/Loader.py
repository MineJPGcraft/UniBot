"""扩展发现、依赖拓扑排序与导入加载。"""

from __future__ import annotations

import ast
import importlib
import shutil
import sys
from pathlib import Path

from Core.Config import config
from Core.Constants import EXTENSIONS_DIR, MANIFEST_FILE
from Core.I18n import register_extension_locales, unregister_extension_locales
from Core.Logging import exception_logger, logger

from ..Command import BUILTIN_PREFIX
from ..Errors import (
    CompatibilityError,
    DependencyError,
    LoadError,
    ManifestError,
)
from ..Extension import (
    Extension,
    ExtensionMetadata,
    ExtensionState,
)
from ..Manifest import (
    _CODE_TYPES,
    _NO_CODE_TYPES,
    ExtensionManifest,
    ExtensionType,
    manifest_from_attributes,
    parse_manifest,
    validate_unibot_constraint,
)
from ..Renderer import TemplateRegistration
from ..Storage import (
    ExtensionConfigStore,
    ExtensionDataStore,
)
from ..TemplateConfig import build_template_config_model
from .Dependencies import is_extension_enabled, load_enabled_config
from .Managers.Command import CommandManager
from .Managers.Renderer import RendererManager
from .Registries import ExtensionRecord, ExtensionRegistries

# 内置内容目录（框架包内随代码分发）：Core/Builtin/Commands|Services
BUILTIN_DIR = Path(__file__).parent.parent.parent / 'Builtin'
CONFIG_ROOT = Path('Config') / 'Extensions'
DATA_ROOT = Path('Data') / 'Exs'


class ExtensionLoader:
    """扫描、校验、排序并加载扩展。"""

    def __init__(
        self,
        registries: ExtensionRegistries,
        renderer_manager: RendererManager,
        command_manager: CommandManager,
    ) -> None:
        # 注册容器与渲染/命令管理器按引用共享（由 ExtensionManager 创建并持有）
        self._registries = registries
        self._renderer_manager = renderer_manager
        self._command_manager = command_manager
        # 已加载的扩展实例（按拓扑顺序）
        self.extensions: list[Extension] = []
        self.load_order: list[str] = []
        self.failures: dict[str, str] = {}
        # 已登记的内置命令类，用于判定扩展是否覆盖内置命令
        self._builtin_command_classes: set[type] = set()
        # 启停配置缓存（load 开头重置，避免重复读文件）
        self._enabled_config: dict | None = None

    def reset(self) -> None:
        """清空发现与加载状态（配合 ExtensionManager.reset 使用）。"""
        self._registries.extensions.clear()
        self.extensions.clear()
        self.load_order.clear()
        self.failures.clear()
        self._builtin_command_classes.clear()
        self._enabled_config = None

    def check_syntax(self) -> list[str]:
        """对所有扩展源码做语法预检，返回语法错误的文件路径列表（空表示全部通过）。"""
        broken: list[str] = []
        targets: list[Path] = []
        for subpackage in ('Commands', 'Services'):
            targets.extend((BUILTIN_DIR / subpackage).rglob('*.py'))
        if EXTENSIONS_DIR.exists():
            targets.extend(EXTENSIONS_DIR.rglob('*.py'))
        for file in targets:
            if file.name.startswith(('.', '_')):
                continue
            try:
                ast.parse(file.read_text('Utf-8'))
            except (OSError, SyntaxError, UnicodeDecodeError) as error:
                broken.append(f'{file}: {error}')
        return broken

    def purge_modules(self) -> None:
        """
        清理扩展模块的 sys.modules 与字节码缓存（热重载前调用）。

        删除用户扩展（`Extensions.` 前缀）与内置扩展（`Core.Builtin.` 前缀）
        的模块条目；同时删除扩展目录下的 `__pycache__`，避免 Python 在源码等长同秒修改时
        复用陈旧 pyc 导致新代码不生效。已注册的扩展语言包一并注销，避免残留旧文案。
        """
        self._unregister_extension_locales()
        targets = [
            name
            for name in sys.modules
            if name.startswith('Extensions.') or name == 'Core.Builtin' or name.startswith('Core.Builtin.')
        ]
        for name in targets:
            sys.modules.pop(name, None)
        for root in (BUILTIN_DIR, EXTENSIONS_DIR):
            if not root.exists():
                continue
            for pycache in root.rglob('__pycache__'):
                shutil.rmtree(pycache, ignore_errors=True)

    def load(self) -> list[Extension]:
        """执行完整加载流程：发现 -> 校验 -> 拓扑排序 -> 导入 -> 声明 -> on_load。"""
        self.reset()
        self._discover()
        self._validate_all()
        order = self._topological_sort()
        self.load_order = order
        self._import_and_load(order)
        self._commit_provided_commands()
        # 扩展目录在加载期不写依赖声明：安装/卸载扩展时由任务中心统一走 uv 同步，
        # 此处仅聚合当前声明（避免加载流程内触发耗时命令阻塞启动）
        return self.extensions

    def _commit_provided_commands(self) -> None:
        """静态命令全部登记后，按扩展归属提交动态生成的命令。"""
        for extension in self.extensions:
            if not extension.command_providers:
                continue
            try:
                with self._registries.transaction():
                    for provider in extension.command_providers:
                        for command_id, command in provider(self._command_manager.get_command_nodes):
                            self._command_manager.register_command(command, command_id, owner_id=extension.id)
            except Exception as error:
                extension.mark_failed(f'动态指令登记失败：{error}')

    # ===== 发现 =====
    def _discover(self) -> None:
        """分别扫描内置扩展子目录与用户扩展目录，解析清单。"""
        for subpackage in ('Commands', 'Services'):
            self._scan_directory(BUILTIN_DIR / subpackage, builtin=True)
        if EXTENSIONS_DIR.exists():
            self._scan_directory(EXTENSIONS_DIR, builtin=False)
            return
        logger.info('User extensions directory not found, skipping user extension discovery.')

    def _scan_directory(self, directory: Path, builtin: bool) -> None:
        """扫描目录下的单文件扩展与扩展目录并解析清单。"""
        for entry in directory.iterdir():
            if entry.name.startswith('.') or entry.name.startswith('_'):
                continue
            if entry.is_dir():
                self._discover_directory(entry)
            elif entry.suffix == '.py':
                self._discover_single_file(entry, builtin=builtin)

    def _discover_directory(self, directory: Path) -> None:
        """发现多文件扩展目录：读取 Extension.toml 并校验 id 与目录名一致。"""
        manifest_path = directory / MANIFEST_FILE
        if not manifest_path.exists():
            logger.warning(f'Extension directory {directory.name} is missing {MANIFEST_FILE}, skipped.')
            return
        try:
            manifest = parse_manifest(manifest_path.read_text('Utf-8'))
        except ManifestError as error:
            self.failures[directory.name] = str(error)
            logger.error(f'Failed to parse manifest of extension {directory.name}: {error}, skipped.')
            return
        extension_id = manifest.extension.id
        # 校验 id 与目录名完全一致（含大小写）
        if extension_id != directory.name:
            logger.error(f'Extension id {extension_id} does not match directory name {directory.name}, skipped.')
            return
        enabled = self._read_enabled(directory.name)
        self._registries.extensions.register_record(extension_id, ExtensionRecord(
            manifest=manifest,
            directory=directory,
            single_file=False,
            enabled=enabled,
        ))
        logger.debug(f'Discovered extension {extension_id} v{manifest.extension.version}.')

    def _discover_single_file(self, file: Path, builtin: bool = False) -> None:
        """
        发现单文件扩展：导入模块读取类属性构建清单，校验 id 与文件名一致。

        内置扩展分布在 `Builtin/` 下的固定子目录（Commands/Services），
        模块 id 以子包名作前缀（如 `Commands.Bot`）；用户扩展位于 `Extensions/` 根目录，模块 id 即文件名。
        """
        extension_id = file.stem
        module_path = f'Extensions.{extension_id}'
        if builtin:
            module_path = f'Core.Builtin.{file.parent.name}.{extension_id}'
        try:
            extension = self._import_single_file(module_path, extension_id)
        except Exception as error:
            self.failures[extension_id] = str(error)
            logger.error(f'Failed to import single-file extension {extension_id}: {error}, skipped.')
            return
        try:
            manifest = manifest_from_attributes(extension)
        except ManifestError as error:
            self.failures[extension_id] = str(error)
            logger.error(f'Metadata validation failed for single-file extension {extension_id}: {error}, skipped.')
            return
        if manifest.extension.id != extension_id:
            logger.error(
                f'Single-file extension id {manifest.extension.id} does not match file name {extension_id}, skipped.'
            )
            return
        enabled = self._read_enabled(extension_id)
        self._registries.extensions.register_record(extension_id, ExtensionRecord(
            manifest=manifest,
            directory=file.parent,
            single_file=True,
            enabled=enabled,
            builtin=builtin,
            module_path=module_path,
        ))
        logger.debug(f'Discovered single-file extension {extension_id} v{manifest.extension.version}.')

    def _read_enabled(self, extension_id: str) -> bool:
        """读取 Config/Extensions.toml 中扩展的启停标志，缺失时默认启用。"""
        # 缓存解析结果，发现阶段多次调用时只读一次文件
        if self._enabled_config is None:
            self._enabled_config = load_enabled_config()
        return is_extension_enabled(self._enabled_config, extension_id)

    # ===== 校验 =====

    def _validate_all(self) -> None:
        """校验发现的扩展：版本兼容性、Python 依赖、入口模块命名。"""
        for extension_id, info in self._registries.extensions.records.items():
            manifest = info.manifest
            try:
                self._validate_compatibility(extension_id, manifest)
                # 纯无代码扩展包没有 __init__.py 入口，跳过入口模块校验
                if not info.single_file and self._has_code_part(manifest):
                    self._validate_entry_module(extension_id, info.directory)
            except (CompatibilityError, ManifestError) as error:
                # 单个扩展校验失败不阻断整体加载：标记为 blocked 并跳过导入
                info.blocked_reason = str(error)
                self._register_display(extension_id, info, ExtensionState.blocked, str(error))
                logger.error(f'Extension {extension_id} validation failed, loading blocked: {error}')
                continue

    @staticmethod
    def _has_no_code_part(manifest: ExtensionManifest) -> bool:
        """清单是否声明了无代码类型（template/resources）。"""
        return bool(_NO_CODE_TYPES & set(manifest.extension.types))

    @staticmethod
    def _has_code_part(manifest: ExtensionManifest) -> bool:
        """清单是否声明了代码能力（api/command/renderer）。"""
        return bool(_CODE_TYPES & set(manifest.extension.types))

    def _validate_compatibility(self, extension_id: str, manifest) -> None:
        """校验扩展与当前 UniBot 版本的兼容性。"""
        validate_unibot_constraint(extension_id, manifest.compatibility.unibot)

    @staticmethod
    def _validate_entry_module(extension_id: str, directory: Path) -> None:
        """校验多文件扩展目录存在 __init__.py 入口。"""
        entry_module = directory / '__init__.py'
        if not entry_module.exists():
            raise ManifestError(f'Extension {extension_id} is missing the entry module __init__.py!')

    # ===== 拓扑排序 =====

    def _topological_sort(self) -> list[str]:
        """
        建立依赖图并进行拓扑排序，检测缺失依赖与循环依赖。

        内置扩展（`builtin: 前缀声明`）优先于用户扩展排序，确保覆盖命令所需的
        内置命令类先被登记，用户扩展随后才能判定并取代内置命令。
        与校验阶段一致：依赖图错误（缺失/循环依赖）只隔离到涉事扩展并标记 blocked，
        不阻断其余扩展的正常加载。
        """
        records = self._registries.extensions.records
        extension_ids = set(records)
        order: list[str] = []
        visited: dict[str, int] = {}  # 0=临时标记, 1=已加入

        def visit(extension_id: str, stack: list[str]) -> None:
            if visited.get(extension_id) == 1:
                return
            if visited.get(extension_id) == 0:
                cycle = ' -> '.join(stack + [extension_id])
                raise DependencyError(f'Circular dependency detected: {cycle}')
            visited[extension_id] = 0
            stack.append(extension_id)
            dependencies = records[extension_id].manifest.dependencies.extensions
            for dependency_id in dependencies:
                if dependency_id not in extension_ids:
                    raise DependencyError(f'Extension {extension_id} has missing dependency: {dependency_id}!')
                visit(dependency_id, stack)
            stack.pop()
            visited[extension_id] = 1
            order.append(extension_id)

        # 先访问内置扩展，确保其命令类先登记
        for extension_id in sorted(extension_ids, key=lambda item: not records[item].builtin):
            # 访问单个扩展；依赖图错误时把当前依赖链上的扩展全部标记 blocked 并跳过。
            try:
                visit(extension_id, [])
            except DependencyError as error:
                # visited==0 的节点即出错时的依赖链（含循环成员/缺失依赖的声明者），
                # 它们都无法得到合法加载顺序，统一标记 blocked，由后续阶段按依赖传播阻塞下游
                for pending_id in [item for item, mark in visited.items() if mark == 0]:
                    del visited[pending_id]
                    info = records[pending_id]
                    info.blocked_reason = str(error)
                    self._register_display(pending_id, info, ExtensionState.blocked, str(error))
                    logger.error(f'Extension {pending_id} blocked by dependency error: {error}')

        return order

    # ===== 导入与加载 =====

    def _import_and_load(self, order: list[str]) -> None:
        """
        按拓扑顺序导入模块、获取扩展实例并执行声明与 on_load。

        主动禁用的扩展直接进入 `disabled`，不导入入口、不绑定、不注册。
        依赖被禁用/失败的扩展进入 `blocked`，记录阻塞原因。
        """
        blocked_reasons: dict[str, str] = {}
        for extension_id in order:
            info = self._registries.extensions.records[extension_id]
            if self._skip_before_import(extension_id, info, blocked_reasons):
                continue
            self._load_extension(extension_id, info, blocked_reasons)

    def _skip_before_import(
        self, extension_id: str, info: ExtensionRecord, blocked_reasons: dict[str, str]
    ) -> bool:
        """
        处理「无需导入代码」的前置情形，命中返回 `True`。

        覆盖：校验不通过、主动禁用、图片模式未开启时的渲染扩展、纯无代码扩展包。
        """
        # 校验不通过（版本不兼容/入口缺失）：已登记 blocked，仅记录原因供依赖传播
        if info.blocked_reason:
            blocked_reasons[extension_id] = info.blocked_reason
            return True
        # 主动禁用：直接进入 disabled，不导入、不绑定、不注册
        if not info.enabled:
            self._register_display(extension_id, info, ExtensionState.disabled, '')
            blocked_reasons[extension_id] = '扩展被禁用'
            return True
        if dependency_block := self._find_blocked_dependency(info.manifest, blocked_reasons):
            blocked_reasons[extension_id] = dependency_block
            self._register_display(extension_id, info, ExtensionState.blocked, dependency_block)
            return True
        # 图片模式未开启：仅「纯渲染器扩展」不加载（避免 html2pic 等原生依赖未安装时导入失败）；
        # 混合扩展（renderer + api/command）仍正常加载，只跳过其渲染器声明（见 _try_commit_declarations）
        if not config.image.mode and set(info.manifest.extension.types) == {ExtensionType.renderer}:
            self._register_display(extension_id, info, ExtensionState.disabled, '图片模式未开启，渲染扩展不加载')
            blocked_reasons[extension_id] = '图片模式未开启，渲染扩展不加载'
            return True
        # 纯无代码扩展包（template/resources）：不导入入口、无 Extension 实例
        if not self._has_code_part(info.manifest):
            self._load_no_code_extension(extension_id, info, blocked_reasons)
            return True
        return False

    def _load_no_code_extension(
        self, extension_id: str, info: ExtensionRecord, blocked_reasons: dict[str, str]
    ) -> None:
        """提交无代码扩展包的资源与模板注册。"""
        try:
            with self._registries.transaction():
                self._commit_no_code_package(extension_id, info)
        except Exception as error:
            self._renderer_manager.invalidate_all()
            exception_logger.error(f'Failed to load no-code extension {extension_id}!')
            blocked_reasons[extension_id] = f'无代码扩展加载失败：{error}'
            self._register_no_code_display(extension_id, info, ExtensionState.failed, str(error))
            return
        self._register_no_code_display(extension_id, info, ExtensionState.enabled, '')
        logger.success(f'Loaded no-code extension package <blue>{extension_id} v{info.manifest.extension.version}</blue>.')

    def _load_extension(self, extension_id: str, info: ExtensionRecord, blocked_reasons: dict[str, str]) -> None:
        """导入代码扩展并依次完成绑定与声明提交。"""
        extension = self._try_import(extension_id, info, blocked_reasons)
        if extension is None:
            return
        # 已绑定实例（模块缓存未清理时的重复 load）：跳过重复绑定，复用实例并重新提交声明
        if not extension.is_bound and not self._try_bind(extension_id, extension, info, blocked_reasons):
            self._register_display(extension_id, info, ExtensionState.failed, blocked_reasons.get(extension_id, ''))
            return
        extension.state = ExtensionState.loaded
        # 注册扩展语言包（Extensions/<id>/Locales/{zh,en}.toml → ext.<id>.*，无需代码）
        if not self._try_commit_declarations(extension_id, extension, info, blocked_reasons):
            self._register_display(extension_id, info, ExtensionState.failed, blocked_reasons.get(extension_id, ''))
            return
        self._register_locales(extension_id, info)
        self.extensions.append(extension)
        info.instance = extension
        info.builtin = extension.builtin
        logger.success(f'Loaded extension <blue>{extension_id} v{extension.metadata.version}</blue>.')

    def _try_import(
        self, extension_id: str, info: ExtensionRecord, blocked_reasons: dict[str, str]
    ) -> Extension | None:
        """导入扩展入口模块并取回实例，失败返回 `None`。"""
        try:
            return self._import_extension(extension_id, info)
        except Exception as error:
            exception_logger.error(f'Failed to import extension {extension_id}: {error}')
            blocked_reasons[extension_id] = f'导入失败：{error}'
            self._register_display(extension_id, info, ExtensionState.failed, f'导入扩展失败：{error}')
            return None

    def _try_bind(
        self, extension_id: str, extension: Extension, info: ExtensionRecord, blocked_reasons: dict[str, str]
    ) -> bool:
        """两阶段绑定：一次性注入 metadata/config/data/api/logger。"""
        try:
            self._bind(extension_id, extension, info.manifest, builtin=info.builtin)
        except Exception as error:
            extension.mark_failed(f'Binding failed: {error}')
            blocked_reasons[extension_id] = f'绑定失败：{error}'
            return False
        return True

    def _try_commit_declarations(
        self, extension_id: str, extension: Extension, info: ExtensionRecord, blocked_reasons: dict[str, str]
    ) -> bool:
        """执行声明：实例化装饰器收集的能力类并统一提交；失败时按 owner 回滚已提交项。"""
        builtin_classes = self._builtin_command_classes.copy()
        try:
            with self._registries.transaction():
                self._commit_services(extension)
                self._commit_commands(extension_id, extension, builtin=info.builtin)
                # 图片模式未开启时跳过渲染器声明提交：纯渲染器扩展已在 _skip_before_import 拦截，
                # 混合扩展的 api/command 能力照常生效，仅其渲染器待图片模式开启后再注册
                if config.image.mode:
                    self._commit_renderers(extension)
                # 混合扩展（代码 + template/resources）：代码部分提交成功后追加注册无代码部分
                if self._has_no_code_part(info.manifest):
                    self._commit_no_code_package(extension_id, info)
        except Exception as error:
            self._builtin_command_classes = builtin_classes
            self._renderer_manager.invalidate_all()
            extension.mark_failed(f'Declaration stage failed: {error}')
            blocked_reasons[extension_id] = f'声明阶段失败：{error}'
            return False
        return True

    def _rollback_declarations(self, extension_id: str) -> None:
        """按 owner 注销某扩展的全部注册项（运行记录、服务、命令、渲染器、模板与资源）。

        各容器按 owner 对称清理；本方法幂等，未登记项静默忽略，
        既用于声明阶段失败回滚，也可安全用作单扩展卸载的收尾。
        """
        self._registries.extensions.unregister_by_owner(extension_id)
        self._registries.services.unregister_by_owner(extension_id)
        self._command_manager.unregister_by_owner(extension_id)
        self._renderer_manager.unregister_renderers_by_owner(extension_id)
        self._renderer_manager.unregister_template(extension_id)
        self._renderer_manager.unregister_resources(extension_id)

    def _bind(
        self,
        extension_id: str,
        extension: Extension,
        manifest: ExtensionManifest,
        *,
        builtin: bool = False,
    ) -> None:
        """
        构建作用域受限的存储与服务注册入口并注入到扩展实例。

        内置扩展的数据存储直接指向 `Data` 根目录；用户扩展保持在
        `Data/Exs/<id>/`（DATA_ROOT）目录式存储下，避免与运行时数据目录混淆。
        `api` 直接指向全局服务容器，登记时带 `owner_id` 以支持按扩展注销与启停。
        """
        assert extension.config_model is not None
        config_store = ExtensionConfigStore(CONFIG_ROOT, extension_id, extension.config_model)
        data_store = ExtensionDataStore(Path('Data') if builtin else DATA_ROOT / extension_id)
        extension._bind(
            api=self._registries.services,
            data_store=data_store,
            config_store=config_store,
            metadata=ExtensionMetadata(manifest),
            builtin=builtin,
            renderer_manager=self._renderer_manager,
        )

    def _find_blocked_dependency(self, manifest: ExtensionManifest, blocked_reasons: dict) -> str | None:
        """查找扩展的依赖是否被禁用/失败，返回阻塞原因或 None。"""
        for dependency_id in manifest.dependencies.extensions:
            if dependency_id in blocked_reasons:
                return f'依赖扩展 {dependency_id} 不可用：{blocked_reasons[dependency_id]}'
            dep_info = self._registries.extensions.records.get(dependency_id)
            if dep_info is not None and not dep_info.enabled:
                return f'依赖扩展 {dependency_id} 被禁用！'
        return None

    def _register_display(self, extension_id: str, info: ExtensionRecord, state: ExtensionState, reason: str):
        """更新扩展记录状态，不构造代码实例。"""
        info.mark_state(state, reason or None)
        self._registries.extensions.records[extension_id] = info

    def _register_no_code_display(
        self,
        extension_id: str,
        info: ExtensionRecord,
        state: ExtensionState,
        reason: str,
    ) -> None:
        """无代码包使用与代码包相同的运行记录。"""
        self._register_display(extension_id, info, state, reason)

    @staticmethod
    def _register_locales(extension_id: str, info: ExtensionRecord) -> None:
        """注册扩展语言包 Extensions/<id>/Locales/{zh,en}.toml → ext.<id>.*（无需代码）。"""
        locales_dir = info.directory / 'Locales'
        if locales_dir.is_dir():
            register_extension_locales(extension_id, locales_dir)

    def _unregister_extension_locales(self) -> None:
        """注销当前已加载扩展的语言包，避免热重载后残留旧文案。"""
        for extension in self.extensions:
            unregister_extension_locales(extension.id)

    # ===== 无代码扩展包（template/resources） =====

    def _commit_no_code_package(self, extension_id: str, info: ExtensionRecord) -> None:
        """提交无代码部分：按声明类型分别注册（template 编译配置、resources 校验根目录）。"""
        manifest = info.manifest
        types = set(manifest.extension.types)
        if ExtensionType.template in types:
            self._commit_template_package(extension_id, info)
        if ExtensionType.resources in types:
            self._commit_resources_package(extension_id, info)

    def _commit_template_package(self, extension_id: str, info: ExtensionRecord) -> None:
        """编译模板配置 schema、创建独立配置存储并注册 TemplateRegistration。"""
        manifest = info.manifest
        templates_dir = info.directory / manifest.template.entry
        if not templates_dir.is_dir():
            raise ManifestError(
                f'template extension {extension_id} entry directory [{manifest.template.entry}] does not exist!'
            )
        config_model = build_template_config_model(extension_id, manifest.template.config_schema)
        config_store = ExtensionConfigStore(CONFIG_ROOT, extension_id, config_model)
        registration = TemplateRegistration(
            extension_id=extension_id,
            templates_dir=templates_dir,
            resource_ids=tuple(manifest.template.resources),
            config_model=config_model,
            config_store=config_store,
            support_renders=tuple(manifest.template.support_renders),
        )
        self._renderer_manager.register_template(registration)

    def _commit_resources_package(self, extension_id: str, info: ExtensionRecord) -> None:
        """校验资源根目录并注册 resources 扩展。"""
        manifest = info.manifest
        resources_root = info.directory / manifest.resources.root
        if not resources_root.is_dir():
            raise ManifestError(
                f'resources extension {extension_id} root directory [{manifest.resources.root}] does not exist!'
            )
        self._renderer_manager.register_resources(extension_id, resources_root)

    @staticmethod
    def _import_extension(extension_id: str, info: ExtensionRecord) -> Extension:
        """导入扩展入口模块并获取 extension 实例。"""
        if info.single_file:
            return ExtensionLoader._import_single_file(info.module_path, extension_id)
        module = importlib.import_module(f'Extensions.{extension_id}')
        return ExtensionLoader._resolve_extension(module, extension_id)

    @staticmethod
    def _import_single_file(module_path: str, extension_id: str) -> Extension:
        """导入单文件扩展模块并获取 extension 实例。"""
        module = importlib.import_module(module_path)
        return ExtensionLoader._resolve_extension(module, extension_id)

    @staticmethod
    def _resolve_extension(module, extension_id: str) -> Extension:
        """从模块中解析唯一 extension 实例并校验类型。"""
        extension = getattr(module, 'extension', None)
        if extension is None:
            raise LoadError(f'Extension {extension_id} does not export an extension instance!')
        if not isinstance(extension, Extension):
            raise LoadError(f'Extension {extension_id} extension is not a subclass of Extension!')
        return extension

    def _commit_services(self, extension: Extension) -> None:
        """实例化并提交装饰器声明的服务到全局服务容器（带归属扩展）。"""
        for service_cls in extension.services:
            service = service_cls()
            name = getattr(service, 'name', '') or service_cls.__name__
            extension.api.register(name, service, owner_id=extension.id)

    def _commit_renderers(self, extension: Extension) -> None:
        """实例化并提交装饰器声明的渲染器到全局注册表（带归属扩展）。"""
        for renderer_cls in extension.renderers:
            self._renderer_manager.register(renderer_cls(), owner_id=extension.id)

    def _commit_commands(self, extension_id: str, extension: Extension, *, builtin: bool = False) -> None:
        for command_cls in extension.commands:
            command = command_cls()
            if builtin:
                # 记录内置命令类，供后续扩展判定是否覆盖内置
                self._builtin_command_classes.add(command_cls)
                self._command_manager.register_command(command, f'{BUILTIN_PREFIX}:{command.name}', owner_id=extension_id)
                continue
            # 扩展命令：若继承自某个内置命令类，则判定为覆盖内置，以同名
            # command_id 取代内置定义；否则作为新增命令以 extension: 前缀注册
            if builtin_cls := self._find_builtin_override(command_cls):
                command_id = f'{BUILTIN_PREFIX}:{command.name}'
                self._command_manager.register_command(command, command_id, override=True, owner_id=extension_id)
                logger.info(
                    f'扩展 {extension_id} 用 {command_cls.__name__} 覆盖内置命令 {builtin_cls.__name__}（{command_id}）！'
                )
                continue
            command_id = f'extension:{extension_id}:{command.name}'
            self._command_manager.register_command(command, command_id, owner_id=extension_id)

    def _find_builtin_override(self, command_cls: type) -> type | None:
        """若命令类继承自某内置命令类，返回该内置类；否则返回 None。"""
        for builtin_cls in self._builtin_command_classes:
            if command_cls is builtin_cls:
                continue
            if issubclass(command_cls, builtin_cls):
                return builtin_cls
        return None
