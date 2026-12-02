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
        return ";".join(dirs) + (";" if dirs else "")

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
