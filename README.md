# SANSAutoReducer

An automated ISIS SANS data reduction and live `matplotlib` plotting desktop application (PyQt5) designed to listen for reduction triggers from an instrument data collection process (such as `sans_sequencer`), run Mantid reductions inside the `mantid7p0-developer` conda environment, save reduced outputs, notify the calling process on completion, and plot the results interactively.

## Features

- **External Process Trigger & Completion Notification**: Built-in HTTP JSON server (`sans_auto_reducer.ipc.ReductionServer`) and zero-dependency Python client (`sans_auto_reducer.ipc.ReducerClient`) supporting:
  - Synchronous blocking calls (`wait=True`) returning saved file paths and status upon completion.
  - Asynchronous calls (`wait=False`) with either polling (`wait_for_job`) or push webhook notifications (`callback_url` + `CallbackListener`).
- **Conda / Mantid Subprocess Execution**: Runs Mantid reductions inside the configured conda environment (`mantid7p0-developer` by default, or an explicit Python executable override) without freezing the GUI.
- **Interactive Matplotlib Plotting**:
  - Select/deselect and overlay multiple reduced datasets from the sidebar (`.h5` NXcanSAS or `.dat` ASCII).
  - Independent X and Y axis scale selectors (`log` / `linear`) and manual or auto axis limits.
  - Toggle error bars (`Idev` / `Qdev`), connecting lines, grid, and legend.
  - Built-in support for both 1D `I(Q)` curves and 2D `I(Qx, Qy)` heatmaps.
- **Configurable Settings (GUI + JSON file)**:
  - Instrument (`LARMOR`, `SANS2D`, `LOQ`, `ZOOM`), user/mask TOML file, Mantid data search directories, raw data directory, output directory, default transmission/direct runs, conda environment, and server host/port are all editable via **File -> Settings...** and persisted in `settings.json`.
- **Extensible Reduction Strategy Architecture**:
  - Built-in strategies:
    - `standard_1d`: Standard 1D `I(Q)` reduction based on `mantidTest.py`.
    - `2d_q`: 2D `Q(Qx, Qy)` reduction (`ici.Set2D()`).
    - `wavelength_overlap`: Multi-band wavelength-slice reductions to inspect overlap and check for multiple scattering.
    - `anisotropic_sectors`: Phi-sector masked reductions (`ici.SetPhiLimit`) to check for anisotropic scattering.
    - `mock_1d` / `mock_2d`: Synthetic NXcanSAS generators for end-to-end testing without Mantid.
  - Add new strategies by subclassing `BaseReductionStrategy` with `@register_strategy` and placing `.py` files in the configured `custom_strategies_dir`.

## Quick Start

### 1. Launch the GUI Application

```bash
python3 run_app.py
# Or specify a custom settings file:
python3 run_app.py --settings /path/to/settings.json
```

### 2. Trigger a Reduction from `sans_sequencer`

```python
from sans_auto_reducer.ipc.client import ReducerClient

client = ReducerClient("http://127.0.0.1:8765")

# Blocking call: waits until reduction finishes and returns saved file paths
result = client.trigger_reduction(
    sample_run=100464,
    can_run=100463,
    strategy="standard_1d",  # or "2d_q", "wavelength_overlap", "anisotropic_sectors"
    wait=True,
)
print(result["status"], result["output_files"])
```

See `examples/trigger_from_sequencer.py` for both synchronous and asynchronous (`CallbackListener`) examples.

### 3. Adding a Custom Reduction Strategy

Create a `.py` file inside the folder configured as `custom_strategies_dir` in `settings.json`:

```python
from sans_auto_reducer.models import ReductionResult
from sans_auto_reducer.reduction.base import BaseReductionStrategy, register_strategy

@register_strategy
class MyCustomReduction(BaseReductionStrategy):
    name = "my_custom_reduction"
    display_name = "My Custom Reduction"
    requires_mantid = True

    def reduce(self, request, settings) -> ReductionResult:
        # Call Mantid ISISCommandInterface / SaveNXcanSAS here
        ...
```

## Running Tests

```bash
pytest -v
```
