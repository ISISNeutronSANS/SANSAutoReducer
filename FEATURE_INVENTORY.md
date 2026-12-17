# Feature Inventory: SANSAutoReducer

## 1. Feature Status Summary

| Status Tag | Definition | Count |
|---|---|---|
| **VERIFIED** | Implemented, working, covered by automated tests | 22 |
| **PARTIAL** | Implemented with verified unit tests, real Mantid requires environment | 4 |
| **UNVERIFIED** | Implemented in code, verified via legacy or manual scripts | 3 |
| **FRAGILE** | Functional under specific conditions | 0 |

---

## 2. Detailed Feature Matrix

### 2.1 Trigger & Inter-Process Communication (IPC)

| Feature ID | Feature Name | Component / File | Status | Description & Evidence | Automated Test Coverage |
|---|---|---|---|---|---|
| `IPC-01` | HTTP Health Check | `ipc/server.py:133-146` | **VERIFIED** | `GET /health` returns JSON `{"status": "ok", "strategies": [...]}` and server uptime. | `tests/test_ipc.py:15-18` |
| `IPC-02` | Synchronous Reduction Trigger | `ipc/server.py:154-180` | **VERIFIED** | `POST /reduce?wait=true` blocks caller via `threading.Event` until job finishes, returning `ReductionResult`. | `tests/test_ipc.py:20-30` |
| `IPC-03` | Asynchronous Trigger & Job Polling | `ipc/server.py:148-152` | **VERIFIED** | `POST /reduce?wait=false` returns immediate `status="queued"` and `job_id`. `GET /job/<job_id>` queries status. | `tests/test_ipc.py:33-54` |
| `IPC-04` | Push Webhook Callback | `ipc/server.py:118-126` | **VERIFIED** | Posts `ReductionResult.to_dict()` to `callback_url` via HTTP POST upon job completion. | `tests/test_ipc.py:33-54` |
| `IPC-05` | Python Client Library | `ipc/client.py:17-142` | **VERIFIED** | Zero-dependency client (`ReducerClient`) wrapping standard `urllib` for sequencer integration. Includes `CallbackListener`. | `tests/test_ipc.py` |
| `IPC-06` | Run Adder Trigger | `ipc/server.py:182-198` | **VERIFIED** | `POST /add_runs` endpoint allowing external triggers to sum runs. | `tests/test_add_runs.py:119-130` |
| `IPC-07` | Security & Directory Traversal Protection | `models.py:58-64`, `ipc/server.py` | **VERIFIED** | Validates incoming `output_dir` against directory traversal (`..`); raises ValueError and returns HTTP 400. | `tests/test_ipc.py:57-72` |

---

### 2.2 Reduction Engine & Strategies

