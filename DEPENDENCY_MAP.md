# Dependency Map: SANSAutoReducer

## 1. Internal Module Dependency Graph

The internal modules in `sans_auto_reducer` follow a tiered dependency hierarchy.

```
       +---------------------------------------------+
       |               gui.main_window               |
       +---------------------------------------------+
         /         |              |               \
        v          v              v                v
+-------------+ +-------------+ +---------------+ +------------------+
| gui.plot_   | | gui.settings| | ipc.server    | | reduction.add_   |
| widget      | | _dialog     | |               | | runs             |
+-------------+ +-------------+ +---------------+ +------------------+
        \          |              |       |        /         |
         \         v              v       v       /          |
          +--> +-----------------------------+ <-+           |
               |       models & config       |               |
               +-----------------------------+               |
                              ^                              |
                              |                              |
               +-----------------------------+               |
               |    reduction.runner         | <-------------+
               +-----------------------------+
                              |
                              v
               +-----------------------------+
               |    reduction.worker         |
               +-----------------------------+
                              |
                              v
               +-----------------------------+
               | reduction.strategies & base |
               +-----------------------------+
                              |
                              v
               +-----------------------------+
               |         io.nxcansas         |
               +-----------------------------+
```

### Module Cross-References

| Module | Depends On Internal Modules | Depended On By | Architectural Classification |
|---|---|---|---|
| `sans_auto_reducer.models` | *None* | `config`, `io.nxcansas`, `ipc.server`, `reduction.base`, `reduction.runner`, `reduction.strategies`, `reduction.worker`, `gui.main_window`, `gui.plot_widget` | **Core Domain Entities** (Leaf tier) |
| `sans_auto_reducer.config` | *None* (pure stdlib + Path) | `ipc.server`, `reduction.base`, `reduction.runner`, `reduction.strategies`, `reduction.worker`, `reduction.add_runs`, `gui.settings_dialog`, `gui.main_window` | **Configuration & Persistence** (Leaf tier) |
| `sans_auto_reducer.io.nxcansas` | `models` | `reduction.strategies`, `gui.main_window` | **I/O & NeXus Serialization** |
| `sans_auto_reducer.reduction.base` | `config`, `models` | `reduction.strategies`, `reduction.runner`, `reduction.worker`, `ipc.server`, `gui.main_window`, `gui.settings_dialog` | **Reduction Abstractions & Registry** |
| `sans_auto_reducer.reduction.strategies` | `config`, `models`, `io.nxcansas`, `reduction.base` | `reduction.runner`, `reduction.worker`, `gui.main_window` | **Concrete Reduction Algorithms** |
| `sans_auto_reducer.reduction.add_runs` | `config`, `models` | `reduction.runner`, `reduction.worker`, `ipc.server`, `gui.main_window` | **Run Addition Utility** |
| `sans_auto_reducer.reduction.runner` | `config`, `models`, `reduction.base`, `reduction.strategies`, `reduction.add_runs` | `ipc.server` | **Subprocess Execution Orchestrator** |
| `sans_auto_reducer.reduction.worker` | `config`, `models`, `reduction.base`, `reduction.strategies`, `reduction.add_runs` | *Invoked via CLI subprocess* | **Conda Environment Entry Point** |
| `sans_auto_reducer.ipc.client` | *None* (stdlib only: `urllib`, `json`, `http.server`) | *External clients, sequencer, integration tests* | **Lightweight Client SDK** |
| `sans_auto_reducer.ipc.server` | `config`, `models`, `reduction.runner`, `reduction.add_runs`, `reduction.base` | `gui.main_window` | **HTTP Trigger Server** |
| `sans_auto_reducer.gui.qt_compat`| *None* | `gui.plot_widget`, `gui.settings_dialog`, `gui.main_window` | **Qt Binding Abstraction Layer** |
| `sans_auto_reducer.gui.plot_widget` | `models`, `gui.qt_compat` | `gui.main_window` | **Matplotlib Canvas Widget** |
| `sans_auto_reducer.gui.settings_dialog` | `config`, `gui.qt_compat`, `reduction.base` | `gui.main_window` | **Modal Settings Editor** |
| `sans_auto_reducer.gui.main_window` | `config`, `models`, `io.nxcansas`, `ipc.server`, `reduction.base`, `reduction.strategies`, `reduction.add_runs`, `gui.qt_compat`, `gui.plot_widget`, `gui.settings_dialog` | `run_app.py`, console script | **Application Presentation Root** |

---

## 2. External Dependencies

### 2.1 Core Runtime Dependencies (`pyproject.toml`)

```toml
[project]
requires-python = ">=3.9"
dependencies = [
    "numpy",
    "matplotlib",
    "h5py",
    "qtpy",
]
```

| Dependency | Purpose | Scope / Usage | Criticality |
|---|---|---|---|
| `numpy` | Vectorized mathematical operations, array storage for $Q, I(Q), \delta I$, transmission vectors | `io/nxcansas.py`, `reduction/strategies.py`, `gui/plot_widget.py`, `reduction/add_runs.py` | **CRITICAL** |
| `matplotlib` | 1D curve plots, error bars, 2D colormesh heatmaps, Qt canvas integration | `gui/plot_widget.py`, `gui/qt_compat.py` | **CRITICAL** |
| `h5py` | Reading/writing NXcanSAS v1.1 HDF5 files; NeXus UUID metadata inspection | `io/nxcansas.py`, `reduction/add_runs.py` | **CRITICAL** |
| `qtpy` | Unified Qt binding wrapper allowing execution across PyQt5, PyQt6, PySide6 | `gui/qt_compat.py` | **HIGH** |

