"""Built-in ISIS SANS reduction strategies (Mantid-based and mock/testing)."""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Any, List, Optional, Tuple

import numpy as np

from sans_auto_reducer.config import AppSettings
from sans_auto_reducer.io.nxcansas import (
    save_1d_nxcansas,
    save_2d_nxcansas,
    save_transmission_ascii,
)
from sans_auto_reducer.models import ReductionRequest, ReductionResult
from sans_auto_reducer.reduction.base import BaseReductionStrategy, register_strategy


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _import_mantid():
    """Import Mantid simpleapi and ISISCommandInterface on demand."""
    try:
        from mantid.simpleapi import (  # type: ignore[import-not-found]
            ConfigService,
            SaveNXcanSAS,
            SaveNexus,
            mtd,
        )
        import sans.command_interface.ISISCommandInterface as ici  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "Mantid is not available in the current Python environment. "
            "Configure 'conda_env' (e.g. 'mantid7p0-developer') or 'python_executable' "
            "in settings, or enable 'use_mock_reducer' for testing."
        ) from exc
    return ConfigService, SaveNXcanSAS, SaveNexus, mtd, ici


def _setup_isis_session(
    request: ReductionRequest,
    settings: AppSettings,
    mode: str = "1D",
):
    """Initialize Mantid ISISCommandInterface with user file and assigned runs."""
    ConfigService, SaveNXcanSAS, SaveNexus, mtd, ici = _import_mantid()

    user_file = request.user_file or settings.user_file
    if not user_file:
        raise ValueError("No instrument user/mask file configured.")

    search_dirs = settings.mantid_search_dirs_string()
    if search_dirs:
        ConfigService.setDataSearchDirs(search_dirs)

    ici.Clean()

    instrument = settings.instrument.strip().upper()
    instrument_fn = getattr(ici, instrument, None)
    if instrument_fn is None:
        raise ValueError(
            f"Unsupported ISIS SANS instrument '{instrument}' in ISISCommandInterface."
        )
    instrument_fn()

    if mode.upper() == "2D":
        ici.Set2D()
    else:
        ici.Set1D()

    ici.MaskFile(user_file)

    sample_path = settings.resolve_run_path(request.sample_run)
    if not sample_path:
        raise ValueError(f"Could not resolve sample run '{request.sample_run}'.")
    ici.AssignSample(sample_path)

    can_path = settings.resolve_run_path(request.can_run)
    if can_path:
        ici.AssignCan(can_path)

    # Only runs supplied with the request are used - there are no default transmission
    # or direct beam runs. With only a sample run, the sample alone is reduced.
    sample_trans = settings.resolve_run_path(request.sample_trans)
    sample_direct = settings.resolve_run_path(request.sample_direct)
    if sample_trans and sample_direct:
        print(f"Sample transmission: {sample_trans} (direct {sample_direct})", flush=True)
        ici.TransmissionSample(sample_trans, sample_direct)
    elif sample_trans or sample_direct:
        print(
            "WARNING: sample transmission needs both a transmission and a direct beam run; "
            "no sample transmission correction applied.",
            flush=True,
        )
    else:
        print("No sample transmission runs supplied; no sample transmission correction.", flush=True)

    can_trans = settings.resolve_run_path(request.can_trans)
    can_direct = settings.resolve_run_path(request.can_direct)
    if can_path:
        print(f"Can run: {can_path}", flush=True)
        if can_trans and can_direct:
            print(f"Can transmission: {can_trans} (direct {can_direct})", flush=True)
            ici.TransmissionCan(can_trans, can_direct)
        else:
            print("No can transmission runs supplied; no can transmission correction.", flush=True)
    else:
        print("No can run supplied; no background subtraction.", flush=True)

    return ConfigService, SaveNXcanSAS, SaveNexus, mtd, ici


#: Suffixes of the uncorrected sample / can workspaces created by
#: ``WavRangeReduction(..., save_can=True)``
LAB_SAMPLE_SUFFIX = "_lab_sample"
LAB_CAN_SUFFIX = "_lab_can"
UNSUBTRACTED_SUFFIXES = (LAB_SAMPLE_SUFFIX, LAB_CAN_SUFFIX)


