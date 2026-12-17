# Architecture: SANSAutoReducer

## 1. System Overview

**SANSAutoReducer** is a scientific data reduction and live visualization application designed for the ISIS Neutron and Muon Source (STFC / UKRI). It automates the reduction of Small-Angle Neutron Scattering (SANS) data collected on ISIS instruments (`LARMOR`, `SANS2D`, `LOQ`, and `ZOOM`).

The system listens for HTTP reduction triggers from instrument sequencer software (such as `sans_sequencer`), executes Mantid reduction routines in an isolated conda environment (`mantid7p0-developer`), saves standardized NeXus/NXcanSAS and ASCII output files, notifies the caller synchronously or via asynchronous HTTP webhooks, and visualizes the results interactively using PyQt and Matplotlib.

```
+-----------------------------------------------------------------------------------+
|                            INSTRUMENT ENVIRONMENT                                 |
|                                                                                   |
|  +--------------------+             HTTP POST /reduce, /add_runs                  |
|  |   sans_sequencer   | ------------------------------------+                     |
|  |  (or CLI client)   | <---------------------------------+ |                     |
|  +--------------------+     HTTP Webhook Notification     | |                     |
+-----------------------------------------------------------|-|---------------------+
                                                            | |
                                                            v |
+-------------------------------------------------------------|---------------------+
|                         SANSAutoReducer (GUI / SERVER PROCESS)                    |
|                                                                                   |
|  +--------------------------------------------------------+ |                     |
|  |           ReductionServer (ThreadingHTTPServer)        | |                     |
|  |   Endpoints: /health, /reduce, /add_runs, /job/<id>    | |                     |
|  +--------------------------------------------------------+ |                     |
|                             |                               |                     |
|                             v (Thread-safe Queue)           |                     |
|  +--------------------------------------------------------+ |                     |
|  |               ReductionRunner (Worker Loop)            | |                     |
|  +--------------------------------------------------------+ |                     |
|          | (Spawns Subprocess)             ^                |                     |
|          v                                 | (result.json)  |                     |
|  +-----------------------------+           |                |                     |
|  |   Worker Subprocess         |-----------+                |                     |
|  |   (conda: mantid-developer) |                            |                     |
|  +-----------------------------+                            |                     |
|          |                                                  |                     |
|          v (Writes to Disk)                                 |                     |
|  +-----------------------------+                            |                     |
|  |  Reduced Data (HDF5 / DAT)  |                            |                     |
|  +-----------------------------+                            |                     |
|          |                                                  |                     |
|          v (Qt Signal Bridge)                               |                     |
|  +--------------------------------------------------------+ |                     |
|  |             MainWindow & SansPlotWidget                | |                     |
|  |        - Live Matplotlib 1D / 2D Curves                | |                     |
|  |        - Interactive Scale, Limits, Error Bars         | |                     |
|  |        - Dataset Sidebar & Activity Log                | |                     |
|  +--------------------------------------------------------+ |                     |
+-------------------------------------------------------------+---------------------+
```

---

## 2. Component Deconstruction

The codebase is organized into four core architectural tiers within `sans_auto_reducer`:

```
sans_auto_reducer/
├── config.py           # Application settings and JSON persistence
├── models.py           # Pure data models (ReductionRequest, ReductionResult, ReducedDataset)
├── gui/                # Presentation tier (PyQt / PySide / Matplotlib)
│   ├── qt_compat.py        # Abstracted Qt binding layer (qtpy, PyQt6, PySide6, PyQt5)
│   ├── plot_widget.py      # Embedded Matplotlib canvas and plot controls
│   ├── settings_dialog.py  # Modal configuration editor
│   └── main_window.py      # Main application window, signal bridge, list manager
├── io/                 # Data Persistence & File Formats
│   └── nxcansas.py         # NXcanSAS (HDF5) and ASCII (.dat) reader/writer
├── ipc/                # Inter-Process Communication
│   ├── server.py           # Threaded HTTP REST JSON server and job queue
│   └── client.py           # Zero-dependency Python client and webhook listener
└── reduction/          # Scientific Reduction Engine
    ├── base.py             # BaseReductionStrategy ABC and ReductionRegistry
    ├── strategies.py       # Built-in strategies (standard_1d, 2d_q, slices, sectors, mocks)
    ├── add_runs.py         # Multi-run adder with NeXus UUID verification
    ├── runner.py           # Subprocess launcher and conda environment runner
    └── worker.py           # Subprocess worker CLI entry point
```

### 2.1 Core Domain & Configuration Tier
- **`models.py`**:
  - `ReductionRequest`: Input payload describing sample run, can run, transmissions, direct beams, reduction strategy, user mask file, output directories, wavelength bounds, and optional webhook URL.
  - `ReductionResult`: Execution output payload containing job ID, completion status (`queued`, `completed`, `failed`), output file paths, timestamps, diagnostic messages, and error tracebacks.
  - `ReducedDataset`: In-memory representation of plottable reduced data (1D $I(Q)$ or 2D $I(Q_x, Q_y)$) with uncertainty vectors, wavelength data, and provenance metadata.
