from typing import Any


class AdapterExecutionError(Exception):
    """Raised when an adapter cannot process the supplied input."""


class DemoCVAdapter:
    """Deterministic post-processing demo; it does not run a real ML model."""

    def predict(self, input_data: dict[str, Any], parameters: dict[str, Any]) -> dict[str, Any]:
        raw_detections = input_data.get("detections", [])
        if not isinstance(raw_detections, list):
            raise AdapterExecutionError("'detections' must be a list")

        try:
            threshold = float(parameters.get("confidence_threshold", 0.5))
        except (TypeError, ValueError) as exc:
            raise AdapterExecutionError("confidence_threshold must be numeric") from exc
        if not 0 <= threshold <= 1:
            raise AdapterExecutionError("confidence_threshold must be between 0 and 1")

        detections = []
        for item in raw_detections:
            if not isinstance(item, dict):
                raise AdapterExecutionError("Each detection must be an object")
            label = item.get("label")
            confidence = item.get("confidence")
            bbox = item.get("bbox")
            if (
                not isinstance(label, str)
                or not label
                or not isinstance(confidence, (int, float))
                or not 0 <= confidence <= 1
                or not isinstance(bbox, list)
                or len(bbox) != 4
                or not all(isinstance(value, (int, float)) for value in bbox)
            ):
                raise AdapterExecutionError(
                    "Each detection requires label, confidence [0..1], and bbox [x1,y1,x2,y2]"
                )
            if confidence >= threshold:
                detections.append(
                    {"label": label, "confidence": round(float(confidence), 4), "bbox": bbox}
                )

        return {
            "simulated": True,
            "adapter": "demo_cv",
            "source": "input_detections",
            "confidence_threshold": threshold,
            "count": len(detections),
            "detections": detections,
        }