def _wav_range_reduction(
    ici: Any,
    wav_min: Optional[float],
    wav_max: Optional[float],
    save_can: bool = False,
) -> Any:
    """Call ``ici.WavRangeReduction`` optionally requesting the ``save_can`` outputs.

    Falls back to a plain call if the installed Mantid does not support ``save_can``.
    """
    if save_can:
        try:
            return ici.WavRangeReduction(wav_min, wav_max, ici.DefaultTrans, save_can=True)
        except TypeError as exc:
            print(
                f"WARNING: WavRangeReduction does not accept save_can ({exc}); "
                "uncorrected sample/can will be produced by separate reductions.",
                flush=True,
            )
    return ici.WavRangeReduction(wav_min, wav_max, ici.DefaultTrans)


def _wants_uncorrected(request: ReductionRequest, settings: AppSettings) -> bool:
    """True when uncorrected sample/can outputs (save_can=True) should be requested."""
    return bool(settings.save_unsubtracted_and_can and settings.resolve_run_path(request.can_run))


def _find_suffixed_workspace(
    names: List[str], suffix: str, target_ws: str, sample_run: str
) -> Optional[str]:
    """Find the workspace ending with ``suffix`` best matching the reduced workspace."""
    candidates = [n for n in names if n.endswith(suffix)]
    if not candidates:
        return None
    exact = f"{target_ws}{suffix}"
    if exact in candidates:
        return exact
    for name in reversed(candidates):
        if name.startswith(target_ws):
            return name
    run_token = Path(str(sample_run)).stem
    digits = "".join(ch for ch in run_token if ch.isdigit()).lstrip("0") or run_token
    for name in reversed(candidates):
        if digits in name:
            return name
    return candidates[-1]


#: Suffixes of the uncorrected sample / can workspaces created by
#: ``WavRangeReduction(..., save_can=True)``
LAB_SAMPLE_SUFFIX = "_lab_sample"
LAB_CAN_SUFFIX = "_lab_can"
UNSUBTRACTED_SUFFIXES = (LAB_SAMPLE_SUFFIX, LAB_CAN_SUFFIX)


def _wav_range_reduction(
    ici: Any,
    wav_min: Optional[float],
    wav_max: Optional[float],
    save_can: bool = False,
) -> Any:
    """Call ``ici.WavRangeReduction`` optionally requesting the ``save_can`` outputs.

    Falls back to a plain call if the installed Mantid does not support ``save_can``.
    """
    if save_can:
        try:
            return ici.WavRangeReduction(wav_min, wav_max, ici.DefaultTrans, save_can=True)
        except TypeError as exc:
            print(
                f"WARNING: WavRangeReduction does not accept save_can ({exc}); "
                "uncorrected sample/can will be produced by separate reductions.",
                flush=True,
            )
    return ici.WavRangeReduction(wav_min, wav_max, ici.DefaultTrans)


def _find_suffixed_workspace(
    names: List[str], suffix: str, target_ws: str, sample_run: str
) -> Optional[str]:
    """Find the workspace ending with ``suffix`` best matching the reduced workspace."""
    candidates = [n for n in names if n.endswith(suffix)]
    if not candidates:
        return None
    exact = f"{target_ws}{suffix}"
    if exact in candidates:
        return exact
    for name in reversed(candidates):
        if name.startswith(target_ws):
            return name
    run_token = Path(str(sample_run)).stem
    digits = "".join(ch for ch in run_token if ch.isdigit()).lstrip("0") or run_token
    for name in reversed(candidates):
        if digits in name:
            return name
    return candidates[-1]


def _find_reduced_workspace_name(
    mtd: Any,
    sample_run: str,
    mode: str,
    returned_name: Optional[str] = None,
) -> str:
    """Locate the output workspace name produced by WavRangeReduction."""
    names = list(mtd.getObjectNames())
    if returned_name and returned_name in names:
        return str(returned_name)

    run_token = Path(str(sample_run)).stem
    # Extract trailing digits if sample_run is a path/filename
    digits = "".join(ch for ch in run_token if ch.isdigit()).lstrip("0") or run_token
    mode_tag = "2D" if mode.upper() == "2D" else "1D"
    # Never pick the uncorrected sample/can workspaces created by save_can=True
    names = [n for n in names if not n.endswith(UNSUBTRACTED_SUFFIXES)]

    for name in reversed(names):
        if digits in name and f"_{mode_tag}_" in name:
            return name
    for name in reversed(names):
        if f"_{mode_tag}_" in name:
            return name
    raise RuntimeError(
        f"Could not locate reduced {mode_tag} workspace for run '{sample_run}'. "
        f"Available workspaces: {names}"
    )


