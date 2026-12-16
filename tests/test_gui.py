"""Headless PyQt5 GUI tests for plot controls, dataset selection, and settings."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np

from sans_auto_reducer.config import AppSettings
from sans_auto_reducer.gui.main_window import MainWindow
from sans_auto_reducer.gui.qt_compat import QT_UNCHECKED, QtWidgets
from sans_auto_reducer.io.nxcansas import (
    save_1d_nxcansas,
    save_2d_nxcansas,
    save_transmission_ascii,
)

QApplication = QtWidgets.QApplication


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_gui_dataset_selection_axes_and_error_bars(tmp_path: Path) -> None:
    app = _get_app()
    assert app is not None
    settings_path = tmp_path / "settings.json"
    AppSettings(output_dir=str(tmp_path / "out"), use_mock_reducer=True).save(settings_path)

    q = np.geomspace(0.01, 0.3, 40)
    i1 = 10.0 / (1.0 + (q * 15.0) ** 2)
    e1 = 0.05 * i1
    f1 = save_1d_nxcansas(tmp_path / "run1.h5", q, i1, e1, title="Run 1")

    f2 = save_2d_nxcansas(
        tmp_path / "run2_2d.h5",
        qx=np.linspace(-0.1, 0.1, 10),
        qy=np.linspace(-0.1, 0.1, 10),
        intensity=np.ones((10, 10)) * 2.0,
        title="Run 2 2D",
    )

    win = MainWindow(settings_path=settings_path, auto_start_server=False)
    try:
        win.add_dataset_file(f1, select=True)
        assert len(win.selected_datasets()) == 1
        assert win.plot_widget.ax.get_xscale() == "log"
        assert win.plot_widget.ax.get_yscale() == "log"

        # Switch to linear axes and set explicit limits
        win.plot_widget.x_scale_combo.setCurrentText("linear")
        win.plot_widget.y_scale_combo.setCurrentText("linear")
        win.plot_widget.x_auto_check.setChecked(False)
        win.plot_widget.x_min_edit.setText("0.02")
        win.plot_widget.x_max_edit.setText("0.2")
        win.plot_widget.error_bars_check.setChecked(False)
        win.plot_widget.replot()

        assert win.plot_widget.ax.get_xscale() == "linear"
        assert win.plot_widget.ax.get_yscale() == "linear"
        xlim = win.plot_widget.ax.get_xlim()
        assert abs(xlim[0] - 0.02) < 1e-6
        assert abs(xlim[1] - 0.2) < 1e-6

        # Uncheck dataset -> empty plot
        win.dataset_list.item(0).setCheckState(QT_UNCHECKED)
        assert len(win.selected_datasets()) == 0

        # Add and select 2D dataset
        win.add_dataset_file(f2, select=True)
        assert len(win.selected_datasets()) == 1
        assert "2D Q" in win.plot_widget.ax.get_title()
    finally:
        win.close()


def test_gui_manual_run_transmission_inputs(tmp_path: Path) -> None:
    app = _get_app()
    assert app is not None
    settings_path = tmp_path / "settings.json"
    AppSettings(
        output_dir=str(tmp_path / "out"),
        default_sample_trans="100462",
        default_can_trans="100461",
        default_sample_direct="100460",
        use_mock_reducer=True,
    ).save(settings_path)

    win = MainWindow(settings_path=settings_path, auto_start_server=False)
    try:
        assert win.sample_trans_edit.text() == "100462"
        assert win.can_trans_edit.text() == "100461"
        assert win.empty_beam_trans_edit.text() == "100460"

        submitted = []
        win.server.submit = lambda req: submitted.append(req)  # type: ignore[method-assign]

        win.sample_run_edit.setText("100500")
        win.can_run_edit.setText("100499")
        win.sample_trans_edit.setText("100502")
        win.can_trans_edit.setText("100501")
        win.empty_beam_trans_edit.setText("100498")
        win._trigger_manual_reduction()

        assert len(submitted) == 1
        req = submitted[0]
        assert req.sample_run == "100500"
        assert req.can_run == "100499"
        assert req.sample_trans == "100502"
        assert req.can_trans == "100501"
        assert req.sample_direct == "100498"
        assert req.can_direct == "100498"
    finally:
        win.close()


def test_gui_x_error_bars_default_off_and_transmission_plot(tmp_path: Path) -> None:
    app = _get_app()
    assert app is not None
    settings_path = tmp_path / "settings.json"
    AppSettings(output_dir=str(tmp_path / "out"), use_mock_reducer=True).save(settings_path)

    q = np.geomspace(0.01, 0.3, 25)
    i1 = 10.0 / (1.0 + (q * 15.0) ** 2)
    f1 = save_1d_nxcansas(tmp_path / "run_with_qerr.h5", q, i1, 0.05 * i1, q_err=0.02 * q)

    wl = np.linspace(1.0, 12.0, 30)
    tr = 0.7 * np.exp(-0.03 * wl)
    f_trans = save_transmission_ascii(
        tmp_path / "sample_trans.dat", wl, tr, np.full_like(wl, 0.01), title="Sample Trans"
    )

    win = MainWindow(settings_path=settings_path, auto_start_server=False)
    try:
        # X error bars must be unchecked by default, Y error bars checked
        assert win.plot_widget.error_bars_check.isChecked() is True
        assert win.plot_widget.x_error_bars_check.isChecked() is False

        win.add_dataset_file(f1, select=True)
        # Only Y errorbar LineCollection should be present (1 collection)
        assert len(win.plot_widget.ax.containers[0][2]) == 1

        # Enable X error bars -> both X and Y errorbar LineCollections present (2 collections)
        win.plot_widget.x_error_bars_check.setChecked(True)
        assert len(win.plot_widget.ax.containers[0][2]) == 2

        # Uncheck scattering and plot transmission dataset
        win.dataset_list.item(0).setCheckState(QT_UNCHECKED)
        win.add_dataset_file(f_trans, select=True)
        assert "Wavelength" in win.plot_widget.ax.get_xlabel()
        assert "Transmission" in win.plot_widget.ax.get_ylabel()
        assert "Transmission" in win.plot_widget.ax.get_title()
    finally:
        win.close()


def test_gui_plot_options_toggle_and_2d_switch(tmp_path: Path) -> None:
    app = _get_app()
    assert app is not None
    settings_path = tmp_path / "settings.json"
    AppSettings(output_dir=str(tmp_path / "out"), use_mock_reducer=True).save(settings_path)

    q = np.geomspace(0.01, 0.3, 20)
    i1 = 5.0 / (1.0 + (q * 10.0) ** 2)
    f1 = save_1d_nxcansas(tmp_path / "1d.h5", q, i1, 0.05 * i1)

    f2 = save_2d_nxcansas(
        tmp_path / "2d.h5",
        qx=np.linspace(-0.1, 0.1, 8),
        qy=np.linspace(-0.1, 0.1, 8),
        intensity=np.ones((8, 8)),
    )

    win = MainWindow(settings_path=settings_path, auto_start_server=False)
    try:
        win.add_dataset_file(f1, select=True)
        # Toggle options without crashing
        win.plot_widget.grid_check.setChecked(False)
        win.plot_widget.legend_check.setChecked(False)
        win.plot_widget.lines_check.setChecked(True)
        assert win.plot_widget.ax is not None

        # Switch to 2D
        win.add_dataset_file(f2, select=True)
        assert win.plot_widget._colorbar is not None

        # Switch back to 1D
        win.dataset_list.item(1).setCheckState(QT_UNCHECKED)
        assert win.plot_widget._colorbar is None
    finally:
        win.close()

