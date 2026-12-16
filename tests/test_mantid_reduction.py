"""Test running actual Mantid reduction on the reference dataset in tests/testdata."""

from pathlib import Path
import sys
import numpy as np
import pytest

from sans_auto_reducer.io.nxcansas import load_reduced_dataset

# Try importing Mantid
try:
    from mantid.simpleapi import ConfigService, mtd, SaveNXcanSAS  # type: ignore
    import sans.command_interface.ISISCommandInterface as ici  # type: ignore
    HAS_MANTID = True
except ImportError:
    HAS_MANTID = False


@pytest.mark.skipif(not HAS_MANTID, reason="Mantid not available in current environment")
def test_real_mantid_reduction(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    testdata = repo_root / "tests" / "testdata"
    rawdata = testdata / "rawdata"
    user_file = testdata / "USER_263D_Changer_r100461.TOML"

    assert testdata.exists(), f"Missing {testdata}"
    assert rawdata.exists(), f"Missing {rawdata}"
    assert user_file.exists(), f"Missing {user_file}"

    ConfigService["CheckMantidVersion.OnStartup"] = "0"
    ConfigService["UpdateInstrumentDefinitions.OnStartup"] = "0"
    ConfigService["usagereports.enabled"] = "0"
    ConfigService["datasearch.searcharchive"] = "Off"

    search_dirs = f"{testdata.as_posix()};{rawdata.as_posix()};"
    ConfigService.setDataSearchDirs(search_dirs)

    ici.Clean()
    ici.LARMOR()
    ici.Set1D()
    ici.MaskFile(user_file.as_posix())

    sample = rawdata / "LARMOR00100464.nxs"
    can = rawdata / "LARMOR00100463.nxs"
    sample_trans = rawdata / "LARMOR00100462.nxs"
    direct = rawdata / "LARMOR00100461.nxs"

    ici.AssignSample(sample.as_posix())
    ici.AssignCan(can.as_posix())
    ici.TransmissionSample(sample_trans.as_posix(), direct.as_posix())
    ici.TransmissionCan(direct.as_posix(), direct.as_posix())

    try:
        ws = ici.WavRangeReduction(None, None, ici.DefaultTrans, save_can=True)
    except TypeError:
        ws = ici.WavRangeReduction(None, None, ici.DefaultTrans)

    names = mtd.getObjectNames()
    target = next((n for n in names if "100464" in n and "_1D_" in n), None)
    assert target is not None, f"Reduced 1D workspace not found in ADS: {names}"

    out_h5 = tmp_path / "LARMOR_100464_1D.h5"
    SaveNXcanSAS(InputWorkspace=target, Filename=out_h5.as_posix())
    assert out_h5.exists()

    ds = load_reduced_dataset(out_h5)
    assert ds.ndim == 1
    assert len(ds.q) > 0
    assert len(ds.intensity) == len(ds.q)
    assert np.all(ds.q > 0)
    assert np.all(np.isfinite(ds.intensity))
    assert ds.intensity_err is not None
    assert np.all(ds.intensity_err >= 0)
