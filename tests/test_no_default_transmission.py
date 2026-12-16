"""Sample-only requests must not apply any default transmission / can runs."""

from sans_auto_reducer.config import AppSettings
from sans_auto_reducer.models import ReductionRequest
from sans_auto_reducer.reduction import strategies as st


class FakeICI:
    DefaultTrans = True

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def record(*args, **kwargs):
            self.calls.append((name, args))
        return record


def _run(monkeypatch, request):
    ici = FakeICI()

    class FakeConfig:
        @staticmethod
        def setDataSearchDirs(_):
            pass

    monkeypatch.setattr(st, "_import_mantid", lambda: (FakeConfig, None, None, None, ici))
    st._setup_isis_session(request, AppSettings(user_file="/x/user.toml", raw_data_dir="/raw"))
    return [name for name, _ in ici.calls], ici.calls


def test_sample_only_reduces_sample_alone(monkeypatch):
    names, _ = _run(monkeypatch, ReductionRequest(sample_run="100464"))
    assert "AssignSample" in names
    for forbidden in ("AssignCan", "TransmissionSample", "TransmissionCan"):
        assert forbidden not in names


def test_supplied_runs_are_used(monkeypatch):
    req = ReductionRequest(
        sample_run="100464", can_run="100463", sample_trans="100462",
        sample_direct="100461", can_trans="100460", can_direct="100461",
    )
    names, calls = _run(monkeypatch, req)
    assert {"AssignSample", "AssignCan", "TransmissionSample", "TransmissionCan"} <= set(names)
    trans = dict((n, a) for n, a in calls)["TransmissionSample"]
    assert trans == ("/raw/LARMOR00100462.nxs", "/raw/LARMOR00100461.nxs")


def test_incomplete_transmission_not_applied(monkeypatch):
    names, _ = _run(monkeypatch, ReductionRequest(sample_run="100464", sample_trans="100462"))
    assert "TransmissionSample" not in names
