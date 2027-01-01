from dataclasses import dataclass
from decimal import Decimal
from time import perf_counter
from typing import cast

import dspy
from typing_extensions import override

from ..types import LlmType
from src.models import AffectedLines, AffectedStations
from ..dspy_utils import (
    UsageResult,
    ModuleCallResult,
    usage_from_tracker,
    lm_for_type,
)
from .base import BaseResponse, LoggerLike

AREAS_TEMPLATE = BaseResponse.load_prompt("areas_prompt.txt")


class AffectedAreasSignature(dspy.Signature):
    __doc__ = AREAS_TEMPLATE

    alert: str = dspy.InputField(desc="Complete non-elevator alert text.")
    affected_lines: AffectedLines | None = dspy.OutputField(
        desc="Structured list of impacted PATH lines (AffectedLines)."
    )
    affected_stations: AffectedStations | None = dspy.OutputField(
        desc="Structured list of impacted PATH stations (AffectedStations)."
    )


class AffectedAreasModule(dspy.Module):
    def __init__(self, llm_type: LlmType) -> None:
        super().__init__()
        self._llm_type: LlmType = llm_type
        self._lm: dspy.LM = lm_for_type(llm_type)
        self._predict: dspy.Predict = dspy.Predict(AffectedAreasSignature)

    @override
    def forward(self, alert: str) -> ModuleCallResult:
        with dspy.context(lm=self._lm), dspy.track_usage() as tracker:
            prediction = self._predict(alert=alert)
        model_name = self._lm.model
        lines: AffectedLines | None = getattr(prediction, "affected_lines", None)
        stations: AffectedStations | None = getattr(
            prediction, "affected_stations", None
        )

        structured_prediction = dspy.Prediction(
            alert=alert, affected_lines=lines, affected_stations=stations
        )
        generation, pricing = usage_from_tracker(
            tracker,
            llm_type=self._llm_type,
            model_name=model_name,
        )
        return ModuleCallResult(
            prediction=structured_prediction,
            generation=generation,
            model_name=model_name,
            pricing=pricing,
        )


@dataclass(frozen=True)
class AffectedAreasResponse(BaseResponse):
    lines: AffectedLines | None
    stations: AffectedStations | None
    usage: UsageResult
    llm_type: LlmType
    pricing: tuple[Decimal, Decimal]

    @classmethod
    @override
    def from_alert(cls, *args: object, **kwargs: object) -> "AffectedAreasResponse":
        alert = cast(str, kwargs.get("alert") or (args[0] if args else ""))
        speed = cast(
            LlmType, kwargs.get("speed") or (args[1] if len(args) > 1 else LlmType.FAST)
        )
        logger = cast(
            LoggerLike | None,
            kwargs.get("logger") or (args[2] if len(args) > 2 else None),
        )
        module = AffectedAreasModule(speed)
        start = perf_counter()
        call = cast(ModuleCallResult, module(alert=alert))
        result = call.generation
        cls.log_llm_call(logger, "affected_areas", "", result, start, call.model_name)

        lines = cast(AffectedLines | None, call.prediction.affected_lines)
        stations = cast(AffectedStations | None, call.prediction.affected_stations)

        return cls(
            lines=lines,
            stations=stations,
            usage=result,
            llm_type=speed,
            pricing=call.pricing,
        )
