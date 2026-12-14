import os
import re
from datetime import UTC, datetime
from uuid import UUID, uuid4

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://reader:pass@localhost/kmplot")

from fastapi.testclient import TestClient

from app.analysis.controller import get_analysis_reader, get_analysis_service
from app.analysis.domain import StoredAnalysis
from app.config import Settings
from app.main import create_app


class FakeService:
    def __init__(self, analysis_id: UUID) -> None:
        self.analysis_id = analysis_id

    async def create(self, _):
        return self.analysis_id


class FakeReader:
    def __init__(self, stored: StoredAnalysis) -> None:
        self.stored = stored

    async def get(self, _):
        return self.stored


def payload() -> dict:
    return {
        "analysis": "kaplan_meier",
        "dataset": "breast_clinical",
        "filters": [{"variable": "stage", "values": [1, 2]}],
        "settings": {
            "survival": "os",
            "grouping": {"type": "clinical", "variable": "grade"},
        },
    }


def test_create_analysis_returns_location_and_links() -> None:
    analysis_id = uuid4()
    app = create_app(Settings(database_url="postgresql+asyncpg://reader:pass@localhost/kmplot"))
    app.dependency_overrides[get_analysis_service] = lambda: FakeService(analysis_id)
    with TestClient(app) as client:
        response = client.post("/api/v1/analyses", json=payload())

    assert response.status_code == 201
    assert response.headers["Location"] == f"/api/v1/analyses/{analysis_id}"
    assert response.json()["links"]["display"] == f"/analyses/{analysis_id}"


def test_request_rejects_duplicate_filters_and_extra_fields() -> None:
    app = create_app(Settings(database_url="postgresql+asyncpg://reader:pass@localhost/kmplot"))
    app.dependency_overrides[get_analysis_service] = lambda: FakeService(uuid4())
    request = payload()
    request["filters"].append({"variable": "stage", "values": [3]})
    request["unexpected"] = True
    with TestClient(app) as client:
        response = client.post("/api/v1/analyses", json=request)

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_analysis_requires_separate_results_database_configuration() -> None:
    app = create_app(Settings(database_url="postgresql+asyncpg://reader:pass@localhost/kmplot"))
    with TestClient(app) as client:
        response = client.post("/api/v1/analyses", json=payload())

    assert response.status_code == 503
    assert response.json()["code"] == "database_unavailable"


def test_saved_result_and_html_use_reader_artifact() -> None:
    analysis_id = uuid4()
    artifact = {
        "schema_version": "1.0",
        "method": "kaplan_meier",
        "groups": [
            {
                "id": "group-1",
                "label": "Grade 1",
                "value": 1,
                "patient_count": 2,
                "event_count": 1,
                "median_survival": None,
                "median_reached": False,
                "curve": [{"time": 0, "survival": 1}],
            }
        ],
    }
    stored = StoredAnalysis(
        id=analysis_id,
        analysis="kaplan_meier",
        status="completed",
        created_at=datetime.now(UTC),
        request=payload(),
        counts={"included": 2},
        warnings=[],
        schema_version="1.0",
        artifact=artifact,
    )
    app = create_app(Settings(database_url="postgresql+asyncpg://reader:pass@localhost/kmplot"))
    app.dependency_overrides[get_analysis_reader] = lambda: FakeReader(stored)
    with TestClient(app) as client:
        result = client.get(f"/api/v1/analyses/{analysis_id}/result")
        page = client.get(f"/analyses/{analysis_id}")
        fragment = client.get(f"/analyses/{analysis_id}?fragment=1")

    assert result.status_code == 200
    assert result.json()["artifact"]["groups"][0]["label"] == "Grade 1"
    assert page.status_code == 200
    assert "Grade 1" in page.text
    assert "<svg" in page.text
    assert 'name="grouping" value="grade" required checked' in page.text
    assert "<svg" in fragment.text
    assert "<html" not in fragment.text
    assert 'id="analysis-form"' not in fragment.text


def test_landing_page_lists_analysis_options() -> None:
    app = create_app(Settings(database_url="postgresql+asyncpg://reader:pass@localhost/kmplot"))
    with TestClient(app) as client:
        page = client.get("/")
        icon = client.get("/static/onkobank_logo_0.png?v=2")
        apple_icon = client.get("/static/apple-touch-icon.png")

    assert page.status_code == 200
    assert (
        '<link rel="icon" type="image/png" '
        'href="http://testserver/static/onkobank_logo_0.png?v=2">' in page.text
    )
    assert icon.status_code == 200
    assert icon.headers["content-type"] == "image/png"
    assert apple_icon.status_code == 200
    assert apple_icon.headers["content-type"] == "image/png"
    rna, protein = page.text.split('<h2 id="protein-heading">Protein</h2>', 1)
    assert '<h2 id="rnaseq-heading">RNAseq</h2>' in rna
    assert re.findall(r"disabled>Start analysis for ([^<]+)", rna) == [
        "bladder cancer",
        "brain cancer",
        "colon cancer",
        "liver cancer",
        "ovarian cancer",
        "pancreatic cancer",
        "skin cancer",
        "renal carcinoma",
    ]
    assert re.findall(r"disabled>Start analysis for ([^<]+)", protein) == [
        "pan-cancer",
        "liver cancer",
    ]
    assert 'href="http://testserver/analysis/start" aria-describedby="protein-note"' in protein
    assert ">Start analysis for breast cancer</a>" in protein
    assert page.text.count("Start analysis for ") == 11


def test_start_workspace_and_static_assets_need_no_database() -> None:
    app = create_app(Settings(database_url="postgresql+asyncpg://reader:pass@localhost/kmplot"))
    with TestClient(app) as client:
        page = client.get("/analysis/start")
        assert page.status_code == 200
        assert "OnkoBank" in page.text
        assert 'id="analysis-form"' in page.text
        assert '<section class="card input-column" aria-labelledby="configuration-heading">' in page.text
        assert '<h2 id="configuration-heading">Analysis configuration</h2>' in page.text
        assert 'id="results-content"' in page.text
        for heading in ("Survival configuration", "Analysis configuration", "Filter for cohort"):
            assert heading in page.text
        assert 'name="show_proportion_at_survival" disabled' in page.text
        assert 'name="cox_regression" value="univariate" checked' in page.text
        assert 'name="cox_regression" value="multivariate"' in page.text
        cohort = re.findall(r'name="grouping" value="([^"]+)"', page.text)
        assert cohort == [
            "histology", "stage", "grade", "tumor_size", "node_positive", "stage_t",
            "stage_m", "age", "sex", "race", "diagnosis_year", "surgery", "chemotherapy",
            "esr_status", "her2_status", "pgr_status",
        ]
        assert 'type="submit"' in page.text
        assert "Kaplan–Meier grouping is available." in page.text
        for asset in ("workspace.css", "workspace.js", "onkobank_logo_0.png"):
            assert client.get(f"/static/{asset}").status_code == 200
