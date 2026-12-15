"""Application settings and persistence for SANSAutoReducer."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, List, Optional


DEFAULT_SETTINGS_PATH = Path(__file__).resolve().parent.parent / "settings.json"


@dataclass
class AppSettings:
    """Configuration for reduction paths, Mantid environment, IPC server, and defaults."""

    # Instrument & ISIS SANS files
    instrument: str = "LARMOR"
    user_file: str = (
        "/home/isissansspark/Documents/data/LARMOR/Masks/"
        "USER_Buchholz_263D_Changer_r100461.TOML"
    )
    data_search_dirs: List[str] = field(
        default_factory=lambda: [
            "/home/isissansspark/Documents/data/LARMOR/Masks/",
        ]
    )
    raw_data_dir: str = "/ISISData/LARMOR/Instrument/data/cycle_26_3"
    run_filename_template: str = "{instrument}00{run}.nxs"
    output_dir: str = "./reduced_data"

    # Default transmission / direct beam runs (can be overridden per trigger)
    default_sample_trans: str = "100462"
    default_sample_direct: str = "100461"
    default_can_trans: str = "100461"
    default_can_direct: str = "100461"

    # Reduction defaults
    default_strategy: str = "standard_1d"
    wavelength_min: Optional[float] = None
    wavelength_max: Optional[float] = None
    save_nxcansas: bool = True
    save_nexus: bool = False
    save_transmission: bool = True
    save_unsubtracted_and_can: bool = True
    custom_strategies_dir: str = ""

    # Add runs (summing raw data files with the ISIS SANS run adder)
    #: Folder for added (summed) run files. Added to the Mantid data search path.
    #: Must NOT be the reduced data output folder (or inside it).
    added_runs_dir: str = "./added_runs"
    add_runs_save_as_event: bool = False
    add_runs_binning: str = "Monitors"  # "Monitors", "SaveAsEventData" or a rebin string
    add_runs_overlay: bool = False
    add_runs_check_uuids: bool = True
    #: HDF5 paths (tried in order) holding the sample UUID in each raw NeXus file
    add_runs_sample_uuid_paths: List[str] = field(
        default_factory=lambda: [
            "raw_data_1/sample/uuid",
            "raw_data_1/sample/sample_id",
            "raw_data_1/sample/id",
            "raw_data_1/selog/sample_id/value",
            "raw_data_1/selog/sample_uuid/value",
        ]
    )
    #: HDF5 paths (tried in order) holding the measurement UUID in each raw NeXus file
    add_runs_measurement_uuid_paths: List[str] = field(
        default_factory=lambda: [
            "raw_data_1/measurement_id",
            "raw_data_1/measurement_uuid",
            "raw_data_1/selog/measurement_id/value",
        ]
    )

    # Mantid execution environment
    conda_env: str = "mantid7p0-developer"
    conda_executable: str = "conda"
    python_executable: str = ""
    use_mock_reducer: bool = False
    reduction_timeout_seconds: int = 600

    # IPC HTTP server
    server_host: str = "127.0.0.1"
    server_port: int = 8765

    # UI preferences
    auto_select_new_datasets: bool = True

    def resolve_run_path(self, run_spec: Optional[str | int]) -> Optional[str]:
        """Resolve a run number or explicit file path to an absolute/formatted path."""
        if run_spec is None:
            return None
        text = str(run_spec).strip()
        if not text or text == "0":
            return None
        # If caller already passed a path or filename with extension, use it directly
        if "/" in text or "\\" in text or text.lower().endswith((".nxs", ".raw", ".h5")):
            return text
        filename = self.run_filename_template.format(
            instrument=self.instrument,
            run=text,
        )
        return str(Path(self.raw_data_dir) / filename)

    def mantid_search_dirs_string(self) -> str:
        """Return semicolon-separated search directory string expected by Mantid ConfigService."""
        dirs = [d.strip() for d in self.data_search_dirs if d and d.strip()]
        if self.raw_data_dir and self.raw_data_dir.strip():
            if self.raw_data_dir.strip() not in dirs:
                dirs.append(self.raw_data_dir.strip())
        if self.user_file and self.user_file.strip():
            user_parent = str(Path(self.user_file).parent)
            if user_parent not in dirs:
                dirs.append(user_parent)
        added = self.resolved_added_runs_dir()
        if added and not self.added_runs_dir_error():
            if str(added) not in dirs:
                dirs.append(str(added))
        return ";".join(dirs) + (";" if dirs else "")

    def resolved_added_runs_dir(self) -> Optional[Path]:
        """Absolute path of the added-runs folder (or None if not configured)."""
        text = (self.added_runs_dir or "").strip()
        if not text:
            return None
        return Path(text).expanduser().resolve()

    def added_runs_dir_error(self) -> Optional[str]:
        """Return a message if the added-runs folder is invalid, otherwise None.

        The folder must differ from the reduced data output folder and must not be
        nested inside it, so the Mantid search path is not polluted with reduced data.
        """
        added = self.resolved_added_runs_dir()
        if added is None:
            return "No added-runs folder is configured."
        output = Path(self.output_dir or ".").expanduser().resolve()
        if added == output:
            return f"Added-runs folder must not be the reduced data folder ({output})."
        if output in added.parents:
            return f"Added-runs folder must not be inside the reduced data folder ({output})."
        return None

    def to_dict(self) -> dict[str, Any]:
        """Serialize settings to a JSON-compatible dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppSettings":
        """Create AppSettings from a dictionary, ignoring unknown keys."""
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)

    def save(self, path: str | Path = DEFAULT_SETTINGS_PATH) -> Path:
        """Persist settings to a JSON file."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, indent=2)
        return target

    @classmethod
    def load(cls, path: str | Path = DEFAULT_SETTINGS_PATH) -> "AppSettings":
        """Load settings from JSON file; returns defaults if file does not exist."""
        target = Path(path)
        if not target.exists():
            return cls()
        with target.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError(f"Settings file {target} must contain a JSON object.")
        return cls.from_dict(data)
