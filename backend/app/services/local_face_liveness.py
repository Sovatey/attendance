"""CPU inference wrapper for Minivision's pretrained MiniFASNet PAD models.

This implements the original repository's two-model fusion configuration and
uses the same YuNet face box as local identity matching. It is a risk signal,
not a guarantee that every replay or mask will be rejected.
"""
from __future__ import annotations

import math
import hashlib
import logging
from pathlib import Path

import cv2
import numpy as np

from app.core.config import settings
from app.services._vendor.minifasnet import MiniFASNetV1SE, MiniFASNetV2

logger = logging.getLogger(__name__)


class LocalFaceLivenessDetector:
    _CHECKPOINT_SHA256 = {
        "2.7_80x80_MiniFASNetV2.pth": "a5eb02e1843f19b5386b953cc4c9f011c3f985d0ee2bb9819eea9a142099bec0",
        "4_0_0_80x80_MiniFASNetV1SE.pth": "84ee1d37d96894d5e82de5a57df044ef80a58be2b218b5ed7cdfd875ec2f5990",
    }

    def __init__(self) -> None:
        try:
            import torch
        except ImportError as exc:
            raise RuntimeError(
                "MiniFASNet needs PyTorch. Install the backend requirements, then restart the API."
            ) from exc

        self.torch = torch
        torch.set_num_threads(max(1, min(2, torch.get_num_threads())))
        self.threshold = settings.face_liveness_threshold
        self.models = [
            self._load_model(settings.face_liveness_model_v2_path, "2.7_80x80_MiniFASNetV2.pth", MiniFASNetV2),
            self._load_model(settings.face_liveness_model_v1se_path, "4_0_0_80x80_MiniFASNetV1SE.pth", MiniFASNetV1SE),
        ]

    @staticmethod
    def _model_path(configured_path: str, filename: str) -> Path:
        path = Path(configured_path)
        if path.is_file():
            return path
        backend_root = Path(__file__).resolve().parents[2]
        fallback = backend_root / "models" / filename
        if fallback.is_file():
            return fallback
        raise RuntimeError(
            f"MiniFASNet checkpoint is missing: {configured_path}. "
            "Download the two pretrained files into backend/models or set the FACE_LIVENESS_MODEL_*_PATH values."
        )

    def _load_model(self, configured_path: str, filename: str, factory):
        path = self._model_path(configured_path, filename)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        expected = self._CHECKPOINT_SHA256[filename]
        if digest != expected:
            raise RuntimeError(f"MiniFASNet checkpoint checksum mismatch: {path.name}")
        model = factory(conv6_kernel=(5, 5), num_classes=3)
        state = self.torch.load(path, map_location="cpu", weights_only=True)
        if not isinstance(state, dict) or not state:
            raise RuntimeError(f"Invalid MiniFASNet state dictionary: {path.name}")
        if next(iter(state)).startswith("module."):
            state = {key.removeprefix("module."): value for key, value in state.items()}
        try:
            model.load_state_dict(state)
        except Exception as exc:
            raise RuntimeError(f"MiniFASNet checkpoint does not match its architecture: {path.name}") from exc
        model.eval()
        return model

    @staticmethod
    def _face_patch(image: np.ndarray, face: np.ndarray, scale: float) -> np.ndarray:
        height, width = image.shape[:2]
        x, y, box_width, box_height = map(float, face[:4])
        if box_width <= 0 or box_height <= 0:
            raise ValueError("Could not locate a usable face for liveness verification")
        scale = min((height - 1) / box_height, (width - 1) / box_width, scale)
        center_x, center_y = x + box_width / 2, y + box_height / 2
        patch_width, patch_height = box_width * scale, box_height * scale
        left_edge, top_edge = center_x - patch_width / 2, center_y - patch_height / 2
        right_edge, bottom_edge = center_x + patch_width / 2, center_y + patch_height / 2
        if left_edge < 0:
            right_edge -= left_edge
            left_edge = 0
        if top_edge < 0:
            bottom_edge -= top_edge
            top_edge = 0
        if right_edge > width - 1:
            left_edge -= right_edge - width + 1
            right_edge = width - 1
        if bottom_edge > height - 1:
            top_edge -= bottom_edge - height + 1
            bottom_edge = height - 1
        left, top = max(0, int(left_edge)), max(0, int(top_edge))
        right, bottom = min(width, int(right_edge) + 1), min(height, int(bottom_edge) + 1)
        patch = image[top:bottom, left:right]
        if patch.size == 0:
            raise ValueError("Could not crop a face for liveness verification")
        return cv2.resize(patch, (80, 80), interpolation=cv2.INTER_LINEAR)

    def _predict(self, model, image: np.ndarray) -> np.ndarray:
        # Match the upstream NumPy ToTensor path: preserve BGR and 0..255 values.
        tensor = self.torch.from_numpy(np.ascontiguousarray(image.transpose(2, 0, 1)))
        tensor = tensor.unsqueeze(0).to(dtype=self.torch.float32)
        with self.torch.inference_mode():
            logits = model(tensor)
            probabilities = self.torch.softmax(logits, dim=1)[0].cpu().numpy()
        if probabilities.shape != (3,) or not np.isfinite(probabilities).all():
            raise RuntimeError("MiniFASNet returned an invalid prediction")
        return probabilities

    def verify(self, frames: list[str], matcher) -> tuple[bool, str | None]:
        if len(frames) < 3:
            return False, "Take at least three live camera frames and try again"

        frame_live_scores: list[float] = []
        for frame_data in frames:
            image = matcher._decode_image(frame_data)
            face = matcher.detect_face(image)
            v2_patch = self._face_patch(image, face, 2.7)
            v1se_patch = self._face_patch(image, face, 4.0)
            scores = (self._predict(self.models[0], v2_patch) + self._predict(self.models[1], v1se_patch)) / 2.0
            live_score = float(scores[1])
            if int(np.argmax(scores)) != 1:
                live_score = 0.0
            frame_live_scores.append(live_score)

        passing_frames = sum(score >= self.threshold for score in frame_live_scores)
        required_frames = math.ceil(len(frame_live_scores) * 0.6)
        mean_score = float(np.mean(frame_live_scores))
        logger.warning(
            "MiniFASNet scores=%s mean=%.3f threshold=%.3f passing=%d/%d required=%d",
            [round(score, 3) for score in frame_live_scores], mean_score,
            self.threshold, passing_frames, len(frame_live_scores), required_frames,
        )
        if passing_frames < required_frames or mean_score < self.threshold:
            return False, "Liveness check failed. Use the live camera and try again."
        return True, None


_detector: LocalFaceLivenessDetector | None = None


def get_local_liveness_detector() -> LocalFaceLivenessDetector:
    global _detector
    if _detector is None:
        _detector = LocalFaceLivenessDetector()
    return _detector
