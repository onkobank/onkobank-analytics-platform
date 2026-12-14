from pathlib import Path
from typing import Annotated
from uuid import UUID
from xml.etree import ElementTree

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.analysis.schemas import (
    AnalysisCreate,
    AnalysisCreated,
    AnalysisLinks,
    AnalysisMetadata,
    AnalysisResult,
)
from app.analysis.services import AnalysisReader, AnalysisService
from app.models import ErrorResponse

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).parent.parent / "templates")


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def landing_page(request: Request):
    return templates.TemplateResponse(request=request, name="landing.html")


@router.get("/analysis/start", response_class=HTMLResponse, include_in_schema=False)
async def start_analysis(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="analysis_start.html",
        context=workspace_context(),
    )


async def get_analysis_service(request: Request):
    if request.app.state.results_session_factory is None:
        raise OSError("ONKOBANK_KMPLOT_DB_URL is not configured")
    async with request.app.state.source_session_factory() as source_session:
        async with request.app.state.results_session_factory() as result_session:
            from app.analysis.repositories import AnalysisResultRepository, ClinicalDataRepository

            yield AnalysisService(
                ClinicalDataRepository(source_session),
                AnalysisResultRepository(result_session),
                result_session,
            )


async def get_analysis_reader(request: Request):
    if request.app.state.results_session_factory is None:
        raise OSError("ONKOBANK_KMPLOT_DB_URL is not configured")
    async with request.app.state.results_session_factory() as result_session:
        from app.analysis.repositories import AnalysisResultRepository

        yield AnalysisReader(AnalysisResultRepository(result_session))


def links(analysis_id: UUID) -> AnalysisLinks:
    root = f"/api/v1/analyses/{analysis_id}"
    return AnalysisLinks(self=root, result=f"{root}/result", display=f"/analyses/{analysis_id}")


@router.post(
    "/api/v1/analyses",
    response_model=AnalysisCreated,
    status_code=status.HTTP_201_CREATED,
    responses={422: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
async def create_analysis(
    payload: AnalysisCreate,
    response: Response,
    service: Annotated[AnalysisService, Depends(get_analysis_service)],
) -> AnalysisCreated:
    analysis_id = await service.create(payload)
    result_links = links(analysis_id)
    response.headers["Location"] = result_links.self
    return AnalysisCreated(
        id=analysis_id, analysis="kaplan_meier", status="completed", links=result_links
    )


@router.get(
    "/api/v1/analyses/{analysis_id}",
    response_model=AnalysisMetadata,
    responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
async def get_analysis(
    analysis_id: UUID, reader: Annotated[AnalysisReader, Depends(get_analysis_reader)]
) -> AnalysisMetadata:
    result = await reader.get(analysis_id)
    return AnalysisMetadata(
        id=result.id,
        analysis=result.analysis,
        status=result.status,
        created_at=result.created_at,
        request=result.request,
        counts=result.counts,
        warnings=result.warnings,
        links=links(result.id),
    )


@router.get(
    "/api/v1/analyses/{analysis_id}/result",
    response_model=AnalysisResult,
    responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
async def get_analysis_result(
    analysis_id: UUID, reader: Annotated[AnalysisReader, Depends(get_analysis_reader)]
) -> AnalysisResult:
    result = await reader.get(analysis_id)
    return AnalysisResult(
        id=result.id, schema_version=result.schema_version, artifact=result.artifact
    )


@router.get("/analyses/{analysis_id}", response_class=HTMLResponse)
async def display_analysis(
    request: Request,
    analysis_id: UUID,
    reader: Annotated[AnalysisReader, Depends(get_analysis_reader)],
):
    from app.analysis.presentation import render_svg

    result = await reader.get(analysis_id)
    return templates.TemplateResponse(
        request=request,
        name="_analysis_results.html"
        if request.query_params.get("fragment") == "1"
        else "analysis_start.html",
        context={
            **workspace_context(result.request),
            "analysis": result,
            "plot_svg": render_svg(result.artifact),
        },
    )


def workspace_context(configuration: dict | None = None) -> dict:
    configuration = configuration or {}
    settings = configuration.get("settings", {})
    xml_dir = Path(__file__).parent / "xml"
    options = ElementTree.parse(xml_dir / "settings.xml").getroot()
    clinical = ElementTree.parse(xml_dir / "breast_clinical_filters.xml").getroot()

    def definition(root, path):
        element = root.find(path)
        return {
            "name": element.findtext("name"),
            "selected": element.get("selected") == "selected",
            "values": [
                {
                    "id": value.findtext("id"),
                    "name": value.findtext("name"),
                    "selected": value.get("selected") == "selected",
                }
                for value in element.findall("values/value")
            ],
        }

    return {
        "survival": definition(clinical, "./event[@id='surv']"),
        "threshold": definition(options, ".//filter[@id='follow_up_threshold']"),
        "proportion": definition(options, ".//filter[@id='show_proportion_at_survival']"),
        "cox": definition(options, ".//filter[@id='cox_regression']"),
        "cohort": definition(clinical, ".//filter[@id='cohort']"),
        "grouping": settings.get("grouping", {}).get("variable"),
        "follow_up_limit": settings.get("follow_up_limit"),
    }
