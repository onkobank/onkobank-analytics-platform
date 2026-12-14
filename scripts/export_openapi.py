from pathlib import Path

import yaml

from app.config import Settings
from app.main import create_app


settings = Settings(database_url="postgresql+asyncpg://reader:pass@localhost/kmplot")
schema = create_app(settings).openapi()
Path("api/openapi.yaml").write_text(yaml.safe_dump(schema, sort_keys=False))
