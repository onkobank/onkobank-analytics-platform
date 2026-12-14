import os
from pathlib import Path

import yaml

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://reader:pass@localhost/kmplot")

from app.config import Settings
from app.main import create_app


def test_checked_in_openapi_matches_runtime_endpoint_contract() -> None:
    checked_in = yaml.safe_load(Path("api/openapi.yaml").read_text())
    runtime = create_app(
        Settings(database_url="postgresql+asyncpg://reader:pass@localhost/kmplot")
    ).openapi()
    path = "/api/v1/probequality/{term}"

    assert checked_in["openapi"] == runtime["openapi"]
    assert path in checked_in["paths"] and path in runtime["paths"]
    for schema in (checked_in, runtime):
        parameters = schema["paths"][path]["get"]["parameters"]
        option = next(
            parameter for parameter in parameters if parameter["name"] == "probe_set_option"
        )
        assert option["required"] is True
        option_schema = option["schema"]
        if "$ref" in option_schema:
            component_name = option_schema["$ref"].rsplit("/", 1)[1]
            option_schema = schema["components"]["schemas"][component_name]
        assert option_schema["enum"] == ["user_selected", "all_values", "jetset"]

    assert "/api/v1/analyses" in checked_in["paths"]
    grouping = checked_in["components"]["schemas"]["ClinicalGrouping"]
    assert grouping["properties"]["type"]["const"] == "clinical"