def _sanitize_stem(stem: str) -> str:
    """Ensure output filename stem contains no directory separators."""
    cleaned = stem.replace("/", "_").replace("\\", "_").strip()
    return cleaned or "sans_reduced"


def _sample_run_token(sample_run: str) -> str:
    """Extract a clean run identifier from a run number or full file path."""
    raw = str(sample_run).strip()
    if "/" in raw or "\\" in raw or raw.lower().endswith((".nxs", ".raw", ".h5")):
        raw = Path(raw).stem
    return _sanitize_stem(raw)


def _run_output_dir(request: ReductionRequest, settings: AppSettings) -> Path:
    """Return the per-run grouped output directory: <output_dir>/<INSTRUMENT>_<sample_run>."""
    base = Path(request.output_dir or settings.output_dir).expanduser().resolve()
    instrument = _sanitize_stem(settings.instrument.strip().upper() or "SANS")
    run_tok = _sample_run_token(request.sample_run)
    if run_tok.upper().startswith(instrument.upper()):
        folder_name = run_tok
    else:
        folder_name = f"{instrument}_{run_tok}"
    run_dir = base / folder_name
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


def _save_transmission_workspace(
    ws: Any,
    file_path: Path,
    title: str,
    metadata: dict,
) -> str:
    """Extract wavelength, transmission, and error arrays from a Mantid workspace and save."""
    wl = np.asarray(ws.readX(0), dtype=np.float64)
    tr = np.asarray(ws.readY(0), dtype=np.float64)
    err = np.asarray(ws.readE(0), dtype=np.float64)
    print(f"Saving transmission file to: {file_path}", flush=True)
    save_transmission_ascii(
        file_path,
        wavelength=wl,
        transmission=tr,
        transmission_err=err,
        title=title,
        metadata=metadata,
    )
    return str(file_path)


def _save_transmission_workspaces(
    mtd: Any,
    run_dir: Path,
    prefix: str,
    request: ReductionRequest,
    settings: AppSettings,
) -> List[str]:
    """Locate and save sample and can transmission workspaces from Mantid ADS."""
    if not settings.save_transmission:
        return []

    names = list(mtd.getObjectNames())
    saved: List[str] = []
    safe_prefix = _sanitize_stem(prefix)

    for kind, label_prefix in (("sample", "Sample"), ("can", "Can")):
        # Mantid ISISCommandInterface names transmission workspaces like:
        #   <run>_trans_sample_0.9_13.0 and <run>_trans_sample_0.9_13.0_unfitted
        matches = [n for n in names if f"trans_{kind}" in n.lower()]
        if not matches:
            continue

        unfitted = [n for n in matches if "unfitted" in n.lower()]
        fitted = [n for n in matches if "unfitted" not in n.lower()]

        if unfitted:
            ws_name = unfitted[-1]
            out_path = run_dir / f"{safe_prefix}_{kind}_trans.dat"
            saved.append(
                _save_transmission_workspace(
                    mtd[ws_name],
                    out_path,
                    title=f"{settings.instrument} {request.sample_run} {label_prefix} Transmission",
                    metadata={
                        "sample_run": request.sample_run,
                        "can_run": request.can_run or "",
                        "transmission_kind": kind,
                        "workspace": ws_name,
                    },
                )
            )
            if fitted:
                fit_ws = fitted[-1]
                fit_path = run_dir / f"{safe_prefix}_{kind}_trans_fit.dat"
                saved.append(
                    _save_transmission_workspace(
                        mtd[fit_ws],
                        fit_path,
                        title=f"{settings.instrument} {request.sample_run} {label_prefix} Transmission (Fit)",
                        metadata={
                            "sample_run": request.sample_run,
                            "can_run": request.can_run or "",
                            "transmission_kind": f"{kind}_fit",
                            "workspace": fit_ws,
                        },
                    )
                )
        elif fitted:
            ws_name = fitted[-1]
            out_path = run_dir / f"{safe_prefix}_{kind}_trans.dat"
            saved.append(
                _save_transmission_workspace(
                    mtd[ws_name],
                    out_path,
                    title=f"{settings.instrument} {request.sample_run} {label_prefix} Transmission",
                    metadata={
                        "sample_run": request.sample_run,
                        "can_run": request.can_run or "",
                        "transmission_kind": kind,
                        "workspace": ws_name,
                    },
                )
            )

    return saved


