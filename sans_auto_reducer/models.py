"""Data models for reduction requests, results, and plottable datasets."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import uuid

import numpy as np


@dataclass
class ReductionRequest:
    """Parameters describing a single triggered SANS data reduction job."""

    sample_run: str
    can_run: Optional[str] = None
    sample_trans: Optional[str] = None
    sample_direct: Optional[str] = None
    can_trans: Optional[str] = None
    can_direct: Optional[str] = None
    strategy: Optional[str] = None
    user_file: Optional[str] = None
    output_dir: Optional[str] = None
    output_prefix: Optional[str] = None
    wavelength_min: Optional[float] = None
    wavelength_max: Optional[float] = None
    extra_params: Dict[str, Any] = field(default_factory=dict)
    #: Runs to add together (only used by "add_runs" jobs)
    runs: List[str] = field(default_factory=list)
    callback_url: Optional[str] = None
    job_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReductionRequest":
        valid = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid}
        if "sample_run" not in filtered or str(filtered["sample_run"]).strip() == "":
            raise ValueError("'sample_run' is required for a reduction request.")
        filtered["sample_run"] = str(filtered["sample_run"])
        for key in ("can_run", "sample_trans", "sample_direct", "can_trans", "can_direct"):
            if key in filtered and filtered[key] is not None:
                filtered[key] = str(filtered[key])
        if "output_dir" in filtered and filtered["output_dir"] is not None:
            out_str = str(filtered["output_dir"]).strip()
            if ".." in Path(out_str).parts:
                raise ValueError(f"Invalid output_dir '{out_str}': directory traversal is not permitted.")
            filtered["output_dir"] = out_str
        if "runs" in filtered:
            raw = filtered["runs"] or []
            if isinstance(raw, (str, int)):
                raw = [raw]
            filtered["runs"] = [str(r) for r in raw]
        return cls(**filtered)


@dataclass
class ReductionResult:
    """Outcome of a reduction job returned to the UI and the calling process."""

    job_id: str
    status: str  # "queued", "running", "completed", "failed"
    sample_run: str
    strategy: str
    output_files: List[str] = field(default_factory=list)
    message: str = ""
    error: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReductionResult":
        valid = {f.name for f in cls.__dataclass_fields__.values()}
        return cls(**{k: v for k, v in data.items() if k in valid})


@dataclass
class ReducedDataset:
    """In-memory representation of a reduced 1D or 2D SANS dataset for plotting."""

    dataset_id: str
    label: str
    file_path: str
    ndim: int  # 1 for I(Q), 2 for I(Qx, Qy)
    intensity: np.ndarray
    q: Optional[np.ndarray] = None
    intensity_err: Optional[np.ndarray] = None
    q_err: Optional[np.ndarray] = None
    qx: Optional[np.ndarray] = None
    qy: Optional[np.ndarray] = None
    q_units: str = "1/A"
    i_units: str = "1/cm"
    x_label: str = "Q"
    y_label: str = "I(Q)"
    data_type: str = "scattering"  # "scattering", "sample_unsubtracted", "can", "transmission"
    metadata: Dict[str, Any] = field(default_factory=dict)
