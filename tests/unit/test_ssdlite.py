import pytest

from ml_integration_hub.integrations.demo_cv import AdapterExecutionError
from ml_integration_hub.integrations.ssdlite import SSDLiteAdapter


@pytest.mark.parametrize("value", [-0.1, 1.1, "bad", None])
def test_ssdlite_rejects_invalid_confidence_threshold(value) -> None:
    with pytest.raises(AdapterExecutionError, match="confidence_threshold"):
        SSDLiteAdapter._threshold(value)


@pytest.mark.parametrize("value", [0.0, 0.25, 1.0])
def test_ssdlite_accepts_confidence_threshold(value) -> None:
    assert SSDLiteAdapter._threshold(value) == value


@pytest.mark.parametrize("value", [0, -1, 301, "many"])
def test_ssdlite_rejects_invalid_max_detections(value) -> None:
    with pytest.raises(AdapterExecutionError, match="max_detections"):
        SSDLiteAdapter._max_detections(value)