def _save_unsubtracted_and_can(
    request: ReductionRequest,
    settings: AppSettings,
    mtd: Any,
    SaveNXcanSAS: Any,
    SaveNexus: Any,
    target_ws: str,
    run_dir: Path,
    prefix: str,
    mode: str,
    wav_min: Optional[float],
    wav_max: Optional[float],
) -> List[str]:
    """Save unsubtracted sample scattering and can scattering when a can run is used."""
    if not settings.save_unsubtracted_and_can:
        return []
    can_path = settings.resolve_run_path(request.can_run)
    if not can_path:
        # Without a can run, the primary reduced output is already unsubtracted sample scattering
        return []

    saved: List[str] = []
    names = list(mtd.getObjectNames())
    # Preferred: uncorrected workspaces produced by WavRangeReduction(..., save_can=True)
    sample_ws_name = _find_suffixed_workspace(
        names, LAB_SAMPLE_SUFFIX, target_ws, request.sample_run
    )
    can_ws_name = _find_suffixed_workspace(names, LAB_CAN_SUFFIX, target_ws, request.sample_run)
    # Secondary: legacy naming
    if sample_ws_name is None and f"{target_ws}_sample" in names:
        sample_ws_name = f"{target_ws}_sample"
    if can_ws_name is None and f"{target_ws}_can" in names:
        can_ws_name = f"{target_ws}_can"
    if sample_ws_name is None or can_ws_name is None:
        print(
            "WARNING: '_lab_sample'/'_lab_can' workspaces not found; falling back to "
            "separate sample-only / can-only reductions.",
            flush=True,
        )
    else:
        print(
            f"Saving uncorrected sample '{sample_ws_name}' and can '{can_ws_name}'",
            flush=True,
        )

    if sample_ws_name:
        saved.extend(
            _save_workspace(
                SaveNXcanSAS,
                SaveNexus,
                mtd[sample_ws_name],
                run_dir,
                f"{prefix}_sample_unsubtracted",
                settings,
            )
        )
    else:
        # Reduce sample alone (without AssignCan) to obtain unsubtracted sample scattering
        sample_only_req = ReductionRequest(
            sample_run=request.sample_run,
            can_run=None,
            sample_trans=request.sample_trans,
            sample_direct=request.sample_direct,
            user_file=request.user_file,
            wavelength_min=wav_min,
            wavelength_max=wav_max,
        )
        _, _, _, mtd_s, ici_s = _setup_isis_session(sample_only_req, settings, mode=mode)
        ws_s = ici_s.WavRangeReduction(wav_min, wav_max, ici_s.DefaultTrans, save_can=True)
        target_s = _find_reduced_workspace_name(mtd_s, request.sample_run, mode, ws_s)
        saved.extend(
            _save_workspace(
                SaveNXcanSAS,
                SaveNexus,
                mtd_s[target_s],
                run_dir,
                f"{prefix}_sample_unsubtracted",
                settings,
            )
        )

    if can_ws_name:
        saved.extend(
            _save_workspace(
                SaveNXcanSAS,
                SaveNexus,
                mtd[can_ws_name],
                run_dir,
                f"{prefix}_can",
                settings,
            )
        )
    else:
        # Reduce can as a standalone sample using can transmission & direct beam
        can_only_req = ReductionRequest(
            sample_run=str(request.can_run),
            can_run=None,
            sample_trans=request.can_trans,
            sample_direct=request.can_direct,
            user_file=request.user_file,
            wavelength_min=wav_min,
            wavelength_max=wav_max,
        )
        _, _, _, mtd_c, ici_c = _setup_isis_session(can_only_req, settings, mode=mode)
        ws_c = ici_c.WavRangeReduction(wav_min, wav_max, ici_c.DefaultTrans)
        target_c = _find_reduced_workspace_name(mtd_c, str(request.can_run), mode, ws_c)
        saved.extend(
            _save_workspace(
                SaveNXcanSAS,
                SaveNexus,
                mtd_c[target_c],
                run_dir,
                f"{prefix}_can",
                settings,
            )
        )

    return saved


