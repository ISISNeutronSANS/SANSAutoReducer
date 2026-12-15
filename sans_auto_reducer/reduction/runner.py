"""Orchestrates running reduction jobs in the configured Mantid conda environment."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Callable, List, Optional

from sans_auto_reducer.config import AppSettings
from sans_auto_reducer.models import ReductionRequest, ReductionResult
from sans_auto_reducer.reduction.base import get_default_registry
import sans_auto_reducer.reduction.strategies  # noqa: F401
from sans_auto_reducer.reduction.add_runs import ADD_RUNS_JOB


class ReductionRunner:
    """Executes reduction requests either via conda subprocess or directly in-process."""

    def __init__(self, log_callback: Optional[Callable[[str], None]] = None) -> None:
        self._log_callback = log_callback

    def _log(self, message: str) -> None:
        if self._log_callback:
            self._log_callback(message)

    def build_worker_command(
        self,
        settings: AppSettings,
        request_path: Path,
        settings_path: Path,
        result_path: Path,
        strategy_requires_mantid: bool = True,
    ) -> List[str]:
        """Construct the subprocess command to invoke the reduction worker."""
        worker_args = [
            "-m",
            "sans_auto_reducer.reduction.worker",
            "--request",
            str(request_path),
            "--settings",
            str(settings_path),
            "--result",
            str(result_path),
        ]

        if not strategy_requires_mantid or settings.use_mock_reducer:
            return [sys.executable, *worker_args]

        if settings.python_executable and settings.python_executable.strip():
            return [settings.python_executable.strip(), *worker_args]

        if settings.conda_env and settings.conda_env.strip():
            conda_exe = settings.conda_executable.strip() or "conda"
            return [
                conda_exe,
                "run",
                "-n",
                settings.conda_env.strip(),
                "--no-capture-output",
                "python",
                *worker_args,
            ]

        return [sys.executable, *worker_args]

    def run(self, request: ReductionRequest, settings: AppSettings) -> ReductionResult:
        """Execute a reduction request and return the resulting ReductionResult."""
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

        requires_mantid = True
        try:
            if strategy_name == ADD_RUNS_JOB:
                requires_mantid = True
            else:
                requires_mantid = registry.get(strategy_name).requires_mantid
        except KeyError:
            # Strategy may only be available inside custom_strategies_dir or worker env
            requires_mantid = not settings.use_mock_reducer

        started_at = datetime.now(timezone.utc).isoformat()
        project_root = str(Path(__file__).resolve().parent.parent.parent)

        with tempfile.TemporaryDirectory(prefix="sans_reduce_") as tmp_dir:
            tmp = Path(tmp_dir)
            req_path = tmp / "request.json"
            set_path = tmp / "settings.json"
            res_path = tmp / "result.json"

            req_path.write_text(json.dumps(request.to_dict(), indent=2), encoding="utf-8")
            settings_dict = settings.to_dict()
            # Resolve relative folders here so the worker (which runs with cwd=project root)
            # uses exactly the same folders as the GUI / server process.
            added_dir = settings.resolved_added_runs_dir()
            if added_dir is not None:
                settings_dict["added_runs_dir"] = str(added_dir)
            settings_dict["output_dir"] = str(Path(settings.output_dir or ".").expanduser().resolve())
            set_path.write_text(json.dumps(settings_dict, indent=2), encoding="utf-8")

            cmd = self.build_worker_command(
                settings=settings,
                request_path=req_path,
                settings_path=set_path,
                result_path=res_path,
                strategy_requires_mantid=requires_mantid,
            )
            self._log(f"[{request.job_id}] Running: {' '.join(cmd)}")

            env = os.environ.copy()
            existing_pp = env.get("PYTHONPATH", "")
            env["PYTHONPATH"] = (
                f"{project_root}{os.pathsep}{existing_pp}" if existing_pp else project_root
            )
            env.setdefault("HDF5_USE_FILE_LOCKING", "FALSE")

            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=settings.reduction_timeout_seconds,
                    env=env,
                    cwd=project_root,
                )
            except FileNotFoundError as exc:
                return ReductionResult(
                    job_id=request.job_id,
                    status="failed",
                    sample_run=request.sample_run,
                    strategy=strategy_name,
                    message=f"Executable not found when launching worker: {exc}",
                    error=str(exc),
                    started_at=started_at,
                    completed_at=datetime.now(timezone.utc).isoformat(),
                )
            except subprocess.TimeoutExpired as exc:
                return ReductionResult(
                    job_id=request.job_id,
                    status="failed",
                    sample_run=request.sample_run,
                    strategy=strategy_name,
                    message=f"Reduction timed out after {settings.reduction_timeout_seconds}s.",
                    error=str(exc),
                    started_at=started_at,
                    completed_at=datetime.now(timezone.utc).isoformat(),
                )

            if proc.stdout.strip():
                self._log(f"[{request.job_id}] stdout:\n{proc.stdout.strip()}")
            if proc.stderr.strip():
                self._log(f"[{request.job_id}] stderr:\n{proc.stderr.strip()}")

            if res_path.exists():
                result = ReductionResult.from_dict(
                    json.loads(res_path.read_text(encoding="utf-8"))
                )
                return result

            return ReductionResult(
                job_id=request.job_id,
                status="failed",
                sample_run=request.sample_run,
                strategy=strategy_name,
                message=f"Worker exited with code {proc.returncode} without producing a result.",
                error=proc.stderr.strip() or proc.stdout.strip() or f"Exit code {proc.returncode}",
                started_at=started_at,
                completed_at=datetime.now(timezone.utc).isoformat(),
            )
