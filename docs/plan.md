# KMplot survival-analysis platform

## Summary and development phases

Extend the existing probeQC application into a biostatistics platform using Python 3.12+,
FastAPI, Pydantic, SQLAlchemy async, asyncpg, pytest, and Docker.

1. **Phase 1 — analysis API:** select and filter clinical data, group patients, run
   Kaplan–Meier survival analysis in Python, and persist reloadable results in a new,
   separate PostgreSQL database. This phase has no browser UI or plot-rendering endpoints.
2. **Phase 2 — result presentation:** use Jinja2 to display saved analyses and plots.
   Keep presentation independent of analysis execution and the source clinical database.

Use Jinja2 rather than the previously proposed React, TypeScript, and Vite frontend.
Preserve the existing `/api/v1/probequality/{term}` contract and behaviour.

## Phase 1: analysis API

### Request contract

`POST /api/v1/analyses` accepts:

```json
{
  "analysis": "kaplan_meier",
  "dataset": "breast_clinical",
  "filters": [
    {"variable": "histology", "values": [1, 2]},
    {"variable": "stage", "values": [1, 2]}
  ],
  "settings": {
    "survival": "os",
    "follow_up_limit": null,
    "grouping": {
      "type": "clinical",
      "variable": "grade"
    }
  }
}
```

- Use consistent `snake_case` names. `grouping` replaces the earlier `split` proposal;
  `clinical` is the more precise name for the earlier `cohort` strategy.
- Resolve public dataset and variable identifiers through an explicit server-side registry.
  Map `breast_clinical` to `breast_clinical_clin` and `os` to `os_time` and `os_event`.
  Never accept arbitrary SQL identifiers from clients.
- Initially support only `kaplan_meier`, `breast_clinical`, `os`, and clinical grouping
  by `histology`, `stage`, or `grade`.
- Filters support those same clinical variables and category codes 1–4. Use OR within a non-empty `values` list
  and AND between filters; an omitted or empty filter list imposes no restrictions.
  Reject repeated filters for the same variable, unsupported variables, and invalid values.
  The current source audit found legacy `-1` missing codes and histology category 5; exclude
  those values under this initial public contract and report the exclusion counts.
- Apply filters before grouping. Each distinct valid value of the grouping variable
  produces one Kaplan–Meier curve.
- `follow_up_limit` is optional; null or omission means no limit. Proposed behaviour is
  administrative censoring: cap durations at the limit and censor events after it, keeping
  events exactly at the limit. Confirm this policy and the source time units before coding.
- Reject unexpected request fields and unsupported settings with actionable validation errors.

### Grouping design and future extensions

Treat `grouping` as a strategy-specific object selected by its required `type` field.
Initially use one strict clinical model. When additional strategies are implemented, use
Pydantic discriminated unions and OpenAPI `oneOf` schemas with `type` as the discriminator.
Avoid a single object with many unrelated optional fields.

A future expression strategy could accept:

```json
{
  "type": "gene_expression",
  "gene": "ESR1",
  "cutoff": {
    "method": "median"
  }
}
```

- Expression grouping is a future capability, not an accepted phase-1 request.
- Calculate expression cutoffs on the filtered eligible population and persist the resolved
  numeric thresholds alongside the request and resulting group definitions.
- Before implementing expression grouping, specify gene/probe resolution, expression source,
  missing values, and assignment of values tied at a cutoff.
- Define quartile strategies explicitly: four groups and lowest-versus-highest quartile
  comparisons are different operations. Do not introduce an ambiguous `quartiles` method.
- Filters determine eligibility; grouping assigns eligible patients to analysis groups.

### Execution and response interfaces

- Proposed phase-1 default: complete calculation and persistence within the POST request;
  run CPU-heavy computation outside the async event loop. Background jobs are deferred
  unless execution-time requirements make them necessary.
- Return `201 Created` only after results are committed, with a UUID analysis ID, analysis
  type, completed status, links, and a `Location` header pointing to the saved analysis.
- `GET /api/v1/analyses/{id}` returns the submitted configuration, timestamps, status,
  inclusion/exclusion counts, warnings, and result links.
- `GET /api/v1/analyses/{id}/result` returns the saved, versioned survival artifact.
  Retrieval must not rerun fitting or access the clinical source database.
- Retain the existing error envelope and request IDs. Use `422` for invalid settings or
  no usable observations, `404` for unknown analysis IDs, and `503` for database outages.
  Add structured field details where necessary without breaking existing error consumers.
- Keep Swagger and the committed OpenAPI contract synchronized with implemented routes.

### Statistical computation

- Use a pure Python analysis function, with `lifelines.KaplanMeierFitter` as the proposed
  estimator. Record the implementation version and statistical conventions.
- Validate duration, event, and grouping data before fitting; report excluded-record counts
  and reasons. Confirm source missing-value codes, event coding, time units, and patient
  uniqueness before finalizing preprocessing.
