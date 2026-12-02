"""Tests for saving the uncorrected '_lab_sample' / '_lab_can' workspaces."""

from pathlib import Path

from sans_auto_reducer.config import AppSettings
from sans_auto_reducer.models import ReductionRequest
from sans_auto_reducer.reduction import strategies as st


class FakeADS:
    def __init__(self, names):
        self._names = list(names)

    def getObjectNames(self):
        return list(self._names)

    def __getitem__(self, name):
        return f"WS<{name}>"


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, InputWorkspace, Filename):
        self.calls.append((InputWorkspace, Path(Filename).name))
        Path(Filename).write_text("x")


MAIN = "100464_rear_1D_0.9_13.0"


def _settings(tmp_path):
    return AppSettings(output_dir=str(tmp_path), save_nxcansas=True, save_nexus=False)


def test_lab_workspaces_saved_as_uncorrected(tmp_path):
    ads = FakeADS([MAIN, f"{MAIN}_lab_sample", f"{MAIN}_lab_can", "100464_trans_sample_1"])
    rec = Recorder()
    req = ReductionRequest(sample_run="100464", can_run="100465")
    saved = st._save_unsubtracted_and_can(
        req, _settings(tmp_path), ads, rec, rec, MAIN, tmp_path, "SANS2D_100464_1D",
        "1D", 0.9, 13.0,
    )
    assert rec.calls == [
        (f"WS<{MAIN}_lab_sample>", "SANS2D_100464_1D_sample_unsubtracted.h5"),
        (f"WS<{MAIN}_lab_can>", "SANS2D_100464_1D_can.h5"),
    ]
    assert len(saved) == 2


def test_lab_workspace_matched_by_suffix_only():
    names = [MAIN, "100464_main_1D_lab_can", "other_lab_sample"]
    assert st._find_suffixed_workspace(names, "_lab_can", MAIN, "100464") == "100464_main_1D_lab_can"
    assert st._find_suffixed_workspace(names, "_lab_sample", MAIN, "100464") == "other_lab_sample"


def test_main_workspace_ignores_lab_workspaces():
    ads = FakeADS([MAIN, f"{MAIN}_lab_sample", f"{MAIN}_lab_can"])
    assert st._find_reduced_workspace_name(ads, "100464", "1D") == MAIN


def test_wav_range_reduction_passes_save_can_and_falls_back():
    class NewICI:
        DefaultTrans = True

        def WavRangeReduction(self, a, b, t, save_can=False):
            return f"ws_{save_can}"

    class OldICI:
        DefaultTrans = True

        def WavRangeReduction(self, a, b, t):
            return "ws_old"

    assert st._wav_range_reduction(NewICI(), 1, 2, save_can=True) == "ws_True"
    assert st._wav_range_reduction(OldICI(), 1, 2, save_can=True) == "ws_old"
    assert st._wav_range_reduction(NewICI(), 1, 2) == "ws_False"
