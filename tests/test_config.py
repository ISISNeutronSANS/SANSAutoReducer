"""Tests for AppSettings loading, saving, and path resolution."""

from pathlib import Path

from sans_auto_reducer.config import AppSettings


def test_settings_roundtrip(tmp_path: Path) -> None:
    cfg = AppSettings(
        instrument="SANS2D",
        user_file="/data/masks/USER_SANS2D.TOML",
        data_search_dirs=["/data/masks", "/data/trans"],
        raw_data_dir="/data/raw",
        output_dir=str(tmp_path / "out"),
        conda_env="mantid7p0-developer",
        server_port=9123,
    )
    path = tmp_path / "custom_settings.json"
    cfg.save(path)

    loaded = AppSettings.load(path)
    assert loaded.instrument == "SANS2D"
    assert loaded.user_file == "/data/masks/USER_SANS2D.TOML"
    assert loaded.data_search_dirs == ["/data/masks", "/data/trans"]
    assert loaded.conda_env == "mantid7p0-developer"
    assert loaded.server_port == 9123


def test_resolve_run_path() -> None:
    cfg = AppSettings(
        instrument="LARMOR",
        raw_data_dir="/ISISData/LARMOR/cycle_26_3",
        run_filename_template="{instrument}00{run}.nxs",
    )
    assert cfg.resolve_run_path(100464) == "/ISISData/LARMOR/cycle_26_3/LARMOR00100464.nxs"
    assert cfg.resolve_run_path("/explicit/path/run.nxs") == "/explicit/path/run.nxs"
    assert cfg.resolve_run_path(None) is None
    assert cfg.resolve_run_path("0") is None


def test_mantid_search_dirs_string() -> None:
    cfg = AppSettings(
        user_file="/masks/USER.TOML",
        data_search_dirs=["/masks"],
        raw_data_dir="/raw",
    )
    search_str = cfg.mantid_search_dirs_string()
    assert "/masks" in search_str
    assert "/raw" in search_str
    assert search_str.endswith(";")
