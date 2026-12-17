"""End-to-end IPC tests between ReductionServer and ReducerClient."""

from pathlib import Path
import threading

from sans_auto_reducer.config import AppSettings
from sans_auto_reducer.ipc.client import CallbackListener, ReducerClient
from sans_auto_reducer.ipc.server import ReductionServer


def test_ipc_sync_trigger_and_health(tmp_path: Path) -> None:
    settings = AppSettings(output_dir=str(tmp_path / "out"), use_mock_reducer=True)
    server = ReductionServer(settings_provider=lambda: settings)
    host, port = server.start(host="127.0.0.1", port=0)
    try:
        client = ReducerClient(f"http://{host}:{port}")
        health = client.health()
        assert health["status"] == "ok"
        assert "standard_1d" in health["strategies"]

        result = client.trigger_reduction(
            sample_run=100464,
            can_run=100463,
            strategy="mock_1d",
            wait=True,
        )
        assert result["status"] == "completed"
        assert len(result["output_files"]) == 5
        assert all(Path(p).exists() for p in result["output_files"])
        assert Path(result["output_files"][0]).parent.name == "LARMOR_100464"
    finally:
        server.stop()


def test_ipc_async_callback_notification(tmp_path: Path) -> None:
    settings = AppSettings(output_dir=str(tmp_path / "out"), use_mock_reducer=True)
    server = ReductionServer(settings_provider=lambda: settings)
    host, port = server.start(host="127.0.0.1", port=0)

    received: list[dict] = []
    done = threading.Event()

    listener = CallbackListener(lambda payload: (received.append(payload), done.set()))
    cb_url = listener.start()
    try:
        client = ReducerClient(f"http://{host}:{port}")
        queued = client.trigger_reduction(
            sample_run=100465,
            strategy="mock_2d",
            callback_url=cb_url,
            wait=False,
        )
        assert queued["status"] == "queued"
        assert done.wait(timeout=15.0)
        assert len(received) == 1
        assert received[0]["status"] == "completed"
        assert received[0]["job_id"] == queued["job_id"]
        assert Path(received[0]["output_files"][0]).exists()
    finally:
        listener.stop()
        server.stop()


def test_ipc_rejects_directory_traversal(tmp_path: Path) -> None:
    settings = AppSettings(output_dir=str(tmp_path / "out"), use_mock_reducer=True)
    server = ReductionServer(settings_provider=lambda: settings)
    host, port = server.start(host="127.0.0.1", port=0)
    try:
        client = ReducerClient(f"http://{host}:{port}")
        import pytest
        with pytest.raises(RuntimeError, match="directory traversal is not permitted"):
            client.trigger_reduction(
                sample_run=100466,
                strategy="mock_1d",
                output_dir="../../etc/malicious",
                wait=True,
            )
    finally:
        server.stop()

