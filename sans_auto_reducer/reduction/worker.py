"""Worker entry point executed inside the Mantid conda environment."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import traceback

from sans_auto_reducer.config import AppSettings
from sans_auto_reducer.models import ReductionRequest, ReductionResult
from sans_auto_reducer.reduction.base import get_default_registry
import sans_auto_reducer.reduction.strategies  # noqa: F401
from sans_auto_reducer.reduction.add_runs import ADD_RUNS_JOB, add_runs_job


def run_worker(request_path: Path, settings_path: Path, result_path: Path) -> int:
    """Load request & settings JSON, execute strategy, and write result JSON."""
    request = ReductionRequest.from_dict(json.loads(request_path.read_text(encoding="utf-8")))
    settings = AppSettings.from_dict(json.loads(settings_path.read_text(encoding="utf-8")))

    if request.strategy == ADD_RUNS_JOB:
        result = add_runs_job(request, settings)
        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text(json.dumps(result.to_dict(), indent=2), encoding="utf-8")
        return 0 if result.status == "completed" else 1

    registry = get_default_registry()
    if settings.custom_strategies_dir:
        registry.load_custom_directory(settings.custom_strategies_dir)

    strategy_name = request.strategy or settings.default_strategy
    if settings.use_mock_reducer and strategy_name in (
        "standard_1d",
        "wavelength_overlap",
        "anisotropic_sectors",
    ):
        strategy_name = "mock_1d"
    elif settings.use_mock_reducer and strategy_name == "2d_q":
        strategy_name = "mock_2d"

    started_at = datetime.now(timezone.utc).isoformat()
    try:
        strategy = registry.get(strategy_name)
        result = strategy.reduce(request, settings)
        exit_code = 0 if result.status == "completed" else 1
    except Exception as exc:
        result = ReductionResult(
            job_id=request.job_id,
            status="failed",
            sample_run=request.sample_run,
            strategy=strategy_name,
            message=f"Reduction failed: {exc}",
            error=traceback.format_exc(),
            started_at=started_at,
            completed_at=datetime.now(timezone.utc).isoformat(),
        )
        exit_code = 1

    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(result.to_dict(), indent=2), encoding="utf-8")
    return exit_code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Execute a single ISIS SANS reduction job inside Mantid."
    )
    parser.add_argument("--request", required=True, type=Path, help="Path to request JSON.")
    parser.add_argument("--settings", required=True, type=Path, help="Path to settings JSON.")
    parser.add_argument("--result", required=True, type=Path, help="Path to output result JSON.")
    args = parser.parse_args(argv)
    return run_worker(args.request, args.settings, args.result)


if __name__ == "__main__":
    sys.exit(main())
