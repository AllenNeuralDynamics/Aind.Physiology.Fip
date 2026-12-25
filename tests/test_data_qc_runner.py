import json

import pytest
from aind_physiology_fip.data_contract import dataset
from aind_physiology_fip.data_qc import DataQcCli, _run_tests
from contraqctor.qc import Status
from contraqctor.qc.results import ASSETS_FOLDER, RESULTS_FILE


@pytest.fixture
def results(session_factory):
    return _run_tests(dataset(session_factory()))


def test_run_tests_produces_expected_suites(results):
    """The runner groups results by contract, dataset and per-channel suites."""
    assert {"Contract tests", "Dataset tests", "green", "iso", "red"} <= {str(k) for k in results}


def test_run_tests_has_no_errors_on_synthetic_session(results):
    """A complete synthetic session runs every suite without any ERROR result."""
    errors = [r for group in results.values() for r in group if r.status == Status.ERROR]
    assert errors == []


def test_run_tests_runs_every_qc_suite_per_channel(results):
    """Each channel runs the metadata, signal and raw-image checks."""
    names = {r.test_name for r in results["green"]}
    assert {
        "test_check_dropped_frames",
        "test_match_expected_fps",
        "test_sensor_floor",
        "test_has_nans",
        "test_sudden_changes",
        "test_saturation",
        "test_frame_count",
        "test_roi_selection",
    } <= names


def test_run_tests_flags_injected_fault(session_factory):
    """A NaN injected into the signal surfaces as a failed test_has_nans."""
    results = _run_tests(dataset(session_factory(nan_at=("ROI_0", 5))))
    failed = {r.test_name for r in results["green"] if r.status == Status.FAILED}
    assert "test_has_nans" in failed


def test_cli_rejects_missing_data_path(tmp_path):
    """The CLI raises FileNotFoundError for a data path that does not exist."""
    with pytest.raises(FileNotFoundError):
        DataQcCli(data_path=tmp_path / "missing", output_path=None).cli_cmd()


def test_cli_writes_results_and_assets(session_factory, tmp_path):
    """The CLI runs all suites on a session and writes results.json and the figures into --output-path."""
    out = tmp_path / "qc"
    DataQcCli(data_path=session_factory(), output_path=out).cli_cmd()
    results = json.loads((out / RESULTS_FILE).read_text(encoding="utf-8"))
    assert results["results"]
    assert not [r for r in results["results"] if r["status"] == "error"]
    assert any((out / ASSETS_FOLDER).glob("*.png"))


def test_cli_writes_nothing_without_output_path(session_factory, tmp_path, monkeypatch):
    """Without --output-path nothing is written."""
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    DataQcCli(data_path=session_factory()).cli_cmd()
    assert list(cwd.iterdir()) == []
