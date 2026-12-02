"""Base classes and plugin registry for extensible SANS reduction strategies."""

from __future__ import annotations

from abc import ABC, abstractmethod
import importlib.util
from pathlib import Path
from typing import Dict, List, Optional, Type

from sans_auto_reducer.config import AppSettings
from sans_auto_reducer.models import ReductionRequest, ReductionResult


class BaseReductionStrategy(ABC):
    """Abstract base class for ISIS SANS data reduction strategies.

    Subclass this and decorate with ``@register_strategy`` (or place the module
    inside ``settings.custom_strategies_dir``) to add new reduction workflows
    such as 2D Q, wavelength overlap slices, or sector-masked reductions.
    """

    name: str = ""
    display_name: str = ""
    description: str = ""
    requires_mantid: bool = True

    @abstractmethod
    def reduce(
        self,
        request: ReductionRequest,
        settings: AppSettings,
    ) -> ReductionResult:
        """Execute the reduction and save output files.

        Returns a ``ReductionResult`` with ``status="completed"`` and populated
        ``output_files`` on success, or raises an exception / returns
        ``status="failed"`` on failure.
        """


class ReductionRegistry:
    """Stores available reduction strategies and supports dynamic plugin loading."""

    def __init__(self) -> None:
        self._strategies: Dict[str, Type[BaseReductionStrategy]] = {}

    def register(self, strategy_cls: Type[BaseReductionStrategy]) -> Type[BaseReductionStrategy]:
        if not strategy_cls.name:
            raise ValueError(f"Strategy class {strategy_cls.__name__} must define a non-empty 'name'.")
        self._strategies[strategy_cls.name] = strategy_cls
        return strategy_cls

    def get(self, name: str) -> BaseReductionStrategy:
        if name not in self._strategies:
            available = ", ".join(sorted(self._strategies.keys()))
            raise KeyError(f"Unknown reduction strategy '{name}'. Available: {available}")
        return self._strategies[name]()

    def list_strategies(self) -> List[Type[BaseReductionStrategy]]:
        return [self._strategies[k] for k in sorted(self._strategies.keys())]

    def names(self) -> List[str]:
        return sorted(self._strategies.keys())

    def load_custom_directory(self, directory: Optional[str | Path]) -> List[str]:
        """Dynamically import all ``*.py`` strategy modules from a user folder."""
        if not directory:
            return []
        folder = Path(directory)
        if not folder.is_dir():
            return []

        before = set(self._strategies.keys())
        for py_file in sorted(folder.glob("*.py")):
            if py_file.name.startswith("_"):
                continue
            mod_name = f"sans_custom_strategy_{py_file.stem}"
            spec = importlib.util.spec_from_file_location(mod_name, py_file)
            if spec and spec.loader:
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
        return sorted(set(self._strategies.keys()) - before)


_DEFAULT_REGISTRY = ReductionRegistry()


def get_default_registry() -> ReductionRegistry:
    return _DEFAULT_REGISTRY


def register_strategy(
    strategy_cls: Type[BaseReductionStrategy],
) -> Type[BaseReductionStrategy]:
    """Class decorator to register a reduction strategy globally."""
    return _DEFAULT_REGISTRY.register(strategy_cls)
