"""Local face embedding and 1:N matching using OpenCV YuNet + SFace."""
import base64
from pathlib import Path

import cv2
import numpy as np

from app.core.config import settings


class LocalFaceMatcher:
    def __init__(self):
        detector_path = Path(settings.face_detector_model_path)
        recognizer_path = Path(settings.face_recognition_model_path)
        if not detector_path.is_file() or not recognizer_path.is_file():
            raise RuntimeError(
                "Local face models are missing. Download the YuNet and SFace ONNX models "
                "and set FACE_DETECTOR_MODEL_PATH and FACE_RECOGNITION_MODEL_PATH."
            )
        self.detector = cv2.FaceDetectorYN.create(str(detector_path), "", (320, 320), 0.65, 0.3, 5000)
        self.recognizer = cv2.FaceRecognizerSF.create(str(recognizer_path), "")

    @staticmethod
    def _decode_image(image_data: str) -> np.ndarray:
        try:
            encoded = image_data.split(",", 1)[1] if "," in image_data else image_data
            raw = base64.b64decode(encoded, validate=True)
            image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
        except Exception as exc:
            raise ValueError("Invalid image data") from exc
        if image is None or image.size == 0:
            raise ValueError("Invalid image data")
        return image

    def detect_face(self, image: np.ndarray) -> np.ndarray:
        height, width = image.shape[:2]
        self.detector.setInputSize((width, height))
        _, faces = self.detector.detect(image)
        if faces is None or len(faces) != 1:
            raise ValueError("Exactly one clear face must be visible")
        face = faces[0]
        if min(float(face[2]), float(face[3])) < 80:
            raise ValueError("Move closer to the camera")
        return face

    def embedding(self, image_data: str) -> np.ndarray:
        image = self._decode_image(image_data)
        face = self.detect_face(image)
        aligned = self.recognizer.alignCrop(image, face)
        vector = np.asarray(self.recognizer.feature(aligned), dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(vector))
        if not norm:
            raise ValueError("Could not create a face template")
        return vector / norm

    def register(self, image_data: str) -> bytes:
        return self.embedding(image_data).astype("<f4").tobytes()

    def match(self, frames: list[str], templates: list[tuple[int, bytes]]) -> tuple[int | None, float]:
        if not templates:
            return None, 0.0
        vectors = [self.embedding(frame) for frame in frames]
        query = np.mean(vectors, axis=0)
        query /= max(float(np.linalg.norm(query)), 1e-12)
        scored: list[tuple[int, float]] = []
        for employee_id, raw_template in templates:
            candidate = np.frombuffer(raw_template, dtype="<f4")
            if candidate.shape != query.shape:
                continue
            candidate_norm = float(np.linalg.norm(candidate))
            if not candidate_norm:
                continue
            scored.append((employee_id, float(np.dot(query, candidate / candidate_norm))))
        if not scored:
            return None, 0.0
        scored.sort(key=lambda item: item[1], reverse=True)
        best_id, best_score = scored[0]
        margin = best_score - scored[1][1] if len(scored) > 1 else 1.0
        if best_score < settings.face_match_threshold or margin < 0.04:
            return None, best_score
        return best_id, best_score


_matcher: LocalFaceMatcher | None = None


def get_local_matcher() -> LocalFaceMatcher:
    global _matcher
    if _matcher is None:
        _matcher = LocalFaceMatcher()
    return _matcher
