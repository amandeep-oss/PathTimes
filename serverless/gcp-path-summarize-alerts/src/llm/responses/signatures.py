"""DSPy signatures for offline component benchmarks only."""

from pathlib import Path

import dspy
from src.models import AffectedLines, AffectedStations


def _prompt(name: str) -> str:
    return (Path(__file__).parent / "prompts" / name).read_text(encoding="utf-8")


class AffectedAreasSignature(dspy.Signature):
    __doc__ = _prompt("areas_prompt.txt")

    alert: str = dspy.InputField(desc="Complete non-elevator alert text.")
    affected_lines: AffectedLines | None = dspy.OutputField(
        desc="Structured list of impacted PATH lines (AffectedLines)."
    )
    affected_stations: AffectedStations | None = dspy.OutputField(
        desc="Structured list of impacted PATH stations (AffectedStations)."
    )


class ElevatorAffectedAreasSignature(dspy.Signature):
    __doc__ = _prompt("elevator_areas_prompt.txt")

    alert: str = dspy.InputField(desc="Elevator-specific alert text.")
    affected_stations: AffectedStations | None = dspy.OutputField(
        desc="Structured AffectedStations result for elevator alerts."
    )


class PreprocessSignature(dspy.Signature):
    __doc__ = _prompt("preprocess_prompt.txt")

    alert: str = dspy.InputField(desc="Raw alert text to normalize.")
    cleaned_text: str = dspy.OutputField(desc="Normalized, compact alert.")


class RemoveSingleAreaSignature(dspy.Signature):
    __doc__ = _prompt("remove_single_area_prompt.txt")

    text: str = dspy.InputField(desc="Current summary text.")
    single_area: str = dspy.InputField(desc="Area/line/station to remove if alone.")
    updated_text: str = dspy.OutputField(
        desc="Summary with area removed when applicable."
    )


class SummarySignature(dspy.Signature):
    __doc__ = _prompt("summary_prompt.txt")

    alert: str = dspy.InputField(desc="Normalized alert text to summarize.")
    summary: str = dspy.OutputField(desc="Concise user-facing summary.")
