import pytest

from app.analysis.domain import ClinicalObservation
from app.analysis.statistics import NoUsableObservationsError, fit_kaplan_meier


def observation(patient: int, duration, event, group=1) -> ClinicalObservation:
    return ClinicalObservation(patient_id=patient, duration=duration, event=event, group=group)


def test_kaplan_meier_groups_rows_and_saves_plot_ready_data() -> None:
    artifact, counts, warnings = fit_kaplan_meier(
        [
            observation(1, 1, 1, 1),
            observation(2, 2, 0, 1),
            observation(3, 1, 0, 2),
        ],
        None,
    )

    assert counts["included"] == 3
    assert warnings == []
    assert [group["value"] for group in artifact["groups"]] == [1, 2]
    first = artifact["groups"][0]
    assert first["patient_count"] == 2
    assert first["event_count"] == 1
    assert first["curve"][-1]["survival"] == pytest.approx(0.5)
    assert first["event_table"][-1]["at_risk"] == 1


def test_follow_up_limit_administratively_censors_later_events() -> None:
    artifact, counts, _ = fit_kaplan_meier([observation(1, 10, 1), observation(2, 4, 1)], 5)

    assert counts["administratively_censored"] == 1
    group = artifact["groups"][0]
    assert group["event_count"] == 1
    assert group["event_table"][-1]["time"] == 5
    assert group["event_table"][-1]["censored"] == 1


def test_missing_invalid_and_duplicate_patients_are_excluded() -> None:
    artifact, counts, warnings = fit_kaplan_meier(
        [
            observation(1, 2, 1),
            observation(1, 3, 1),
            observation(2, None, 0),
            observation(3, -1, 1),
            observation(4, 2, -1),
            observation(5, 2, 1, 5),
        ],
        None,
    )

    assert artifact["groups"][0]["patient_count"] == 1
    assert counts["excluded_missing"] == 2
    assert counts["excluded_invalid"] == 3
    assert len(warnings) == 2


def test_no_usable_observations_is_rejected() -> None:
    with pytest.raises(NoUsableObservationsError):
        fit_kaplan_meier([observation(1, None, 0)], None)
