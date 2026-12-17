"""Tests for NXcanSAS 1D/2D and ASCII dataset I/O."""

from pathlib import Path

import numpy as np

from sans_auto_reducer.io.nxcansas import (
    load_reduced_dataset,
    save_1d_nxcansas,
    save_2d_nxcansas,
)


def test_1d_nxcansas_roundtrip(tmp_path: Path) -> None:
    q = np.geomspace(0.005, 0.3, 50)
    intensity = 10.0 / (1.0 + (q * 20.0) ** 2)
    err = 0.05 * intensity
    q_err = 0.01 * q

    out = save_1d_nxcansas(
        tmp_path / "test_1d.h5",
        q=q,
        intensity=intensity,
        intensity_err=err,
        q_err=q_err,
        title="Run 100464",
        metadata={"sample_run": "100464"},
    )
    ds = load_reduced_dataset(out)
    assert ds.ndim == 1
    assert ds.label == "Run 100464"
    assert np.allclose(ds.q, q)
    assert np.allclose(ds.intensity, intensity)
    assert np.allclose(ds.intensity_err, err)
    assert np.allclose(ds.q_err, q_err)
    assert ds.metadata["sample_run"] == "100464"


def test_2d_nxcansas_roundtrip(tmp_path: Path) -> None:
    qx = np.linspace(-0.1, 0.1, 16)
    qy = np.linspace(-0.1, 0.1, 12)
    intensity = np.ones((12, 16)) * 3.5

    out = save_2d_nxcansas(
        tmp_path / "test_2d.h5",
        qx=qx,
        qy=qy,
        intensity=intensity,
        title="Run 100464 2D",
    )
    ds = load_reduced_dataset(out)
    assert ds.ndim == 2
    assert ds.intensity.shape == (12, 16)
    assert np.allclose(ds.qx, qx)
    assert np.allclose(ds.qy, qy)


def test_ascii_1d_load(tmp_path: Path) -> None:
    dat = tmp_path / "curve.dat"
    dat.write_text("# Q I dI\n0.01 12.5 0.5\n0.02 6.2 0.3\n", encoding="utf-8")
    ds = load_reduced_dataset(dat)
    assert ds.ndim == 1
    assert len(ds.q) == 2
    assert np.allclose(ds.intensity_err, [0.5, 0.3])


def test_nxcansas_provenance_sasprocess(tmp_path: Path) -> None:
    import h5py

    out = save_1d_nxcansas(
        tmp_path / "prov_1d.h5",
        q=np.array([0.01, 0.05]),
        intensity=np.array([1.0, 2.0]),
        metadata={"mask_file": "USER_test.TOML", "strategy": "standard_1d"},
    )
    with h5py.File(out, "r") as h5:
        proc = h5["sasentry01/sasprocess"]
        assert proc.attrs["canSAS_class"] == "SASprocess"
        assert proc["name"][()].decode("utf-8") == "SANSAutoReducer"
        assert proc.attrs["mask_file"] == "USER_test.TOML"
        assert proc.attrs["strategy"] == "standard_1d"

