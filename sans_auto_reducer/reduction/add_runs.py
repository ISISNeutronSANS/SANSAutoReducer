"""Add (sum) several raw SANS runs using the ISIS SANS GUI run adder (``SANSadd2.add_runs``).

The output file is named after the run with the largest run number, e.g.
``LARMOR00123456-add.nxs``, and is written to ``settings.added_runs_dir``, which
is also added to the Mantid data search path so the added file can be used as a
sample / can run in later reductions.

Before adding, the sample UUID and measurement UUID of every raw file are compared.
If they don't all match, nothing is added and the job fails.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import inspect
import os
from pathlib import Path
import re
import shutil
import time
import traceback
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from sans_auto_reducer.config import AppSettings
from sans_auto_reducer.models import ReductionRequest, ReductionResult

#: Value of ``ReductionRequest.strategy`` identifying an add-runs job
ADD_RUNS_JOB = "add_runs"


class AddRunsError(RuntimeError):
    """Raised when runs cannot be added (bad input, UUID mismatch, Mantid failure)."""


class UUIDMismatchError(AddRunsError):
    """Raised when the sample or measurement UUIDs of the runs do not all match."""


@dataclass
class RunFileInfo:
    run_spec: str
    run_number: int
    path: str
    sample_uuid: Optional[str] = None
    measurement_uuid: Optional[str] = None


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Run list handling & output naming
# ---------------------------------------------------------------------------
def parse_run_list(runs: Any) -> List[str]:
    """Accept a list or a comma/space separated string; expand ranges like ``100-103``."""
    if runs is None:
        return []
    if isinstance(runs, (str, int)):
        tokens = re.split(r"[,\s;]+", str(runs).strip())
    else:
        tokens = []
        for item in runs:
            tokens.extend(re.split(r"[,\s;]+", str(item).strip()))
    out: List[str] = []
    for tok in tokens:
        if not tok:
            continue
        m = re.fullmatch(r"(\d+)-(\d+)", tok)
        if m:
            start, end = int(m.group(1)), int(m.group(2))
            if end < start:
                start, end = end, start
            if end - start > 1000:
                raise AddRunsError(f"Run range '{tok}' is unreasonably large.")
            out.extend(str(r) for r in range(start, end + 1))
        else:
            out.append(tok)
    return out


def run_number(run_spec: str) -> int:
    """Extract the run number from a run number, file name or path."""
    stem = Path(str(run_spec).strip()).name
    stem = stem.split(".")[0]
    digit_groups = re.findall(r"\d+", stem)
    if not digit_groups:
        raise AddRunsError(f"Cannot determine a run number from '{run_spec}'.")
    # The run number is the longest digit group (handles e.g. 'LARMOR00123456-add')
    return int(max(digit_groups, key=len))


def sort_runs(runs: Sequence[str]) -> List[str]:
    """Sort runs by run number (ascending, so the largest run is last). Rejects duplicates."""
    if len(runs) < 2:
        raise AddRunsError("At least two runs are required to add data.")
    numbers = [run_number(r) for r in runs]
    dupes = sorted({n for n in numbers if numbers.count(n) > 1})
    if dupes:
        raise AddRunsError(f"Duplicate run number(s) in add list: {dupes}")
    return [r for _, r in sorted(zip(numbers, runs), key=lambda item: item[0])]


def added_file_name(runs: Sequence[str], settings: AppSettings) -> str:
    """Name of the added file based on the largest run, e.g. ``LARMOR00123456-add.nxs``."""
    largest = max(run_number(r) for r in runs)
    template = settings.run_filename_template or "{instrument}00{run}.nxs"
    base = template.format(instrument=settings.instrument.strip().upper(), run=largest)
    stem = Path(base).name.split(".")[0]
    return f"{stem}-add.nxs"


# ---------------------------------------------------------------------------
# UUID checks
# ---------------------------------------------------------------------------
def _decode_value(value: Any) -> Optional[str]:
    try:
        import numpy as np
    except ImportError:  # pragma: no cover
        np = None  # type: ignore[assignment]
    if np is not None and isinstance(value, np.ndarray):
        if value.size == 0:
            return None
        value = value.flat[0]
    if isinstance(value, (bytes, bytearray)):
        value = bytes(value).decode("utf-8", errors="replace")
    text = str(value).replace("\x00", "").strip()
    return text or None


def read_uuid(nexus_path: str | Path, candidate_paths: Iterable[str]) -> Tuple[Optional[str], Optional[str]]:
    """Return ``(value, hdf5_path)`` for the first candidate dataset present in the file."""
    try:
        import h5py
    except ImportError as exc:
        raise AddRunsError("h5py is required to check run UUIDs.") from exc
    with h5py.File(str(nexus_path), "r") as h5:
        for hpath in candidate_paths:
            hpath = hpath.strip().strip("/")
            if not hpath or hpath not in h5:
                continue
            obj = h5[hpath]
            if not isinstance(obj, h5py.Dataset):
                continue
            value = _decode_value(obj[()])
            if value:
                return value, hpath
    return None, None


def check_uuids(files: Sequence[RunFileInfo], settings: AppSettings) -> Dict[str, str]:
    """Populate UUIDs on ``files`` and verify they all match.

    Raises ``UUIDMismatchError`` when a UUID is missing or differs between files.
    Returns ``{"sample_uuid": ..., "measurement_uuid": ...}`` on success.
    """
    checks = (
        ("sample", "sample_uuid", settings.add_runs_sample_uuid_paths),
        ("measurement", "measurement_uuid", settings.add_runs_measurement_uuid_paths),
    )
    problems: List[str] = []
    agreed: Dict[str, str] = {}
    for label, attr, paths in checks:
        for info in files:
            value, _ = read_uuid(info.path, paths)
            setattr(info, attr, value)
        missing = [Path(i.path).name for i in files if not getattr(i, attr)]
        if missing:
            problems.append(
                f"{label} UUID not found in {', '.join(missing)} (looked in: {', '.join(paths)})"
            )
            continue
        values = {getattr(i, attr).lower() for i in files}
        if len(values) > 1:
            detail = "; ".join(f"{Path(i.path).name}={getattr(i, attr)}" for i in files)
            problems.append(f"{label} UUIDs differ: {detail}")
        else:
            agreed[attr] = getattr(files[0], attr)
    if problems:
        raise UUIDMismatchError("Runs NOT added - " + " | ".join(problems))
    return agreed


# ---------------------------------------------------------------------------
# Run file resolution
# ---------------------------------------------------------------------------
def _find_with_mantid(run_spec: str, settings: AppSettings) -> Optional[str]:
    try:
        from mantid.api import FileFinder  # type: ignore[import-not-found]
    except ImportError:
        return None
    candidates = [Path(run_spec).name]
    if run_spec.isdigit():
        candidates.insert(0, f"{settings.instrument}{run_spec}")
    for cand in candidates:
        try:
            found = FileFinder.findRuns(cand)
            if found:
                return str(found[0])
        except Exception:
            pass
        try:
            full = FileFinder.getFullPath(cand)
            if full:
                return str(full)
        except Exception:
            pass
    return None


def resolve_run_files(runs: Sequence[str], settings: AppSettings) -> List[RunFileInfo]:
    infos: List[RunFileInfo] = []
    missing: List[str] = []
    for spec in runs:
        path = settings.resolve_run_path(spec)
        if not path or not Path(path).is_file():
            path = _find_with_mantid(spec, settings)
        if not path or not Path(path).is_file():
            missing.append(spec)
            continue
        infos.append(RunFileInfo(run_spec=spec, run_number=run_number(spec), path=str(Path(path).resolve())))
    if missing:
        raise AddRunsError(f"Could not find raw data file(s) for run(s): {', '.join(missing)}")
    return infos


# ---------------------------------------------------------------------------
# Mantid run adder
# ---------------------------------------------------------------------------
def _import_add_runs():
    """Import the run adder used by the ISIS SANS GUI 'Sum Runs' page."""
    try:
        from SANSadd2 import add_runs  # type: ignore[import-not-found]

        return add_runs
    except ImportError:
        pass
    try:
        from sans.command_interface.ISISCommandInterface import AddRuns  # type: ignore[import-not-found]

        return AddRuns
    except ImportError as exc:
        raise AddRunsError(
            "Could not import the ISIS SANS run adder (SANSadd2.add_runs). "
            "Check the Mantid conda environment."
        ) from exc


def _call_add_runs(add_fn: Any, run_paths: List[str], out_path: Path, settings: AppSettings) -> Any:
    """Call the run adder with the same options as the ISIS SANS GUI, filtered by signature."""
    instrument = settings.instrument.strip().upper()
    kwargs: Dict[str, Any] = {
        "lowMem": True,
        "binning": settings.add_runs_binning or "Monitors",
        "isOverlay": settings.add_runs_overlay,
        "saveAsEvent": settings.add_runs_save_as_event,
        "time_shifts": [],
        "outFile": str(out_path),
        "save_directory": str(out_path.parent),
        "estimate_logs": True,
        "defType": ".nxs",
    }
    try:
        params = inspect.signature(add_fn).parameters
        if not any(p.kind == p.VAR_KEYWORD for p in params.values()):
            kwargs = {k: v for k, v in kwargs.items() if k in params}
        first_kw = "inst" if "inst" in params else ("instrument" if "instrument" in params else None)
    except (TypeError, ValueError):
        first_kw = None
    if first_kw:
        kwargs[first_kw] = instrument
        return add_fn(run_paths, **kwargs)
    return add_fn(run_paths, instrument, **kwargs)


def _locate_output(expected: Path, search_dirs: Iterable[Path], started: float) -> Optional[Path]:
    """Find the file written by the adder and move it to ``expected`` if needed."""
    if expected.is_file():
        return expected
    stem = expected.name[: -len(".nxs")]
    for folder in search_dirs:
        if not folder or not folder.is_dir():
            continue
        for cand in (folder / expected.name, folder / f"{expected.name}.nxs", folder / stem):
            if cand.is_file() and cand.stat().st_mtime >= started - 1:
                shutil.move(str(cand), str(expected))
                return expected
    return None


def _mantid_add(run_paths: List[str], out_path: Path, settings: AppSettings) -> List[str]:
    try:
        from mantid.kernel import ConfigService  # type: ignore[import-not-found]
    except ImportError as exc:
        raise AddRunsError(
            "Mantid is not available in the current Python environment."
        ) from exc
    search_dirs = settings.mantid_search_dirs_string()
    if search_dirs:
        ConfigService.setDataSearchDirs(search_dirs)
    ConfigService["default.instrument"] = settings.instrument.strip().upper()
    ConfigService["defaultsave.directory"] = str(out_path.parent)

    add_fn = _import_add_runs()
    started = time.time()
    print(f"Adding runs with {getattr(add_fn, '__module__', '')}.{add_fn.__name__}: {run_paths}", flush=True)
    ret = _call_add_runs(add_fn, run_paths, out_path, settings)
    print(f"Run adder returned: {ret}", flush=True)

    located = _locate_output(out_path, [out_path.parent, Path.cwd()], started)
    if located is None:
        raise AddRunsError(f"Run adder finished but the added file was not found: {out_path}")
    outputs = [str(located)]
    stem = out_path.name[: -len(".nxs")]
    for extra in sorted(out_path.parent.glob(f"{stem}*")):
        if str(extra) not in outputs and extra.is_file() and extra.stat().st_mtime >= started - 1:
            outputs.append(str(extra))
    return outputs


def _mock_add(files: List[RunFileInfo], out_path: Path) -> List[str]:
    """Testing stand-in: copies the largest run's file to the added-file name."""
    shutil.copyfile(files[-1].path, out_path)
    return [str(out_path)]


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
def make_add_runs_request(runs: Any, **kwargs: Any) -> ReductionRequest:
    """Build a ``ReductionRequest`` describing an add-runs job."""
    run_list = sort_runs(parse_run_list(runs))
    return ReductionRequest(
        sample_run=run_list[-1],
        runs=run_list,
        strategy=ADD_RUNS_JOB,
        **kwargs,
    )