def _save_workspace(
    SaveNXcanSAS: Any,
    SaveNexus: Any,
    workspace: Any,
    output_dir: Path,
    stem: str,
    settings: AppSettings,
) -> List[str]:
    resolved_dir = Path(output_dir).expanduser().resolve()
    resolved_dir.mkdir(parents=True, exist_ok=True)
    if not os.access(resolved_dir, os.W_OK):
        raise PermissionError(f"Output directory is not writable: {resolved_dir}")

    safe_stem = _sanitize_stem(stem)
    saved: List[str] = []
    if settings.save_nxcansas:
        h5_path = resolved_dir / f"{safe_stem}.h5"
        print(f"Saving NXcanSAS file to: {h5_path}", flush=True)
        try:
            SaveNXcanSAS(InputWorkspace=workspace, Filename=str(h5_path))
        except Exception as exc:
            raise RuntimeError(f"SaveNXcanSAS failed for '{h5_path}': {exc}") from exc
        saved.append(str(h5_path))
    if settings.save_nexus:
        nxs_path = resolved_dir / f"{safe_stem}.nxs"
        print(f"Saving Nexus file to: {nxs_path}", flush=True)
        SaveNexus(InputWorkspace=workspace, Filename=str(nxs_path))
        saved.append(str(nxs_path))
    return saved


@register_strategy
class Standard1DStrategy(BaseReductionStrategy):
    """Standard ISIS SANS 1D I(Q) reduction based on mantidTest.py."""

    name = "standard_1d"
    display_name = "Standard 1D I(Q)"
    description = "Standard 1D azimuthal average reduction using ISISCommandInterface."
    requires_mantid = True

    def reduce(self, request: ReductionRequest, settings: AppSettings) -> ReductionResult:
        started = _utc_now()
        _, SaveNXcanSAS, SaveNexus, mtd, ici = _setup_isis_session(
            request, settings, mode="1D"
        )

        wav_min = request.wavelength_min if request.wavelength_min is not None else settings.wavelength_min
        wav_max = request.wavelength_max if request.wavelength_max is not None else settings.wavelength_max
        ws_name = _wav_range_reduction(
            ici, wav_min, wav_max, save_can=_wants_uncorrected(request, settings)
        )
        target_ws = _find_reduced_workspace_name(mtd, request.sample_run, "1D", ws_name)

        run_dir = _run_output_dir(request, settings)
        run_tok = _sample_run_token(request.sample_run)
        prefix = request.output_prefix or f"{settings.instrument}_{run_tok}_1D"
        saved_files = _save_workspace(
            SaveNXcanSAS, SaveNexus, mtd[target_ws], run_dir, prefix, settings
        )
        # Save sample & can transmission workspaces before any subsequent ici.Clean()
        saved_files.extend(
            _save_transmission_workspaces(mtd, run_dir, prefix, request, settings)
        )
        saved_files.extend(
            _save_unsubtracted_and_can(
                request,
                settings,
                mtd,
                SaveNXcanSAS,
                SaveNexus,
                target_ws,
                run_dir,
                prefix,
                "1D",
                wav_min,
                wav_max,
            )
        )

        return ReductionResult(
            job_id=request.job_id,
            status="completed",
            sample_run=request.sample_run,
            strategy=self.name,
            output_files=saved_files,
            message=f"Reduced workspace '{target_ws}' saved to {len(saved_files)} file(s) in {run_dir.name}.",
            started_at=started,
            completed_at=_utc_now(),
            metadata={
                "workspace": target_ws,
                "instrument": settings.instrument,
                "output_dir": str(run_dir),
            },
        )


