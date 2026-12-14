from app.analysis.cohorts import classify_observations
from app.analysis.domain import ClinicalObservation
from app.analysis.controller import workspace_context


def test_all_displayed_cohorts_have_valid_definitions():
    for option in workspace_context()["cohort"]["values"]:
        _, labels = classify_observations([], option["id"])
        assert labels


def test_age_groups_use_xml_boundaries_and_labels():
    rows = [ClinicalObservation(i, 10, 1, value) for i, value in enumerate([49, 50, 80, -1, 200])]
    result, labels = classify_observations(rows, "age")
    assert [row.group for row in result] == [1, 2, 5, None, 5]
    assert labels[1] == "18-49.9"
    assert labels[5] == "80+"


def test_grouping_preserves_unmatched_values_for_exclusion():
    rows = [ClinicalObservation(1, 10, 1, 2019), ClinicalObservation(2, 10, 1, 2018)]
    result, labels = classify_observations(rows, "diagnosis_year")
    assert [row.group for row in result] == [0, 4]
    assert labels[4] == "2015-19"
