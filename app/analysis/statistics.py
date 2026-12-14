import math
from collections import defaultdict
from importlib.metadata import version
from typing import Any

from lifelines import KaplanMeierFitter

from app.analysis.domain import ClinicalObservation

ARTIFACT_SCHEMA_VERSION = "1.0"
CONFIDENCE_LEVEL = 0.95


class NoUsableObservationsError(ValueError):
    pass


def fit_kaplan_meier(
        observations: list[ClinicalObservation], follow_up_limit: float | None
) -> tuple[dict[str, Any], dict[str, int], list[str]]:
    groups: dict[float, list[tuple[float, bool]]] = defaultdict(list)
    counts = {
        "source": len(observations),
        "included": 0,
        "excluded_missing": 0,
        "excluded_invalid": 0,
        "administratively_censored": 0,
    }

    seen_patients: set[float] = set()
    for row in observations:
        if row.patient_id in seen_patients:
            counts["excluded_invalid"] += 1
            continue
        seen_patients.add(row.patient_id)
        if (
                row.duration is None
                or row.event is None
                or row.group is None
                or row.event == -1
                or row.group == -1
        ):
            counts["excluded_missing"] += 1
            continue
        if (
                not math.isfinite(row.duration)
                or row.duration < 0
                or row.event not in (0, 1)
                or row.group not in (1, 2, 3, 4, 5)
        ):
            counts["excluded_invalid"] += 1
            continue
        duration = row.duration
        event = bool(row.event)
        if follow_up_limit is not None and duration > follow_up_limit:
            duration = follow_up_limit
            event = False
            counts["administratively_censored"] += 1
        groups[row.group].append((duration, event))
        counts["included"] += 1

    if not groups:
        raise NoUsableObservationsError("No usable observations remain after validation")

    curves = [_fit_group(value, values) for value, values in sorted(groups.items())]
    warnings: list[str] = []
    if counts["excluded_missing"]:
        warnings.append(
            f"{counts['excluded_missing']} observations were excluded for missing values."
        )
    if counts["excluded_invalid"]:
        warnings.append(f"{counts['excluded_invalid']} observations were excluded as invalid.")
    artifact = {
        "schema_version": ARTIFACT_SCHEMA_VERSION,
        "method": "kaplan_meier",
        "implementation": {"library": "lifelines", "version": version("lifelines")},
        "confidence_level": CONFIDENCE_LEVEL,
        "time_unit": "unknown",
        "follow_up_limit": follow_up_limit,
        "groups": curves,
    }
    return artifact, counts, warnings


def _finite_or_none(value: float) -> float | None:
    return float(value) if math.isfinite(value) else None


def _fit_group(group_value: float, values: list[tuple[float, bool]]) -> dict[str, Any]:
    durations = [item[0] for item in values]
    events = [item[1] for item in values]
    fitter = KaplanMeierFitter(alpha=1 - CONFIDENCE_LEVEL, label="survival")
    fitter.fit(durations, event_observed=events)
    survival = fitter.survival_function_["survival"]
    confidence = fitter.confidence_interval_survival_function_
    lower, upper = confidence.columns
    curve = [
        {
            "time": float(time),
            "survival": float(probability),
            "confidence_lower": float(confidence.loc[time, lower]),
            "confidence_upper": float(confidence.loc[time, upper]),
        }
        for time, probability in survival.items()
    ]
    event_table = [
        {
            "time": float(time),
            "removed": int(row["removed"]),
            "observed": int(row["observed"]),
            "censored": int(row["censored"]),
            "at_risk": int(row["at_risk"]),
        }
        for time, row in fitter.event_table.iterrows()
    ]
    return {
        "id": f"group-{group_value:g}",
        "value": group_value,
        "label": f"{group_value:g}",
        "patient_count": len(values),
        "event_count": sum(events),
        "median_survival": _finite_or_none(float(fitter.median_survival_time_)),
        "median_reached": math.isfinite(float(fitter.median_survival_time_)),
        "curve": curve,
        "event_table": event_table,
    }
