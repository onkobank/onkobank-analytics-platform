# OnkoBank architecture

This document describes the application's components, their responsibilities, and the
decisions behind their boundaries. Feature-specific statistical rules, API contracts,
and database schemas belong in their respective documentation and code.

See [plan.md](plan.md) for development direction, [code-style.md](code-style.md) for coding
conventions, [AGENTS.md](../AGENTS.md) for contributor instructions, and
[README.md](../README.md) for setup. The [OpenAPI contract](../api/openapi.yaml) documents
the HTTP interfaces.

## Purpose and scope

OnkoBank is a biostatistical tool for running analyses on existing datasets, storing
results, and presenting them through a browser interface and an API.

The application is currently a **modular monolith**: presentation, API, orchestration,
scientific computation, and data access run in one deployable Python application.
Their responsibilities remain separate so presentation can evolve independently of analysis.

Analyses currently execute in Python. A later phase will add R as another execution
backend. R integration is planned and is not part of the current runtime.

## System overview

```mermaid
flowchart LR
    Browser[Browser] --> Presentation[Presentation layer]
    Client[API client] --> API[API layer]
    subgraph Application[OnkoBank monolith]
        Presentation --> Services[Application services]
        API --> Services
        Services --> Execution[Analysis execution]
        Services --> Data[Data access]
    end
    Execution --> Python[Python statistical libraries]
    Execution -. Future integration .-> R[R runtime]
    Data -->|Read only| Source[(External source database)]
    Data -->|Read and write| Results[(Application results database)]
```

Presentation and API are entry points into the same application services. The browser
uses the API to start analyses and server-rendered HTML to display results. Direct API
clients can run analyses and retrieve structured results independently of the browser.

## Application components

### Presentation layer

The interface uses Jinja2 templates, plain CSS, and JavaScript. FastAPI serves pages and
static assets from the monolith; there is no separate frontend application or build pipeline.

- Collect user inputs and display execution states.
- Render pages, plots, and saved results.
- Retrieve results through application services.
- Keep statistical calculations and direct source-data queries outside this layer.

Templates and assets live in `app/templates/` and `app/static/`. Python presentation
helpers belong to the relevant feature module.

### API layer

FastAPI controllers expose versioned HTTP interfaces.

- Validate request structure using Pydantic schemas.
- Resolve dependencies and invoke application services.
- Map application results into response schemas and set HTTP status codes and headers.
- Delegate business rules, semantic validation, and scientific work to services.
- Keep SQL and statistical calculations outside controllers.

Common middleware and exception handlers provide request IDs and consistent error responses.

### Application services

- Apply business rules and validate the meaning of inputs in the application context.
- Coordinate data loading, analysis execution, and persistence.
- Own transaction boundaries and commit related writes together.
- Accept and return typed application data.
- Keep result retrieval independent of analysis execution.
- Delegate queries to repositories and scientific calculations to analysis functions.
- Remain independent of templates and HTTP request/response objects.

Result retrieval is a separate responsibility from running an analysis. A saved result
can be read and displayed without loading source data or rerunning scientific code.

### Analysis execution

Python functions and statistical libraries provide the current implementation.

- Accept prepared analysis inputs and return structured results.
- Implement scientific calculations and analysis-specific mathematical validation.
- Keep HTTP, templates, database access, and transaction management outside scientific code.
- Preserve an execution boundary that can later support R through an adapter.

The general workflow is:

```mermaid
flowchart LR
    Input[Validate inputs] --> Load[Load source data]
    Load --> Prepare[Prepare analysis inputs]
    Prepare --> Compute[Run analysis]
    Compute --> Save[Store structured results]
    Save --> Present[Retrieve and present results]
```

Services coordinate this workflow. Computation runs outside the async event loop, while
the initiating HTTP request currently waits for completion. There is no durable job queue.

In a later phase, execution will also support R. The intended boundary is an adapter that
accepts prepared inputs and returns structured outputs, keeping R-specific invocation and
serialization out of controllers and presentation. The integration mechanism, runtime
isolation, and packaging remain future decisions.

### Data access and databases

SQLAlchemy asynchronous sessions and asyncpg provide PostgreSQL access.

- Encapsulate queries and map database records into typed application data.
- Use bound query parameters and explicitly allowed database identifiers.
- Separate source-data readers from application-results persistence.
- Leave commits and transaction boundaries to application services.
- Keep business rules, scientific calculations, and HTTP handling outside repositories.

There are two database roles:

