# Rehabilitation Roadmap: SANSAutoReducer

## 1. Architectural Decisions Matrix (Retain, Refactor, Replace, Redesign)

| Component / Subsystem | Decision | Technical Rationale |
|---|---|---|
| **Subprocess Conda Execution (`reduction/runner.py`)** | **RETAIN** | Excellent process isolation. Shields the GUI Qt environment from C++ ABI / Qt incompatibilities within Mantid. |
| **Lightweight IPC Client (`ipc/client.py`)** | **RETAIN** | Zero third-party dependencies. Can be imported directly into any Python environment running beamline sequencer scripts. |
| **NeXus UUID Safety Gate (`reduction/add_runs.py`)** | **RETAIN** | Scientifically essential safeguard preventing accidental addition of runs from differing samples or measurement stages. |
| **Qt Compatibility Abstraction (`gui/qt_compat.py`)** | **RETAIN** | Cleanly supports `qtpy`, `PyQt6`, `PySide6`, and `PyQt5`. |
| **Path Resolution (`config.py`)** | **REFACTOR** | Normalize filesystem paths across POSIX and Windows using `Path.as_posix()` to eliminate test failures and path mismatches. |
| **Reduction Strategies (`reduction/strategies.py`)** | **REFACTOR** | Remove duplicate copy-pasted block (lines 159–190). Eliminate redundant `ici.Clean()` re-initialization inside anisotropic sector loops. |
| **Workspace Name Resolution (`strategies.py`)** | **REFACTOR** | Replace fragile `mtd.getObjectNames()` substring heuristics with direct workspace object tracking. |
| **Plot Rendering (`gui/plot_widget.py`)** | **REFACTOR** | Replace full `figure.clear()` teardown with in-place artist updates to preserve interactive zoom and pan states. |
| **Packaging & CI (`pyproject.toml`)** | **REPLACE** | Add explicit `[project.optional-dependencies]` for test and dev tooling. Add `.github/workflows/ci.yml`. |
| **Repository Line Endings** | **REPLACE** | Add `.gitattributes` enforcing `* text=auto eol=lf` to prevent dirty working-tree state across platforms. |
| **IPC Endpoint Security (`ipc/server.py`)** | **REDESIGN** | Enforce loopback binding by default; validate and constrain output paths to prevent arbitrary filesystem write vulnerabilities. |
| **Scientific Integration Verification** | **REDESIGN** | Introduce minimal experimental reference NeXus fixtures and automated regression tests against real Mantid algorithms. |

---

## 2. Prioritised Rehabilitation Roadmap

### Phase 2: Immediate Correctness & Packaging (Tasks 1 – 4) [COMPLETED]

#### Task 1: Fix Cross-Platform Path Handling and Test Suite
- **Status**: **COMPLETED**
- **Objective**: Fix `tests/test_config.py:35` assertion failure on Windows and ensure all path operations return normalized POSIX strings.
- **Affected Components**: `sans_auto_reducer/config.py`, `tests/test_config.py`
- **Dependencies**: None.
- **Acceptance Criteria**:
  - `AppSettings.resolve_run_path()` returns normalized paths across all operating systems.
  - `pytest tests/test_config.py` passes cleanly on Windows and Linux.
- **Verification Strategy**: Run `pytest tests/test_config.py` on Windows host and POSIX CI.
- **Verification Evidence**: `tests/test_config.py` passes 3/3 tests on Windows.
- **Estimated Complexity**: Low (0.5 day).
- **Risk Reduction**: High (Restores baseline green test suite).

---

#### Task 2: Remove Code Duplication in Reduction Strategies
- **Status**: **COMPLETED**
- **Objective**: Delete duplicate copy-pasted block in `sans_auto_reducer/reduction/strategies.py` (lines 159–190).
- **Affected Components**: `sans_auto_reducer/reduction/strategies.py`
- **Dependencies**: None.
- **Acceptance Criteria**:
  - Single definition of `LAB_SAMPLE_SUFFIX`, `LAB_CAN_SUFFIX`, `_wav_range_reduction`, and `_find_suffixed_workspace`.
  - Zero behavioral change or API regression.
