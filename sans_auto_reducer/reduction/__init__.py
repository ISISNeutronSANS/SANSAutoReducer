"""Extensible reduction strategy registry and runner."""

from sans_auto_reducer.reduction.base import (
    BaseReductionStrategy,
    ReductionRegistry,
    get_default_registry,
    register_strategy,
)
from sans_auto_reducer.reduction.runner import ReductionRunner

# Ensure built-in strategies are registered on import
import sans_auto_reducer.reduction.strategies as _strategies  # noqa: F401

__all__ = [
    "BaseReductionStrategy",
    "ReductionRegistry",
    "ReductionRunner",
    "get_default_registry",
    "register_strategy",
]