@register_strategy
class Reduction2DQStrategy(BaseReductionStrategy):
    """2D Q(Qx, Qy) reduction for checking anisotropic or oriented scattering."""

    name = "2d_q"
    display_name = "2D Q (Qx, Qy)"
    description = "2D Q-space reduction using ici.Set2D() saved as NXcanSAS 2D."
    requires_mantid = True

    def reduce(self, request: ReductionRequest, settings: AppSettings) -> ReductionResult:
        started = _utc_now()
        _, SaveNXcanSAS, SaveNexus, mtd, ici = _setup_isis_session(
            request, settings, mode="2D"
        )

        wav_min = request.wavelength_min if request.wavelength_min is not None else settings.wavelength_min
        wav_max = request.wavelength_max if request.wavelength_max is not None else settings.wavelength_max
        ws_name = _wav_range_reduction(
            ici, wav_min, wav_max, save_can=_wants_uncorrected(request, settings)
        )
        target_ws = _find_reduced_workspace_name(mtd, request.sample_run, "2D", ws_name)

        run_dir = _run_output_dir(request, settings)
        run_tok = _sample_run_token(request.sample_run)
        prefix = request.output_prefix or f"{settings.instrument}_{run_tok}_2D"
        saved_files = _save_workspace(
            SaveNXcanSAS, SaveNexus, mtd[target_ws], run_dir, prefix, settings
        )
        saved_files.extend(
            _save_transmission_workspaces(mtd, run_dir, prefix, request, settings)
        )
        saved_files.extend(
            _save_unsubtracted_and_can(
                request,
                settings,
                mtd,
                SaveNXcanSAS,
                SaveNexus,
                target_ws,
                run_dir,
                prefix,
                "2D",
                wav_min,
                wav_max,
            )
        )

        return ReductionResult(
            job_id=request.job_id,
            status="completed",
            sample_run=request.sample_run,
            strategy=self.name,
            output_files=saved_files,
            message=f"2D Q workspace '{target_ws}' saved to {run_dir.name}.",
            started_at=started,
            completed_at=_utc_now(),
            metadata={
                "workspace": target_ws,
                "instrument": settings.instrument,
                "output_dir": str(run_dir),
            },
        )


@register_strategy
class WavelengthOverlapStrategy(BaseReductionStrategy):
    """Multiple wavelength-slice 1D reductions to check for multiple scattering."""

    name = "wavelength_overlap"
    display_name = "Wavelength Overlap Slices"
    description = (
        "Reduces multiple wavelength bands (extra_params['wavelength_slices']) "
        "to inspect overlap and check for multiple scattering."
    )
    requires_mantid = True

    DEFAULT_SLICES: List[Tuple[float, float]] = [
        (1.0, 4.0),
        (4.0, 7.0),
        (7.0, 10.0),
        (10.0, 13.0),
    ]

    def reduce(self, request: ReductionRequest, settings: AppSettings) -> ReductionResult:
        started = _utc_now()
        _, SaveNXcanSAS, SaveNexus, mtd, ici = _setup_isis_session(
            request, settings, mode="1D"
        )

        slices = request.extra_params.get("wavelength_slices", self.DEFAULT_SLICES)
        output_dir = _run_output_dir(request, settings)
        run_tok = _sample_run_token(request.sample_run)
        base_prefix = request.output_prefix or f"{settings.instrument}_{run_tok}_wav"

        saved_files: List[str] = []
        workspaces: List[str] = []
        for wmin, wmax in slices:
            ws_name = ici.WavRangeReduction(float(wmin), float(wmax), ici.DefaultTrans)
            target_ws = _find_reduced_workspace_name(mtd, request.sample_run, "1D", ws_name)
            workspaces.append(target_ws)
            stem = f"{base_prefix}_{wmin:g}_{wmax:g}A"
            saved_files.extend(
                _save_workspace(SaveNXcanSAS, SaveNexus, mtd[target_ws], output_dir, stem, settings)
            )

        return ReductionResult(
            job_id=request.job_id,
            status="completed",
            sample_run=request.sample_run,
            strategy=self.name,
            output_files=saved_files,
            message=f"Completed {len(slices)} wavelength slices.",
            started_at=started,
            completed_at=_utc_now(),
            metadata={"workspaces": workspaces, "slices": slices},
        )