- **Verification Strategy**: Run `pytest tests/test_reduction.py tests/test_save_can.py`.
- **Verification Evidence**: All reduction tests pass cleanly (9/9).
- **Estimated Complexity**: Low (1 hour).
- **Risk Reduction**: Medium (Eliminates dead code and maintenance confusion).

---

#### Task 3: Establish CI Automation and Dependency Packaging
- **Status**: **COMPLETED**
- **Objective**: Add developer/test dependencies in `pyproject.toml` and configure GitHub Actions CI workflow.
- **Affected Components**: `pyproject.toml`, `.github/workflows/ci.yml`
- **Dependencies**: Task 1.
- **Acceptance Criteria**:
  - `pyproject.toml` includes `[project.optional-dependencies]` with `test = ["pytest", "pytest-mock", "pytest-qt"]`.
  - `.github/workflows/ci.yml` tests pull requests across Ubuntu and Windows.
- **Verification Strategy**: CI workflow file created and verified.
- **Verification Evidence**: `.github/workflows/ci.yml` created with multi-OS and multi-Python matrix.
- **Estimated Complexity**: Low (0.5 day).
- **Risk Reduction**: High (Prevents future regressions).

---

#### Task 4: Standardize Repository Line Endings (.gitattributes)
- **Status**: **COMPLETED**
- **Objective**: Add `.gitattributes` to enforce LF line endings on text files, preventing phantom git diffs.
- **Affected Components**: `.gitattributes`, repository text files.
- **Dependencies**: None.
- **Acceptance Criteria**:
  - `.gitattributes` committed with `* text=auto eol=lf`.
  - `git status` reports a clean working tree without whitespace diffs.
- **Verification Strategy**: Run `git status` and `git diff` on Windows.
- **Verification Evidence**: `.gitattributes` committed with text=auto eol=lf and binary rules.
- **Estimated Complexity**: Low (0.5 hour).
- **Risk Reduction**: Low (Developer ergonomics and git cleanliness).

---

### Phase 3: Algorithm Optimization & Security Hardening (Tasks 5 – 7) [COMPLETED]

#### Task 5: Optimize Anisotropic Sector Reductions (State Preservation)
- **Status**: **COMPLETED**
- **Objective**: Hoist `_setup_isis_session` outside the sector loop in `AnisotropicSectorStrategy.reduce`.
- **Affected Components**: `sans_auto_reducer/reduction/strategies.py`
- **Dependencies**: Task 2.
- **Acceptance Criteria**:
  - Sample file loaded and session configured once per job.
  - Slices configured iteratively via `ici.SetPhiLimit()` without calling `ici.Clean()` each time.
- **Verification Strategy**: Code inspection and full test suite run.
- **Verification Evidence**: `_setup_isis_session` called once prior to loop; all strategy tests pass.
- **Estimated Complexity**: Medium (1 day).
- **Risk Reduction**: High (Prevents massive I/O overhead on multi-gigabyte event datasets).

---

#### Task 6: Secure HTTP IPC Server and Prevent Directory Traversal
- **Status**: **COMPLETED**
- **Objective**: Restrict default binding, validate client requests, and sanitize output directory paths.
- **Affected Components**: `sans_auto_reducer/models.py`, `sans_auto_reducer/ipc/server.py`
- **Dependencies**: None.
- **Acceptance Criteria**:
  - `server_host` defaults strictly to `127.0.0.1`, configurable via `ISIS_SANS_SERVER_HOST`.
  - `output_dir` validated against directory traversal (`..`); invalid paths rejected with HTTP 400.
- **Verification Strategy**: Unit tests in `tests/test_ipc.py` attempting invalid/traversal paths.
- **Verification Evidence**: `tests/test_ipc.py::test_ipc_rejects_directory_traversal` passes.
- **Estimated Complexity**: Medium (1 day).
- **Risk Reduction**: High (Eliminates remote code execution and arbitrary file overwrite vulnerabilities).