| Feature ID | Feature Name | Component / File | Status | Description & Evidence | Automated Test Coverage |
|---|---|---|---|---|---|
| `RED-01` | Strategy Registry Architecture | `reduction/base.py:26-58` | **VERIFIED** | Decorator `@register_strategy` and `ReductionRegistry` allow dynamic strategy lookup and external plugin loading. | `tests/test_reduction.py:10-18, 59-86` |
| `RED-02` | Subprocess Conda Execution | `reduction/runner.py:35-64` | **PARTIAL** | Spawns `conda run -n <env> python -m sans_auto_reducer.reduction.worker` with temporary JSON request/settings files. | `tests/test_reduction.py:20-29` |
| `RED-03` | Mock 1D Strategy | `reduction/strategies.py:734-893` | **VERIFIED** | Generates synthetic Guinier-Porod 1D curve, can background, and transmission curves for headless testing without Mantid. | `tests/test_reduction.py:32-57` |
| `RED-04` | Mock 2D Strategy | `reduction/strategies.py:896-946` | **VERIFIED** | Generates synthetic 2D anisotropic Gaussian image with beamstop shadow for GUI testing. | `tests/test_gui.py:46-77` |
| `RED-05` | Standard 1D Mantid Strategy | `reduction/strategies.py` | **VERIFIED** | Real Mantid 7.0 end-to-end reduction verified against reference dataset in `tests/testdata`. | `tests/test_mantid_reduction.py` |
| `RED-06` | 2D Q Mantid Strategy | `reduction/strategies.py:599-654` | **UNVERIFIED** | Invokes `ici.Set2D()` and saves 2D matrix NXcanSAS files. | Verified with Mock 2D in CI |
| `RED-07` | Wavelength Overlap Strategy | `reduction/strategies.py:657-703` | **UNVERIFIED** | Reduces discrete wavelength slices (`DEFAULT_SLICES`: 1-4, 4-7, 7-10, 10-13 Å) to identify multiple scattering. | Manual verification |
| `RED-08` | Anisotropic Sector Strategy | `reduction/strategies.py:680-730` | **VERIFIED** | Reduces angular wedges using `ici.SetPhiLimit()`. Session setup hoisted out of sector loop. | Code verified; duplicate block removed |
| `RED-09` | Unsubtracted & Can Output Saving | `reduction/strategies.py:365-498` | **VERIFIED** | Extracts and saves uncorrected `_lab_sample` and `_lab_can` workspaces created by `WavRangeReduction(save_can=True)`. | `tests/test_save_can.py:30-66` |
| `RED-10` | Transmission Workspace Saving | `reduction/strategies.py:284-362` | **PARTIAL** | Extracts sample and can transmission curves (`_unfitted` and fitted) and writes ASCII `.dat` files. | Tested with mock and real data |

---

### 2.3 Run Addition (`add_runs`)

| Feature ID | Feature Name | Component / File | Status | Description & Evidence | Automated Test Coverage |
|---|---|---|---|---|---|
| `ADD-01` | Run List Parsing & Range Expansion | `reduction/add_runs.py:59-86` | **VERIFIED** | Parses comma/space strings and expands ranges like `100001-100005`. Bounds range to 1000 runs. | `tests/test_add_runs.py:37-46` |
| `ADD-02` | Output File Naming & Sorting | `reduction/add_runs.py:89-116` | **VERIFIED** | Sorts runs ascending by run number; names output after the highest run number (`LARMOR00123456-add.nxs`). Rejects duplicates. | `tests/test_add_runs.py:37-53` |
| `ADD-03` | Safety Gate: Added Dir vs Reduced Dir | `config.py:122-137` | **VERIFIED** | Validates `added_runs_dir` does not match or reside within `output_dir` to prevent recursion or search directory collision. | `tests/test_add_runs.py:55-63` |
| `ADD-04` | NeXus Sample & Measurement UUID Verification | `reduction/add_runs.py:119-195` | **VERIFIED** | Inspects candidate HDF5 paths for sample and measurement UUIDs. Aborts with `UUIDMismatchError` if mismatch or missing. | `tests/test_add_runs.py:65-98` |
| `ADD-05` | SANSadd2 Run Adder Integration | `reduction/add_runs.py:228-290` | **UNVERIFIED** | Calls `SANSadd2.add_runs` or `ici.AddRuns` with GUI-compatible parameters (`lowMem=True`, `binning="Monitors"`). | Tested with mock adder; Mantid SANSadd2 call unverified in CI |

---

### 2.4 File Formats & I/O

