"""Resolve clinical cohort groups from the dataset's XML definitions."""

import math
import re
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree

from app.analysis.domain import ClinicalObservation


_CONDITION = re.compile(r"([a-z_][a-z_0-9]*)\s*(>=|<=|=|>|<)\s*(-?\d+(?:\.\d+)?)")


def classify_observations(
    observations: list[ClinicalObservation], variable: str
) -> tuple[list[ClinicalObservation], dict[int, str]]:
    root = ElementTree.parse(Path(__file__).parent / "xml" / "breast_clinical_filters.xml").getroot()
    cohort = root.find(".//filter[@id='cohort']")
    allowed = {item.findtext("id") for item in cohort.findall("values/value")}
    if variable not in allowed:
        raise ValueError("Unsupported cohort variable")
    definition = root.find(f".//filter[@id='{variable}']")
    rules = []
    for value in definition.findall("values/value"):
        if value.findtext("id") == "false":
            continue
        conditions = []
        for part in (value.findtext("filterDB") or "").strip().split(" and "):
            match = _CONDITION.fullmatch(part.strip())
            if not match or match.group(1) != variable:
                raise ValueError("Invalid cohort definition")
            conditions.append((match.group(2), float(match.group(3))))
        rules.append((value.findtext("name"), conditions))

    def matches(number: float, conditions: list[tuple[str, float]]) -> bool:
        return all(
            {"=": number == bound, ">=": number >= bound, "<=": number <= bound,
             ">": number > bound, "<": number < bound}[operator]
            for operator, bound in conditions
        )

    classified = []
    for observation in observations:
        value = observation.group
        if value is None or value == -1:
            group = None
        elif not math.isfinite(value):
            group = 0
        else:
            group = next(
                (index for index, (_, conditions) in enumerate(rules, 1)
                 if matches(value, conditions)),
                0,
            )
        classified.append(replace(observation, group=group))
    return classified, {index: label for index, (label, _) in enumerate(rules, 1)}