- **`config.py`**:
  - `AppSettings`: Dataclass holding instrument name, search directories, raw data folder, template formatting (`{instrument}00{run}.nxs`), output directories, conda environment name, server bind options, and run adder configuration.
  - Provides JSON file loading and serialization (`load()`, `save()`).
  - Resolves run numbers to absolute file paths (`resolve_run_path()`).

### 2.2 IPC Tier (Server & Client)
- **`ipc/server.py` (`ReductionServer`)**:
  - Encapsulates Python's standard `http.server.ThreadingHTTPServer`.
  - Exposes REST endpoints:
    - `GET /health`: Diagnostics and list of registered reduction strategies.
    - `POST /reduce`: Submits a reduction request. If `wait=true`, blocks until execution completes; otherwise returns `status="queued"` immediately.
    - `POST /add_runs`: Submits an add-runs request to sum raw files.
    - `GET /job/<job_id>`: Queries job status and returns `ReductionResult`.
  - Employs an internal worker thread (`_worker_loop`) reading from a thread-safe `queue.Queue[ReductionRequest]`.
  - Executes jobs sequentially through `ReductionRunner`.
  - Dispatches completion webhook notifications (`urllib.request.urlopen`) to `request.callback_url` when configured.
- **`ipc/client.py` (`ReducerClient`, `CallbackListener`)**:
  - Dependency-free client using only standard library `urllib` and `json`, ensuring it can run in any instrument python environment (e.g. Python 2/3 embedded in instrument controls).
  - `CallbackListener`: Temporary local HTTP server that listens for asynchronous completion webhooks.

### 2.3 Reduction Subsystem Tier
- **`reduction/runner.py` (`ReductionRunner`)**:
  - Acts as the orchestrator between the GUI/Server process and the Mantid conda environment.
  - Serializes `request` and `settings` to temporary JSON files in a secure temporary directory (`tempfile.TemporaryDirectory`).
  - Constructs command: `[conda, run, -n, <conda_env>, --no-capture-output, python, -m, sans_auto_reducer.reduction.worker, ...]`.
  - If `settings.use_mock_reducer` is true or strategy requires no Mantid, spawns using the current `sys.executable`.
  - Enforces `reduction_timeout_seconds` (default 600s) to guard against hung reduction algorithms.
  - Reads back `result.json` emitted by the worker process.
- **`reduction/worker.py`**:
  - Headless script executed inside the Mantid environment.
  - Deserializes JSON parameters, queries `get_default_registry()`, invokes `strategy.reduce()`, writes `result.json`, and exits with return code 0 (success) or 1 (failure).
- **`reduction/base.py` & `reduction/strategies.py`**:
  - Implements the Strategy Pattern (`BaseReductionStrategy`) and a dynamic plugin registry (`ReductionRegistry`).
  - Built-in strategies:
    - `Standard1DStrategy` (`standard_1d`): 1D azimuthal average $I(Q)$ reduction.
    - `Reduction2DQStrategy` (`2d_q`): 2D $I(Q_x, Q_y)$ reduction.
    - `WavelengthOverlapStrategy` (`wavelength_overlap`): Multi-wavelength slice reductions.
    - `AnisotropicSectorStrategy` (`anisotropic_sectors`): Angular phi-sector masked reductions.
    - `Mock1DStrategy` / `Mock2DStrategy`: Pure-NumPy synthetic reductions for testing without Mantid.
- **`reduction/add_runs.py`**:
  - Multi-run summing utility interfacing with `SANSadd2.add_runs` or `ISISCommandInterface.AddRuns`.
  - Extracts and verifies `sample_uuid` and `measurement_uuid` directly from NeXus HDF5 datasets before summing.
  - Writes summed NeXus files (`<INSTRUMENT>00<LARGEST_RUN>-add.nxs`) to a dedicated directory on the Mantid search path.

### 2.4 IO Subsystem Tier
- **`io/nxcansas.py`**:
  - Implements reading and writing of standardized NXcanSAS (v1.1) HDF5 files using `h5py`.
  - Formats:
    - 1D NXcanSAS: `/sasentry01/sasdata01` containing `I` vs `Q`, `Idev`, and optional `Qdev`.
    - 2D NXcanSAS: 2D array `I(Qx, Qy)` with spatial coordinate datasets `Qx` and `Qy`.
    - ASCII Transmission: Tab-delimited/space-delimited `.dat` files with wavelength, transmission ratio, and uncertainty.
  - Loader auto-detects HDF5 NXcanSAS versus ASCII formats and yields `ReducedDataset` objects.

### 2.5 Presentation Tier (GUI)
- **`gui/qt_compat.py`**:
  - Dynamic abstraction wrapper supporting `qtpy`, `PyQt6`, `PySide6`, and `PyQt5`.
  - Normalizes differences in scoped enums (`Qt.Orientation.Horizontal` vs `Qt.Horizontal`) and `QAction` module locations.