@register_strategy
class AnisotropicSectorStrategy(BaseReductionStrategy):
    """Phi-sector masked 1D reductions to check for anisotropic scattering."""

    name = "anisotropic_sectors"
    display_name = "Anisotropic Sector Masks"
    description = (
        "Reduces separate phi-angle sectors (extra_params['phi_sectors']) "
        "to compare scattering along orthogonal detector directions."
    )
    requires_mantid = True

    DEFAULT_SECTORS: List[Tuple[float, float]] = [
        (-30.0, 30.0),
        (60.0, 120.0),
    ]

    def reduce(self, request: ReductionRequest, settings: AppSettings) -> ReductionResult:
        started = _utc_now()
        sectors = request.extra_params.get("phi_sectors", self.DEFAULT_SECTORS)
        use_mirror = bool(request.extra_params.get("use_mirror", True))
        output_dir = _run_output_dir(request, settings)
        run_tok = _sample_run_token(request.sample_run)
        base_prefix = request.output_prefix or f"{settings.instrument}_{run_tok}_phi"

        saved_files: List[str] = []
        workspaces: List[str] = []
        wav_min = request.wavelength_min if request.wavelength_min is not None else settings.wavelength_min
        wav_max = request.wavelength_max if request.wavelength_max is not None else settings.wavelength_max

        for phi_min, phi_max in sectors:
            _, SaveNXcanSAS, SaveNexus, mtd, ici = _setup_isis_session(
                request, settings, mode="1D"
            )
            ici.SetPhiLimit(float(phi_min), float(phi_max), use_mirror=use_mirror)
            ws_name = ici.WavRangeReduction(wav_min, wav_max, ici.DefaultTrans)
            target_ws = _find_reduced_workspace_name(mtd, request.sample_run, "1D", ws_name)
            workspaces.append(target_ws)
            stem = f"{base_prefix}_{phi_min:g}_to_{phi_max:g}deg"
            saved_files.extend(
                _save_workspace(SaveNXcanSAS, SaveNexus, mtd[target_ws], output_dir, stem, settings)
            )

        return ReductionResult(
            job_id=request.job_id,
            status="completed",
            sample_run=request.sample_run,
            strategy=self.name,
            output_files=saved_files,
            message=f"Completed {len(sectors)} sector-masked reductions.",
            started_at=started,
            completed_at=_utc_now(),
            metadata={"workspaces": workspaces, "phi_sectors": sectors},
        )


@register_strategy
class Mock1DStrategy(BaseReductionStrategy):
    """Synthetic 1D SANS reduction (Guinier + Porod curve) for testing without Mantid."""

    name = "mock_1d"
    display_name = "Mock 1D (Testing)"
    description = "Generates realistic synthetic 1D I(Q) NXcanSAS data without Mantid."
    requires_mantid = False

    def reduce(self, request: ReductionRequest, settings: AppSettings) -> ReductionResult:
        started = _utc_now()
        seed = abs(hash(f"{request.sample_run}_{request.can_run}")) % (2**32)
        rng = np.random.default_rng(seed)

        q = np.geomspace(0.004, 0.35, 120)
        rg = float(request.extra_params.get("rg", 25.0 + (seed % 20)))
        i0 = float(request.extra_params.get("i0", 15.0 + (seed % 10)))
        bg = float(request.extra_params.get("background", 0.04))

        # Guinier-Porod-like scattering profile
        ideal = i0 / (1.0 + (q * rg) ** 2 / 3.0) ** 2 + bg
        err = np.maximum(0.03 * ideal + 0.004 / np.sqrt(q), 0.002)
        noisy = np.maximum(ideal + rng.normal(0.0, err * 0.5), 1e-4)

        run_dir = _run_output_dir(request, settings)
        run_tok = _sample_run_token(request.sample_run)
        prefix = request.output_prefix or f"{settings.instrument}_{run_tok}_mock_1D"
        h5_path = run_dir / f"{prefix}.h5"

        can_ideal = bg + 0.08 * np.exp(-q * 5.0)
        can_err = np.maximum(0.04 * can_ideal + 0.002, 0.001)
        can_noisy = np.maximum(can_ideal + rng.normal(0.0, can_err * 0.3), 1e-4)

        sample_unsub = noisy + (can_noisy if request.can_run else 0.0)
        sample_unsub_err = np.sqrt(err**2 + (can_err**2 if request.can_run else 0.0))

        save_1d_nxcansas(
            h5_path,
            q=q,
            intensity=noisy,
            intensity_err=err,
            q_err=0.02 * q,
            title=f"Run {request.sample_run} (Mock 1D)",
            metadata={
                "sample_run": request.sample_run,
                "can_run": request.can_run or "",
                "strategy": self.name,
                "instrument": settings.instrument,
                "data_type": "scattering",
            },
        )
        saved_files = [str(h5_path)]

        if settings.save_unsubtracted_and_can and request.can_run:
            unsub_path = run_dir / f"{prefix}_sample_unsubtracted.h5"
            save_1d_nxcansas(
                unsub_path,
                q=q,
                intensity=sample_unsub,
                intensity_err=sample_unsub_err,
                q_err=0.02 * q,
                title=f"Run {request.sample_run} Sample Unsubtracted (Mock)",
                metadata={
                    "sample_run": request.sample_run,
                    "strategy": self.name,
                    "instrument": settings.instrument,
                    "data_type": "sample_unsubtracted",
                },
            )
            saved_files.append(str(unsub_path))

            can_path = run_dir / f"{prefix}_can.h5"
            save_1d_nxcansas(
                can_path,
                q=q,
                intensity=can_noisy,
                intensity_err=can_err,
                q_err=0.02 * q,
                title=f"Run {request.can_run} Can Scattering (Mock)",
                metadata={
                    "sample_run": request.sample_run,
                    "can_run": request.can_run,
                    "strategy": self.name,
                    "instrument": settings.instrument,
                    "data_type": "can",
                },
            )
            saved_files.append(str(can_path))

        if settings.save_transmission:
            wl = np.linspace(0.9, 13.0, 80)
            s_trans = 0.65 * np.exp(-0.04 * wl) + rng.normal(0.0, 0.005, size=len(wl))
            s_trans_err = np.full_like(wl, 0.006)
            s_trans_path = run_dir / f"{prefix}_sample_trans.dat"
            save_transmission_ascii(
                s_trans_path,
                wavelength=wl,
                transmission=np.clip(s_trans, 0.01, 1.0),
                transmission_err=s_trans_err,
                title=f"Run {request.sample_run} Sample Transmission (Mock)",
                metadata={"sample_run": request.sample_run, "transmission_kind": "sample"},
            )
            saved_files.append(str(s_trans_path))

            if request.can_run:
                c_trans = 0.88 * np.exp(-0.015 * wl) + rng.normal(0.0, 0.004, size=len(wl))
                c_trans_err = np.full_like(wl, 0.005)
                c_trans_path = run_dir / f"{prefix}_can_trans.dat"
                save_transmission_ascii(
                    c_trans_path,
                    wavelength=wl,
                    transmission=np.clip(c_trans, 0.01, 1.0),
                    transmission_err=c_trans_err,
                    title=f"Run {request.can_run} Can Transmission (Mock)",
                    metadata={"can_run": request.can_run, "transmission_kind": "can"},
                )
                saved_files.append(str(c_trans_path))

        return ReductionResult(
            job_id=request.job_id,
            status="completed",
            sample_run=request.sample_run,
            strategy=self.name,
            output_files=saved_files,
            message=f"Mock 1D reduction saved {len(saved_files)} file(s) to {run_dir.name}.",
            started_at=started,
            completed_at=_utc_now(),
            metadata={"mock": True, "rg": rg, "i0": i0, "output_dir": str(run_dir)},
        )