- Save per-group survival probabilities, confidence intervals, event tables, patient/event
  counts, and median survival. Represent a median not reached using null and an explicit
  indicator rather than non-standard JSON infinity.
- Define confidence level, missing-group handling, and minimum usable-group rules before
  implementation. Log-rank comparisons, hazard ratios, and Cox models are outside phase 1.

## Separate result database and reloadable survival artifacts

- Keep the existing `DATABASE_URL` for the read-only `kmplot` source connection and add
  `ONKOBANK_KMPLOT_DB_URL` for the separate `onkobank_kmplot` database.
  These must identify different databases; reject accidental reuse of the source database.
- Never write analysis records, migrations, temporary tables, or results into `kmplot`.
  Use read-only source transactions and a read-only source role where available.
- Provision the results database explicitly and apply versioned schema migrations only to
  it. Normal application startup must not create or modify the source database.
- Store an analysis record with request configuration, timestamps, dataset/endpoint
  metadata, source provenance where available, counts, warnings, and result-schema and
  analysis-library versions.
- Store related group records with stable IDs, grouping values and labels, patient/event
  counts, and summaries. Store versioned survival artifacts in JSONB linked to the analysis
  and group records; commit each completed analysis and its artifacts atomically.
- The recommended saved survival object is a structured representation containing curve
  coordinates, confidence intervals, and event tables sufficient to recreate plots without
  refitting. Confirm whether reconstruction of the fitted Python estimator is also required;
  do not silently substitute a Python pickle for a portable result artifact.
- Persist resolved grouping rules and numeric cutoffs when applicable. Presentation must
  not need to infer labels or recompute thresholds.
- Configure credentials through local environment variables; never commit passwords.
  Document container-accessible database addresses and readiness for both databases.

## Phase 2: independent Jinja2 presentation

- Add Jinja2 pages that load an existing analysis by ID and display its configuration,
  group summaries, warnings, and survival plots.
- Use a result-reading service shared with the retrieval API. In-process presentation may
  call that service directly rather than making loopback HTTP requests.
- Keep plotting in a presentation module consuming the versioned result artifact. It must
  not import the runner, query patient data, or fit an estimator to render a saved result.
- Select plotting library and output formats in phase 2. UI and plotting dependencies do
  not belong in the phase-1 runner.

## Architecture and code conventions

- Use a modular monolith grouped by feature. Keep application assembly, middleware,
  exception handlers, and lifecycle management in `app/main.py`; move routes to controllers.
- **Controllers:** validate request structure, call services, map response schemas, and set
  HTTP metadata. No SQL or statistical calculations.
- **Services:** handle semantic validation, analysis orchestration, and transaction boundaries.
  Use typed application data without FastAPI request, response, or HTTP-exception dependencies.
- **Repositories:** execute bound queries and map persistence records to typed objects.
  Separate source readers from results writers; repositories never commit independently.
- Inject dependencies; use request-scoped sessions and translate persistence failures into
  application errors. Keep API schemas distinct from database and statistical objects.
- Follow PEP 8, four-space indentation, a 100-character line limit, public type annotations,
  and Ruff formatting/linting. Add `docs/code-style.md` and update startup/check documentation.
- Document statistical assumptions, units, missing-value handling, and reference methods.
  Never log credentials, patient records, or sensitive analysis inputs.

## Validation and acceptance

### Phase 1

- Preserve existing probe-quality API, service, repository, and OpenAPI tests.
- Test request validation, filter combination, clinical grouping, unsupported strategies,
  persistence/retrieval, unknown IDs, and consistent failure responses.
- Validate fitting against small datasets with known survival steps, tied times, censoring,
  all-censored observations, median not reached, and follow-up-limit boundary cases.
- Cover missing/invalid observations, empty filtered data, group exclusions, and per-group
  counts using the agreed statistical rules.
- Repository integration tests use disposable source and results databases; prove that
  source reads do not write and result transactions cannot target the source database.
- Verify atomic persistence and artifact round-tripping. Retrieve saved results with source
  access unavailable to establish independence from the runner and clinical database.
- Tests never modify the local `kmplot` database. Validate migrations on disposable result
  databases, and document explicit provisioning, configuration, and checks.

### Phase 2

- Verify Jinja2 pages and plots render from saved artifacts without source access or refitting.
- Check group labels, confidence intervals, time units, warnings, and unknown-analysis pages.

## Decisions still requiring confirmation

- Source audit confirms unique patient IDs, `os_event` values -1/0/1, and -1 missing category
  codes. The exact `os_time` unit still requires dataset documentation.
- Follow-up administrative-censoring policy; confidence level; handling of missing grouping
  values; and minimum usable observations/groups.
- Whether structured survival artifacts are sufficient or estimator reconstruction is required.
- Request-bound execution is the proposed default; verify runtime and concurrency requirements.
- Authentication, uploads, retention/deletion policy, background queues, expression grouping,
  and plot formats remain outside the initial implementation.
