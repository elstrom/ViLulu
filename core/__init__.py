"""Project ViLulu core source package with backwards-compatible import aliases."""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys
from types import ModuleType
from typing import Sequence


class _AliasLoader(importlib.abc.Loader):
    """Loads a canonical core.* module and registers it under the legacy alias name."""

    def __init__(self, target_name: str) -> None:
        self._target_name = target_name

    def create_module(self, spec: importlib.machinery.ModuleSpec) -> ModuleType:
        mod = importlib.import_module(self._target_name)
        sys.modules[spec.name] = mod
        return mod

    def exec_module(self, module: ModuleType) -> None:
        return None


class _LegacyImportAliasFinder(importlib.abc.MetaPathFinder):
    """Maps legacy src.*, core.core.*, and top-level config imports to canonical core.* modules."""

    @staticmethod
    def _map_target(fullname: str) -> str | None:
        if fullname == "config":
            return "core.scripts.config"
        if fullname == "src":
            return "core"
        if fullname == "src.core" or fullname == "core.core":
            return "core.engine"
        if fullname.startswith("src.core."):
            return "core.engine." + fullname[len("src.core.") :]
        if fullname.startswith("core.core."):
            return "core.engine." + fullname[len("core.core.") :]
        if fullname.startswith("src."):
            return "core." + fullname[len("src.") :]
        return None

    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None = None,
        target: ModuleType | None = None,
    ) -> importlib.machinery.ModuleSpec | None:
        mapped = self._map_target(fullname)
        if mapped is None:
            return None
        target_spec = importlib.util.find_spec(mapped)
        if target_spec is None:
            return None
        is_pkg = target_spec.submodule_search_locations is not None
        spec = importlib.machinery.ModuleSpec(
            name=fullname,
            loader=_AliasLoader(mapped),
            is_package=is_pkg,
        )
        if is_pkg and target_spec.submodule_search_locations is not None:
            spec.submodule_search_locations = list(target_spec.submodule_search_locations)
        return spec


def install_legacy_import_aliases() -> None:
    """Install meta-path finder once so legacy src.*/config imports never fail."""
    if not any(isinstance(f, _LegacyImportAliasFinder) for f in sys.meta_path):
        sys.meta_path.insert(0, _LegacyImportAliasFinder())


install_legacy_import_aliases()
