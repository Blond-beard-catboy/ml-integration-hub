import logging
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image

from ml_integration_hub.integrations.demo_cv import AdapterExecutionError

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _load_model():
    try:
        import torch
        from torchvision.models.detection import (
            SSDLite320_MobileNet_V3_Large_Weights,
            ssdlite320_mobilenet_v3_large,
        )
    except ImportError as exc:
        raise AdapterExecutionError(
            "Для SSDLite worker необходимы зависимости torch и torchvision"
        ) from exc

    torch.set_num_threads(1)
    weights = SSDLite320_MobileNet_V3_Large_Weights.DEFAULT
    model = ssdlite320_mobilenet_v3_large(weights=weights)
    model.eval()
    return torch, model, weights, weights.transforms(), weights.meta["categories"]


class SSDLiteAdapter:
    """CPU inference adapter for the pretrained COCO SSDLite320 MobileNetV3-Large model."""

    def predict(self, image_path: Path, parameters: dict[str, Any]) -> dict[str, Any]:
        threshold = self._threshold(parameters.get("confidence_threshold", 0.5))
        max_detections = self._max_detections(parameters.get("max_detections", 100))
        started = time.perf_counter()

        try:
            torch, model, weights, transform, categories = _load_model()
            with Image.open(image_path) as source:
                image = source.convert("RGB")
                width, height = image.size
                tensor = transform(image)
            with torch.inference_mode():
                prediction = model([tensor])[0]
        except AdapterExecutionError:
            raise
        except Exception as exc:
            logger.exception("ssdlite_inference_failed")
            raise AdapterExecutionError(f"Ошибка SSDLite inference: {exc}") from exc

        boxes = prediction["boxes"].cpu().tolist()
        scores = prediction["scores"].cpu().tolist()
        labels = prediction["labels"].cpu().tolist()
        detections: list[dict[str, Any]] = []

        for box, score, label_id in zip(boxes, scores, labels, strict=True):
            if score < threshold:
                continue
            class_id = int(label_id)
            if class_id < 0 or class_id >= len(categories):
                continue
            detections.append(
                {
                    "label": categories[class_id],
                    "class_id": class_id,
                    "confidence": round(float(score), 6),
                    "bbox": [round(float(value), 2) for value in box],
                }
            )
            if len(detections) >= max_detections:
                break

        inference_ms = round((time.perf_counter() - started) * 1000, 2)
        logger.info(
            "ssdlite_inference_completed",
            extra={
                "inference_ms": inference_ms,
                "detection_count": len(detections),
                "image_width": width,
                "image_height": height,
            },
        )
        return {
            "engine": "torchvision",
            "model": "SSDLite320_MobileNet_V3_Large",
            "weights": "COCO_V1",
            "simulated": False,
            "image": {"width": width, "height": height},
            "confidence_threshold": threshold,
            "inference_ms": inference_ms,
            "count": len(detections),
            "detections": detections,
        }

    @staticmethod
    def _threshold(value: Any) -> float:
        try:
            threshold = float(value)
        except (TypeError, ValueError) as exc:
            raise AdapterExecutionError("confidence_threshold должен быть числом") from exc
        if not 0 <= threshold <= 1:
            raise AdapterExecutionError("confidence_threshold должен быть в диапазоне [0, 1]")
        return threshold

    @staticmethod
    def _max_detections(value: Any) -> int:
        try:
            maximum = int(value)
        except (TypeError, ValueError) as exc:
            raise AdapterExecutionError("max_detections должен быть целым числом") from exc
        if not 1 <= maximum <= 300:
            raise AdapterExecutionError("max_detections должен быть в диапазоне [1, 300]")
        return maximum