- **`gui/main_window.py` (`MainWindow`)**:
  - Central GUI hub containing tabs for dataset inspection, manual reduction trigger, and run addition.
  - Integrates `_ServerSignalBridge` (`QObject`) to receive asynchronous background thread notifications from `ReductionServer` and marshal them safely to the Qt main event loop.
- **`gui/plot_widget.py` (`SansPlotWidget`)**:
  - Embeds Matplotlib's `FigureCanvasQTAgg` and `NavigationToolbar2QT`.
  - Offers interactive scale selection (`log`/`linear`), automatic or manual axis limits, error bar toggles, connecting lines, and grid.
- **`gui/settings_dialog.py` (`SettingsDialog`)**:
  - Multi-tab configuration dialog for editing instrument settings, Mantid conda parameters, transmission defaults, and UUID search paths.

---

## 3. Data Flow & Execution Workflows

### 3.1 Triggered Reduction Flow
```
[External Trigger: sans_sequencer]
       |
       | HTTP POST /reduce {sample_run: 100464, can_run: 100463, ...}
       v
[ReductionServer]
       |
       | 1. Validates request & generates job_id
       | 2. Pushes to thread-safe queue.Queue
       v
[Worker Thread (_worker_loop)]
       |
       | 3. Emits on_job_started -> Qt GUI updates status bar
       | 4. Invokes ReductionRunner.run(request, settings)
       v
[ReductionRunner]
       |
       | 5. Writes temp/request.json and temp/settings.json
       | 6. Spawns Subprocess: conda run -n mantid7p0-developer python -m worker
       v
[Worker Subprocess inside Mantid]
       |
       | 7. Initializes Mantid ISISCommandInterface
       | 8. Sets user mask file, assigns runs, runs WavRangeReduction()
       | 9. Saves NXcanSAS (.h5) & transmission (.dat) to output_dir
       | 10. Serializes result to temp/result.json
       v
[ReductionRunner]
       |
       | 11. Reads temp/result.json & cleans temp directory
       | 12. Returns ReductionResult to Server
       v
[ReductionServer]
       |
       | 13. Stores result in _jobs[job_id] & unblocks waiting HTTP requests
       | 14. If callback_url is set, sends HTTP POST webhook notification
       | 15. Emits on_job_completed -> Qt GUI Signal Bridge
       v
[MainWindow (Qt Event Loop)]
       |
       | 16. Appends log entry
       | 17. Automatically loads saved .h5 / .dat files into sidebar
       | 18. Triggers SansPlotWidget.replot() to display updated curves
```

### 3.2 Multi-Run Addition Flow
```
[User in GUI or HTTP POST /add_runs]
       |
       | Request runs: [100001, 100002, 100003]
       v
[add_runs.py: add_runs_job()]
       |
       | 1. Parses & sorts runs: [100001, 100002, 100003] (largest is 100003)
       | 2. Validates added_runs_dir (must not be inside reduced_data)
       | 3. Resolves raw NeXus file paths
       | 4. UUID Validation Gate (check_uuids):
       |    - Inspects sample_uuid & measurement_uuid via h5py
       |    - Rejects if UUIDs differ or are absent
       | 5. Sums runs via SANSadd2.add_runs() in Mantid
       | 6. Saves added file: LARMOR00100003-add.nxs in added_runs_dir
       v
[Mantid Search Path Updated]
       |
       | Added file is immediately available as input run for subsequent reductions
```

---

## 4. Architectural Boundaries and Interfaces

| Interface | Caller | Callee | Contract / Protocol | Failure Mode |
|---|---|---|---|---|
| Trigger API | Sequencer / Client | `ReductionServer` | HTTP REST JSON (POST `/reduce`, `/add_runs`) | HTTP 400 / 500 JSON error payload |
| Webhook Callback | `ReductionServer` | External Listener | HTTP POST JSON (`ReductionResult.to_dict()`) | Logged warning; non-fatal to reduction |
| Subprocess IPC | `ReductionRunner` | `worker.py` | CLI flags + Temporary JSON files | Process exit code != 0, timeout (600s) |
| Reduction Strategy | `worker.py` | `BaseReductionStrategy` | Python ABC method `reduce(request, settings)` | Exception caught, formatted into `result.error` |
| Mantid Interface | Strategy classes | `ISISCommandInterface` | Python in-memory API (`ici`, `mtd`, `SaveNXcanSAS`) | `RuntimeError`, workspace lookup failures |
| Data Persistence | Strategy / IO | File System / HDF5 | NXcanSAS 1.1 HDF5 standard, ASCII tables | `PermissionError`, disk full, I/O errors |
| GUI Signal Bridge | Background Server | Qt Main Thread | `_ServerSignalBridge` (Qt Signals / Slots) | Thread-safe queue delivery |
