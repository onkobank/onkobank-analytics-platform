# KMplot analysis API

## Access

- Landing page — [http://localhost:8000/](http://localhost:8000/)
- Analysis wireframe — [http://localhost:8000/analysis/start](http://localhost:8000/analysis/start)
- Swagger UI — [http://localhost:8000/docs](http://localhost:8000/docs)
- Application HTTP port — `8000`
- Docker Compose results database ports — `5434` on the host and `5432` in the container
- External KMplot source database — `5433` is the example host port in `.env.example`

## Installation and start

Both options require the existing `kmplot` PostgreSQL source database to be running.
The application reads clinical data from it and writes analysis artifacts to a separate
results database. See [`.env.example`](.env.example) for connection string templates.

### Docker Compose

```sh
cp .env.example .env
```

Set this required variable in `.env`:

- `KMPLOT_SOURCE_DOCKER_URL` points to the existing KMplot source database from inside
  the API container. Use the existing source credentials. The example address is
  `host.docker.internal:5433`.

Compose passes this URL to the API container as `DATABASE_URL` and supplies
`ONKOBANK_KMPLOT_DB_URL` for the Compose results database.

```sh
docker compose up
```

Compose builds the API image on each startup and reuses cached layers where possible.
Compose applies the results migration when it initializes a fresh results database.
The API readiness endpoint checks connectivity to the external source.

### Local Python

Use Python 3.12 or later and run these commands from the repository root.

```sh
python3 -m venv .venv
.venv/bin/pip install .
cp .env.example .env
```

Set these variables in `.env`:

- `DATABASE_URL` is the read-only KMplot source connection URL and is required for startup.
- `ONKOBANK_KMPLOT_DB_URL` is the separate results database connection URL and is required
  to save and retrieve analyses.

Use `localhost` for databases reachable on the local host. Create a separate results database and apply
[`001_create_analyses.sql`](migrations/results/001_create_analyses.sql) to it.

```sh
.venv/bin/uvicorn app.main:app --reload
```

### Optional login

- `ONKOBANK_AUTH_BASE_URL` is the auth service origin. Local Python defaults to
  `http://localhost:8081`. Compose defaults to `http://host.docker.internal:8081`
  for an auth service hosted on your machine.
- `ONKOBANK_INTERNAL_AUTH_KEY` is the server-to-server auth key. Set it in your
  environment or private `.env` file to enable login.
- `ONKOBANK_AUTH_APPLICATION_ID` selects which application permissions to load.
  The default is `bff95a32-ea98-49b6-8140-3bb5e6413b17`.

Login needs a results database. Compose initializes new databases with both results
migrations. For an existing results database, apply
[`002_create_auth_sessions.sql`](migrations/results/002_create_auth_sessions.sql)
once before enabling login. For a fresh local results database, apply it after migration 001.
Only apply these migrations to the project-owned results database. Outside development,
serve OnkoBank and the authentication service over HTTPS and set `ENVIRONMENT=production`.

## Architecture

See [architecture.md](docs/architecture.md) for system structure, data flows, database
boundaries, design decisions, and current limitations.

## Analysis wireframe

The analysis wireframe's dropdowns and radio controls
are interactive, but Run analysis displays a wireframe notice without submitting data.
Patient filters offer Histology (Breast invasive carcinoma (NST), Not malignant, Other),
Stage (1–4), and Grade (1–4), each with a label beside a single-select dropdown.
Histology labels are placeholders without verified source-code mappings. Saved result
pages still display stored results; patient filter controls show wireframe defaults.
The collapsible menu remembers your desktop preference.
The results panel previews a static Kaplan-Meier chart with dummy analysis settings,
patient filters, p value, hazard rate, and FDR. These illustrative values are independent
of the form controls and are never saved or returned by the analysis API.

The settings box offers overall/relapse free survival, follow-up thresholds from 2 to
48 months (every 2 months, default All), and univariate/multivariate Cox regression.
Relapse and Cox execution are not yet implemented, and month thresholds require
confirmation of the source time unit before connecting the wireframe to analysis execution.
Saved follow-up limits remain visible, including values outside the new option list.

## API usage

The source-controlled API contract is [api/openapi.yaml](api/openapi.yaml).

Create a Kaplan–Meier analysis with `POST /api/v1/analyses`, retrieve metadata at
`GET /api/v1/analyses/{id}`, retrieve the portable result artifact at
`GET /api/v1/analyses/{id}/result`, and view the Jinja2 result page at `/analyses/{id}`.
The analysis request supports `breast_clinical`, overall survival, clinical filters, and
clinical grouping by `histology`, `stage`, or `grade`.

## Database details

The repository reads the existing `genevsaffy` and `jetset_score2` tables only; it does not run migrations. The legacy schema uses `genevsaffy.affyid`, `genevsaffy.genesymbol`, and `genevsaffy.platform`; `jetset_score2` uses `affyid`, `nprobes`, `specificity`, `coverage`, `robust`, `overall`, and `best`.

`DATABASE_URL` is forced into read-only transaction mode. `ONKOBANK_KMPLOT_DB_URL` must point
to a different database; application startup rejects configurations that target the same
host, port, and database name.

## Development checks

```sh
.venv/bin/pip install --group dev
.venv/bin/pytest -q
```

Set `TEST_DATABASE_URL` to run the PostgreSQL repository integration fixture against a disposable database.
