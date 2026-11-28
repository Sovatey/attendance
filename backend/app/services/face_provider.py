from dataclasses import dataclass
from typing import Protocol
from app.core.config import settings


@dataclass
class FaceResult:
    verified: bool
    live: bool
    employee_id: int | None = None
    template: bytes | None = None
    model_version: str = ""
    reason: str | None = None


class FaceVerificationProvider(Protocol):
    async def register(self, image_data: str) -> FaceResult: ...
    async def verify(self, frames: list[str], challenge: str, templates: list[tuple[int, bytes]]) -> FaceResult: ...


class DisabledFaceProvider:
    """Fail-closed provider used until a vetted face + liveness vendor is configured."""
    async def register(self, image_data: str) -> FaceResult:
        return FaceResult(False, False, reason="Face verification provider is not configured")

    async def verify(self, frames: list[str], challenge: str, templates: list[tuple[int, bytes]]) -> FaceResult:
        return FaceResult(False, False, reason="Face verification provider is not configured")


class LocalFaceProvider:
    """Local face recognition plus MiniFASNet presentation-attack detection."""
    async def register(self, image_data: str) -> FaceResult:
        try:
            from app.services.local_face_matcher import get_local_matcher
            template = get_local_matcher().register(image_data)
            return FaceResult(True, False, template=template, model_version="opencv-yunet-sface-local")
        except Exception as exc:
            return FaceResult(False, False, reason=str(exc))

    async def verify(self, frames: list[str], challenge: str, templates: list[tuple[int, bytes]]) -> FaceResult:
        try:
            from app.services.local_face_matcher import get_local_matcher
            from app.services.local_face_liveness import get_local_liveness_detector
            matcher = get_local_matcher()
            employee_id, score = matcher.match(frames, templates)
            if employee_id is None:
                return FaceResult(False, False, reason=f"No registered face matched (score {score:.3f})")
            live, reason = get_local_liveness_detector().verify(frames, matcher)
            if not live:
                return FaceResult(False, False, employee_id=employee_id,
                    model_version="opencv-yunet-sface+minifasnet-local", reason=reason)
            return FaceResult(True, True, employee_id=employee_id,
                model_version="opencv-yunet-sface+minifasnet-local")
        except Exception as exc:
            return FaceResult(False, False, reason=str(exc))


class HTTPFaceProvider:
    """Adapter contract for an external provider implementing /register and /verify."""
    async def _post(self, path: str, payload: dict) -> dict:
        import httpx
        if not settings.face_provider_url or not settings.face_provider_api_key:
            raise RuntimeError("Face provider URL/API key not configured")
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(settings.face_provider_url.rstrip("/") + path, json=payload,
                headers={"Authorization": f"Bearer {settings.face_provider_api_key}"})
            response.raise_for_status()
            return response.json()

    async def register(self, image_data: str) -> FaceResult:
        result = await self._post("/register", {"image": image_data})
        import base64
        return FaceResult(bool(result.get("success")), bool(result.get("live")), template=base64.b64decode(result["template"]) if result.get("template") else None, model_version=str(result.get("model_version", "unknown")), reason=result.get("reason"))

    async def verify(self, frames: list[str], challenge: str, templates: list[tuple[int, bytes]]) -> FaceResult:
        import base64
        result = await self._post("/verify", {"frames": frames, "challenge": challenge, "templates": [{"employee_id": employee_id, "template": base64.b64encode(template).decode()} for employee_id, template in templates]})
        return FaceResult(bool(result.get("verified")), bool(result.get("live")), result.get("employee_id"), model_version=str(result.get("model_version", "unknown")), reason=result.get("reason"))


def get_face_provider() -> FaceVerificationProvider:
    if settings.face_provider == "http":
        return HTTPFaceProvider()
    if settings.face_provider == "local":
        return LocalFaceProvider()
    return DisabledFaceProvider()
