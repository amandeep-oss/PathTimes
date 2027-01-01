"""Ground replacement-service tags in the source notice."""

import re

from src.models import PathStation, PathLine

_ALIASES = {s.value.lower(): s for s in PathStation}
_ALIASES.update({s.name.lower(): s for s in PathStation})
_ALIASES.update(
    {
        "newark": PathStation.NWK,
        "newark penn": PathStation.NWK,
        "ex pl": PathStation.EXP,
        "expl": PathStation.EXP,
        "nwp": PathStation.NEW,
        "nwpt": PathStation.NEW,
    }
)
for station in PathStation:
    if station.value.endswith(" Street"):
        _ALIASES[re.sub(r"(th|rd)? Street$", " St", station.value).lower()] = station
_STATION = re.compile(
    r"(?<!\w)("
    + "|".join(map(re.escape, sorted(_ALIASES, key=len, reverse=True)))
    + r")(?!\w)",
    re.I,
)
_SHUTTLE = re.compile(
    r"\b(?:shuttle (?:trains?|bus(?:es)?)|replacement bus(?:es)?)\b[^.!?;\n]{0,65}?\b(?:between|from|serving|at)\s+([^.!?;\n]+)",
    re.I,
)
_ROUTE = re.compile(
    r"\b(?:NWK|WTC|HOB|JSQ|33(?:rd)?(?: St(?:reet)?)?|Newark(?: Penn)?|Hoboken|Journal Square|World Trade Center)\s*(?:[-–—/]|to)\s*(?:NWK|WTC|HOB|JSQ|33(?:rd)?|Newark|Hoboken|Journal Square|World Trade Center)\b",
    re.I,
)


def grounded_areas(
    text: str, lines: list[PathLine], stations: list[PathStation]
) -> tuple[list[PathLine], list[PathStation]]:
    """Add explicit replacement stops. Never infer a regular line from a shuttle."""
    stops: list[PathStation] = []
    if re.search(
        r"\b(?:suspend\w*|suspension\w*|replac\w*|no train service)\b", text, re.I
    ):
        for clause in _SHUTTLE.finditer(text):
            segment = re.split(
                r"\b(?:to replace|instead of|except|excluding|via|for riders|use|transfer|due to)\b",
                clause[1],
                flags=re.I,
            )[0]
            named = [_ALIASES[m[1].lower()] for m in _STATION.finditer(segment)]
            if len(set(named)) >= 2:
                stops.extend(named)
    if stops and not _ROUTE.search(_SHUTTLE.sub("", text)):
        lines = []
    return list(dict.fromkeys(lines)), list(dict.fromkeys([*stations, *stops]))