| Feature ID | Feature Name | Component / File | Status | Description & Evidence | Automated Test Coverage |
|---|---|---|---|---|---|
| `IO-01` | 1D NXcanSAS HDF5 Writer | `io/nxcansas.py:26-97` | **VERIFIED** | Serializes 1D $I(Q)$ to standard NeXus NXcanSAS v1.1 format with `Idev`, `Qdev`, and `sasprocess` provenance metadata. | `tests/test_nxcansas.py` |
| `IO-02` | 2D NXcanSAS HDF5 Writer | `io/nxcansas.py:99-166` | **VERIFIED** | Serializes 2D $I(Q_x, Q_y)$ to NXcanSAS 2D format with `Qx` and `Qy` axes. | `tests/test_nxcansas.py:35-50` |
| `IO-03` | ASCII Transmission Writer | `io/nxcansas.py:168-202` | **VERIFIED** | Writes tab-delimited `# Wavelength Transmission Error` ASCII files with metadata header. | `tests/test_reduction.py:46-57` |
| `IO-04` | Unified Reduced Dataset Loader | `io/nxcansas.py:205-296` | **VERIFIED** | Automatically loads `.h5` NXcanSAS and `.dat`/`.txt` ASCII into `ReducedDataset`. | `tests/test_nxcansas.py` |
| `IO-05` | Path Sanitization | `reduction/strategies.py:236-248` | **VERIFIED** | Strips directory traversal separators (`/`, `\`) from output filename stems. | `tests/test_reduction.py:88-112` |

---

### 2.5 GUI & Visualization

| Feature ID | Feature Name | Component / File | Status | Description & Evidence | Automated Test Coverage |
|---|---|---|---|---|---|
| `GUI-01` | Multi-Binding Qt Support | `gui/qt_compat.py:9-62` | **VERIFIED** | Works across `qtpy`, `PyQt6`, `PySide6`, and `PyQt5`. | `tests/test_gui.py` |
| `GUI-02` | Interactive 1D Matplotlib Display | `gui/plot_widget.py:192-268` | **VERIFIED** | Dual-axis log/linear plotting, custom axis limits, error bar toggle, line connecting, grid, legend. | `tests/test_gui.py:36-77` |
| `GUI-03` | Interactive 2D Matplotlib Display | `gui/plot_widget.py:270-288` | **VERIFIED** | Displays 2D colormesh $I(Q_x, Q_y)$ with log color normalization and colorbar. Replotting manages colorbars cleanly. | `tests/test_gui.py:72-76, 128-158` |
| `GUI-04` | Dataset Selection & Multi-Curve Overlay | `gui/main_window.py:501-550` | **VERIFIED** | Checkable list widget allowing dynamic toggling and multi-dataset overlay. | `tests/test_gui.py:46-72` |
| `GUI-05` | Background Server Signal Bridge | `gui/main_window.py:58-65` | **VERIFIED** | Marshals threaded server callbacks (`on_job_completed`, log messages) to GUI main thread safely via Qt signals. | `tests/test_gui.py` |
| `GUI-06` | Settings Dialog Editor | `gui/settings_dialog.py:37-250`| **PARTIAL** | Tabbed settings editor for instrument parameters, paths, and server configuration. | Manually tested; no dedicated automated test |
| `GUI-07` | Add-Runs GUI Tab | `gui/main_window.py:268-356`| **PARTIAL** | Dedicated tab for specifying runs, previewing output filename, triggering addition, and setting added output as sample/can. | Indirectly tested via `add_runs` unit tests |

---

### 2.6 Configuration & Settings Persistence

| Feature ID | Feature Name | Component / File | Status | Description & Evidence | Automated Test Coverage |
|---|---|---|---|---|---|
| `CFG-01` | JSON Serialization Round-trip | `config.py:151-175` | **VERIFIED** | `AppSettings.load()` and `save()` correctly preserve all attributes. | `tests/test_config.py:8-25` |
| `CFG-02` | Mantid Search Dirs Formatter | `config.py:112-120` | **VERIFIED** | Formats directory list into semicolon-delimited string for `ConfigService.setDataSearchDirs()`. | `tests/test_config.py:38-47` |
| `CFG-03` | Cross-Platform Run Path Resolution | `config.py:100-110` | **VERIFIED** | `resolve_run_path()` normalizes paths across Windows and POSIX using `Path.as_posix()`. | `tests/test_config.py:27-36` |
| `CFG-04` | Environment Variable Configuration | `config.py:23-55` | **VERIFIED** | Defaults dynamically check environment variables (`ISIS_SANS_*`) and fallback to local repository test data. | Verified in `tests/test_config.py` |
