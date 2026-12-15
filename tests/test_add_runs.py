"""Tests for the add-runs capability (sorting, naming, UUID checks, server endpoint)."""

from pathlib import Path

import h5py
import pytest

from sans_auto_reducer.config import AppSettings
from sans_auto_reducer.ipc.client import ReducerClient
from sans_auto_reducer.ipc.server import ReductionServer
from sans_auto_reducer.reduction import add_runs as ar

SAMPLE = "3f2b7c1e-0000-4000-8000-000000000001"
MEAS = "9a8b7c6d-0000-4000-8000-000000000002"


def _make_run(folder: Path, run: int, sample=SAMPLE, meas=MEAS) -> Path:
    path = folder / f"LARMOR00{run}.nxs"
    with h5py.File(path, "w") as h5:
        g = h5.create_group("raw_data_1")
        if meas is not None:
            g.create_dataset("measurement_id", data=[meas.encode()])
        s = g.create_group("sample")
        if sample is not None:
            s.create_dataset("uuid", data=sample.encode())
        g.create_dataset("run_number", data=[run])
    return path


def _settings(tmp_path: Path, **kw) -> AppSettings:
    raw = tmp_path / "raw"
    raw.mkdir(exist_ok=True)
    base = dict(
        raw_data_dir=str(raw),
        output_dir=str(tmp_path / "reduced"),
        added_runs_dir=str(tmp_path / "added"),
        use_mock_reducer=True,
    )
    base.update(kw)
    return AppSettings(**base)


def test_parse_sort_and_name():
    runs = ar.parse_run_list("123456, 123450 123452-123453")
    assert runs == ["123456", "123450", "123452", "123453"]
    ordered = ar.sort_runs(runs)
    assert ordered == ["123450", "123452", "123453", "123456"]
    assert ar.added_file_name(ordered, AppSettings(instrument="LARMOR")) == "LARMOR00123456-add.nxs"
    # Run numbers taken from file paths too
    assert ar.run_number("/data/LARMOR00123456.nxs") == 123456


def test_sort_rejects_duplicates_and_single_run():
    with pytest.raises(ar.AddRunsError):
        ar.sort_runs(["100", "100"])
    with pytest.raises(ar.AddRunsError):
        ar.sort_runs(["100"])


def test_added_dir_must_differ_from_reduced_dir(tmp_path):
    same = AppSettings(output_dir=str(tmp_path / "r"), added_runs_dir=str(tmp_path / "r"))
    inside = AppSettings(output_dir=str(tmp_path / "r"), added_runs_dir=str(tmp_path / "r" / "a"))
    ok = AppSettings(output_dir=str(tmp_path / "r"), added_runs_dir=str(tmp_path / "a"))
    assert same.added_runs_dir_error() and inside.added_runs_dir_error()
    assert ok.added_runs_dir_error() is None
    assert str((tmp_path / "a").resolve()) in ok.mantid_search_dirs_string()
    assert str((tmp_path / "r").resolve()) not in same.mantid_search_dirs_string()


def test_add_runs_success_mock(tmp_path):
    s = _settings(tmp_path)
    for r in (100003, 100001, 100002):
        _make_run(Path(s.raw_data_dir), r)
    req = ar.make_add_runs_request(["100003", "100001", "100002"])
    assert req.runs == ["100001", "100002", "100003"] and req.sample_run == "100003"
    result = ar.add_runs_job(req, s)
    assert result.status == "completed", result.error
    out = Path(result.output_files[0])
    assert out.name == "LARMOR00100003-add.nxs" and out.parent == (tmp_path / "added").resolve()
    assert out.is_file()
    assert result.metadata["sample_uuid"] == SAMPLE
    assert result.metadata["measurement_uuid"] == MEAS


@pytest.mark.parametrize(
    "kwargs",
    [{"sample": "different-sample"}, {"meas": "different-meas"}, {"sample": None}],
)
def test_add_runs_refused_on_uuid_mismatch(tmp_path, kwargs):
    s = _settings(tmp_path)
    _make_run(Path(s.raw_data_dir), 200001)
    _make_run(Path(s.raw_data_dir), 200002, **kwargs)
    result = ar.add_runs_job(ar.make_add_runs_request("200001,200002"), s)
    assert result.status == "failed"
    assert result.metadata["uuid_mismatch"] is True
    assert not (tmp_path / "added" / "LARMOR00200002-add.nxs").exists()


def test_add_runs_refused_when_dir_is_reduced_dir(tmp_path):
    s = _settings(tmp_path, added_runs_dir=str(tmp_path / "reduced"))
    _make_run(Path(s.raw_data_dir), 1)
    _make_run(Path(s.raw_data_dir), 2)
    result = ar.add_runs_job(ar.make_add_runs_request([1, 2]), s)
    assert result.status == "failed" and "reduced data folder" in result.message


def test_call_add_runs_uses_gui_style_arguments(tmp_path):
    calls = {}

    def fake_add_runs(runs, inst="sans2d", defType=".nxs", lowMem=False, binning="Monitors",
                      saveAsEvent=False, isOverlay=False, time_shifts=None, outFile=None,
                      save_directory=None, estimate_logs=False):
        calls.update(locals())

    out = tmp_path / "LARMOR00000002-add.nxs"
    ar._call_add_runs(fake_add_runs, ["a.nxs", "b.nxs"], out, AppSettings(instrument="larmor"))
    assert calls["runs"] == ["a.nxs", "b.nxs"] and calls["inst"] == "LARMOR"
    assert calls["outFile"] == str(out) and calls["save_directory"] == str(tmp_path)
    assert calls["lowMem"] is True and calls["estimate_logs"] is True


def test_add_runs_via_server(tmp_path):
    s = _settings(tmp_path)
    for r in (300001, 300002):
        _make_run(Path(s.raw_data_dir), r)
    server = ReductionServer(settings_provider=lambda: s)
    host, port = server.start("127.0.0.1", 0)
    try:
        client = ReducerClient(f"http://{host}:{port}")
        result = client.add_runs([300002, 300001], wait=True, wait_timeout=60)
        assert result["status"] == "completed", result
        assert Path(result["output_files"][0]).name == "LARMOR00300002-add.nxs"
    finally:
        server.stop()
