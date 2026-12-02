"""Tests for the extensible reduction strategy registry and worker runner."""

from pathlib import Path

from sans_auto_reducer.config import AppSettings
from sans_auto_reducer.io.nxcansas import load_reduced_dataset
from sans_auto_reducer.models import ReductionRequest
from sans_auto_reducer.reduction import ReductionRunner, get_default_registry


def test_builtin_strategies_registered() -> None:
    names = get_default_registry().names()
    for expected in (
        "standard_1d",
        "2d_q",
        "wavelength_overlap",
        "anisotropic_sectors",
        "mock_1d",
        "mock_2d",
    ):
        assert expected in names


def test_conda_command_building(tmp_path: Path) -> None:
    runner = ReductionRunner()
    settings = AppSettings(conda_env="mantid7p0-developer", conda_executable="conda")
    cmd = runner.build_worker_command(
        settings=settings,
        request_path=tmp_path / "req.json",
        settings_path=tmp_path / "set.json",
        result_path=tmp_path / "res.json",
        strategy_requires_mantid=True,
    )
    assert cmd[:6] == ["conda", "run", "-n", "mantid7p0-developer", "--no-capture-output", "python"]


def test_runner_executes_mock_1d_subprocess(tmp_path: Path) -> None:
    settings = AppSettings(output_dir=str(tmp_path / "out"), use_mock_reducer=True)
    req = ReductionRequest(sample_run="100464", can_run="100463", strategy="standard_1d")
    result = ReductionRunner().run(req, settings)

    assert result.status == "completed"
    # Subtracted 1D, unsubtracted sample, can, sample trans, can trans
    assert len(result.output_files) == 5
    paths = [Path(p) for p in result.output_files]
    assert all(p.parent.name == "LARMOR_100464" for p in paths)
    assert any(p.name.endswith("_sample_unsubtracted.h5") for p in paths)
    assert any(p.name.endswith("_can.h5") for p in paths)
    assert any(p.name.endswith("_sample_trans.dat") for p in paths)
    assert any(p.name.endswith("_can_trans.dat") for p in paths)

    ds = load_reduced_dataset(result.output_files[0])
    assert ds.ndim == 1
    assert ds.intensity_err is not None

    trans_file = next(p for p in paths if p.name.endswith("_sample_trans.dat"))
    trans_ds = load_reduced_dataset(trans_file)
    assert trans_ds.data_type == "transmission"
    assert trans_ds.x_label == "Wavelength"
    assert trans_ds.y_label == "Transmission"


def test_custom_strategy_plugin_loading(tmp_path: Path) -> None:
    plugin_dir = tmp_path / "plugins"
    plugin_dir.mkdir()
    plugin_code = """
from sans_auto_reducer.models import ReductionResult
from sans_auto_reducer.reduction.base import BaseReductionStrategy, register_strategy

@register_strategy
class CustomTestStrategy(BaseReductionStrategy):
    name = "custom_test_plugin"
    display_name = "Custom Test"
    requires_mantid = False

    def reduce(self, request, settings):
        return ReductionResult(
            job_id=request.job_id,
            status="completed",
            sample_run=request.sample_run,
            strategy=self.name,
            message="custom ok",
        )
"""
    (plugin_dir / "my_custom.py").write_text(plugin_code, encoding="utf-8")

    settings = AppSettings(
        output_dir=str(tmp_path / "out"),
        custom_strategies_dir=str(plugin_dir),
    )
    req = ReductionRequest(sample_run="100500", strategy="custom_test_plugin")
    result = ReductionRunner().run(req, settings)
    assert result.status == "completed"
    assert result.message == "custom ok"


def test_save_workspace_passes_absolute_path_and_sanitizes_stem(
    tmp_path: Path, monkeypatch
) -> None:
    from sans_auto_reducer.reduction.strategies import _save_workspace

    monkeypatch.chdir(tmp_path)
    calls = []

    def fake_save_nxcansas(**kwargs):
        calls.append(kwargs)

    settings = AppSettings(save_nxcansas=True, save_nexus=False)
    saved = _save_workspace(
        SaveNXcanSAS=fake_save_nxcansas,
        SaveNexus=lambda **kwargs: None,
        workspace="ws_dummy",
        output_dir=Path("./reduced_data"),
        stem="LARMOR_/ISISData/100464_1D",
        settings=settings,
    )
    assert len(saved) == 1
    saved_path = Path(saved[0])
    assert saved_path.is_absolute()
    assert saved_path.parent == (tmp_path / "reduced_data").resolve()
    assert "/" not in saved_path.name
    assert calls[0]["Filename"] == str(saved_path)