- **Source database:** externally owned datasets, accessed read-only. Application writes,
  migrations, and temporary tables must never target this database.
- **Application results database:** application-owned analysis configuration, metadata,
  and saved results. This is the writable persistence boundary.

They use separate connections and pools. Configuration checks prevent obvious reuse of
the same database, and source connections default to read-only transactions. Schema and
migration details are maintained alongside the persistence implementation.

Saved results use structured, versioned data rather than serialized Python objects.
Presentation and retrieval therefore remain independent of language-specific estimators.
Future Python and R execution paths should preserve this separation.

### Shared infrastructure and dependency direction

Application assembly has these responsibilities:

- Load configuration and construct shared dependencies.
- Manage application lifecycle and connection pools.
- Register middleware, exception handlers, routes, and static assets.
- Supply dependencies through constructors and FastAPI dependency providers.

Feature modules contain their own controllers, schemas, domain objects, services,
repositories, and scientific functions.

```text
Presentation / API controllers → Application services → Repositories
                                                    → Analysis execution
```

Domain data and scientific functions should remain usable without the web framework.

## Technology and deployment

| Area | Current technology |
| --- | --- |
| Runtime | Python 3.12+ |
| HTTP server and API | Uvicorn and FastAPI |
| Boundary validation | Pydantic |
| Presentation | Jinja2, JavaScript, CSS, and SVG |
| Scientific computation | Python libraries, currently including lifelines |
| Data access | SQLAlchemy async and asyncpg |
| Database | PostgreSQL |
| Local deployment | Docker Compose or a local Python virtual environment |
| Planned execution extension | R |

Compose runs the application and its results database. The source database belongs to
another project and must be reachable separately. The application can also run locally
while connecting to containerized databases.

Environment settings configure database connections, pools, and logging. Local and container
execution require different reachable database addresses. Credentials belong in environment
configuration and must not appear in documentation or logs.

The current container setup supports development with mounted code and Uvicorn reload.
It is not a complete production deployment specification.

Liveness and readiness endpoints distinguish process availability from database connectivity.
Request IDs connect HTTP responses to structured logs. Public errors use a consistent
envelope; server diagnostics provide details without exposing credentials or patient-level
data. Readiness currently checks connectivity, not schema completeness.

## Design decisions and tradeoffs

| Decision | Reason and consequence |
| --- | --- |
| Modular monolith | Simple development and deployment; components cannot yet scale independently |
| Presentation and API share services | Reuses orchestration and keeps business rules out of UI and HTTP handlers |
| Separate source and results databases | Protects externally owned datasets and isolates application writes |
| Scientific code independent of HTTP and persistence | Enables isolated testing and future execution backends |
| Python execution now, R later | Delivers current capabilities while preserving a boundary for additional tooling |
| Request-bound execution | Simple lifecycle; clients wait, and long analyses face request timeouts |
| Structured, versioned results | Presentation is independent of fitting and language-specific objects; compatibility must be maintained |
| Jinja2 with small JavaScript enhancements | One application and no frontend build; interactive behaviour is maintained explicitly |
| Explicit dataset/variable mapping | Controlled access and validation; adding data sources requires code changes |

## Validation and current limitations

Validation covers scientific functions, service behaviour, HTTP contracts, configuration,
persistence adapters, and presentation. Database integration tests use disposable databases.
Browser checks cover responsive layout and interaction states. Passing isolated or mocked
tests does not establish successful execution against live databases.

Current limits and extension points:

- Selected data is loaded into memory. Threads keep computation off the event loop but
  do not provide durable execution, hard concurrency limits, or workload isolation.
- There is no job queue, persisted execution-progress model, or retry/idempotency mechanism.
- Source datasets are not versioned or snapshotted, limiting exact reproduction after changes.
- R execution is not implemented; its integration and deployment model remain to be designed.
- Login verifies credentials through the external auth service. Revocable browser sessions
  live in the results database and include the selected application's permission codes.
- Analysis ownership checks, permission enforcement, and retention/deletion policies are absent.
  A result identifier is not an access-control mechanism.
- Plotting and export capabilities are basic.
- Result-format changes need explicit compatibility handling. Schema changes currently use
  SQL files without an automated migration-history runner.
- Production operation needs decisions on durable storage, backups, migrations, credentials,
  TLS, resource limits, and process management.

Keep feature-specific rules and proposed functionality in their appropriate documents.
Use separate architecture decision records when a significant choice needs a fuller
comparison of alternatives and rationale.