@register_strategy
class Mock2DStrategy(BaseReductionStrategy):
    """Synthetic 2D anisotropic SANS reduction for testing 2D plotting without Mantid."""

    name = "mock_2d"
    display_name = "Mock 2D Q (Testing)"
    description = "Generates realistic synthetic 2D I(Qx, Qy) NXcanSAS data without Mantid."
    requires_mantid = False

    def reduce(self, request: ReductionRequest, settings: AppSettings) -> ReductionResult:
        started = _utc_now()
        qx = np.linspace(-0.2, 0.2, 64)
        qy = np.linspace(-0.2, 0.2, 64)
        gx, gy = np.meshgrid(qx, qy)
        # Mildly anisotropic scattering pattern with beamstop mask
        r2 = (gx / 0.05) ** 2 + (gy / 0.08) ** 2
        intensity = 25.0 * np.exp(-0.5 * r2) + 0.05
        beamstop = (gx**2 + gy**2) < 0.015**2
        intensity[beamstop] = np.nan

        output_dir = _run_output_dir(request, settings)
        run_tok = _sample_run_token(request.sample_run)
        prefix = request.output_prefix or f"{settings.instrument}_{run_tok}_mock_2D"
        h5_path = output_dir / f"{prefix}.h5"

        save_2d_nxcansas(
            h5_path,
            qx=qx,
            qy=qy,
            intensity=intensity,
            title=f"Run {request.sample_run} (Mock 2D)",
            metadata={
                "sample_run": request.sample_run,
                "strategy": self.name,
                "instrument": settings.instrument,
            },
        )

        return ReductionResult(
            job_id=request.job_id,
            status="completed",
            sample_run=request.sample_run,
            strategy=self.name,
            output_files=[str(h5_path)],
            message=f"Mock 2D reduction saved to {h5_path.name}.",
            started_at=started,
            completed_at=_utc_now(),
            metadata={"mock": True},
        )
