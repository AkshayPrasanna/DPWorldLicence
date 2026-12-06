"""A scripted stand-in for the Gemini client."""

from dataclasses import dataclass
from typing import Any

from app.schemas.licence import ExtractionResponse, LicenceRead


@dataclass
class Call:
    model: str
    system: str
    prompt: str
    image: Any


class FakeLlm:
    """Returns queued responses in order; raises any queued Exception."""

    def __init__(self, *responses: Any) -> None:
        self._responses = list(responses)
        self.calls: list[Call] = []

    def generate_structured(self, *, model, system, prompt, schema, image=None):
        self.calls.append(Call(model=model, system=system, prompt=prompt, image=image))
        if not self._responses:
            raise AssertionError("FakeLlm received more calls than responses were queued")
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        assert isinstance(response, schema)
        return response


def single(licence: LicenceRead) -> ExtractionResponse:
    return ExtractionResponse(
        is_driving_licence=True,
        licence_count=1,
        licence_boxes=[[0, 0, 1000, 1000]],
        licence=licence,
    )


def multiple(*boxes: list[int]) -> ExtractionResponse:
    return ExtractionResponse(
        is_driving_licence=True, licence_count=len(boxes), licence_boxes=list(boxes), licence=None
    )


def not_a_licence() -> ExtractionResponse:
    return ExtractionResponse(
        is_driving_licence=False, licence_count=0, licence_boxes=[], licence=None
    )