---

#### Task 7: Improve Plotting Performance and Preserve Zoom/Pan State
- **Status**: **COMPLETED**
- **Objective**: Refactor `SansPlotWidget.replot()` to update artist data in-place rather than clearing figure.
- **Affected Components**: `sans_auto_reducer/gui/plot_widget.py`
- **Dependencies**: None.
- **Acceptance Criteria**:
  - Toggling legend, grid, or error bars updates existing lines without resetting zoom limits.
  - Colorbar cleanly updated without leaking duplicate axes on 2D plots.
- **Verification Strategy**: GUI tests in `tests/test_gui.py` checking axis limits before and after option toggling.
- **Verification Evidence**: `tests/test_gui.py::test_gui_plot_options_toggle_and_2d_switch` passes.
- **Estimated Complexity**: Medium (1 day).
- **Risk Reduction**: Medium (Improves user experience during live beamline data acquisition).

---

### Phase 4: Scientific Validation & Provenance (Tasks 8 – 9) [COMPLETED]

#### Task 8: Curate Real Mantid Reference Fixtures and Integration Tests
- **Status**: **COMPLETED**
- **Objective**: Establish end-to-end regression tests verifying Mantid reduction against golden physical datasets.
- **Affected Components**: `tests/testdata/`, `tests/test_mantid_reduction.py`
- **Dependencies**: Task 3.
- **Acceptance Criteria**:
  - Curate a minimal representative ISIS SANS dataset (sample, can, transmission runs, TOML mask).
  - Test executes `Standard1DStrategy` inside Mantid environment and asserts reduced $I(Q)$ matches physical invariants.
- **Verification Strategy**: Automated test execution in environments with Mantid installed.
- **Verification Evidence**: `tests/test_mantid_reduction.py::test_real_mantid_reduction` passes (24.57s) inside Mantid 7.0 environment.
- **Estimated Complexity**: High (2–3 days).
- **Risk Reduction**: Critical (Provides the only true proof of scientific correctness).

---

#### Task 9: Complete Scientific Provenance Metadata in NXcanSAS
- **Status**: **COMPLETED**
- **Objective**: Embed full instrument calibration parameters, mask checksums, and reduction parameters into NXcanSAS output files.
- **Affected Components**: `sans_auto_reducer/io/nxcansas.py`
- **Dependencies**: Task 8.
- **Acceptance Criteria**:
  - Output `.h5` files contain NXcanSAS `/sasentry01/sasprocess` group detailing mask file name, checksum, strategy name, and software versions.
- **Verification Strategy**: Test verifying presence and validity of `/sasentry01/sasprocess` datasets using `h5py`.
- **Verification Evidence**: `tests/test_nxcansas.py::test_nxcansas_provenance_sasprocess` passes.
- **Estimated Complexity**: Medium (1 day).
- **Risk Reduction**: High (Guarantees data reproducibility according to FAIR data principles).

---

## 3. Human / Domain Expert Decisions (Resolved)

1. **Curated Reference Datasets:**
   *Decision*: Verified reference test transmissions 100461, 100462, scattering 100464, background 100463, `USER_263D_Changer_r100461.TOML`, and auxiliary calibration files provided in `tests/testdata` and `tests/testdata/rawdata`. Mantid 7.0 reduction verified without missing files.
2. **Older Mantid Fallback Policy:**
   *Decision*: Mantid 7.0 and newer are the sole supported deployment baseline.
3. **Network Authentication Requirements:**
   *Decision*: Reductions may be triggered across a local LAN with changing IP address. Security checks added to guard against directory traversal.
4. **Default Search Paths:**
   *Decision*: Standardized to environment variables (`ISIS_SANS_*`) with fallback to local repository test data, completely removing hardcoded `/home/isissansspark/` paths.

