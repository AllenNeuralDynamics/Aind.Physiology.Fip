from pathlib import Path

from sprig import load_spec

SPEC_PATH = Path(__file__).parents[1] / "protocol.yml"


def test_protocol_matches_spec():
    spec = load_spec(SPEC_PATH)

    assert set(spec.operations) == {"Start", "Stop"}
    assert set(spec.operations["Start"].errors) == {"AlreadyRunning", "NotReady", "StartTimedOut"}
    assert set(spec.operations["Stop"].errors) == {"NotRunning"}
    assert spec.endpoints.zmq.rpc == 5610
    assert spec.endpoints.zmq.events == 5611
    assert spec.endpoints.http.port == 5612


def test_generated_module_imports():
    from aind_physiology_fip.protocol import FipProtocol

    assert hasattr(FipProtocol, "start")
    assert hasattr(FipProtocol, "stop")
