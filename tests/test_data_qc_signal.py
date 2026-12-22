import pytest
from aind_physiology_fip.data_qc import FipChannelSignalTestSuite
from contraqctor.qc import ContextExportableObj, Status

from tests.qc_fixtures import ROI_INTENSITY, load_stream


def _suite(root, channel="green", **kwargs):
    return FipChannelSignalTestSuite(load_stream(root, channel), **kwargs)


def test_sensor_floor_passes_on_nominal_data(session_factory):
    """A floor of 256 passes and the figure is attached as context."""
    result = _suite(session_factory()).test_sensor_floor()
    assert result.status == Status.PASSED
    assert isinstance(result.context, dict) and isinstance(result.context["asset"], ContextExportableObj)


def test_sensor_floor_fails_above_limit(session_factory):
    """A floor above the limit fails and the message names the limit."""
    result = _suite(session_factory(floor=300.0)).test_sensor_floor()
    assert result.status == Status.FAILED
    assert "exceeds the limit of 265" in result.message


def test_sensor_floor_respects_custom_limit(session_factory):
    """A lower custom limit makes the same data fail."""
    result = _suite(session_factory(floor=256.0), cmos_floor_limit=250).test_sensor_floor()
    assert result.status == Status.FAILED


def test_has_nans_passes_on_clean_data(session_factory):
    """Data without NaNs passes."""
    assert _suite(session_factory()).test_has_nans().status == Status.PASSED


def test_has_nans_counts_nans(session_factory):
    """A single injected NaN fails and is counted in the message."""
    result = _suite(session_factory(nan_at=("ROI_1", 10))).test_has_nans()
    assert result.status == Status.FAILED
    assert "1 NaNs" in result.message


def test_sudden_changes_reports_every_fiber_and_ignores_other_columns(session_factory):
    """One result per ROI_N column; Background and camera columns are not checked."""
    results = list(_suite(session_factory(n_fibers=3)).test_sudden_changes())
    assert len(results) == 3
    assert all(r.status == Status.PASSED for r in results)


def test_sudden_changes_flags_only_the_affected_fiber(session_factory):
    """A spike in one fiber fails only that fiber."""
    results = list(_suite(session_factory(spike_at=("ROI_2", 50, 5000.0))).test_sudden_changes())
    status_by_fiber = {f"ROI_{i}": r.status for i, r in enumerate(results)}
    assert status_by_fiber == {
        "ROI_0": Status.PASSED,
        "ROI_1": Status.PASSED,
        "ROI_2": Status.FAILED,
        "ROI_3": Status.PASSED,
    }


def test_sudden_changes_respects_configured_limit(session_factory):
    """A spike passes under a high limit and fails under a low one."""
    # A single-sample spike of 1500 produces two ~1500 steps (up and down)
    root = session_factory(spike_at=("ROI_2", 50, 1500.0))
    assert all(r.status == Status.PASSED for r in _suite(root, sudden_change_limit=2000).test_sudden_changes())
    assert any(r.status == Status.FAILED for r in _suite(root, sudden_change_limit=1000).test_sudden_changes())


def _saturation_status_by_roi(root, **kwargs):
    return {f"ROI_{i}": r.status for i, r in enumerate(_suite(root, **kwargs).test_saturation())}


def test_saturation_passes_on_nominal_data(session_factory):
    """One result per ROI_N column, all passing with no clipped samples and the signal mean reported."""
    results = list(_suite(session_factory(n_fibers=3)).test_saturation())
    assert len(results) == 3
    for r in results:
        assert r.status == Status.PASSED
        assert r.result["clipped_fraction"] == 0.0
        assert r.result["mean"] == pytest.approx(ROI_INTENSITY, abs=5)


def test_saturation_fails_only_the_saturated_roi(session_factory):
    """A fully saturated ROI fails; the others pass."""
    root = session_factory(saturate=("ROI_3", 1.0, 65535.0))
    assert _saturation_status_by_roi(root) == {
        "ROI_0": Status.PASSED,
        "ROI_1": Status.PASSED,
        "ROI_2": Status.PASSED,
        "ROI_3": Status.FAILED,
    }


def test_saturation_fails_on_any_clipped_sample(session_factory):
    """A single clipped sample out of 100 fails and is reported as a 1% clipped fraction."""
    result = next(iter(_suite(session_factory(saturate=("ROI_0", 0.01, 65535.0))).test_saturation()))
    assert result.status == Status.FAILED
    assert result.result["clipped_fraction"] == pytest.approx(0.01)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (65534.0, Status.FAILED),
        (65533.9, Status.PASSED),
        (1.0, Status.FAILED),
        (1.1, Status.PASSED),
        (0.0, Status.FAILED),
    ],
)
def test_saturation_clipping_bounds(session_factory, value, expected):
    """Samples at or beyond 65534 (top) or 1 (bottom) count as clipped; values just inside do not."""
    root = session_factory(saturate=("ROI_0", 0.5, value))
    assert _saturation_status_by_roi(root)["ROI_0"] == expected


def test_saturation_reports_mean_and_clipped_fraction(session_factory):
    """The result holds the signal mean and the clipped fraction, and the message reports both."""
    result = next(iter(_suite(session_factory(saturate=("ROI_0", 0.5, 65535.0))).test_saturation()))
    assert result.result["clipped_fraction"] == pytest.approx(0.5)
    assert result.result["mean"] == pytest.approx((65535.0 + ROI_INTENSITY) / 2, abs=5)
    assert result.message.startswith("50.00% of samples in channel ROI_0 are clipped (outside 1-65534); mean signal ")