def add_runs_job(request: ReductionRequest, settings: AppSettings) -> ReductionResult:
    """Execute an add-runs job and return a ``ReductionResult``."""
    started = _utc_now()
    metadata: Dict[str, Any] = {"job_type": ADD_RUNS_JOB}
    try:
        runs = sort_runs(parse_run_list(request.runs or request.extra_params.get("runs")))
        metadata["runs"] = runs
        dir_error = settings.added_runs_dir_error()
        if dir_error:
            raise AddRunsError(dir_error)
        out_dir = settings.resolved_added_runs_dir()
        assert out_dir is not None
        out_dir.mkdir(parents=True, exist_ok=True)
        if not os.access(out_dir, os.W_OK):
            raise AddRunsError(f"Added-runs folder is not writable: {out_dir}")
        out_path = out_dir / added_file_name(runs, settings)
        metadata.update({"added_file": str(out_path), "added_runs_dir": str(out_dir)})

        files = resolve_run_files(runs, settings)
        metadata["run_files"] = [f.path for f in files]
        if settings.add_runs_check_uuids:
            metadata.update(check_uuids(files, settings))
            print(
                f"UUID check passed: sample={metadata['sample_uuid']} "
                f"measurement={metadata['measurement_uuid']}",
                flush=True,
            )
        else:
            print("WARNING: UUID check disabled in settings.", flush=True)

        if out_path.exists():
            print(f"Overwriting existing added file {out_path}", flush=True)
            out_path.unlink()

        if settings.use_mock_reducer:
            outputs = _mock_add(files, out_path)
        else:
            outputs = _mantid_add([f.path for f in files], out_path, settings)

        return ReductionResult(
            job_id=request.job_id,
            status="completed",
            sample_run=runs[-1],
            strategy=ADD_RUNS_JOB,
            output_files=outputs,
            message=(
                f"Added {len(runs)} runs ({runs[0]}..{runs[-1]}) and saved "
                f"{out_path.name} to {out_dir}"
            ),
            started_at=started,
            completed_at=_utc_now(),
            metadata=metadata,
        )
    except Exception as exc:
        metadata["uuid_mismatch"] = isinstance(exc, UUIDMismatchError)
        return ReductionResult(
            job_id=request.job_id,
            status="failed",
            sample_run=request.sample_run,
            strategy=ADD_RUNS_JOB,
            message=f"Add runs failed: {exc}",
            error=traceback.format_exc(),
            started_at=started,
            completed_at=_utc_now(),
            metadata=metadata,
        )


def inspect_uuid_fields(nexus_path: str | Path) -> List[Tuple[str, str]]:
    """List short string datasets whose path mentions 'id' or 'uuid' (to configure UUID paths)."""
    import h5py

    found: List[Tuple[str, str]] = []

    def visit(name: str, obj: Any) -> None:
        if isinstance(obj, h5py.Dataset) and re.search(r"(uuid|_id\b|/id\b|measurement|sample)", name, re.I):
            try:
                if obj.size <= 4:
                    val = _decode_value(obj[()])
                    if val and len(val) < 200:
                        found.append((name, val))
            except Exception:
                pass

    with h5py.File(str(nexus_path), "r") as h5:
        h5.visititems(visit)
    return found


if __name__ == "__main__":  # pragma: no cover
    import sys

    for f in sys.argv[1:]:
        print(f"== {f}")
        for name, val in inspect_uuid_fields(f):
            print(f"  {name} = {val}")