---

### 2.2 Isolated / Environment Scientific Dependencies (Mantid)

These dependencies are **not** imported directly by the main application process. Instead, they are resolved inside the designated Mantid conda environment (`mantid7p0-developer`) or an explicit Python executable.

| Dependency Symbol | Importing Module | Description | Isolation Mechanism |
|---|---|---|---|
| `mantid.simpleapi` (`ConfigService`, `SaveNXcanSAS`, `SaveNexus`, `mtd`) | `reduction/strategies.py:34-40`, `reduction/add_runs.py:270-272` | Core Mantid data processing algorithms and workspace registry | Spawns `conda run -n mantid7p0-developer python -m sans_auto_reducer.reduction.worker` |
| `sans.command_interface.ISISCommandInterface` (`ici`) | `reduction/strategies.py:41` | High-level ISIS SANS reduction workflow commands (`LARMOR()`, `MaskFile()`, `AssignSample()`, `WavRangeReduction()`) | Spawns worker subprocess |
| `SANSadd2.add_runs` | `reduction/add_runs.py:228-233` | Dedicated ISIS SANS run adder algorithm (sums raw NeXus event/histogram runs) | Spawns worker subprocess |
| `mantid.api.FileFinder` | `reduction/add_runs.py:198-216` | Mantid data archive file resolver | Spawns worker subprocess |

---

### 2.3 Build, Development & Test Dependencies

*Note:* Currently missing from `pyproject.toml` `optional-dependencies` / `dev` table (Identified Technical Debt).

| Dependency | Purpose | Evidence |
|---|---|---|
| `pytest` | Test execution harness | Configured in `pyproject.toml: [tool.pytest.ini_options]` |
| `pytest-mock` | Function monkeypatching and mock object injection | Used across `tests/` |
| `pytest-qt` | Headless Qt widget lifecycle management and signal testing | Used in `tests/test_gui.py` |
| `setuptools>=61.0` | Build backend | Configured in `pyproject.toml: [build-system]` |

---

## 3. Platform Dependencies and OS Coupling

### 3.1 Path Separators & Case Sensitivity
- **Evidence:** `tests/test_config.py:35` fails on Windows:
  ```python
  AssertionError: assert '\\ISISData\\LARMOR\\cycle_26_3\\LARMOR00100464.nxs' == '/ISISData/LARMOR/cycle_26_3/LARMOR00100464.nxs'
  ```
- **Cause:** `AppSettings.resolve_run_path` relies on `Path / filename` and converts to `str`, which produces backslashes (`\`) on Windows and forward slashes (`/`) on POSIX. The test fixture strictly asserts POSIX slashes.
- **Impact:** Any component expecting normalized POSIX paths or comparing path strings fails on Windows.

### 3.2 Hardcoded Infrastructure Paths
- **Evidence:** `settings.json` and `sans_auto_reducer/config.py`:
  - `user_file`: `/home/isissansspark/Documents/data/LARMOR/Masks/USER_Buchholz_263D_Changer_r100461.TOML`
  - `data_search_dirs`: `["/home/isissansspark/Documents/data/LARMOR/Masks/"]`
  - `raw_data_dir`: `/ISISData/LARMOR/Instrument/data/cycle_26_3`
- **Impact:** The application is tightly coupled to the local filesystem hierarchy of ISIS instrument beamline workstations (`isissansspark`). When executed in CI, test environments, or personal developer machines, these paths are invalid.

### 3.3 HDF5 File Locking
- **Evidence:** `reduction/runner.py:112`:
  ```python
  env.setdefault("HDF5_USE_FILE_LOCKING", "FALSE")
  ```
- **Reason:** Network filesystems (e.g. NFS / Lustre / SMB mounts at ISIS) frequently fail or hang on HDF5 POSIX advisory file locks. Setting `HDF5_USE_FILE_LOCKING="FALSE"` bypasses locking errors.

---

## 4. Coupling Analysis

1. **Mantid Global State Coupling (HIGH RISK):**
   - `ISISCommandInterface` is an imperative, stateful facade over Mantid's global singleton `AnalysisDataService` (`mtd`).
   - Multiple calls to `_setup_isis_session` execute `ici.Clean()`, clearing all workspaces in memory. If intermediate workspaces are needed across calls, they are deleted unless written to disk immediately.
2. **Subprocess Isolation Coupling (HEALTHY):**
   - The design isolates Mantid's heavy, C++-backed Python libraries into a separate worker subprocess. This prevents version incompatibilities between the GUI Qt runtime (e.g. PySide6 / PyQt6) and Mantid's internal Qt5/PyQt5 dependencies.
3. **IPC Loose Coupling (EXCELLENT):**
   - The `ReducerClient` requires zero third-party packages, depending strictly on Python standard library modules (`urllib.request`, `json`, `http.server`). This allows external instrument control sequencers to trigger reductions without needing Mantid or PyQt installed in their environment.
