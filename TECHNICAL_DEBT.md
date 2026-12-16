# Technical Debt & Vulnerability Audit: SANSAutoReducer

## 1. Audit Methodology & Classification Scheme

Every finding in this report is grounded in repository evidence and categorized according to:
- **Epistemic Status**:
  - `FACT`: Directly verified through code inspection, test execution, or git logs.
  - `INFERENCE`: Logical deduction derived directly from facts.
  - `HYPOTHESIS`: Plausible risk requiring empirical testing or domain validation.
  - `UNKNOWN`: Insufficient evidence in codebase; requires beamline scientist clarification.
- **Severity**: `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`.
- **Confidence**: `HIGH`, `MEDIUM`, `LOW`.

---

## 2. Evidence-Based Technical Findings

### Finding 1: Cross-Platform Path Resolution Failure on Windows
- **Classification**: `FACT`
- **Severity**: `HIGH`
- **Confidence**: `HIGH`
- **Affected Components**: `sans_auto_reducer/config.py:109`, `tests/test_config.py:35`
- **Description & Supporting Evidence**:
  Running `pytest` on Windows results in immediate failure:
  ```
  FAILED tests/test_config.py::test_resolve_run_path - AssertionError:
    assert '\\ISISData\\LARMOR\\cycle_26_3\\LARMOR00100464.nxs' == '/ISISData/LARMOR/cycle_26_3/LARMOR00100464.nxs'
  ```
  `AppSettings.resolve_run_path()` constructs the path using `Path(self.raw_data_dir) / filename` and converts it via `str()`. On Windows, this introduces backslashes (`\`), whereas unit tests and POSIX systems expect normalized forward slashes (`/`).
- **Recommended Action**:
  Normalize output of `resolve_run_path` using `Path.as_posix()` or accept `Path` objects throughout internal interfaces. Update unit tests to verify cross-platform normalization.
- **Required Verification**:
  `pytest tests/test_config.py` passes cleanly on both Windows and Linux without path assertion mismatches.

---

### Finding 2: Duplicate Code Block in Reduction Strategies
- **Classification**: `FACT`
- **Severity**: `MEDIUM`
- **Confidence**: `HIGH`
- **Affected Components**: `sans_auto_reducer/reduction/strategies.py:125-156` and `159-190`
- **Description & Supporting Evidence**:
  Lines 125–156 and lines 159–190 of `sans_auto_reducer/reduction/strategies.py` are identical:
  ```python
  # Lines 125-156:
  LAB_SAMPLE_SUFFIX = "_lab_sample"
  LAB_CAN_SUFFIX = "_lab_can"
  UNSUBTRACTED_SUFFIXES = (LAB_SAMPLE_SUFFIX, LAB_CAN_SUFFIX)
  def _wav_range_reduction(...): ...
  def _find_suffixed_workspace(...): ...

  # Lines 159-190:
  LAB_SAMPLE_SUFFIX = "_lab_sample"
  LAB_CAN_SUFFIX = "_lab_can"
  UNSUBTRACTED_SUFFIXES = (LAB_SAMPLE_SUFFIX, LAB_CAN_SUFFIX)
  def _wav_range_reduction(...): ...
  def _find_suffixed_workspace(...): ...
  ```
  This indicates an unreviewed merge or duplicate copy-paste error.
- **Recommended Action**:
  Delete the redundant duplicate block (lines 159–190) and verify that all calls to `_wav_range_reduction` and `_find_suffixed_workspace` reference the single authoritative definition.
- **Required Verification**:
  Run full test suite (`pytest`) and static analysis (`flake8` / `ruff`).

---

### Finding 3: Hardcoded Local Beamline File Paths in Defaults
- **Classification**: `FACT`
- **Severity**: `HIGH`
- **Confidence**: `HIGH`
- **Affected Components**: `settings.json:3,5,7`, `sans_auto_reducer/config.py:23-32`, `mantidTest.py:8-25`
- **Description & Supporting Evidence**:
  Default configuration contains hardcoded Linux filesystem paths specific to a single user workstation (`isissansspark`):
  ```json
  "user_file": "/home/isissansspark/Documents/data/LARMOR/Masks/USER_Buchholz_263D_Changer_r100461.TOML",
  "data_search_dirs": ["/home/isissansspark/Documents/data/LARMOR/Masks/"],
  "raw_data_dir": "/ISISData/LARMOR/Instrument/data/cycle_26_3"
  ```
  On any other machine (including developer workstations or CI runners), starting reductions in non-mock mode crashes immediately with missing file errors.
- **Recommended Action**:
  Refactor defaults to use environment variable overrides (e.g. `ISIS_SANS_DATA`, `ISIS_SANS_MASKS`) or relative example fixtures. Surface clear GUI validation warnings when configured files do not exist on disk.
- **Required Verification**:
  Verify application startup and mock/fallback execution when configured paths do not exist on the host filesystem.

---

### Finding 4: Global State Destruction via `ici.Clean()` in Sector Loops
- **Classification**: `FACT`
- **Severity**: `HIGH`
- **Confidence**: `HIGH`
- **Affected Components**: `sans_auto_reducer/reduction/strategies.py:716-724`
- **Description & Supporting Evidence**:
  In `AnisotropicSectorStrategy.reduce`, the loop over azimuthal sectors executes:
  ```python
  for phi_min, phi_max in sectors:
      _, SaveNXcanSAS, SaveNexus, mtd, ici = _setup_isis_session(request, settings, mode="1D")
      ici.SetPhiLimit(float(phi_min), float(phi_max), use_mirror=use_mirror)
  ```
  `_setup_isis_session` calls `ici.Clean()`, clearing Mantid's global `AnalysisDataService` workspace cache and reloading the raw NeXus sample file from disk on every single sector iteration. For large event datasets (often several gigabytes), this creates massive I/O disk thrashing and makes reduction excessively slow.
- **Recommended Action**:
  Call `_setup_isis_session` once outside the loop. Inside the loop, only update `ici.SetPhiLimit()` and execute `ici.WavRangeReduction()`.
- **Required Verification**:
  Profile reduction time for multi-sector execution and verify output datasets match expected sector angular slices.

---

### Finding 5: Complete Absence of CI/CD Automation and Incomplete Dependency Specifications
- **Classification**: `FACT`
- **Severity**: `HIGH`
- **Confidence**: `HIGH`
- **Affected Components**: Repository root, `pyproject.toml:9-15`
- **Description & Supporting Evidence**:
  1. There are **no** GitHub Actions or CI configuration files anywhere in the repository (`.github/workflows` does not exist).
  2. `pyproject.toml` declares only runtime dependencies:
     ```toml
     dependencies = [
         "numpy",
         "matplotlib",
         "h5py",
         "qtpy",
     ]
     ```
     Test dependencies (`pytest`, `pytest-mock`, `pytest-qt`) and code quality tools (`ruff`, `mypy`) are not specified under `[project.optional-dependencies]`.
- **Recommended Action**:
  1. Add `[project.optional-dependencies]` with `test` and `dev` sections in `pyproject.toml`.
  2. Introduce `.github/workflows/ci.yml` running multi-OS test matrix (Ubuntu, Windows) on pull requests.
- **Required Verification**:
  `pip install -e .[test]` installs all required test runners; automated CI runs pass on GitHub.

---

### Finding 6: Zero Scientific Integration Tests Against Real Mantid
- **Classification**: `FACT`
- **Severity**: `CRITICAL`
- **Confidence**: `HIGH`
- **Affected Components**: `tests/test_reduction.py`, `tests/test_save_can.py`, `tests/test_add_runs.py`
- **Description & Supporting Evidence**:
  All existing reduction tests either:
  1. Run `Mock1DStrategy` / `Mock2DStrategy` (synthetic polynomial/Gaussian math).
  2. Monkeypatch Mantid methods with recording fakes (`fake_save_nxcansas`, `FakeADS`).
  Not a single test verifies that `Standard1DStrategy`, `Reduction2DQStrategy`, `WavelengthOverlapStrategy`, or `SANSadd2.add_runs` actually run successfully inside Mantid or produce physically accurate cross-sections.
- **Recommended Action**:
  1. Create a curated minimal test fixture containing a small ISIS raw NeXus file (or synthetic event file) and a valid TOML mask file.
  2. Add an integration test suite that executes `runner.run()` against a real Mantid conda environment when available, asserting numerical tolerances against pre-computed golden reference outputs.
- **Required Verification**:
  Numerical comparison showing reduced $I(Q)$ matches golden benchmark within relative tolerance $\le 10^{-5}$.

---

### Finding 7: Unauthenticated HTTP Trigger Server with Arbitrary Filesystem Write Access
- **Classification**: `FACT`
- **Severity**: `HIGH`
- **Confidence**: `HIGH`
- **Affected Components**: `sans_auto_reducer/ipc/server.py:154-198`, `sans_auto_reducer/reduction/runner.py:87-95`
- **Description & Supporting Evidence**:
  `ReductionServer` accepts `output_dir` directly from the incoming HTTP JSON payload:
  ```python
  settings_dict["output_dir"] = str(Path(settings.output_dir or ".").expanduser().resolve())
  ```
  If `server_host` is bound to `0.0.0.0` or accessible across the beamline LAN, an unauthenticated client can send `POST /reduce` with arbitrary system paths (or paths containing directory traversal tokens), causing files to be written or overwritten anywhere the application user has write permissions.
- **Recommended Action**:
  1. Restrict default binding strictly to `127.0.0.1`.
  2. Require an API auth token for non-loopback connections.
  3. Validate and constrain `output_dir` to be within designated allowed base paths (e.g. `settings.output_dir`).
- **Required Verification**:
  Unit test attempting path traversal via HTTP trigger fails with HTTP 403 / 400.

---

### Finding 8: Heuristic Workspace Name Resolution
- **Classification**: `FACT`
- **Severity**: `MEDIUM`
- **Confidence**: `HIGH`
- **Affected Components**: `sans_auto_reducer/reduction/strategies.py:201-224`
- **Description & Supporting Evidence**:
  `_find_reduced_workspace_name()` iterates over Mantid's workspace list and guesses the output name using substring heuristics:
  ```python
  for name in reversed(names):
      if digits in name and f"_{mode_tag}_" in name:
          return name
  ```
  If Mantid changes internal workspace naming conventions or if `sample_run` is a complex string (e.g. run addition outputs with suffixes like `-add`), the heuristic can select an incorrect workspace or fail with `RuntimeError: Could not locate reduced workspace`.
- **Recommended Action**:
  Capture the workspace name returned directly from `ici.WavRangeReduction()`. Use explicit workspace handle tracking rather than scanning string names in `mtd.getObjectNames()`.
- **Required Verification**:
  Test workspace resolution across diverse run identifiers (`100464`, `LARMOR100464`, `LARMOR00100464-add.nxs`).

---

### Finding 9: Inefficient Matplotlib Redraw and 2D Colorbar Leakage
- **Classification**: `FACT`
- **Severity**: `MEDIUM`
- **Confidence**: `HIGH`
- **Affected Components**: `sans_auto_reducer/gui/plot_widget.py:177-185, 280-282`
- **Description & Supporting Evidence**:
  In `SansPlotWidget.replot()`, the entire figure is cleared on every user interaction (`self.figure.clear()`), recreating subplots from scratch. In `_plot_2d()`, `self._colorbar = self.figure.colorbar(mesh, ax=self.ax)` creates a new colorbar axis each time. While `figure.clear()` prevents stacking, it destroys all interactive user zoom/pan states whenever the user toggles a legend or error bar.
- **Recommended Action**:
  Refactor `replot()` to update existing `Line2D` and `QuadMesh` artists in-place. Manage colorbar instances cleanly without tearing down the entire subplot.
- **Required Verification**:
  Interactive test confirming zoom/pan limits are preserved when toggling display options.

---

### Finding 10: Inconsistent Line Endings Creating Phantom Diffs
- **Classification**: `FACT`
- **Severity**: `LOW`
- **Confidence**: `HIGH`
- **Affected Components**: Entire repository (`.git`, `README.md`, `tests/test_add_runs.py`, etc.)
- **Description & Supporting Evidence**:
  Running `git status` reveals unstaged modifications across 12 files purely due to Windows CRLF vs Unix LF differences (`git diff -w` is empty).
- **Recommended Action**:
  Add a repository `.gitattributes` file enforcing `* text=auto eol=lf` to standardize line endings across all platforms.
- **Required Verification**:
  `git checkout-index` and `git status` report clean working tree.
